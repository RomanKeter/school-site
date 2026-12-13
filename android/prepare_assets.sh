#!/usr/bin/env bash
# Готовит содержимое assets/www для APK: оформление сайта (static/) + все уроки (JSON из базы контента).
# Использование: android/prepare_assets.sh <каталог www>
# Уроки берутся из content_samples через import_all_content во временную базу — живая база не нужна.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
WWW="$1"
PY="${PYTHON:-/workspace/fenya-venv/bin/python}"
mkdir -p "$WWW/static" "$WWW/data"
cp -r "$ROOT/static/css" "$ROOT/static/js" "$ROOT/static/img" "$ROOT/static/fonts" "$WWW/static/"
cp "$ROOT/static/favicon.svg" "$WWW/static/" 2>/dev/null || true
# В приложении не нужны: сайтовые service worker/HTMX/PWA
rm -f "$WWW/static/js/sw.js" "$WWW/static/js/htmx.min.js" "$WWW/static/js/pwa.js"
TMPDB="$(mktemp -d)/content.sqlite3"
export DJANGO_SQLITE_PATH="$TMPDB" DJANGO_SECRET_KEY="${DJANGO_SECRET_KEY:-build-only}"
# Математика 5 класса — по учебнику (apps/content/textbook_course.py). Каталог и уменьшенные картинки заданий (webp)
# готовятся на сервере (import_math_textbook) и кладутся в BOOK_DIR: catalog.json + bookwebp/*.webp (в git не входят).
# Без BOOK_DIR в приложение попадёт прежний курс математики из content_samples.
BOOK_DIR="${BOOK_DIR:-/workspace/repo-sync/book}"
(cd "$ROOT" && "$PY" manage.py migrate -v0 && "$PY" manage.py import_all_content >/dev/null)
if [ -f "$BOOK_DIR/catalog.json" ]; then
  (cd "$ROOT" && MATH_TEXTBOOK_ROOT="$BOOK_DIR" "$PY" manage.py publish_math_textbook)
  mkdir -p "$WWW/static/book"
  cp "$BOOK_DIR"/bookwebp/*.webp "$WWW/static/book/"
fi
(cd "$ROOT" && "$PY" manage.py export_app_library "$WWW/data")
rm -f "$TMPDB"
