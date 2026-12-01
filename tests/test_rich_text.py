"""Фильтры rich_text / plain_text / split_prompt: разметка, автоподсветка, XSS."""
from django.template import Context, Template
from django.utils.safestring import SafeString

from apps.learning.templatetags.learn import plain_text, rich_text, split_prompt


def _html(s):
    return Template("{% load learn %}{{ s|rich_text }}").render(Context({"s": s}))


def test_explicit_tags():
    html = rich_text("Правило ==НОД==, пример ++3/4++, ловушка !!не складывай!!, акцент **неверный**.")
    assert '<span class="hl-rule">НОД</span>' in html
    assert '<span class="hl-good">3/4</span>' in html
    assert '<span class="hl-warn">не складывай</span>' in html
    assert '<strong class="hl-emph">неверный</strong>' in html
    assert "==" not in html and "++" not in html and "!!" not in html and "**" not in html
    assert isinstance(html, SafeString)


def test_auto_blanks():
    html = rich_text("Вставь букву: «ц_плёнок» и ____ .")
    assert html.count('<span class="hl-blank">?</span>') == 2
    assert "ц" in html and "плёнок" in html
    assert "____" not in html and "ц_п" not in html


def test_auto_fractions_and_equations():
    html = rich_text("Домножаем: 1/4 = 3/12, а затем 5/12.")
    assert '<span class="hl-rule">1/4 = 3/12</span>' in html
    assert '<span class="hl-rule">5/12</span>' in html
    # даты вида 2026/11/26 не должны краситься как одна дробь целиком
    dated = rich_text("дата 2026/11/26")
    assert "2026/11/26" in dated
    assert '<span class="hl-rule">2026/11/26</span>' not in dated


def test_auto_markers():
    html = rich_text("Складываем числители. Ответ: 5/12.")
    assert '<span class="hl-good">5/12</span>' in html
    warn = rich_text("Исключения: цыган, цыплёнок, цыц.")
    assert '<span class="hl-warn">Исключения: цыган, цыплёнок, цыц</span>' in warn
    trap = rich_text("Ловушка: знаменатели не складываем")
    assert 'class="hl-warn"' in trap and "не складываем" in trap


def test_no_double_wrap():
    html = rich_text("Слагаем ==1/4 = 3/12== и всё.")
    assert html.count("hl-rule") == 1
    assert '<span class="hl-rule">1/4 = 3/12</span>' in html


def test_xss_escaped():
    html = rich_text('<script>alert(1)</script> ==<img src=x onerror=alert(1)>==')
    assert "<script>" not in html
    assert "<img" not in html
    assert "&lt;script&gt;" in html
    assert "&lt;img" in html
    assert 'class="hl-rule"' in html


def test_plain_text_strips_markup():
    assert plain_text("Выбери **неверный** вариант: ==НОД==, ++ок++, !!нет!!") == (
        "Выбери неверный вариант: НОД, ок, нет"
    )
    # в атрибуте шаблона тоже без тегов разметки
    out = Template('{% load learn %}<b data-speak="{{ s|plain_text }}">x</b>').render(
        Context({"s": 'Слово ==Ц== и **буква**'})
    )
    assert "data-speak=" in out
    assert "==" not in out and "**" not in out
    assert "Слово Ц и буква" in out


def test_split_prompt_and_template_output():
    parts = split_prompt("Вставь пропущенную букву.\nСлово: «ц_плёнок»")
    assert parts["action"].startswith("Вставь")
    assert "ц_плёнок" in parts["condition"]
    whole = split_prompt("Просто одно предложение без явной инструкции")
    assert whole["action"] == ""
    assert "Просто одно" in whole["condition"]
    rendered = _html("Правило ==НОД==")
    assert '<span class="hl-rule">НОД</span>' in rendered
    assert "&lt;span" not in rendered  # is_safe: span не экранируется повторно


def test_multiline_rt_line():
    html = rich_text("==Суть== — общий **корень**.\nПримеры: ++вода, подводный++.\n!!Не путай с формами слова!!")
    assert html.count('class="rt-line"') == 3
    assert html.startswith('<span class="rt-line">')
    assert "</span><span class=\"rt-line\">" in html or html.count("<span class=\"rt-line\">") == 3
    assert "\n" not in html
    assert '<span class="hl-rule">Суть</span>' in html
    assert '<span class="hl-good">вода, подводный</span>' in html
    assert '<span class="hl-warn">Не путай с формами слова</span>' in html
    assert '<strong class="hl-emph">корень</strong>' in html


def test_multiline_skips_empty_and_single_line_untouched():
    html = rich_text("Первая строка\n\nВторая строка")
    assert html.count("rt-line") == 2
    assert "Первая строка" in html and "Вторая строка" in html
    single = rich_text("==НОД== — общий делитель")
    assert "rt-line" not in single
    assert '<span class="hl-rule">НОД</span>' in single


def test_multiline_xss_escaped():
    html = rich_text("<script>alert(1)</script>\n==ok==")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert 'class="rt-line"' in html
    assert 'class="hl-rule"' in html


def test_plain_text_strips_markup_keeps_newlines():
    assert plain_text("==Суть==\n++пример++\n!!ловушка!!") == "Суть\nпример\nловушка"
