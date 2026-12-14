from django.contrib import admin

from .models import Term


@admin.register(Term)
class TermAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "subject_code")
    search_fields = ("title", "slug", "short")
