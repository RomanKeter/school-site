import json

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import RequestDataTooBig
from django.db import OperationalError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.models import ChildProfile
from apps.accounts.utils import get_child, get_parent
from .academy_progress import report
from . import academy


def _child(request):
    child = get_child(request)
    if not child or not settings.ACADEMY_MATH_P0:
        raise Http404
    return child


@never_cache
@require_GET
def position(request, revision_id):
    if not academy.positive_id(revision_id):
        raise Http404
    return JsonResponse(academy.position_info(_child(request), revision_id))


@never_cache
@require_POST
@csrf_protect
def interact(request, operation):
    child = _child(request)
    throttle = f"academy:write:{child.pk}"
    try:
        count = 1 if cache.add(throttle, 1, timeout=60) else cache.incr(throttle)
    except ValueError:  # expiration between add and increment
        return JsonResponse({"status": "unavailable"}, status=503)
    if count > 120:
        return JsonResponse({"status": "unavailable"}, status=429)
    try:
        if request.content_type != "application/json" or int(request.META.get("CONTENT_LENGTH") or 0) > 4096:
            raise ValueError
        body = request.read(4097)
        if len(body) > 4096:
            raise ValueError
        payload = json.loads(body.decode("utf-8"))
        result = academy.apply(child, operation, payload)
    except (ValueError, RecursionError, RequestDataTooBig):
        return JsonResponse({"status": "format"}, status=400)
    except OperationalError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse(result, status=409 if result["status"] == "conflict" else 200)


@never_cache
@require_GET
def parent_report(request, child_id):
    parent = get_parent(request)
    if not settings.ACADEMY_MATH_P0 or not parent or not academy.positive_id(child_id):
        raise Http404
    child = get_object_or_404(ChildProfile, pk=child_id, family=parent.family)
    skills = report(child)
    return JsonResponse({"skills": skills, "no_data": not skills})
