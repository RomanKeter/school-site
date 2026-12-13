"""Private P0 bundles. No PDF, file path, HTML or answer goes into the legacy catalog."""
import hashlib
import json
import re
from fractions import Fraction

from django.core.exceptions import PermissionDenied
from django.db import transaction

from .management.commands.import_math_textbook import EDITION_SHA
from .models import (
    BookEdition, BookPage, ContentRevision, Exercise, RevisionReview,
    Skill, SourceExercise, Subject, Topic, Unit,
)

Stage = ContentRevision.Stage
FLOW = {
    Stage.DRAFT: Stage.EXTRACTED, Stage.EXTRACTED: Stage.SOURCE,
    Stage.SOURCE: Stage.METHOD, Stage.METHOD: Stage.READY,
    Stage.READY: Stage.LIVE, Stage.LIVE: Stage.ARCHIVED,
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate_item(row):
    require(type(row) is dict, "Expected a position")
    for key in ("section", "number", "ordinal", "page", "index"):
        require(type(row[key]) is int and 0 < row[key] < 316, "Invalid address")
    require(row["source"] == "source" and row["index"] == row["page"] + 163, "Wrong page")
    require(row["author_help"] is True and row["require_reduced"] is False, "Invalid help policy")
    require(type(row["hints"]) is list and len(row["hints"]) == 2, "Two hints required")
    require(all(type(s) is str and 0 < len(s.strip()) <= 2000 and not re.search(r"[<>\x00]", s)
                for s in [row["prompt"], row["solution"], *row["hints"]]), "Plain text required")
    require(re.fullmatch(r"[0-9]{1,9}/[1-9][0-9]{0,8}", row["answer"]), "Invalid answer")
    require(row["answer"] in row["solution"], "Missing final answer")
    feedback = row.get("feedback", {})
    require(isinstance(feedback, dict) and len(feedback) <= 12 and all(
        isinstance(v, str) and len(v) <= 300 and not re.search(r"[<>\x00]", v) for v in feedback.values()
    ), "Invalid feedback")
    if row["number"] == 1:
        f = row["figure"]
        require(row["page"] == 8 and row["section"] == 1 and not row["expression"], "Figure address")
        require(row["skill"] == "FR-PART" and f["kind"] in {"segment", "strips", "grid", "circle"}, "Figure")
        require(type(f["parts"]) is int and 1 <= f["parts"] <= 100 and isinstance(f["marked"], list),
                "Figure dimensions")
        require(all(type(n) is int and 0 <= n < f["parts"] for n in f["marked"])
                and len(set(f["marked"])) == len(f["marked"]), "Figure selection")
        require(Fraction(len(f["marked"]), f["parts"]) == Fraction(row["answer"]), "Figure answer")
        return
    require(row["section"] == 5 and row["page"] == 38 and "figure" not in row, "Expression address")
    frac = r"([0-9]{1,5}/[1-9][0-9]{0,4})"
    match = re.fullmatch(frac + r"([+-])" + frac, row["expression"])
    require(match, "Unknown expression")
    a, op, b = match.groups()
    skill = "FR-SUB" if op == "-" else "FR-ADD-S" if row["number"] == 109 else "FR-ADD-D"
    require(row["skill"] == skill, "Skill mismatch")
    answer = Fraction(a) + Fraction(b) if op == "+" else Fraction(a) - Fraction(b)
    require(answer == Fraction(row["answer"]), "Answer mismatch")


def anchor(subject, row):
    """Reuse the book number when present. Otherwise add only inert draft metadata."""
    address = f"2-p{row['section']}-n{row['number']}"
    old = Exercise.objects.filter(external_key="math.book.2025." + address).first()
    if old:
        require(old.skill.topic.unit.subject_id == subject.pk, "Wrong subject")
        return old
    unit, _ = Unit.objects.get_or_create(external_key="academy.math.5", defaults={
        "title": "Пилот · математика", "subject": subject, "status": "draft",
    })
    topic, _ = Topic.objects.get_or_create(external_key=f"academy.math.5.{row['section']}", defaults={
        "unit": unit, "title": "Дроби", "status": "draft",
    })
    skill, _ = Skill.objects.get_or_create(external_key="academy." + row["skill"], defaults={
        "topic": topic, "title": row["skill"], "status": "draft",
    })
    ex, _ = Exercise.objects.get_or_create(external_key="academy." + address + "." + row["skill"], defaults={
        "skill": skill, "type": "fraction_input", "status": "draft",
    })
    require(ex.skill_id == skill.pk and ex.status == "draft" and unit.subject_id == subject.pk,
            "Unexpected catalog binding")
    return ex


@transaction.atomic
def import_pack(pack, dry_run=True):
    require(pack["schema"] == 1 and pack["edition"] == "math-by-5-2025" and pack["part"] == 2
            and pack["subject"] == "math" and pack["grade"] == 5 and pack["year"] == 2025
            and pack["language"] == "be" and pack["access"] == "family"
            and pack["sha256"] == EDITION_SHA and pack["isbn"] == "978-985-34-0202-5", "Wrong edition")
    require(len(pack["positions"]) == 41, "Expected a complete pilot")
    expected = {(no, c, i) for no, letters, count in [(109, "абв", 4), (111, "абвгдежз", 3), (1, [""], 5)]
                for c in letters for i in range(1, count + 1)}
    for row in pack["positions"]:
        validate_item(row)
        key = row["number"], row["letter"], row["ordinal"]
        require(key in expected, "Unexpected or duplicate address")
        expected.remove(key)
    subject = Subject.objects.get(code="math")
    meta = {k: pack[k] for k in ("grade", "title", "language", "authors", "year", "sha256")}
    edition, _ = BookEdition.objects.get_or_create(code=pack["edition"], part=2, subject=subject, defaults=meta)
    require(all(getattr(edition, k) == v for k, v in meta.items()), "Edition changed")
    created = 0
    for row in pack["positions"]:
        page, _ = BookPage.objects.get_or_create(edition=edition, printed=row["page"],
                                                  defaults={"pdf_index": row["index"]})
        require(page.pdf_index == row["index"], "Conflicting page")
        address = (f"{edition.code}/part-2/section-{row['section']}/ex-{row['number']}/"
                   f"{row['letter'] or 'figure'}/{row['ordinal']}")
        fields = {k: row[k] for k in ("section", "number", "letter", "ordinal")}
        fields.update(page=page, skill_code=row["skill"])
        pos, _ = SourceExercise.objects.get_or_create(
            address=address, defaults=dict(fields, exercise=lambda: anchor(subject, row))
        )
        require(all(getattr(pos, k) == v for k, v in fields.items()), "Cannot rebind history")
        digest = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
        _, new = ContentRevision.objects.get_or_create(position=pos, digest=digest, defaults={"data": row})
        created += int(new)
    if dry_run:
        transaction.set_rollback(True)
    return created


@transaction.atomic
def transition(revision, stage, reviewer, evidence):
    if not reviewer.is_active or not reviewer.is_staff or not reviewer.has_perm("content.change_contentrevision"):
        raise PermissionDenied
    require(isinstance(evidence, str) and 0 < len(evidence.strip()) <= 300, "Review evidence required")
    pos = SourceExercise.objects.select_for_update().get(pk=revision.position_id)
    current = ContentRevision.objects.select_for_update().get(pk=revision.pk, position=pos)
    require(FLOW.get(current.stage) == stage, "Invalid transition")
    if stage == Stage.LIVE:
        if not reviewer.is_superuser:
            raise PermissionDenied
        require(pos.page.edition.families.exists(), "No family grant")
        validate_item(current.data)
        old = pos.revisions.filter(stage=Stage.LIVE).first()
        if old:
            transition(old, Stage.ARCHIVED, reviewer, evidence)
    ContentRevision.objects.filter(pk=current.pk).update(stage=stage)
    RevisionReview.objects.create(revision=current, stage=stage, reviewer=reviewer, evidence=evidence.strip())
