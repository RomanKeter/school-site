import os

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.models import AVATARS
from apps.accounts.utils import child_required

from . import rating, stats
from .avatar import AvatarError, process_upload


@child_required
def cabinet(request):
    return render(request, "child/cabinet.html", {"s": stats.build(request.child), "rating": rating.build(request.child)})


@child_required
@require_POST
def redo_topic(request, skill_id):
    """«Пройти заново»: задания темы, которые формировали оценку (плохой балл или пропущенные)."""
    from django.shortcuts import get_object_or_404

    from apps.content.models import Skill
    from apps.learning.models import Block

    skill = get_object_or_404(Skill, pk=skill_id, status="published")
    queue = rating.redo_queue(request.child, skill)
    if not queue:
        return redirect("cabinet")
    block = Block.objects.create(
        child=request.child, kind="free", title=f"Повторяем: {skill.title}"[:120], skill=skill,
        subject_code=skill.topic.unit.subject.code, queue=queue, meta={"level": 1, "redo": True},
    )
    return redirect("play_block", block_id=block.id)


def _drop_old_file(child):
    f = child.avatar_image
    if f:
        path = f.path if hasattr(f, "path") else None
        f.close()
        if path and os.path.isfile(path):
            os.remove(path)


@child_required
def avatar_picker(request):
    return render(request, "child/avatar.html", {"avatars": AVATARS, "err": request.GET.get("err", "")})


@child_required
@require_POST
def avatar_choose(request):
    """Выбор встроенного зверька. Свою загруженную фотографию при этом удаляем."""
    code = request.POST.get("code", "")
    if code not in {c for c, _, _ in AVATARS}:
        return render(request, "child/avatar.html", {"avatars": AVATARS, "err": "Такого зверька нет."}, status=400)
    child = request.child
    _drop_old_file(child)
    child.avatar_image = None
    child.avatar_code = code
    child.save(update_fields=["avatar_code", "avatar_image"])
    return redirect("cabinet")


@child_required
@require_POST
def avatar_upload(request):
    up = request.FILES.get("photo")
    if not up:
        return render(request, "child/avatar.html", {"avatars": AVATARS, "err": "Выбери фото."}, status=400)
    try:
        content = process_upload(up)
    except AvatarError as e:
        return render(request, "child/avatar.html", {"avatars": AVATARS, "err": str(e)}, status=400)
    child = request.child
    _drop_old_file(child)
    child.avatar_image.save(content.name, content, save=False)
    child.save(update_fields=["avatar_image"])
    return redirect("cabinet")


@child_required
@require_POST
def sound_toggle(request):
    """Вкл/выкл звук кнопок («поп»): хранится в ChildProfile.sound_on."""
    child = request.child
    child.sound_on = request.POST.get("on") == "1"
    child.save(update_fields=["sound_on"])
    return redirect("cabinet")


@child_required
def account(request):
    """«Вход и безопасность» (D-1200): привязать/изменить/отвязать почту и телефон, сменить пароль.
    Подтверждения кодом нет — письма и SMS сервер пока не отправляет; интерфейс этого и не обещает."""
    from apps.accounts import devices
    from apps.accounts.identity import ContactError, change_password, clear_contact, set_contact

    child = request.child
    ctx = {"ok": "", "err": {}, "vals": {}}
    if request.method == "POST":
        action = request.POST.get("action", "")
        try:
            if action in ("set_email", "set_phone"):
                field = action[4:]
                ctx["vals"][field] = request.POST.get(field, "")
                val = set_contact(child, field, request.POST.get(field, ""))
                ctx["ok"] = (f"Почта {val} привязана. Теперь можно входить по ней вместо логина." if field == "email"
                             else f"Телефон {val} привязан. Теперь можно входить по нему вместо логина.")
            elif action == "set_name":
                name = " ".join(request.POST.get("display_name", "").split())[:20]
                ctx["vals"]["display_name"] = name
                if not name:
                    raise ContactError("Напиши имя или прозвище.")
                child.display_name = name
                child.save(update_fields=["display_name"])
                ctx["ok"] = f"Теперь тебя зовут {name}!"
            elif action == "set_login":
                from apps.accounts.identity import validate_login

                ctx["vals"]["login"] = request.POST.get("login", "")
                if not child.check_secret(request.POST.get("pw", "")):
                    raise ContactError("Пароль не подошёл.")
                new = validate_login(request.POST.get("login", ""))
                child.user.username = new
                child.user.save(update_fields=["username"])
                ctx["ok"] = f"Логин изменён на {new}. Входи теперь с ним."
            elif action in ("remove_email", "remove_phone"):
                field = action[7:]
                clear_contact(child, field)
                ctx["ok"] = "Почта отвязана." if field == "email" else "Телефон отвязан."
            elif action == "password":
                change_password(child, request.POST.get("old", ""), request.POST.get("new1", ""), request.POST.get("new2", ""))
                from django.contrib.auth import update_session_auth_hash
                update_session_auth_hash(request, child.user)
                # Другие телефоны и браузеры выходят: войти там можно уже с новым паролем.
                keep = devices.lookup(request.COOKIES.get(devices.COOKIE)) if request.COOKIES.get(devices.COOKIE) else None
                from django.utils import timezone
                qs = child.devices.filter(revoked_at__isnull=True)
                if keep:
                    qs = qs.exclude(pk=keep.pk)
                qs.update(revoked_at=timezone.now())
                ctx["ok"] = "Пароль изменён. Запомни новый пароль. На других устройствах нужно будет войти заново."
            else:
                ctx["err"]["form"] = "Неизвестное действие."
        except ContactError as e:
            key = {"set_email": "email", "set_phone": "phone", "password": "password",
                   "set_name": "name", "set_login": "login"}.get(action, "form")
            ctx["err"][key] = str(e)
        child.refresh_from_db()
        request.child = child
        status = 400 if ctx["err"] else 200
        return render(request, "child/account.html", ctx, status=status)
    return render(request, "child/account.html", ctx)
