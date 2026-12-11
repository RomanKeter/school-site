import pytest

from apps.accounts.services import create_child, create_parent


def trust(client, family):
    """Сделать устройство клиента «семейным» (как после входа родителя или ввода кода семьи)."""
    from django.core import signing

    from apps.accounts.utils import TRUSTED_COOKIE, _SALT

    client.cookies[TRUSTED_COOKIE] = signing.dumps({"family": family.pk}, salt=_SALT)
    return client


@pytest.fixture
def family(db, client):
    parent = create_parent("parent1", "VeryLongPass123", family_name="Семья А")
    trust(client, parent.family)
    child = create_child(parent.family, "kid1", "Аня", avatar_code="fox", pin="1234")
    child.settings.quiet_from = child.settings.quiet_to
    child.settings.save()
    return parent, child


@pytest.fixture
def content(db):
    from django.core.management import call_command
    from pathlib import Path

    from apps.rewards.badges import seed_badges

    seed_badges()
    base = Path(__file__).resolve().parent.parent / "content_samples"
    for n in ("math_divisibility.json", "math_fractions.json", "en_words.json", "en_program.json"):
        call_command("import_content", str(base / n), update=True)


@pytest.fixture(autouse=True)
def _clear_cache():
    from django.core.cache import cache

    cache.clear()
    yield


def map_pages_html(client, subject_code):
    """Собрать HTML всех страниц карты предмета (темы идут по 12 на страницу)."""
    import re

    from django.urls import reverse

    url = reverse("map", args=[subject_code])
    first = client.get(url, {"page": 1}).content.decode()
    pages = [first]
    m = re.search(r"(\d+)\s+из\s+(\d+)", first)
    if m:
        for n in range(2, int(m.group(2)) + 1):
            pages.append(client.get(url, {"page": n}).content.decode())
    return "\n".join(pages)
