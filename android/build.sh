#!/usr/bin/env bash
# Сборка APK без Gradle: aapt2 → javac → d8 → zipalign → apksigner.
# Использование: android/build.sh [выходной.apk] [BASE_URL]
#   Ключ подписи и пароли: /workspace/android-keystore/ (НЕ в git). Если ключа нет — создаётся.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-/workspace/android/school-site.apk}"
BASE_URL="${2:-}"
SDK="${ANDROID_HOME:-/opt/android-sdk}"
BT="$SDK/build-tools/34.0.0"
JAR="$SDK/platforms/android-34/android.jar"
KS_DIR="${KS_DIR:-/workspace/android-keystore}"
KS="$KS_DIR/masya-release.jks"
PROPS="$KS_DIR/keystore.properties"
VERSION_CODE="${VERSION_CODE:-7}"
VERSION_NAME="${VERSION_NAME:-1.6}"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
# Иконки (PNG) в git не лежат: если их нет — делаем из маскота (нужен playwright: /workspace/fenya-venv)
[ -f "$HERE/app/src/main/res/mipmap-xxxhdpi/ic_launcher.png" ] || "${PYTHON:-/workspace/fenya-venv/bin/python}" "$HERE/make_icons.py"
cp -r "$HERE/app/src/main" "$WORK/src"
if [ -n "$BASE_URL" ]; then
  sed -i "s#<string name=\"base_url\">[^<]*</string>#<string name=\"base_url\">$BASE_URL</string>#" "$WORK/src/res/values/strings.xml"
fi
sed -i "s#VERSION = \"[^\"]*\"#VERSION = \"$VERSION_NAME\"#" "$WORK/src/java/by/masya/school/BuildInfo.java"
# Уроки и оформление внутрь APK (автономная работа без сети)
"$HERE/prepare_assets.sh" "$WORK/src/assets/www"

# 1. Ресурсы
mkdir -p "$WORK/flat" "$WORK/gen" "$WORK/classes"
"$BT/aapt2" compile --dir "$WORK/src/res" -o "$WORK/flat/res.zip"
"$BT/aapt2" link -I "$JAR" --manifest "$WORK/src/AndroidManifest.xml" \
  --min-sdk-version 24 --target-sdk-version 34 \
  --version-code "$VERSION_CODE" --version-name "$VERSION_NAME" \
  -A "$WORK/src/assets" --java "$WORK/gen" -o "$WORK/base.apk" "$WORK/flat/res.zip"

# 2. Код
javac -nowarn -Xlint:-options -source 8 -target 8 -encoding UTF-8 -bootclasspath "$JAR:$BT/core-lambda-stubs.jar" -classpath "$JAR" \
  -d "$WORK/classes" $(find "$WORK/gen" "$WORK/src/java" -name '*.java')
(cd "$WORK/classes" && jar cf "$WORK/classes.jar" .)
"$BT/d8" --release --min-api 24 --lib "$JAR" --output "$WORK" "$WORK/classes.jar"
(cd "$WORK" && zip -qj base.apk classes.dex)

# 3. Выравнивание и подпись
"$BT/zipalign" -f -p 4 "$WORK/base.apk" "$WORK/aligned.apk"
if [ ! -f "$KS" ]; then
  mkdir -p "$KS_DIR" && chmod 700 "$KS_DIR"
  PASS="$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)"
  (umask 077; printf 'storeFile=%s\nkeyAlias=masya\nstorePassword=%s\nkeyPassword=%s\n' "$KS" "$PASS" "$PASS" > "$PROPS")
  keytool -genkeypair -keystore "$KS" -storetype PKCS12 -alias masya -keyalg RSA -keysize 3072 -validity 10000 \
    -dname "CN=Uchimsya s Masey, O=Masya School, C=BY" -storepass:file <(printf '%s' "$PASS") -keypass:file <(printf '%s' "$PASS") >/dev/null 2>&1
  unset PASS
fi
STORE_PASS="$(sed -n 's/^storePassword=//p' "$PROPS")"
mkdir -p "$(dirname "$OUT")"
STORE_PASS_ENV="$STORE_PASS" "$BT/apksigner" sign --ks "$KS" --ks-key-alias masya \
  --ks-pass env:STORE_PASS_ENV --key-pass env:STORE_PASS_ENV --out "$OUT" "$WORK/aligned.apk"
unset STORE_PASS
rm -f "$OUT.idsig"
chmod 644 "$OUT"
echo "APK: $OUT ($(stat -c %s "$OUT") байт)"
