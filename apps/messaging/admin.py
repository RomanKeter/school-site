from django.contrib import admin

from .models import Message


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "sender", "recipient", "read_at")
    search_fields = ("text",)
    raw_id_fields = ("sender", "recipient")
