# Учимся с Масей • Клубничка

Рабочий каталог masya в ветке masya/berry-v1. Старое приложение независимо. Сначала открыть STATUS.md. Для продолжения использовать приватный проект «Учимся с Масей» с уже собранными книгами. Не разворачивать public/shelf в открытом доступе.

## Восстановление для разработки на Debian

Node.js 22.13+ (рекомендуется 24), npm, Python 3, PyMuPDF и Ghostscript. Из каталога masya распаковать сюда личный Masya-Family-Content.zip с сохранением путей. Приватные файлы в GitHub не отправлять.

```sh
npm ci
npm install --no-save pdfjs-dist@5.6.205
mkdir -p public/pdf
cp -r node_modules/pdfjs-dist/{LICENSE,standard_fonts,wasm,legacy/build/pdf.min.mjs,legacy/build/pdf.worker.min.mjs} public/pdf/
python3 scripts/books.py ../books
node tests/check.mjs
npm run build
node --import ./scripts/sites-env.mjs ./node_modules/wrangler/bin/wrangler.js d1 execute DB --local --config dist/server/wrangler.json --persist-to .wrangler/state --file drizzle/0000_students.sql
npm run dev
```

Команды для Bash. Миграция выше для новой локальной базы. В режиме разработки профиль preview общий, доступ только через локальный компьютер. Рабочий сервер требует доверенного входа платформы и её базы DB. Не открывать локальный сервер в интернет. Внешние службы по умолчанию отключены. Образец переменных в settings.example, правила общения в lib/learn/masya.js.

В ../books нужны файлы 0.pdf … 11.pdf из личной папки «материалы» по порядку из массива labels файла lib/learn/model.js. Части в одном PDF. Полка хранит индекс, текст для поиска и фрагменты по 48 страниц. Проверка ответов относится к заданиям из каталога, в книге есть поиск и собственные записи.

После каждого этапа фиксировать изменения, проверки и следующий шаг в STATUS.md, сохранять коммит в рабочей ветке. Перед перерывом проверить наличие коммита на GitHub.
