"""Загрузка собственного аватара: проверка, обрезка до квадрата 256×256, безопасное имя файла."""
from __future__ import annotations

import io
import uuid

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 15 * 1024 * 1024  # фото с телефона бывают 5–12 МБ; сайт и приложение и так ужимают их до отправки
MAX_SIDE = 12000  # 50-мегапиксельные камеры дают ~8000 px; больше — защита от «бомб»
SIZE = 256
ALLOWED = {"JPEG", "PNG", "WEBP", "GIF", "HEIF", "MPO"}

try:  # фото с iPhone/новых Android (HEIC), если на сервере есть pillow-heif
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:  # pragma: no cover - необязательная зависимость
    pass


class AvatarError(ValueError):
    """Текст ошибки — на детском языке, его можно показывать ребёнку."""


def process_upload(upload) -> ContentFile:
    if upload.size > MAX_BYTES:
        raise AvatarError("Фото слишком большое. Нужно не больше 15 МБ.")
    data = upload.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise AvatarError("Фото слишком большое. Нужно не больше 15 МБ.")
    try:
        probe = Image.open(io.BytesIO(data))
        fmt = probe.format
        probe.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise AvatarError("Не получилось открыть это фото. Выбери другое фото — JPG, PNG или WEBP.")
    if fmt not in ALLOWED:
        raise AvatarError("Подходят только фото JPG, PNG, WEBP или HEIC.")
    try:
        img = Image.open(io.BytesIO(data))
        if img.width > MAX_SIDE or img.height > MAX_SIDE or img.width < 1 or img.height < 1:
            raise AvatarError("Фото слишком большое по размеру. Выбери поменьше.")
        img.seek(0)
        if img.format == "JPEG":
            img.draft("RGB", (SIZE * 4, SIZE * 4))  # декодируем сразу уменьшенным: быстро и мало памяти
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            img = bg
        else:
            img = img.convert("RGB")
        img = ImageOps.fit(img, (SIZE, SIZE), Image.LANCZOS)
    except AvatarError:
        raise
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise AvatarError("Не получилось открыть фото. Попробуй другое.")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88, optimize=True)  # EXIF и метаданные не переносятся
    return ContentFile(buf.getvalue(), name=f"{uuid.uuid4().hex}.jpg")
