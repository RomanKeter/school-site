from django.urls import path

from . import views

urlpatterns = [
    path("me/", views.cabinet, name="cabinet"),
    path("me/account/", views.account, name="cabinet_account"),
    path("me/sound/", views.sound_toggle, name="sound_toggle"),
    path("me/avatar/", views.avatar_picker, name="avatar_picker"),
    path("me/avatar/choose/", views.avatar_choose, name="avatar_choose"),
    path("me/avatar/upload/", views.avatar_upload, name="avatar_upload"),
]
