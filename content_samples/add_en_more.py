"""Добавляет по 3 новых задания в каждый английский навык + поле explain для всех заданий.
Запуск: python content_samples/add_en_more.py  (идемпотентно, правит en_program.json)."""
from __future__ import annotations
import json, re
from pathlib import Path
from build_en_program import ch, sc, txt, match, cat, order

P = Path(__file__).parent / "en_program.json"


def X(ex, text):
    ex["payload"]["explain"] = text
    return ex


def mk(prefix, *items):
    out = []
    for i, e in enumerate(items, 1):
        e["key"] = f"en.gr.{prefix}.m{i}"
        out.append(e)
    return out


NEW = {
"en.gr.have_got": mk("hg",
  X(ch("", "My sister ___ got long hair (волосы — hair).", ["have", "has", "is"], "has",
       ["My sister — это она (she).", "Для she нужна особая форма."], diff=1), "My sister = she, значит **has got**. Have got — с I/you/we/they."),
  X(ch("", "Скажи «У меня НЕТ брата»: I ___ got a brother.", ["haven't", "hasn't", "doesn't"], "haven't",
       ["Посмотри на слово I.", "Нужна форма «не имею»."], 2), "I + **haven't got**. Hasn't — только для he/she/it."),
  X(order("", "Составь вопрос: «У тебя есть ручка?»", [("a", "Have"), ("b", "you"), ("c", "got"), ("d", "a"), ("e", "pen"), ("f", "?")],
       ["a", "b", "c", "d", "e", "f"], ["Вопрос начинается с have.", "Потом идёт подлежащее."], diff=3), "В вопросе ==have== выходит вперёд: **Have you got a pen?**")),
"en.gr.was_were": mk("ww",
  X(ch("", "Yesterday I ___ at school.", ["was", "were", "are"], "was", ["Yesterday — это прошлое.", "С I есть своя форма."], 1), "I + **was**. Were — с you/we/they."),
  X(ch("", "We ___ in Minsk last summer.", ["was", "were", "is"], "were", ["Last summer — прошлое.", "We (мы) — много людей."], 1), "We + **were**. Was — только с I/he/she/it."),
  X(txt("", "Впиши was или were: The books ___ on the desk yesterday.", "were", ["Books — их много.", "Прошлое время."], 2, accept=["were"]), "Books — много, значит **were**.")),
"en.gr.was_were_neg_q": mk("wq",
  X(ch("", "She ___ at home yesterday (не была).", ["wasn't", "weren't", "didn't"], "wasn't", ["She — она, одна.", "Нужна форма «не была»."], 1), "She + **wasn't** (was not)."),
  X(sc("", "Как спросить «Вы были в парке?»", ["Were you in the park?", "Was you in the park?", "Did you in the park?"], "Were you in the park?",
       ["С you какая форма?", "Глагол был/были идёт в начало вопроса."], 2), "С you всегда **were**, и он идёт в начало: Were you…?"),
  X(order("", "Составь вопрос: «Они были в зоопарке?»", [("a", "Were"), ("b", "they"), ("c", "at"), ("d", "the"), ("e", "zoo"), ("f", "?")],
       ["a", "b", "c", "d", "e", "f"], ["Начни с глагола был/были.", "Они — they."], 2), "Вопрос: ==Were== + they + место. **Were they at the zoo?**")),
"en.gr.past_regular": mk("pr",
  X(ch("", "Yesterday I ___ football (футбол).", ["played", "play", "plays"], "played", ["Yesterday — прошлое.", "К глаголу добавляем окончание."], 1), "В прошлом правильному глаголу добавляем **-ed**: play → played."),
  X(txt("", "Впиши прошедшую форму: study → ___", "studied", ["Глагол заканчивается на согласная + y.", "y меняется на другую букву."], 3, accept=["studied"]), "!!study → studied!! Согласная + y: y меняем на **i** и добавляем -ed."),
  X(ch("", "We ___ the window (окно) yesterday.", ["opened", "opend", "open"], "opened", ["Это прошлое.", "Проверь, как пишется окончание -ed."], 2), "open + **ed** = opened. Пишем -ed полностью.")),
"en.gr.past_irregular": mk("pi",
  X(ch("", "I ___ a cake (торт) yesterday. (eat — есть)", ["ate", "eated", "eat"], "ate", ["Это неправильный глагол.", "Его форма не заканчивается на -ed."], 1), "eat → **ate**. У неправильных глаголов -ed не нужно."),
  X(txt("", "Впиши прошедшую форму: go → ___", "went", ["Это неправильный глагол.", "Форма совсем не похожа на go."], 2, accept=["went"]), "go → **went**. Запомни как отдельное слово."),
  X(match("", "Соедини глагол (verb) с его формой в прошлом.", [("see", "saw"), ("take", "took"), ("make", "made"), ("have", "had")],
          ["Это неправильные глаголы.", "Читай вслух, так проще вспомнить."], 2), "Это неправильные глаголы: see → **saw**, take → **took**, make → **made**, have → **had**.")),
"en.gr.past_did": mk("pd",
  X(ch("", "Did you ___ TV yesterday?", ["watch", "watched", "watches"], "watch", ["После did глагол стоит просто так.", "Прошлое уже показал did."], 1), "После **did** глагол без изменений: Did you **watch**…?"),
  X(ch("", "He didn't ___ his homework (домашнее задание).", ["do", "did", "does"], "do", ["Didn't уже показывает прошлое.", "Глагол просто в начальной форме."], 2), "После didn't — начальная форма: didn't **do**."),
  X(order("", "Составь вопрос: «Она играла в теннис?»", [("a", "Did"), ("b", "she"), ("c", "play"), ("d", "tennis"), ("e", "?")],
          ["a", "b", "c", "d", "e"], ["Начни со слова did.", "Потом кто?"], 2), "Вопрос: **Did she play tennis?** play не меняется.")),
"en.gr.past_wh": mk("pw",
  X(ch("", "Where ___ you go yesterday?", ["did", "do", "are"], "did", ["Yesterday — прошлое.", "После Where нужен помощник прошлого."], 1), "Вопрос в прошлом: Where + **did** + you + глагол."),
  X(sc("", "Как спросить «Что ты делал вчера?»", ["What did you do yesterday?", "What you did yesterday?", "What did you did yesterday?"], "What did you do yesterday?",
       ["Вопросительное слово — первое.", "Did уже показывает прошлое."], 2), "Порядок: What + did + you + **do**. Второй раз did не нужен."),
  X(txt("", "Впиши вопросительное слово (одно): ___ did you go to school? — By bus. (Как?)", "how", ["Ответ — By bus (на автобусе).", "Нужно слово «как»."], 2, accept=["how", "How"]), "By bus — это способ, спросим **How**.")),
"en.gr.object_pronouns": mk("op",
  X(ch("", "Look at Tom. I like ___.", ["him", "he", "his"], "him", ["Tom — мальчик.", "После глагола нужна форма «его»."], 1), "После глагола: he → **him**."),
  X(ch("", "Mum, can you help ___? (меня)", ["me", "I", "my"], "me", ["После help нужна форма «меня».", "I здесь не подходит."], 1), "I → **me** после глагола."),
  X(txt("", "Впиши местоимение: We are friends. Tom likes ___ (нас).", "us", ["Нужна форма «нас».", "Она начинается на u."], 2, accept=["us"]), "we → **us**: Tom likes us.")),
"en.gr.adverbs_freq": mk("af",
  X(ch("", "She ___ is late for school (никогда).", ["never", "always", "often"], "never", ["Ищи слово «никогда».", "Это слово из пяти букв."], 1), "never — «никогда». always — «всегда»."),
  X(sc("", "Где стоит usually?", ["I usually walk to school.", "I walk usually to school.", "Usually I to school walk."], "I usually walk to school.",
       ["Обычно наречие стоит перед глаголом.", "Порядок слов не меняем."], 2), "Наречие частоты ставим **перед** глаголом: I usually walk."),
  X(order("", "Составь предложение: «Мы часто играем в шахматы.»", [("a", "We"), ("b", "often"), ("c", "play"), ("d", "chess")],
          ["a", "b", "c", "d"], ["Сначала кто?", "Наречие идёт перед глаголом."], 2), "We **often play** chess. Наречие — перед глаголом.")),
"en.gr.telling_time": mk("tt",
  X(ch("", "3:30 — it's half ___ three.", ["past", "to", "at"], "past", ["Half — это половина.", "Половина после трёх."], 1), "half **past** three = полчетвёртого, 3:30."),
  X(ch("", "7:45 — it's a quarter ___ eight.", ["to", "past", "at"], "to", ["Без пятнадцати — до следующего часа.", "Нужно слово «до»."], 2), "7:45 = без четверти восемь: a quarter **to** eight."),
  X(sc("", "Как сказать «Сейчас пять часов»?", ["It's five o'clock.", "It's five clock.", "It's at five o'clock."], "It's five o'clock.",
       ["Для ровного часа есть особое слово.", "Слово из двух частей."], 1), "Ровное время: **o'clock**. It's five o'clock.")),
"en.gr.time_prep": mk("tp",
  X(ch("", "We have a lesson ___ 9 o'clock.", ["at", "in", "on"], "at", ["9 o'clock — точное время.", "Точное время — одно слово."], 1), "Точное время с **at**: at 9 o'clock."),
  X(ch("", "My birthday is ___ May.", ["in", "on", "at"], "in", ["May — месяц.", "С месяцами — одно слово."], 1), "Месяц — **in**: in May."),
  X(ch("", "I go to the cinema ___ Saturday.", ["on", "in", "at"], "on", ["Saturday — день недели.", "День — не месяц и не часы."], 2), "День недели — **on**: on Saturday.")),
"en.gr.countable_some_any": mk("cs",
  X(ch("", "I have ___ apples.", ["some", "any", "a"], "some", ["Яблок несколько.", "Утверждение, не вопрос."], 1), "В утверждении — **some**."),
  X(ch("", "Have you got ___ milk (молоко)?", ["any", "some", "an"], "any", ["Это вопрос.", "Молоко — неисчисляемое."], 2), "В вопросе обычно **any**."),
  X(sc("", "Как правильно?", ["There isn't any bread.", "There isn't some bread.", "There aren't a bread."], "There isn't any bread.",
       ["Это отрицание.", "В отрицании some не ставим."], 2), "В отрицании — **any**. Bread неисчисляемое, поэтому isn't.")),
"en.gr.much_many": mk("mm",
  X(ch("", "How ___ water is there?", ["much", "many", "few"], "much", ["Water — вода, её не посчитаешь.", "Для неисчисляемых — одно слово."], 1), "Water неисчисляемое → **much**."),
  X(ch("", "How ___ books have you got?", ["many", "much", "lot"], "many", ["Книги можно посчитать.", "Для исчисляемых во мн. числе."], 1), "Books можно считать → **many**."),
  X(cat("", "Разложи слова: с чем скажешь many, а с чем much?", [("many", "many"), ("much", "much")],
        [("a", "apples"), ("b", "milk"), ("c", "friends"), ("d", "sugar")], {"many": ["a", "c"], "much": ["b", "d"]},
        ["Что можно посчитать по штукам?", "Остальное считать нельзя."], 2), "**Many** — то, что считаем: apples, friends. **Much** — то, что не считаем: milk, sugar.")),
"en.gr.should": mk("sh",
  X(ch("", "You ___ wear a hat. It's cold (холодно). Стоит надеть.", ["should", "shouldn't", "are"], "should", ["Это совет — стоит.", "Холодно, шапка нужна."], 1), "Совет «стоит» — **should**."),
  X(ch("", "You ___ eat too many sweets (сладости). Это вредно.", ["shouldn't", "should", "is"], "shouldn't", ["Это совет — не стоит.", "Вредно — значит нужно отрицание."], 2), "Совет «не стоит» — **shouldn't**."),
  X(txt("", "Впиши одно слово: You ___ drink water. (стоит пить)", "should", ["Это слово совета.", "Начинается на sh."], 2, accept=["should"]), "**should** — совет «стоит».")),
"en.gr.must": mk("mu",
  X(ch("", "You ___ listen to the teacher (нужно, обязан).", ["must", "mustn't", "are"], "must", ["Это правило — нужно.", "Без отрицания."], 1), "Обязанность — **must**."),
  X(ch("", "You ___ run in the corridor (коридор). Это запрещено.", ["mustn't", "must", "have"], "mustn't", ["Запрещено — значит «нельзя».", "Нужно отрицание."], 2), "Запрет — **mustn't**: «нельзя»."),
  X(txt("", "Впиши одно слово: Cars ___ stop at a red light (обязаны).", "must", ["Слово обязанности.", "Начинается на m."], 2, accept=["must"]), "**must** — «обязан».")),
"en.gr.prepositions": mk("pp",
  X(ch("", "The cat is ___ the table (под столом).", ["under", "on", "in"], "under", ["Кот внизу.", "Нужен предлог «под»."], 1), "under = под."),
  X(ch("", "The book is ___ the bag (внутри).", ["in", "on", "under"], "in", ["Книга внутри.", "Нужен предлог «в»."], 1), "in = в, внутри."),
  X(match("", "Соедини предлог (preposition) с переводом.", [("in", "в"), ("on", "на"), ("under", "под"), ("between", "между")],
          ["Представь каждый предлог на картинке.", "Начни с самых простых."], 1), "in — в, on — на, under — под, between — между.")),
"en.gr.articles": mk("ar",
  X(ch("", "She is ___ teacher.", ["a", "an", "the"], "a", ["Слово teacher начинается на согласный звук.", "Один из многих."], 1), "Перед согласным звуком — **a**: a teacher."),
  X(ch("", "He eats ___ apple every day.", ["an", "a", "the"], "an", ["Слово apple начинается на гласный звук.", "Один из многих."], 1), "Перед гласным звуком — **an**: an apple."),
  X(ch("", "___ sun is hot (единственное в мире).", ["The", "A", "An"], "The", ["Солнце одно.", "Оно уже известно всем."], 2), "Единственный в мире — **the**: the sun.")),
"en.gr.because": mk("bc",
  X(ch("", "I like summer ___ it is warm.", ["because", "but", "and"], "because", ["Нужно слово «потому что».", "Объясняем причину."], 1), "**because** — «потому что»."),
  X(sc("", "Что значит because?", ["потому что", "но", "и"], "потому что", ["Это слово отвечает на вопрос Why?", "Оно объясняет причину."], 1), "Because отвечает на Why? — «потому что»."),
  X(order("", "Составь предложение: «Я люблю зиму, потому что могу кататься на лыжах.»", [("a", "I"), ("b", "like"), ("c", "winter"), ("d", "because"), ("e", "I"), ("f", "can"), ("g", "ski")],
          ["a", "b", "c", "d", "e", "f", "g"], ["Сначала главное: что я люблю.", "Потом причина."], 3), "Сначала главное: I like winter. Потом **because** + причина.")),
"en.gr.plurals_adj": mk("pa",
  X(ch("", "one foot (нога) — two ___.", ["feet", "foots", "feets"], "feet", ["Это особое слово.", "Окончание -s не добавляем."], 2), "foot → **feet**. Запомни исключение."),
  X(txt("", "Впиши: one mouse (мышь) — two ___.", "mice", ["Это исключение.", "Слово пишется с i."], 2, accept=["mice"]), "mouse → **mice**."),
  X(ch("", "This is the ___ day (хороший, самый).", ["best", "better", "goodest"], "best", ["Самый — высшая степень.", "У good своя форма."], 3), "good → better → **the best**.")),
"en.gr.future_will": mk("fw",
  X(ch("", "Tomorrow I ___ visit my grandma.", ["will", "did", "am"], "will", ["Tomorrow — будущее.", "Нужно слово будущего."], 1), "Будущее: **will** + глагол."),
  X(ch("", "It ___ rain tomorrow (дождя не будет).", ["won't", "will", "doesn't"], "won't", ["Нужно отрицание.", "Сокращение от will not."], 2), "will not = **won't**."),
  X(order("", "Составь вопрос: «Ты поможешь мне?»", [("a", "Will"), ("b", "you"), ("c", "help"), ("d", "me"), ("e", "?")],
          ["a", "b", "c", "d", "e"], ["Начни со слова будущего.", "Потом кто?"], 2), "Will выходит вперёд: **Will you help me?**")),
}


