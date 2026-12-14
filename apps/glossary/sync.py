from .data import TERMS
from .models import Term

FIELDS = ("title", "forms", "short", "detail", "examples", "picture", "emoji", "related")


def sync(model=Term, update=False) -> tuple[int, int]:
    created = updated = 0
    for i, row in enumerate(TERMS):
        vals = {k: row.get(k, [] if k in ("forms", "examples", "related") else "") for k in FIELDS}
        vals["order"] = i
        obj = model.objects.filter(slug=row["slug"]).first()
        if obj is None:
            model.objects.create(slug=row["slug"], **vals)
            created += 1
        elif update:
            for k, v in vals.items():
                setattr(obj, k, v)
            obj.save()
            updated += 1
    return created, updated
