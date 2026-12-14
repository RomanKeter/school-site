from django.contrib import admin
from django.http import HttpResponse
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from apps.learning import offline_views

admin.site.site_header = "Учебный сайт — администрирование"
admin.site.site_title = "Учебный сайт"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz", lambda r: HttpResponse("ok", content_type="text/plain")),
    path("manifest.webmanifest", offline_views.manifest, name="manifest"),
    path("sw.js", offline_views.service_worker, name="service_worker"),
    path("", include("apps.accounts.urls")),
    path("", include("apps.missions.urls")),
    path("", include("apps.learning.urls")),
    path("", include("apps.rewards.urls")),
    path("", include("apps.cabinet.urls")),
    path("parent/", include("apps.parents.urls")),
    path("", include("apps.content.urls")),
    path("", include("apps.ai.urls")),
    path("", include("apps.homework.urls")),
    path("", include("apps.glossary.urls")),
    path("", include("apps.messaging.urls")),
]

if settings.DEBUG:  # в проде /media/ отдаёт nginx (см. deploy/nginx.conf)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
