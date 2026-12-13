import datetime as dt

from django.contrib import messages
from django.contrib.auth import password_validation
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.devices import revoke_all_for_child
from apps.accounts.forms import ChildCreateForm
from apps.accounts.models import ChildProfile
from apps.accounts.services import create_child
from apps.accounts.utils import family_child_or_404, hide_child_on_device, local_today, parent_required, set_trusted_device
from apps.content.models import Skill, Subject
from apps.learning.models import AssignedSkill, Attempt, SkillMastery
from apps.missions.models import DailyMission
from apps.rewards.models import StarTransaction
from apps.rewards.prize import for_child as family_prize
from apps.rewards.stars import balance
from apps.srs.models import ReviewItem
from apps.reports.models import WeeklyReport
from apps.reports.weekly import fenya_week_line


MAX_CHILDREN = 10


@parent_required
def dashboard(request):
    parent = request.parent
    children = list(parent.family.children.all())
    child_id = request.GET.get("child")
    child = None
    if child_id:
        child = family_child_or_404(parent.family, child_id)
    elif children:
        child = children[0]
    ctx = {"children": children, "child": child}
    if child:
        today = local_today(parent.family)
        mission = DailyMission.objects.filter(child=child, date=today).first()
        week = [today - dt.timedelta(days=i) for i in range(6, -1, -1)]
        done_days = set(
            DailyMission.objects.filter(child=child, date__in=week, status="done").values_list("date", flat=True)
        )
        # прогресс по предметам
        subjects = []
        for subj in Subject.objects.order_by("order", "id"):
            if subj.code == "en":
                total = ReviewItem.objects.filter(child=child, item_type="word").count()
                learned = ReviewItem.objects.filter(child=child, item_type="word", interval_days__gte=7).count()
                subjects.append({"subject": subj, "label": f"{total} слов, выучено {learned}"})
            else:
                skills = Skill.objects.filter(topic__unit__subject=subj, status="published")
                total = skills.count() or 1
                mastered = SkillMastery.objects.filter(child=child, skill__in=skills, status="mastered").count()
                subjects.append({"subject": subj, "label": f"{int(100 * mastered / total)} % освоено", "pct": int(100 * mastered / total)})
        weak = []
        for m in SkillMastery.objects.filter(child=child).select_related("skill").order_by("mastery"):
            if m.attempts_count >= 6 and m.mastery < 0.6:
                last = (
                    Attempt.objects.filter(child=child, exercise__skill=m.skill, is_final=True, is_correct=False)
                    .select_related("exercise").order_by("-created_at").first()
                )
                weak.append({"mastery": m, "last": last})
            if len(weak) >= 5:
                break
        # 3+ ошибки подряд за последние 7 дней (FR-PAR-2)
        since = timezone.now() - dt.timedelta(days=7)
        for m in SkillMastery.objects.filter(child=child).select_related("skill"):
            if any(w["mastery"].skill_id == m.skill_id for w in weak):
                continue
            last3 = list(Attempt.objects.filter(child=child, exercise__skill=m.skill, is_final=True, created_at__gte=since)
                         .select_related("exercise").order_by("-created_at")[:3])
            if len(last3) == 3 and not any(a.is_correct for a in last3):
                weak.append({"mastery": m, "last": last3[0], "note": "3 ошибки подряд"})
        # fail streak reviews
        for it in ReviewItem.objects.filter(child=child, fail_streak__gte=2, skill__isnull=False).select_related("skill")[:3]:
            if not any(w["mastery"].skill_id == it.skill_id for w in weak):
                m = SkillMastery.objects.filter(child=child, skill=it.skill).first()
                if m:
                    weak.append({"mastery": m, "last": None, "note": "2 провала повторения подряд"})
        ctx.update({
            "mission": mission,
            "week": week,
            "done_days": done_days,
            "subjects": subjects,
            "weak": weak,
            "stars": balance(child),
            "family_prize": family_prize(child),
            "fenya_week": fenya_week_line({"missions_done": len(done_days)}),
            "settings": child.settings,
        })
    return render(request, "parent/dashboard.html", ctx)


