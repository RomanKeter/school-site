# Чек-лист выкладки release-2026-12-03 (вручную, НЕ запускать deploy_main.sh)

0. Бэкап: /srv/school-site/backups/<MSK>/ — код (tar), db.sqlite3, .env, nginx, service, **media/** (tar), счётчики записей. LATEST → новый.
1. Pillow: `/srv/school-site/.venv/bin/pip install -r requirements.txt` (нужен Pillow>=10 для аватаров; проверка: `python -c "import PIL"`).
2. Код: rsync/git archive с исключениями `--exclude .env --exclude config/settings.py --exclude data/ --exclude media/ --exclude staticfiles/ --exclude db.sqlite3`.
   media/ НЕЛЬЗЯ затирать (там фото детей).
3. Правки settings.py по `deploy/settings-patch.md`.
4. Каталог media: `mkdir -p /srv/school-site/app/media/avatars && chown -R <user gunicorn> /srv/school-site/app/media && chmod 755 /srv/school-site/app/media` (dirs 755, файлы 644).
5. nginx (только блок сайта school-site, остальные не трогать) — внутрь server { } рядом с /static/:

       location /media/ {
           alias /srv/school-site/app/media/;
           expires 7d;
           add_header X-Content-Type-Options nosniff;
           add_header Content-Security-Policy "default-src 'none'; img-src 'self'";
       }
   `nginx -t && systemctl reload nginx`. (alias со слэшем на конце обязателен.) client_max_body_size ≥ 3m для загрузки фото.
6. `manage.py migrate` — применит accounts.0005_avatar_image, accounts.0006_child_device (от 0004). Проверено на копии БД.
7. `manage.py import_all_content` (контент изменился: by, en). НЕ seed_demo.
8. `manage.py collectstatic --noinput` (app.css ?v=8, app.js ?v=5, pop.css/js, pwa.js ?v=4, cabinet.css; service worker в статике обновится; import_all_content: by, en, cim).
9. `systemctl restart school-site`.
10. Проверка: /start/ 200; вход ребёнка (не Алеся/Яна — только тест-ребёнок или смотреть без входа), /me/ 200, /media/ отдаётся, /offline/library/ 200;
    счётчики пользователей/прогресса = как до выкладки; соседние сайты отвечают.
11. Откат: код из tar, restore db.sqlite3 (миграции 0005/0006 только добавляют), settings.py из бэкапа, restart.
12. Android APK: после выкладки (скачивание уроков требует /offline/package/ на сервере).
