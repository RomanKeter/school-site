from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import ChildProfile, ChildSettings, Family, ParentProfile, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("Роль", {"fields": ("role",)}),)
    list_display = ("username", "email", "role", "is_staff")


admin.site.register(Family)
admin.site.register(ParentProfile)


class SettingsInline(admin.StackedInline):
    model = ChildSettings


@admin.register(ChildProfile)
class ChildAdmin(admin.ModelAdmin):
    list_display = ("display_name", "user", "email", "phone", "family", "grade", "avatar_code")
    search_fields = ("display_name", "user__username", "email", "phone")
    exclude = ("picture_password_hash", "pin_hash",)
    inlines = [SettingsInline]
