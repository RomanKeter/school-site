import io

import pytest
from django.urls import reverse
from PIL import Image

from apps.accounts.services import create_child


def png(size=(500, 300), mode="RGB", fmt="PNG"):
    b = io.BytesIO()
    Image.new(mode, size, (200, 80, 80)).save(b, fmt)
    b.seek(0)
    b.name = "x." + fmt.lower()
    return b


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


def login(client, child, pin="1234"):
    return client.post(reverse("child_start"), {"login": child.user.username, "password": pin})


def test_cabinet_requires_login(client, family):
    r = client.get(reverse("cabinet"))
    assert r.status_code == 302 and r.url == reverse("child_start")
    for name in ("avatar_picker",):
        assert client.get(reverse(name)).status_code == 302
    assert client.post(reverse("avatar_upload")).status_code == 302


def test_parent_cannot_open_child_cabinet(client, family):
    parent, _ = family
    client.force_login(parent.user)
    assert client.get(reverse("cabinet")).status_code == 302


def test_cabinet_shows_only_own_data(client, family, content):
    parent, kid1 = family
    kid2 = create_child(parent.family, "kid2", "Борис", avatar_code="owl", pin="4321")
    from apps.rewards.models import StarTransaction
    import datetime as dt
    StarTransaction.objects.create(child=kid2, amount=777, source_type="attempt", source_id="z", day=dt.date.today())
    login(client, kid1)
    r = client.get(reverse("cabinet"))
    assert r.status_code == 200
    html = r.content.decode()
    assert "Аня" in html and "Борис" not in html and "777" not in html
    # в URL нет идентификатора ребёнка — чужой кабинет открыть нечем
    assert reverse("cabinet") == "/me/"
    assert r.context["s"]["stars"] == 0


def test_cabinet_stats(client, family, content):
    from apps.content.models import Skill
    from apps.learning.models import SkillMastery
    _, kid = family
    sk = Skill.objects.first()
    SkillMastery.objects.create(child=kid, skill=sk, status="mastered", mastery=1, attempts_count=5)
    login(client, kid)
    s = client.get(reverse("cabinet")).context["s"]
    assert s["skills_mastered"] == 1
    assert sum(x["done"] for x in s["subjects"]) == 1
    assert len(s["days"]) == 7


def test_choose_builtin_avatar(client, family, media):
    _, kid = family
    login(client, kid)
    r = client.post(reverse("avatar_choose"), {"code": "panda"})
    assert r.status_code == 302
    kid.refresh_from_db()
    assert kid.avatar_code == "panda" and kid.avatar_url.endswith("img/avatars/panda.svg")
    assert client.post(reverse("avatar_choose"), {"code": "../../etc"}).status_code == 400
    kid.refresh_from_db()
    assert kid.avatar_code == "panda"


def test_picker_has_12_avatars(client, family):
    _, kid = family
    login(client, kid)
    html = client.get(reverse("avatar_picker")).content.decode()
    assert html.count('class="cab-pick') == 12


def test_upload_resizes_and_renames(client, family, media):
    _, kid = family
    login(client, kid)
    r = client.post(reverse("avatar_upload"), {"photo": png((800, 400))})
    assert r.status_code == 302
    kid.refresh_from_db()
    name = kid.avatar_image.name
    assert name.startswith("avatars/") and name.endswith(".jpg") and "x.png" not in name
    img = Image.open(kid.avatar_image.path)
    assert img.size == (256, 256) and img.format == "JPEG"
    # меняем на другое фото — старый файл удаляется
    old = kid.avatar_image.path
    client.post(reverse("avatar_upload"), {"photo": png((300, 300), "RGBA")})
    kid.refresh_from_db()
    import os
    assert not os.path.exists(old) and os.path.exists(kid.avatar_image.path)
    # возврат к зверьку удаляет фото
    cur = kid.avatar_image.path
    client.post(reverse("avatar_choose"), {"code": "fox"})
    kid.refresh_from_db()
    assert not kid.avatar_image and not os.path.exists(cur)


def test_upload_rejects_non_image(client, family, media):
    _, kid = family
    login(client, kid)
    f = io.BytesIO(b"<?php echo 1; ?>")
    f.name = "evil.png"
    r = client.post(reverse("avatar_upload"), {"photo": f})
    assert r.status_code == 400 and "Не получилось открыть это фото" in r.content.decode()
    kid.refresh_from_db()
    assert not kid.avatar_image
    assert list(media.rglob("*")) == []


def test_upload_rejects_svg_and_text_with_image_ext(client, family, media):
    _, kid = family
    login(client, kid)
    f = io.BytesIO(b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>')
    f.name = "a.svg"
    assert client.post(reverse("avatar_upload"), {"photo": f}).status_code == 400


def test_upload_rejects_big_file(client, family, media):
    _, kid = family
    login(client, kid)
    f = io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * (15 * 1024 * 1024 + 10))
    f.name = "big.png"
    r = client.post(reverse("avatar_upload"), {"photo": f})
    assert r.status_code == 400 and "15 МБ" in r.content.decode()


def test_upload_rejects_bmp_format(client, family, media):
    _, kid = family
    login(client, kid)
    r = client.post(reverse("avatar_upload"), {"photo": png((20, 20), fmt="BMP")})
    assert r.status_code == 400


def test_upload_get_not_allowed(client, family):
    _, kid = family
    login(client, kid)
    assert client.get(reverse("avatar_upload")).status_code == 405


def test_header_shows_uploaded_photo(client, family, media):
    _, kid = family
    login(client, kid)
    client.post(reverse("avatar_upload"), {"photo": png()})
    html = client.get(reverse("rewards")).content.decode()
    assert "/media/avatars/" in html and 'href="/me/"' in html


def test_sound_toggle_persists_and_body_attr(client, family):
    from apps.accounts.models import ChildProfile
    _, child = family
    login(client, child)
    assert 'data-sound-on="1"' in client.get(reverse("cabinet")).content.decode()
    client.post(reverse("sound_toggle"), {"on": "0"})
    assert ChildProfile.objects.get(pk=child.pk).sound_on is False
    assert 'data-sound-on="0"' in client.get(reverse("home")).content.decode()