def auto_explain(ex):
    p = ex["payload"]
    a = ex["answer"]
    if "correct" in a:
        ids = a["correct"]
        ans = " / ".join(o["text"] for o in p["options"] if o["id"] in ids)
    elif "value" in a:
        ans = a["value"]
    elif "pairs" in a:
        ans = "; ".join(next(l["text"] for l in p["left"] if l["id"] == k) + " — " + next(r["text"] for r in p["right"] if r["id"] == v) for k, v in a["pairs"].items())
    elif "order" in a:
        by = {i["id"]: i["text"] for i in p["items"]}
        ans = " ".join(by[i] for i in a["order"])
    else:
        ans = ""
    tip = p["hints"][-1]["text"] if p.get("hints") else ""
    return (f"Правильно: ++{ans}++. " if ans else "") + tip


def reveals(e):
    hs = e["payload"].get("hints") or []
    if not hs:
        return False
    a, p = e["answer"], e["payload"]
    if "correct" in a:
        ts = [o["text"] for o in p["options"] if o["id"] in a["correct"]]
    elif "value" in a:
        ts = [a["value"]] + a.get("accept", [])
    else:
        return False
    return any(len(t) >= 4 and re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", hs[0]["text"], re.I) for t in ts)


GENERIC = "Прочитай предложение целиком. Подумай, какое правило здесь работает, и посмотри на слова-подсказки."


def fix_hint1(e):
    if not reveals(e):
        return
    texts = [h["text"] for h in e["payload"]["hints"]]
    texts = [GENERIC] + (texts if len(texts) < 3 else texts[1:])
    e["payload"]["hints"] = [{"level": i + 1, "text": t} for i, t in enumerate(texts)]


def main():
    d = json.loads(P.read_text(encoding="utf-8"))
    added = 0
    for u in d["units"]:
        for t in u["topics"]:
            for s in t.get("skills", []):
                have = {e["key"] for e in s["exercises"]}
                for e in NEW.get(s["key"], []):
                    if e["key"] not in have:
                        s["exercises"].append(e); added += 1
                for e in s["exercises"]:
                    fix_hint1(e)
                    if not e["payload"].get("explain"):
                        e["payload"]["explain"] = auto_explain(e)
    P.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    W = P.with_name("en_words.json")
    w = json.loads(W.read_text(encoding="utf-8"))
    for t in w["topics"]:
        for s in t.get("skills", []):
            for e in s["exercises"]:
                fix_hint1(e)
                if not e["payload"].get("explain"):
                    e["payload"]["explain"] = auto_explain(e)
    W.write_text(json.dumps(w, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("added", added)


if __name__ == "__main__":
    main()
