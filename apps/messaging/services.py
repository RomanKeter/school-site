"""Сообщения между участниками: проверки и выборки."""
from __future__ import annotations

import datetime as dt

from django.db.models import Max, Q
from django.utils import timezone

from apps.accounts.models import ChildProfile

from .models import Block, Message

MAX_LEN = 500
PER_HOUR = 30


class MessageError(Exception):
    pass


def find_participant(login: str):
    login = (login or "").strip().lstrip("@")
    if not login:
        return None
    return ChildProfile.objects.select_related("user").filter(user__username__iexact=login, user__is_active=True).first()


def unread_count(child) -> int:
    return Message.objects.filter(recipient=child, read_at__isnull=True, hidden_by_recipient=False).count()


def is_blocked(owner, other) -> bool:
    return Block.objects.filter(owner=owner, blocked=other).exists()


def send(sender, recipient, text: str) -> Message:
    text = (text or "").strip()
    if recipient is None:
        raise MessageError("Такого участника нет. Проверь логин.")
    if recipient.pk == sender.pk:
        raise MessageError("Самому себе писать не нужно — лучше напиши другу 🙂")
    if not text:
        raise MessageError("Сообщение пустое.")
    if len(text) > MAX_LEN:
        raise MessageError(f"Слишком длинно: не больше {MAX_LEN} знаков.")
    since = timezone.now() - dt.timedelta(hours=1)
    if Message.objects.filter(sender=sender, created_at__gte=since).count() >= PER_HOUR:
        raise MessageError("Ты отправил(а) очень много сообщений за час. Отдохни немного и вернись к заданиям!")
    hidden = is_blocked(recipient, sender)  # заблокировавший просто не увидит
    return Message.objects.create(sender=sender, recipient=recipient, text=text, hidden_by_recipient=hidden)


def conversations(child) -> list[dict]:
    """Список собеседников: последнее сообщение, сколько непрочитанных."""
    qs = Message.objects.filter(Q(sender=child) | Q(recipient=child, hidden_by_recipient=False))
    partners = {}
    for sid, rid, last in qs.values("sender_id", "recipient_id").annotate(last=Max("created_at")).values_list("sender_id", "recipient_id", "last"):
        other = rid if sid == child.pk else sid
        if other not in partners or partners[other] < last:
            partners[other] = last
    people = {c.pk: c for c in ChildProfile.objects.select_related("user").filter(pk__in=partners)}
    unread = {}
    for sid in Message.objects.filter(recipient=child, read_at__isnull=True, hidden_by_recipient=False).values_list("sender_id", flat=True):
        unread[sid] = unread.get(sid, 0) + 1
    out = []
    for pk, last in sorted(partners.items(), key=lambda kv: kv[1], reverse=True):
        p = people.get(pk)
        if not p:
            continue
        lm = qs.filter(Q(sender=p) | Q(recipient=p)).order_by("-created_at").first()
        out.append({"who": p, "last": lm, "unread": unread.get(pk, 0), "blocked": is_blocked(child, p)})
    return out


def thread(child, other, limit: int = 100):
    qs = Message.objects.filter(
        Q(sender=child, recipient=other) | Q(sender=other, recipient=child, hidden_by_recipient=False)
    ).order_by("-created_at")[:limit]
    msgs = list(reversed(list(qs)))
    Message.objects.filter(sender=other, recipient=child, read_at__isnull=True).update(read_at=timezone.now())
    return msgs
