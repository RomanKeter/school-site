#!/bin/bash
# Install only the receiver. Run this from a verified checkout, before any site changes.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
cd "$(dirname "$0")"
[[ $EUID -eq 0 && -d /run/systemd/system ]] || { echo "Требуются root и systemd."; exit 1; }
/usr/bin/python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo 'Требуется Python 3.10+'; exit 1; }
git --version
base=/usr/local/lib/school-delivery
units=/etc/systemd/system
for dest in "$base" "$units"/school-delivery.{service,timer} /var/lib/school-delivery /var/lib/private/school-delivery; do
    if [[ -e "$dest" || -L "$dest" ]]; then
        echo "Установка остановлена. Путь уже существует: $dest"
        exit 1
    fi
done
if systemctl cat school-delivery.timer >/dev/null 2>&1 || systemctl cat school-delivery.service >/dev/null 2>&1; then
    echo "Такой модуль systemd уже есть."
    exit 1
fi
systemd-analyze verify ./school-delivery.service ./school-delivery.timer
install -d -m 0755 "$base"
install -m 0644 delivery.py "$base/"
install -m 0644 school-delivery.service school-delivery.timer "$units/"
systemctl daemon-reload
if ! systemctl start school-delivery.service; then
    echo 'Приём не подтверждён. Таймер не включён. Повторный запуск описан в deploy/DELIVERY.md.'
    exit 1
fi
systemctl enable --now school-delivery.timer
systemctl is-active --quiet school-delivery.timer
/usr/bin/python3 -I -c 'import json; print("DELIVERED",json.load(open("/var/lib/school-delivery/state.json"))["candidate"],"• сайт не переключён")'
