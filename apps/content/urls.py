from django.urls import path

from . import views, textbook_views

urlpatterns = [
    path("preview/exercise/<int:pk>/", views.preview_exercise, name="preview_exercise"),
    path("math/book/image/<slug:name>/", textbook_views.image, name="textbook_image"),
    path("math/book/<slug:key>/", textbook_views.lesson, name="textbook_lesson"),
    path("math/book/<slug:key>/exercise/<int:task_id>/", textbook_views.exercise, name="textbook_exercise"),
    path("math/book/<slug:key>/exercise/<int:task_id>/check/", textbook_views.check, name="textbook_check"),
    path("math/book/<slug:key>/exercise/<int:task_id>/help/<slug:step>/", textbook_views.help_step, name="textbook_help"),
]
