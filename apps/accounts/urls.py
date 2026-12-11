from django.urls import path

from . import views

urlpatterns = [
    path("", views.root, name="root"),
    path("start/", views.child_start, name="child_start"),
    path("start/<int:child_id>/", views.child_pin, name="child_pin"),
    path("register/", views.child_register, name="child_register"),
    path("parent/register/", views.parent_register, name="parent_register"),
    path("parent/login/", views.ParentLoginView.as_view(), name="parent_login"),
    path("parent/forgot/", views.forgot_password, name="forgot_password"),
    path("parent/reset/<uidb64>/<token>/", views.reset_confirm, name="password_reset_confirm"),
    path("logout/", views.do_logout, name="logout"),
]
