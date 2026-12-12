"""P0 is opt-in. The server owns answers, help history and classifications."""
import hashlib
import json
import re
from fractions import Fraction
from math import gcd
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404

from apps.accounts.models import ChildProfile
from apps.content.models import ContentRevision
from .academy_progress import pause_reason
from .models import AcademyEvent, AcademySession

TOKEN = re.compile(r"(-?)([0-9]{1,9})(?:[ ]*/[ ]*([0-9]{1,9}))?")
MIXED = re.compile(r"(-?)([0-9]{1,9}) +([0-9]{1,9})[ ]*/[ ]*([0-9]{1,9})")
SUCCESS = {"independent", "corrected", "assisted", "after_solution"}


def parse(raw, mixed=False):
    if not isinstance(raw, str) or len(raw) > 48:
        raise ValueError
    text = raw.strip().replace("−", "-")
    m = MIXED.fullmatch(text) if mixed else None
    if m:
        sign, whole, part, denominator = m.groups()
        n, d = int(part), int(denominator)
        if not (0 < n < d and int(whole)):
            raise ValueError
        n += int(whole) * d
    else:
        m = TOKEN.fullmatch(text)
        if not m:
            raise ValueError
        sign, numerator, denominator = m.groups()
        n, d = int(numerator), int(denominator or "1")
        if not d:
            raise ValueError
    return Fraction(-n if sign else n, d), gcd(n, d) == 1


def check_answer(raw, data):
    try:
        value, reduced = parse(raw, data.get("allow_mixed", False))
    except ValueError:
        return "format", "", "Запиши целое число или дробь. Проверь, что знаменатель не равен нулю."
    if value != Fraction(data["answer"]):
        note = data.get("feedback", {}).get(raw.strip(), "Проверь, какие доли ты считаешь.")
        return "incorrect", str(value), note
    if data.get("require_reduced") and not reduced:
        return "reduce", str(value), "Значения равны. Осталось сократить дробь."
    return "correct", str(value), "Верно!"


def allowed(child):
    if not settings.ACADEMY_MATH_P0 or not child:
        raise Http404
    return ContentRevision.objects.filter(
        stage=ContentRevision.Stage.LIVE, position__page__edition__subject__code="math",
        position__page__edition__families=child.family_id,
    ).select_related("position", "position__page", "position__page__edition")


def snapshot(session):
    pos = session.revision.position
    return {
        "session_id": session.pk, "revision": session.revision_id, "position_id": pos.pk,
        "state_version": session.state_version, "step": session.step, "answer": session.draft,
        "help_level": session.help_level, "solution_seen": session.solution_seen,
        "route": session.route, "activity": session.activity,
        "next": ["save", "check", "help:1", "help:solution"] + (["help:2"] if session.help_level else []),
    }


def position_info(child, revision_id):
    rev = get_object_or_404(allowed(child), pk=revision_id)
    pos = rev.position
    public = {key: rev.data[key] for key in ("prompt", "expression", "figure") if key in rev.data}
    public.update(revision=rev.pk, position_id=pos.pk, number=pos.number, letter=pos.letter,
                  ordinal=pos.ordinal, section=pos.section, page=pos.page.printed,
                  part=pos.page.edition.part, language=pos.page.edition.language)
    session = AcademySession.objects.filter(child=child, revision=rev, activity="homework").first()
    if session:
        public["session"] = snapshot(session)
    return public


def positive_id(value):
    return type(value) is int and 0 < value < 2**63


def validate(operation, payload):
    if not isinstance(payload, dict) or not positive_id(payload.get("revision")):
        raise ValueError
    common = {"revision", "position_id", "request_id"}
    if not positive_id(payload.get("position_id")) or not isinstance(payload.get("request_id"), str):
        raise ValueError
    if operation != "start":
        common |= {"session_id", "state_version"}
        if not positive_id(payload.get("session_id")) or type(payload.get("state_version")) is not int:
            raise ValueError
    extras = {"start": set(), "check": {"answer"}, "save": {"answer"}, "help": {"level"}}
    if operation not in extras or set(payload) != common | extras[operation]:
        raise ValueError
    if operation in ("check", "save"):
        answer = payload["answer"]
        if not isinstance(answer, str) or len(answer) > 256 or "\x00" in answer:
            raise ValueError
        answer.encode()
    if operation == "help" and str(payload["level"]) not in ("1", "2", "solution"):
        raise ValueError
    return UUID(payload["request_id"])


def _classify(session):
    from django.db.models import Q

    rev = session.revision
    same = Q(revision__position=rev.position)
    for field in ("expression", "equivalence_id"):
        if rev.data.get(field):
            same |= Q(**{f"revision__data__{field}": rev.data[field]})
    history = AcademyEvent.objects.filter(same, child=session.child, policy="pilot-v1",
                                          revision__position__skill_code=rev.position.skill_code)
    if history.filter(category__in=SUCCESS).exists():
        return "repeat"
    if session.solution_seen or history.filter(category="solution").exists():
        return "after_solution"
    if session.help_level or history.filter(category__in=["hint1", "hint2"]).exists():
        return "assisted"
    return "corrected" if history.filter(category="incorrect").exists() else "independent"


@transaction.atomic
def apply(child, operation, payload):
    """Serialize per profile; the same identifier can never grant a second attempt."""
    key = validate(operation, payload)
    child = ChildProfile.objects.select_for_update().get(pk=child.pk)
    rev = get_object_or_404(allowed(child), pk=payload["revision"], position_id=payload["position_id"])
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    identity = dict(child=child, operation=operation, request_id=key)
    prior = AcademyEvent.objects.filter(**identity).first()
    if prior:
        if prior.payload_digest != digest:
            return {"status": "conflict", "feedback": "Этот запрос уже использован."}
        return prior.response

    reason = pause_reason(child)
    if reason and operation != "save":
        return {"status": "paused", "reason": reason, "feedback": "Сейчас перерыв. Можно продолжить позже."}
    normalized = category = ""
    if operation == "start":
        session, _ = AcademySession.objects.get_or_create(
            revision=rev, child=child, activity="homework", defaults={"route": {"from": "M7"}}
        )
        result = {"status": "resumed"}
    else:
        session = get_object_or_404(AcademySession, pk=payload["session_id"], child=child, revision=rev)
        if session.state_version != payload["state_version"]:
            result = {"status": "conflict", "feedback": "Есть более новая запись. Выбери, какой ответ сохранить."}
        elif operation == "help":
            level = str(payload["level"])
            if level == "2" and not session.help_level:
                result = {"status": "conflict", "feedback": "Сначала открой наводящий вопрос."}
            elif level == "solution":
                session.solution_seen = True
                category = "solution"
                result = {"status": "help", "feedback": rev.data["solution"]}
            else:
                session.help_level = max(session.help_level, int(level))
                category = "hint" + level
                result = {"status": "help", "feedback": rev.data["hints"][int(level) - 1]}
        else:
            session.draft = payload["answer"]
            result = {"status": "saved"}
            if operation == "check":
                status, normalized, feedback = check_answer(session.draft, rev.data)
                category = _classify(session) if status == "correct" else status
                result = {"status": status, "feedback": feedback, "category": category}

        if result["status"] != "conflict":
            session.state_version += 1
            session.save()
    result.update(snapshot(session))
    if reason:
        result.update(reason=reason, next=["save"])
    AcademyEvent.objects.create(**identity, session=session, revision=rev, payload_digest=digest,
                                response=result, normalized=normalized, category=category)
    return result
