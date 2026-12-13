"""Отметка знакомых тем: одна тема, «все до этой», страница темы."""
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.utils import child_required
from apps.content.models import Skill
from apps.learning.paging import is_htmx
from apps.missions.views import build_map_context

from . import known as known_svc


def _map_response(request, subject_code):
    ctx = build_map_context(request, subject_code)
    if is_htmx(request):
        return render(request, "child/_islands.html", ctx)
    url = reverse("map", args=[subject_code])
    params = []
    if request.GET.get("mark") == "1" or request.POST.get("mark") == "1":
        params.append("mark=1")
    page = request.GET.get("page") or request.POST.get("page")
    if page:
        params.append(f"page={page}")
    if params:
        url = f"{url}?{'&'.join(params)}"
    return redirect(url)


def _subject_of(skill):
    return skill.topic.unit.subject.code


@child_required
def topic_page(request, skill_id):
    """Страница темы: можно начать урок или отметить «Знаю, пропустить»."""
    child = request.child
    skill = get_object_or_404(Skill, pk=skill_id, status="published")
    is_known_topic = known_svc.is_known(child, skill)
    from apps.learning.known import known_skill_ids, prereq_status
    from apps.learning.mastery import STATUS_VIEW, is_unlocked
    from apps.learning.models import SkillMastery

    pr = list(skill.prerequisites.all())
    known_ids = known_skill_ids(child)
    masteries = {m.skill_id: m for m in SkillMastery.objects.filter(child=child, skill__in=pr + [skill])}
    locked = False
    if pr and not is_known_topic:
        locked = not is_unlocked([prereq_status(masteries.get(p.id), p.id in known_ids) for p in pr])
    st = "known" if is_known_topic else (masteries[skill.id].status if skill.id in masteries else "not_started")
    icon, label = STATUS_VIEW.get(st, ("🏝️", ""))
    return render(request, "child/topic.html", {
        "skill": skill,
        "subject": skill.topic.unit.subject,
        "known": is_known_topic,
        "locked": locked,
        "status": st,
        "status_icon": icon,
        "status_label": "Сначала пройди: " + ", ".join(p.title for p in pr) if locked else label,
    })


@child_required
@require_POST
def mark_known_skill(request, skill_id):
    skill = get_object_or_404(Skill, pk=skill_id, status="published")
    action = request.POST.get("action") or "mark"
    if action == "unmark":
        known_svc.unmark_known(request.child, skill)
        known_svc.refresh_pending_missions(request.child)
    else:
        known_svc.mark_known(request.child, skill)
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt == "topic":
        if is_htmx(request):
            request.method = "GET"
            return topic_page(request, skill_id)
        return redirect("topic_page", skill_id=skill.id)
    return _map_response(request, _subject_of(skill))


@child_required
@require_POST
def mark_known_until(request, skill_id):
    skill = get_object_or_404(Skill, pk=skill_id, status="published")
    known_svc.mark_until(request.child, skill)
    return _map_response(request, _subject_of(skill))

