# Правки серверного config/settings.py (prod хранит свой settings.py — код его не перезаписывает)

Сравнение `fenya-site-content` (af8d721, на проде) → `release-2026-12-03`: в `config/settings.py` изменились РОВНО две строки.
Остальное (urls.py и др.) едет с кодом. Перед правкой: бэкап settings.py. Значения .env не трогать.

1. MIDDLEWARE — добавить строку ПОСЛЕ AuthenticationMiddleware и ДО MessageMiddleware:

       "django.contrib.auth.middleware.AuthenticationMiddleware",
       "apps.accounts.middleware.ChildDeviceAuthMiddleware",      # <-- новая
       "django.contrib.messages.middleware.MessageMiddleware",

2. После `CHILD_SESSION_SECONDS = 8 * 3600` добавить:

       CHILD_APP_SESSION_SECONDS = 180 * 24 * 3600  # долгий вход в приложении

Проверить, что в прод-settings УЖЕ есть (в dev-версии они есть; если на проде нет — добавить):

       MEDIA_URL = "/media/"
       MEDIA_ROOT = BASE_DIR / "media"      # = /srv/school-site/app/media
       # img-src в CSP уже 'self' data: — менять не нужно (аватары со своего домена)

Не нужно: новых INSTALLED_APPS (apps.cabinet подключается через urls.py `include("apps.cabinet.urls")`; убедиться, что `apps.cabinet`
не требует INSTALLED_APPS — моделей у него нет), новых env-переменных, смены DATABASES.
`config/urls.py` отдаёт /media/ через Django только при DEBUG; на проде — nginx (ниже).

Проверка после правки: `manage.py check` → "no issues"; `manage.py makemigrations --check` → "No changes detected".
