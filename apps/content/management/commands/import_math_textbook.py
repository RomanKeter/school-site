"""Prepare the exact print edition for the lesson reader."""
import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.core.management.base import BaseCommand, CommandError

from apps.content.math_textbook import book_root
from apps.content.textbook_course import publish_course

EDITION_SHA = "b58f9d1ec76bc825204d540243607a66f6b672788b44e549ce55e2c1ba4322b5"
OFFSETS = {1: 5, 2: 163}
# Printed page numbers, in order of appearance in each volume.
PARAGRAPHS = {
    1: [10, 24, 30, 35, 41, 45, 49, 54, 64, 75, 82, 86, 92, 98, 108, 112, 119, 124, 130, 135],
    2: [4, 12, 21, 27, 35, 43, 52, 59, 65, 68, 79, 84, 89, 94, 98, 103, 109, 113],
}
EXTRAS = {
    1: [
        (5, 0, "repeat", "Паўтарэнне", 1),
        (105, 66, "check-1", "Выніковая самаацэнка", 1),
        (107, 69, "world-1", "Матэматыка вакол нас", 1),
        (144, 71, "check-2", "Выніковая самаацэнка", 2),
        (146, 227, "world-2", "Матэматыка вакол нас", 2),
    ],
    2: [
        (119, 343, "check-3", "Выніковая самаацэнка", 3),
        (121, 369, "world-3", "Матэматыка вакол нас", 3),
        (123, 170, "repeat-practice", "Заданні для трэніроўкі", 4),
        (129, 374, "repeat-check", "Задачы для праверкі ведаў", 4),
        (136, 150, "repeat-extra", "Задачы для дапытлівых", 4),
    ],
}
FIRST_NUMBER = {
    1: [1, 58, 73, 88, 107, 117, 133, 151, 181, 213, 242, 260, 276, 295, 315, 331, 362, 378, 397, 413],
    2: [1, 30, 64, 86, 109, 140, 169, 194, 216, 224, 260, 274, 295, 315, 330, 352, 363, 376],
}
LAST_NUMBER = {1: 434, 2: 397}
LAST_PAGE = {1: 146, 2: 142}
ILLUSTRATION_TOPS = {(2, 104, 352): 429}
CHAPTERS = [
    {"number": 1, "title": "Натуральныя лікі"},
    {"number": 2, "title": "Выразы. Ураўненні"},
    {"number": 3, "title": "Звычайныя дробы"},
    {"number": 4, "title": "Паўтарэнне і абагульненне"},
]
RUBRICS = {"Рашаем разам", "Правяраем сябе", "Рашаем самастойна", "Даследуем", "Паўтараем"}

def get_lines(page):
    lines = []
    for block in page.get_text("dict", flags=195)["blocks"]:
        for line in block.get("lines", []):
            span = line["spans"][0]
            text = " ".join("".join(s["text"] for s in line["spans"]).split())
            x, y = span["bbox"][:2]
            lines.append((y, x, text, span["font"], span["text"], line["bbox"][3]))
    return sorted(lines)


def get_sections(part, pages):
    starts = list(EXTRAS[part])
    for number, page in enumerate(PARAGRAPHS[part], 1):
        title_lines = [l for l in pages[page] if l[3] == "MyriadPro-Bold" and l[0] > 65]
        index = next(i for i, l in enumerate(title_lines) if re.match(rf"§\s*{number}\.", l[2]))
        y, _, title, *_ = title_lines[index]
        # Long headings wrap onto one or two consecutive lines in this font.
        previous_y = y
        for line in title_lines[index + 1:]:
            if line[0] - previous_y > 23:
                break
            title += " " + line[2]
            previous_y = line[0]
        title = re.sub(r"^§\s*\d+\.\s*", "", title)
        chapter = 3 if part == 2 else (1 if number <= 14 else 2)
        starts.append((page, y, f"p{number}", title, chapter))
    return sorted(starts)


def exercise_markers(lines):
    for y, x, text, font, span, _ in lines:
        match = re.match(r"(\d{1,3})(?:\*?\.|\.\*)(?!\d)", span)
        if match and font == "SchoolBookNewC-Bold" and 48 < x < 195 and 64 < y < 563:
            yield y, int(match[1]), text


def without_overflow(lines, end):
    """Stop at a full line above the next heading or exercise."""
    overlapping = [line[0] for line in lines if line[0] < end < line[-1] and line[0] >= end - 7]
    return min(overlapping, default=end)


def printed_answers(doc, part):
    """Use complete inline answers only. Equations spanning text boxes need manual review."""
    start, stop = (147, 151) if part == 1 else (143, 151)
    answers = {}
    paragraph = None
    for page in range(start, stop):
        for block in doc[OFFSETS[part] + page].get_text("dict", flags=195)["blocks"]:
            for line in block.get("lines", []):
                spans = line["spans"]
                for i, span in enumerate(spans):
                    if span["font"] != "SchoolBookNewC-Bold":
                        continue
                    label = span["text"].strip()
                    section = re.fullmatch(r"§\s*(\d+)\.", label)
                    if section:
                        paragraph = int(section[1])
                        continue
                    if label.startswith("Я"):
                        paragraph = None
                    if paragraph is None or not re.fullmatch(r"\d{1,3}\.", label):
                        continue
                    text = []
                    for next_span in spans[i + 1:]:
                        if next_span["font"] == "SchoolBookNewC-Bold" and next_span["text"].strip():
                            break
                        text.append(next_span["text"])
                    answer = " ".join("".join(text).split())
                    if answer.endswith(".") and re.fullmatch(r"[\w\s,;’'–.°−+×:()-]+", answer):
                        answers[paragraph, int(label[:-1])] = answer
    return answers


