from django.urls import path

from . import views

urlpatterns = [
    path("messages/", views.inbox, name="messages"),
    path("messages/<str:login>/", views.thread, name="message_thread"),
    path("messages/<str:login>/block/", views.block_toggle, name="message_block"),
]
