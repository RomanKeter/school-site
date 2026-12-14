from django.db import models


class Message(models.Model):
    """ТЗ «Взаимодействие участников»: участники могут писать друг другу сообщения."""

    sender = models.ForeignKey("accounts.ChildProfile", on_delete=models.CASCADE, related_name="sent_messages")
    recipient = models.ForeignKey("accounts.ChildProfile", on_delete=models.CASCADE, related_name="received_messages")
    text = models.TextField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)
    hidden_by_recipient = models.BooleanField(default=False)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["recipient", "read_at"]), models.Index(fields=["sender", "recipient", "created_at"])]
        verbose_name = "сообщение"
        verbose_name_plural = "сообщения"


class Block(models.Model):
    """Участник больше не хочет получать сообщения от другого участника."""

    owner = models.ForeignKey("accounts.ChildProfile", on_delete=models.CASCADE, related_name="message_blocks")
    blocked = models.ForeignKey("accounts.ChildProfile", on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("owner", "blocked")]