@sensitive_post_parameters("parent_password", "new1", "new2")
@never_cache
@parent_required
@require_POST
def child_recovery(request, child_id):
    """The signed-in parent may set up a child who has no usable credential."""
    if request.user.role != "parent" or not request.user.is_active:
        raise Http404
    target = f"/parent/settings/?child={child_id}"
    family = request.parent.family
    child = family_child_or_404(family, child_id)
    if not child.needs_login_setup or not child.user.is_active or not child.user.is_child:
        raise Http404
    key = f"child-setup:{request.user.pk}"
    if cache.get(key, 0) >= 5:
        messages.error(request, "Подождите пять минут и повторите попытку.")
        return redirect(target)
    current = request.POST.get("parent_password", "")
    if not current or len(current) > 1024 or not request.user.check_password(current):
        try:
            if not cache.add(key, 1, timeout=300):
                cache.incr(key)
        except ValueError:
            cache.add(key, 1, timeout=300)
        messages.error(request, "Проверьте пароль родителя.")
        return redirect(target)
    cache.delete(key)
    new = request.POST.get("new1", "")
    if not new.strip() or len(new) > 128 or new != request.POST.get("new2"):
        messages.error(request, "Введите один и тот же новый пароль дважды, до 128 символов.")
        return redirect(target)
    if new == current:
        messages.error(request, "Для ребёнка нужен отдельный пароль.")
        return redirect(target)
    try:
        password_validation.validate_password(new, child.user)
        password_validation.CommonPasswordValidator().validate(new)
    except ValidationError:
        messages.error(request, "Выберите менее распространённый пароль длиной от четырёх символов.")
        return redirect(target)
    with transaction.atomic():
        locked = get_object_or_404(
            ChildProfile.objects.select_for_update().select_related("user"),
            pk=child_id, family=family, user__role="child", user__is_active=True)
        if not locked.needs_login_setup:
            raise Http404
        locked.set_secret(new)
        revoke_all_for_child(locked)
        transaction.on_commit(lambda: cache.delete(f"pinfail:{child_id}"))
    messages.success(request, "Вход восстановлен. Используйте логин ребёнка и новый пароль.")
    return redirect(target)


