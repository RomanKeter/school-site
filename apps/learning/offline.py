"""Пакет дня и синхронизация офлайн-ответов (раздел 23.5 ТЗ, D-700+)."""
from __future__ import annotations

import datetime as dt
import json
import logging
import uuid
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.accounts.utils import local_today
from apps.content.models import Exercise, VocabularyWord
from apps.missions.builder import ensure_mission
from apps.missions.models import DailyMission

from .models import Attempt, Block, OfflinePackage, SyncConflict
from . import services

log = logging.getLogger(__name__)

MAX_PACKAGE_BYTES = 15 * 1024 * 1024

SHELL_ASSETS = [
    "/static/css/app.css",
    "/static/js/app.js",
    "/static/js/htmx.min.js",
    "/static/js/pwa.js",
    "/static/js/sw.js",
    "/static/favicon.svg",
    "/static/img/mascot/zubrik-hello.svg",
    "/static/img/mascot/zubrik-hint.svg",
    "/static/img/mascot/zubrik-party.svg",
    "/static/img/mascot/zubrik-think.svg",
    "/static/img/mascot/zubrik-rest.svg",
    "/static/img/fenya/portrait-cut.svg",
    "/static/img/fenya/fullbody-cut.svg",
    "/static/fonts/manrope-cyrillic-500-normal.woff2",
    "/static/fonts/manrope-cyrillic-700-normal.woff2",
    "/static/fonts/manrope-cyrillic-800-normal.woff2",
    "/static/fonts/manrope-latin-500-normal.woff2",
    "/static/fonts/manrope-latin-700-normal.woff2",
    "/static/fonts/manrope-latin-800-normal.woff2",
]


def _settings_payload(child) -> dict:
    s = child.settings
    return {
        # Режим сна отключён: пустые границы, чтобы офлайн-клиент тоже не блокировал занятия.
        "quiet_from": "",
        "quiet_to": "",
        "daily_limit_min": s.daily_limit_min,
        "break_every_min": s.break_every_min,
        "days_off": list(s.days_off or []),
    }


def _exercise_payload(ex: Exercise) -> dict:
    payload = ex.payload or {}
    return {
        "id": ex.id,
        "type": ex.type,
        "payload": payload,
        "answer": ex.answer or {},
        "hints": payload.get("hints") or [],
        "skill_id": ex.skill_id,
        "solution_on_request": bool(payload.get("textbook")),
        "est_seconds": ex.est_seconds,
    }


def _word_payload(word: VocabularyWord) -> dict:
    slug = "".join(ch if ch.isalnum() else "_" for ch in (word.word or "").lower())
    image = f"/static/img/words/{slug}.svg"
    return {
        "id": word.id,
        "word": word.word,
        "translation_ru": word.translation_ru,
        "transcription": word.transcription,
        "picture": word.picture or "",
        "image": image,
        "example": word.example,
    }


def build_package(child, today: dt.date | None = None) -> dict:
    today = today or local_today(child.family)
    days = []
    exercises, words, assets = {}, {}, list(SHELL_ASSETS)
    ex_ids, word_ids = [], []
    for i, day in enumerate((today, today + dt.timedelta(days=1))):
        mission = ensure_mission(child, today=day)
        blocks = []
        for b in mission.blocks.all().order_by("order"):
            blocks.append({
                "id": b.id,
                "title": b.title,
                "kind": b.kind,
                "queue": b.queue,
                "position": b.position,
                "status": b.status,
                "play_url": f"/play/{b.id}/",
            })
            for step in b.queue or []:
                if step.get("t") == "ex" and step.get("id"):
                    ex_ids.append(int(step["id"]))
                if step.get("t") == "word" and step.get("id"):
                    word_ids.append(int(step["id"]))
        days.append({"date": day.isoformat(), "mission_id": mission.id, "status": mission.status, "blocks": blocks})
    # Одним запросом на тип, а не по запросу на шаг (было N+1).
    ex_map = Exercise.objects.in_bulk(set(ex_ids))
    word_map = VocabularyWord.objects.in_bulk(set(word_ids))
    for eid in ex_ids:
        ex = ex_map.get(eid)
        if ex:
            exercises[str(ex.id)] = _exercise_payload(ex)
    for wid in word_ids:
        w = word_map.get(wid)
        if w:
            words[str(w.id)] = _word_payload(w)
            assets.append(f"/static/img/words/{''.join(ch if ch.isalnum() else '_' for ch in (w.word or '').lower())}.svg")
    pkg = {
        "version": 1,
        "generated_at": timezone.now().isoformat(),
        "child": {"id": child.pk, "name": child.display_name, "settings": _settings_payload(child),
                  "known_topics": _known_topics_payload(child)},
        "days": days,
        "exercises": exercises,
        "words": words,
        "assets": sorted(set(assets)),
        "needs_net": ["/homework/", "/ai/teach/", "/parent/"],
    }
    raw = json.dumps(pkg, ensure_ascii=False, separators=(",", ":"))
    size = len(raw.encode())
    pkg["size_bytes"] = size
    if size > MAX_PACKAGE_BYTES:
        log.warning("Офлайн-пакет %s байт > 15 МБ", size)
    rec, _ = OfflinePackage.objects.update_or_create(
        child=child, date=today,
        defaults={"version": pkg["version"], "size_bytes": size},
    )
    pkg["package_id"] = rec.pk
    return pkg


