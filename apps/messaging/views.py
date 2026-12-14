from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.utils import child_required

from . import services
from .models import Block


@child_required
def inbox(request):
    child = request.child
    ctx = {"convs": services.conversations(child), "err": "", "to": "", "text": ""}
    if request.method == "POST":
        ctx["to"] = request.POST.get("to", "")[:40]
        ctx["text"] = request.POST.get("text", "")
        try:
            other = services.find_participant(ctx["to"])
            services.send(child, other, ctx["text"])
            return redirect("message_thread", login=other.user.username)
        except services.MessageError as e:
            ctx["err"] = str(e)
            return render(request, "messaging/inbox.html", ctx, status=400)
    return render(request, "messaging/inbox.html", ctx)


@child_required
def thread(request, login):
    child = request.child
    other = services.find_participant(login)
    if other is None or other.pk == child.pk:
        raise Http404
    err = ""
    if request.method == "POST":
        try:
            services.send(child, other, request.POST.get("text", ""))
            return redirect(reverse("message_thread", args=[other.user.username]) + "#last")
        except services.MessageError as e:
            err = str(e)
    msgs = services.thread(child, other)
    return render(request, "messaging/thread.html", {
        "other": other, "msgs": msgs, "err": err, "blocked": services.is_blocked(child, other),
        "max_len": services.MAX_LEN,
    }, status=400 if err else 200)


@child_required
@require_POST
def block_toggle(request, login):
    child = request.child
    other = services.find_participant(login)
    if other is None or other.pk == child.pk:
        raise Http404
    obj = Block.objects.filter(owner=child, blocked=other).first()
    if obj:
        obj.delete()
    else:
        Block.objects.create(owner=child, blocked=other)
    return redirect("message_thread", login=other.user.username)