class Command(BaseCommand):
    help = "Подготовить оглавление, страницы и задания из приложенного учебника математики (2025)."

    def add_arguments(self, parser):
        parser.add_argument("pdf", type=Path)

    def handle(self, pdf, **kwargs):
        try:
            import pymupdf as fitz
        except ImportError as exc:
            raise CommandError("Для импорта установите PyMuPDF.") from exc
        if hashlib.sha256(pdf.read_bytes()).hexdigest() != EDITION_SHA:
            raise CommandError("Этот импорт рассчитан на предоставленное издание 2025 года (316 страниц).")

        root = book_root()
        edition = root / (EDITION_SHA[:12] + "-v4")
        edition.mkdir(parents=True, exist_ok=True)
        lessons = []
        with fitz.open(pdf) as doc:
            def render(part, number, name, top=0, bottom=638):
                path = edition / f"{name}.png"
                if not path.exists():
                    page = doc[OFFSETS[part] + number]
                    clip = fitz.Rect(0, top, page.rect.width, min(bottom, page.rect.height))
                    pix = page.get_pixmap(matrix=fitz.Matrix(1.7, 1.7), clip=clip)
                    with NamedTemporaryFile(dir=edition, delete=False) as target:
                        target.write(pix.tobytes("png"))
                    Path(target.name).chmod(0o644)
                    Path(target.name).replace(path)
                return name

            for part in (1, 2):
                first = 5 if part == 1 else 4
                last = LAST_PAGE[part]
                pages = {p: get_lines(doc[OFFSETS[part] + p]) for p in range(first, last + 1)}
                starts = get_sections(part, pages)
                answers = printed_answers(doc, part)
                for start, finish in zip(starts, starts[1:] + [(last + 1, 0, "", "", 0)]):
                    page, y, slug, title, chapter = start
                    end_page, end_y, *_ = finish
                    key = f"{part}-{slug}"
                    book_pages = []
                    markers = []
                    current_rubric = ""
                    for p in range(page, end_page + 1):
                        if p not in pages or (p == end_page and end_y <= 82):
                            break
                        top = max(0, y - 6) if p == page else 65
                        bottom = end_y - 4 if p == end_page else 579
                        if bottom <= top + 8:
                            continue
                        img = render(part, p, f"{key}-page-{p}", top, bottom)
                        book_pages.append({"number": p, "image": img})
                        events = [(by, 0, text, "") for by, _, text, font, *_ in pages[p]
                                  if font == "HeliosNew-Bold" and text in RUBRICS]
                        events += [(by, 1, n, text) for by, n, text in exercise_markers(pages[p])]
                        for by, kind, value, text in sorted(events):
                            if not top <= by < bottom:
                                continue
                            if kind == 0:
                                current_rubric = value
                            else:
                                markers.append((p, by, value, text, current_rubric))
                    paragraph = int(slug[1:]) if re.fullmatch(r"p\d+", slug) else None
                    if paragraph is not None:
                        bounds = FIRST_NUMBER[part] + [LAST_NUMBER[part] + 1]
                        expected = range(bounds[paragraph - 1], bounds[paragraph])
                        markers = [m for m in markers if m[2] in expected]
                        if [m[2] for m in markers] != list(expected):
                            raise CommandError(f"Не совпала нумерация параграфа {key}: {[m[2] for m in markers]}")
                    exercises = []
                    for index, (p, by, number, text, rubric) in enumerate(markers):
                        next_p, next_y = markers[index + 1][:2] if index + 1 < len(markers) else (end_page, end_y)
                        # A gap between numbered items can introduce a new rubric. Stop before it.
                        ends = [line[0] for line in pages[p] if line[2] in RUBRICS and line[0] > by]
                        limit = next_y if next_p == p else 567
                        limit = max(by + 12, min([limit, *ends]))
                        image_name = f"{key}-task-{index + 1}"
                        start_y = min(by - 4, ILLUSTRATION_TOPS.get((part, p, number), by))
                        image = render(part, p, image_name, start_y, without_overflow(pages[p], limit - 1))
                        continuation = None
                        if not ends and next_p > p and next_p in pages and next_y > 89 and next_p == p + 1:
                            continuation_end = min([next_y - 2, *(l[0] - 3 for l in pages[next_p]
                                                                   if l[2] in RUBRICS and l[0] >= 68)])
                            if continuation_end > 87:
                                continuation = render(part, next_p, f"{image_name}-continued", 65, continuation_end)
                        exercises.append({"id": index + 1, "number": number, "page": p, "rubric": rubric,
                                          "text": text, "image": image, "continuation": continuation,
                                          "title": f"№ {number}", "printed_answer": answers.get((paragraph, number))})
                    full_range = str(book_pages[0]["number"])
                    if book_pages[-1]["number"] != book_pages[0]["number"]:
                        full_range += f"–{book_pages[-1]['number']}"
                    lessons.append({"key": key, "title": title, "part": part, "chapter": chapter,
                                    "paragraph": paragraph,
                                    "range": full_range, "pages": book_pages, "exercises": exercises})
        # The catalog is the publication point; readers never see an unfinished import.
        book = {"edition": edition.name, "chapters": CHAPTERS, "lessons": lessons}
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, delete=False) as manifest:
            json.dump(book, manifest, ensure_ascii=False, separators=(",", ":"))
        manifest_path = Path(manifest.name)
        try:
            publish_course(book)
            manifest_path.replace(root / "catalog.json")
        finally:
            manifest_path.unlink(missing_ok=True)
        self.stdout.write(self.style.SUCCESS(
            f"Готово: {len(lessons)} уроков, {sum(len(lesson['exercises']) for lesson in lessons)} номеров."
        ))