@never_cache
@parent_required
def settings_view(request):
    parent = request.parent
    first = parent.family.children.first()
    if first is None and not (request.GET.get("child")):
        return redirect("add_child")
    child = family_child_or_404(parent.family, request.GET.get("child") or first.pk)
    s = child.settings
    if request.method == "POST":
        if request.POST.get("pin") and child.needs_login_setup:
            messages.error(request, "Сначала восстановите вход ребёнка в отдельной форме.")
            return redirect(f"/parent/settings/?child={child.pk}")
        s.daily_limit_min = int(request.POST.get("daily_limit_min", s.daily_limit_min))
        s.break_every_min = int(request.POST.get("break_every_min", s.break_every_min))
        s.srs_daily_limit = int(request.POST.get("srs_daily_limit", s.srs_daily_limit))
        days = request.POST.getlist("days_off")
        s.days_off = [int(d) for d in days]
        s.prize_title = (request.POST.get("prize_title") or "").strip()[:80]
        raw_stars = (request.POST.get("prize_stars") or "").strip()
        if raw_stars:
            try:
                n = int(raw_stars)
            except ValueError:
                n = None
            if n is None or n < 1 or n > 10000:
                messages.error(request, "Число звёзд для приза — целое число от 1 до 10000.")
                return redirect(f"/parent/settings/?child={child.pk}")
            s.prize_stars = n
        else:
            s.prize_stars = None
        if request.POST.get("extend15"):
            today = local_today(parent.family)
            s.extra_minutes_date = today
            s.extra_minutes = 15
        s.save()
        pin = (request.POST.get("pin") or "").strip()
        if pin:
            try:
                child.set_pin(pin)
                child.save(update_fields=["pin_hash"])
                revoke_all_for_child(child)
            except ValueError:
                messages.error(request, "PIN-код должен состоять из 4 цифр.")
                return redirect(f"/parent/settings/?child={child.pk}")
        messages.success(request, "Настройки сохранены.")
        return redirect(f"/parent/settings/?child={child.pk}")
    days = list(enumerate(["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]))
    ctx = {"child": child, "settings": s, "days": days, "children": parent.family.children.all(), "parent": parent}
    preview = request.GET.get("preview")
    if preview:
        ctx["report"] = WeeklyReport.objects.filter(pk=preview, child__family=parent.family).first()
    return render(request, "parent/settings.html", ctx)


@parent_required
@require_POST
def trust_device(request):
    response = redirect("parent_dashboard")
    set_trusted_device(response, request.parent.family)
    messages.success(request, "Это устройство теперь семейное. Ребёнок сможет входить по аватарке.")
    return response


@parent_required
def add_child(request):
    parent = request.parent
    form = ChildCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        cd = form.cleaned_data
        from apps.accounts.models import User
        from apps.accounts.services import child_username

        if parent.family.children.count() >= MAX_CHILDREN:
            form.add_error(None, f"В семье может быть не больше {MAX_CHILDREN} детей.")
        elif User.objects.filter(username__iexact=cd["login"].lower()).exists() or User.objects.filter(username=child_username(parent.family, cd["login"])).exists():
            form.add_error("login", "Такой логин уже есть.")
        else:
            create_child(
                parent.family, cd["login"], cd["display_name"],
                avatar_code=cd["avatar_code"], grade=cd["grade"], pin=cd["pin"], scoped=False,  # D-1200: логин = введённый, PIN = пароль
            )
            messages.success(request, f"Профиль «{cd['display_name']}» создан.")
            return redirect("parent_dashboard")
    return render(request, "parent/add_child.html", {"form": form, "parent": parent})


@parent_required
@require_POST
def assign_skill(request):
    parent = request.parent
    child = family_child_or_404(parent.family, request.POST.get("child"))
    skill = get_object_or_404(Skill, pk=request.POST.get("skill"))
    day = dt.date.fromisoformat(request.POST.get("date") or (local_today(parent.family) + dt.timedelta(days=1)).isoformat())
    AssignedSkill.objects.create(child=child, skill=skill, date=day)
    messages.success(request, f"Тема «{skill.title}» добавлена в миссию на {day.isoformat()}.")
    return redirect(f"/parent/?child={child.pk}")


@parent_required
def children_list(request):
    return render(request, "parent/children.html", {"children": request.parent.family.children.order_by("id")})


@parent_required
@require_POST
def child_unlink_device(request, child_id):
    """«Убрать с этого устройства»: токены ребёнка отзываются, на этом телефоне его в списке нет."""
    child = get_object_or_404(request.parent.family.children, pk=child_id)
    revoke_all_for_child(child)
    response = redirect("parent_children")
    hide_child_on_device(request, response, child.pk)
    messages.success(request, f"«{child.display_name}» убран с этого устройства. Результаты сохранены.")
    return response


@parent_required
def child_delete(request, child_id):
    """Полное удаление ребёнка (только родитель своей семьи): каскадом данные, фото, вход."""
    child = get_object_or_404(request.parent.family.children, pk=child_id)
    if request.method == "POST":
        if (request.POST.get("confirm_name") or "").strip().casefold() != child.display_name.strip().casefold():
            return render(request, "parent/child_delete.html", {"target": child, "error": "Имя не совпадает. Профиль не удалён."})
        name = child.display_name
        image = child.avatar_image.name if child.avatar_image else None
        storage = child.avatar_image.storage if child.avatar_image else None
        user = child.user
        user.delete()  # каскад: профиль, настройки, попытки, звёзды, миссии, устройства…
        if image:
            try:
                storage.delete(image)
            except Exception:
                pass
        messages.success(request, f"Профиль «{name}» удалён вместе с результатами.")
        return redirect("parent_children")
    return render(request, "parent/child_delete.html", {"target": child})