def mark_downloaded(child, today: dt.date | None = None):
    today = today or local_today(child.family)
    OfflinePackage.objects.filter(child=child, date=today).update(downloaded_at=timezone.now())


def _int(v, default=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def sync_item(child, item: dict, app: bool = False) -> dict:
    """Принимает один офлайн-ответ. Идемпотентно по client_uuid. Сервер перепроверяет ответ.

    app=True — автономное приложение: ошибка сразу итоговая (как на сайте), задание только опубликованное."""
    raw_uuid = item.get("client_uuid") or ""
    try:
        client_uuid = uuid.UUID(str(raw_uuid))
    except (ValueError, TypeError, AttributeError):
        return {"ok": False, "error": "нужен client_uuid"}
    existing = Attempt.objects.filter(client_uuid=client_uuid).first()
    if existing and existing.child_id != child.pk:
        return {"ok": False, "error": "чужой client_uuid"}
    if existing:
        return {"ok": True, "duplicate": True, "attempt_id": existing.pk, "is_correct": existing.is_correct}

    exercise = word = block = None
    if item.get("exercise_id"):
        try:
            ex_qs = Exercise.objects.filter(pk=int(item["exercise_id"]))
        except (TypeError, ValueError):
            return {"ok": False, "error": "плохой exercise_id"}
        if app:
            ex_qs = ex_qs.filter(status="published")
        exercise = ex_qs.first()
    if item.get("word_id"):
        word = VocabularyWord.objects.filter(pk=_int(item["word_id"], -1)).first()
    if item.get("block_id"):
        block = Block.objects.filter(pk=_int(item["block_id"], -1), child=child).first()
    if exercise and exercise.type == "notebook":
        return {"ok": False, "error": "проверка в тетради"}
    if not exercise and not word:
        return {"ok": False, "error": "нет задания"}

    given = item.get("answer") or {}
    if not isinstance(given, dict):
        given = {"value": given}
    created = parse_datetime(item.get("client_created_at") or "") or timezone.now()
    if timezone.is_naive(created):
        created = timezone.make_aware(created)
    if created > timezone.now():
        created = timezone.now()
    context = item.get("context") or (block.kind if block else "mission")
    if app and context not in ("free", "lesson", "review", "mission"):
        context = "free"

    try:
        with transaction.atomic():
            att, fb = _submit(child, item, exercise, word, block, given, context, created, client_uuid, app)
    except IntegrityError:  # тот же client_uuid пришёл параллельно — уже записан
        existing = Attempt.objects.filter(client_uuid=client_uuid, child=child).first()
        if not existing:
            raise
        return {"ok": True, "duplicate": True, "attempt_id": existing.pk, "is_correct": existing.is_correct}
    return _sync_result(att, fb, item, given)


def _submit(child, item, exercise, word, block, given, context, created, client_uuid, app):
    return services.submit_answer(
        child,
        exercise=exercise,
        word=word,
        word_mode=item.get("word_mode") or "",
        block=block,
        given=given,
        attempt_no=max(1, min(_int(item.get("attempt_no"), 1), 3)),
        hints_used=max(0, min(_int(item.get("hints_used"), 0), 10)),
        duration_ms=max(0, min(_int(item.get("duration_ms"), 0), 3_600_000)),
        context=context,
        solution_shown=bool(item.get("solution_shown")),
        final_now=(app or bool(item.get("client_final"))) and (app or not exercise),
        client_uuid=client_uuid,
        client_created_at=created,
        offline=True,
    )


def _sync_result(att, fb, item, given):
    client_correct = item.get("client_correct")
    if client_correct is not None and bool(client_correct) != bool(att.is_correct):
        SyncConflict.objects.create(
            attempt=att,
            client_result={"correct": client_correct, "answer": given},
            server_result={"correct": att.is_correct, "partial": att.partial_score},
        )
    return {"ok": True, "duplicate": False, "attempt_id": att.pk, "is_correct": att.is_correct, "is_final": att.is_final, "stars": fb.get("stars", 0)}


def _known_topics_payload(child) -> dict:
    from .known import payload_for
    return payload_for(child)


def apply_known_topics_sync(child, payload: dict | None) -> dict | None:
    """Принять набор знакомых тем из офлайн-приложения. См. CONTRACT.md.

    Поддерживаемые формы:
      {"skill_ids": [...], "action": "set"|"add"|"remove"}
      {"topic_ids": [...], ...}  — раскрываются во все опубликованные навыки темы
    """
    if not payload or not isinstance(payload, dict):
        return None
    from .known import expand_topic_ids, mark_known, payload_for, set_known_for_child, unmark_known

    skill_ids = list(payload.get("skill_ids") or payload.get("known_skill_ids") or [])
    topic_ids = list(payload.get("topic_ids") or payload.get("known_topic_ids") or [])
    try:
        skill_ids = [int(x) for x in skill_ids]
        topic_ids = [int(x) for x in topic_ids]
    except (TypeError, ValueError):
        return {"ok": False, "error": "id должны быть числами"}
    ids = set(skill_ids) | expand_topic_ids(topic_ids)
    action = (payload.get("action") or "set").lower()
    if action == "add":
        added = mark_known(child, list(ids), source="sync")
        return {"ok": True, "action": "add", "added": added, **payload_for(child)}
    if action == "remove":
        removed = unmark_known(child, list(ids))
        from .known import refresh_pending_missions
        if removed:
            refresh_pending_missions(child)
        return {"ok": True, "action": "remove", "removed": removed, **payload_for(child)}
    result = set_known_for_child(child, ids, source="sync")
    result["ok"] = True
    result["action"] = "set"
    return result


def sync_known_item(child, item: dict) -> dict:
    """Один элемент синхронизации типа known_topic / known_skill."""
    from .known import expand_topic_ids, is_known, mark_known, unmark_known, refresh_pending_missions

    skill_id = item.get("skill_id")
    topic_id = item.get("topic_id")
    ids = set()
    if skill_id is not None:
        try:
            ids.add(int(skill_id))
        except (TypeError, ValueError):
            return {"ok": False, "error": "некорректный skill_id"}
    if topic_id is not None:
        try:
            ids |= expand_topic_ids([int(topic_id)])
        except (TypeError, ValueError):
            return {"ok": False, "error": "некорректный topic_id"}
    if not ids:
        return {"ok": False, "error": "нужен skill_id или topic_id"}
    want = item.get("known")
    if want is None:
        want = True
    if want:
        mark_known(child, list(ids), source="sync")
    else:
        unmark_known(child, list(ids))
        refresh_pending_missions(child)
    return {"ok": True, "skill_ids": sorted(ids), "known": bool(want)}


def sync_batch(child, items: list, known_topics=None) -> dict:
    results = []
    for it in items:
        if not isinstance(it, dict):
            results.append({"ok": False, "error": "элемент не объект"})
            continue
        kind = it.get("type") or it.get("kind") or ""
        if kind in ("known_topic", "known_skill", "known"):
            results.append(sync_known_item(child, it))
        else:
            results.append(sync_item(child, it))
    known_result = apply_known_topics_sync(child, known_topics)
    out = {"ok": all(r.get("ok") for r in results), "results": results,
           "known_topics": _known_topics_payload(child)}
    if known_result is not None:
        out["known_topics_sync"] = known_result
        if not known_result.get("ok"):
            out["ok"] = False
    return out


# ---------- «Скачать все уроки»: вся библиотека тем для работы без интернета (D-710) ----------

LIBRARY_ASSETS = SHELL_ASSETS + [
    "/static/js/offline-library.js",
    "/static/css/offline-library.css",
    "/static/img/icons.svg",
    "/manifest.webmanifest",
    "/offline/library/",
]


def _skill_payload(skill) -> dict:
    return {
        "id": skill.id,
        "title": skill.title,
        "description": skill.description,
        "rule_card": skill.rule_card,
        "worked_example": skill.worked_example or {},
        "exercises": [],
    }


def library_version() -> str:
    """Короткая метка версии контента: меняется при любом импорте заданий или тем."""
    from django.db.models import Count, Max

    from apps.content.models import Skill

    ex = Exercise.objects.filter(status="published").aggregate(n=Count("id"), t=Max("updated_at"))
    sk = Skill.objects.filter(status="published").aggregate(n=Count("id"), t=Max("updated_at"))
    stamp = f"{ex['n']}-{ex['t'].timestamp() if ex['t'] else 0:.0f}-{sk['n']}-{sk['t'].timestamp() if sk['t'] else 0:.0f}"
    return stamp


def build_library(child=None, grade: int | None = None) -> dict:
    """Все опубликованные темы класса ребёнка: теория, разобранный пример и задания с ответами.

    Ответы входят в пакет осознанно (как и в пакете дня, IMP-OFF-3): без них нельзя проверить
    задание без интернета. Сервер всё равно перепроверяет каждый ответ при синхронизации.
    """
    from apps.content.models import Skill, Subject, Unit

    if grade is None:
        grade = child.grade
    units = Unit.objects.filter(status="published", grade=grade)
    if not units.exists():
        units = Unit.objects.filter(status="published")
    units = units.select_related("subject").order_by("subject__order", "order", "id")
    unit_ids = [u.id for u in units]
    skills = (Skill.objects.filter(status="published", topic__unit_id__in=unit_ids, topic__status="published")
              .select_related("topic").order_by("topic__order", "order", "id"))
    from .known import known_skill_ids
    known = known_skill_ids(child) if child else set()
    skill_map = {}
    topics = {}
    for s in skills:
        sp = _skill_payload(s)
        sp["known"] = s.id in known
        skill_map[s.id] = sp
        t = topics.setdefault(s.topic_id, {"id": s.topic_id, "title": s.topic.title, "unit_id": s.topic.unit_id,
                                           "order": s.topic.order, "skills": []})
        t["skills"].append(sp)
    exs = (Exercise.objects.filter(status="published", is_template=False, skill_id__in=skill_map.keys())
           .exclude(type="flashcard").order_by("skill_id", "difficulty", "id"))
    total = 0
    for ex in exs:
        skill_map[ex.skill_id]["exercises"].append({
            "id": ex.id, "type": ex.type, "difficulty": ex.difficulty,
            "payload": ex.payload or {}, "answer": ex.answer or {},
        })
        total += 1
    subjects = {}
    for u in units:
        subj = subjects.setdefault(u.subject.code, {"code": u.subject.code, "title": u.subject.title,
                                                    "icon": u.subject.icon, "units": []})
        u_topics = sorted((t for t in topics.values() if t["unit_id"] == u.id), key=lambda t: (t["order"], t["id"]))
        for topic in u_topics:
            topic["known"] = bool(topic["skills"]) and all(sk.get("known") for sk in topic["skills"])
        u_topics = [t for t in u_topics if any(sk["exercises"] or sk["rule_card"] for sk in t["skills"])]
        if u_topics:
            subj["units"].append({"id": u.id, "title": u.title, "quarter": u.quarter, "topics": u_topics})
    lib = {
        "version": library_version(),
        "generated_at": timezone.now().isoformat(),
        "child": {"id": child.pk, "name": child.display_name, "known_topics": _known_topics_payload(child)} if child else None,
        "grade": grade,
        "subjects": [s for s in subjects.values() if s["units"]],
        "counts": {"skills": len(skill_map), "exercises": total},
        "assets": sorted(set(LIBRARY_ASSETS + ([f"/static/img/avatars/{child.avatar_code}.svg"] if child else []))),
    }
    raw = json.dumps(lib, ensure_ascii=False, separators=(",", ":"))
    lib["size_bytes"] = len(raw.encode())
    return lib
