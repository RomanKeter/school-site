from django.urls import path

from . import views
from apps.reports import views as report_views

urlpatterns = [
    path("", views.dashboard, name="parent_dashboard"),
    path("settings/", views.settings_view, name="parent_settings"),
    path("trust-device/", views.trust_device, name="trust_device"),
    path("children/<int:child_id>/restore/", views.child_recovery, name="child_recovery"),
    path("children/", views.children_list, name="parent_children"),
    path("children/<int:child_id>/unlink-device/", views.child_unlink_device, name="child_unlink_device"),
    path("children/<int:child_id>/delete/", views.child_delete, name="child_delete"),
    path("add-child/", views.add_child, name="add_child"),
    path("assign/", views.assign_skill, name="assign_skill"),
    path("telegram/", report_views.telegram_settings, name="parent_telegram"),
    path("weekly-image/<int:pk>/", report_views.weekly_image, name="parent_weekly_image"),
]
