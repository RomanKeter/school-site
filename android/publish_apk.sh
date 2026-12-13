#!/usr/bin/env bash
# Публикация новой версии APK для обновления по сети.
#   android/publish_apk.sh <путь к apk> "Пункт 1" "Пункт 2" ...
# Кладёт APK и version.json в /srv/school-site/app-dist (вне кода — откат кода их не трогает).
# Телефоны узнают о версии через GET /api/app/version/, качают https?://<сайт>/app/school-site.apk.
# Перед заменой — копия предыдущих файлов в app-dist/prev/ (откат: android/publish_apk.sh --rollback).
set -euo pipefail
SSH=${SSH:-"ssh -i $HOME/.ssh/id_ed25519_vps -o BatchMode=yes root@78.17.198.115"}
SCP_KEY=${SCP_KEY:-"$HOME/.ssh/id_ed25519_vps"}
HOST=${HOST:-root@78.17.198.115}
DIST=/srv/school-site/app-dist
BT=${BT:-/opt/android-sdk/build-tools/34.0.0}
if [ "${1:-}" = "--rollback" ]; then
  $SSH "set -e; cd $DIST; test -f prev/version.json; cp prev/school-site.apk .school-site.apk.new; cp prev/version.json .version.json.new; mv .school-site.apk.new school-site.apk; mv .version.json.new version.json; cat version.json"
  exit 0
fi
APK=$1; shift
[ -f "$APK" ] || { echo "нет файла $APK"; exit 1; }
"$BT/apksigner" verify "$APK" >/dev/null
BADGING=$("$BT/aapt2" dump badging "$APK" | awk "NR==1")
CODE=$(sed -n "s/.*versionCode='\([0-9]*\)'.*/\1/p" <<<"$BADGING")
NAME=$(sed -n "s/.*versionName='\([^']*\)'.*/\1/p" <<<"$BADGING")
PKG=$(sed -n "s/.*package: name='\([^']*\)'.*/\1/p" <<<"$BADGING")
[ "$PKG" = "by.masya.school" ] || { echo "чужой пакет: $PKG"; exit 1; }
SHA=$(sha256sum "$APK" | cut -d' ' -f1)
SIZE=$(stat -c %s "$APK")
TMP=$(mktemp -d)
python3 - "$CODE" "$NAME" "$SHA" "$SIZE" "$@" > "$TMP/version.json" <<'PY'
import json, sys, datetime
code, name, sha, size, *log = sys.argv[1:]
print(json.dumps({"version_code": int(code), "version_name": name, "sha256": sha, "size": int(size),
                  "published_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                  "changelog": log}, ensure_ascii=False, indent=1))
PY
cp "$APK" "$TMP/school-site.apk"
$SSH "mkdir -p $DIST/prev && chmod 755 $DIST && cd $DIST && if [ -f version.json ]; then cp -p school-site.apk version.json prev/; fi"
scp -q -i "$SCP_KEY" -o BatchMode=yes "$TMP/school-site.apk" "$HOST:$DIST/.school-site.apk.new"
scp -q -i "$SCP_KEY" -o BatchMode=yes "$TMP/version.json" "$HOST:$DIST/.version.json.new"
# сначала APK, потом version.json — телефон не увидит версию раньше файла
$SSH "set -e; cd $DIST; echo '$SHA  .school-site.apk.new' | sha256sum -c --quiet; chmod 644 .school-site.apk.new .version.json.new; mv .school-site.apk.new school-site.apk; mv .version.json.new version.json; ls -l"
rm -rf "$TMP"
echo "Опубликовано: $NAME (versionCode $CODE), sha256 $SHA"
