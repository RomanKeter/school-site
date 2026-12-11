"""Ещё по 2 задания на каждый английский навык (до 20). Идемпотентно."""
import json
from add_en_more import X, ch, sc, txt, match, cat, order, P, fix_hint1, auto_explain


def mk(prefix, *items):
    for i, e in enumerate(items, 4):
        e["key"] = f"en.gr.{prefix}.m{i}"
    return list(items)


NEW = {
"en.gr.have_got": mk("hg",
  X(ch("", "Has Anna ___ a pet (питомец)?", ["got", "have", "is"], "got", ["Это вопрос с has.", "Нужно слово из пары have got/has got."], 2), "Вопрос: **Has** Anna **got** a pet? Has got — пара."),
  X(txt("", "Впиши слово: She ___ got blue eyes (глаза).", "has", ["She — она.", "Одно слово, 3 буквы."], 1, accept=["has"]), "She → **has got**.")),
"en.gr.was_were": mk("ww",
  X(ch("", "My parents ___ at work yesterday.", ["were", "was", "is"], "were", ["Parents — их двое.", "Вчера — прошлое."], 1), "Parents = they → **were**."),
  X(sc("", "Как сказать «Он был дома»?", ["He was at home.", "He were at home.", "He is at home."], "He was at home.", ["He — один человек.", "Нужно прошедшее время."], 1), "He + **was**; is — это настоящее.")),
"en.gr.was_were_neg_q": mk("wq",
  X(ch("", "___ he at school yesterday?", ["Was", "Were", "Did"], "Was", ["He — один человек.", "Вопрос начинается с глагола был."], 1), "Для he — **Was** he…?"),
  X(txt("", "Впиши сокращение: They ___ in the park (не были). (weren't)", "weren't", ["They — они.", "Нужно отрицание было/были."], 2, accept=["weren't", "werent", "were not"]), "They + **weren't** (were not).")),
"en.gr.past_regular": mk("pr",
  X(ch("", "She ___ her room (комната) last week.", ["cleaned", "clean", "cleans"], "cleaned", ["Last week — прошлое.", "Добавь окончание к глаголу."], 1), "clean + **ed** = cleaned."),
  X(txt("", "Впиши прошедшую форму: stop → ___", "stopped", ["Короткое слово с одной согласной в конце.", "Согласная удваивается."], 3, accept=["stopped"]), "!!stop → stopped!! Конечная согласная удваивается перед -ed.")),
"en.gr.past_irregular": mk("pi",
  X(ch("", "We ___ to the cinema yesterday. (go)", ["went", "goed", "gone"], "went", ["Неправильный глагол.", "Форма не с -ed."], 1), "go → **went**."),
  X(txt("", "Впиши прошедшую форму: have → ___", "had", ["Это неправильный глагол.", "Три буквы."], 1, accept=["had"]), "have → **had**.")),
"en.gr.past_did": mk("pd",
  X(ch("", "___ they play football yesterday?", ["Did", "Do", "Were"], "Did", ["Вчера — прошлое.", "Нужен помощник прошлого."], 1), "Вопрос в прошлом: **Did** they play…?"),
  X(sc("", "Как сказать «Я не читал эту книгу»?", ["I didn't read this book.", "I didn't read-ed this book.", "I don't read this book."], "I didn't read this book.", ["Didn't уже показывает прошлое.", "Глагол в начальной форме."], 2), "didn't + **начальная форма**: didn't read.")),
"en.gr.past_wh": mk("pw",
  X(ch("", "___ did you eat for breakfast? — Porridge (каша).", ["What", "Where", "Who"], "What", ["Ответ — каша, то есть еда.", "Спрашиваем о предмете."], 1), "Каша — что? → **What**."),
  X(ch("", "When ___ she come home?", ["did", "does", "was"], "did", ["Вопрос в прошлом.", "Помощник прошлого."], 2), "When + **did** + she + глагол.")),
"en.gr.object_pronouns": mk("op",
  X(ch("", "Anna is my friend. I often see ___.", ["her", "she", "hers"], "her", ["Anna — девочка.", "После глагола нужна форма «её»."], 1), "she → **her** после глагола."),
  X(ch("", "Give ___ the ball (мяч), please. (нам)", ["us", "we", "our"], "us", ["Форма «нам/нас».", "После глагола."], 2), "we → **us**.")),
"en.gr.adverbs_freq": mk("af",
  X(ch("", "He ___ plays computer games on Sundays (иногда).", ["sometimes", "never", "always"], "sometimes", ["Ищи слово «иногда».", "Оно длиннее остальных."], 1), "sometimes — «иногда»."),
  X(sc("", "Где стоит always с глаголом be?", ["She is always happy.", "She always is happy.", "Always she is happy."], "She is always happy.", ["С глаголом be наречие стоит после него.", "Сначала is."], 3), "С be наречие стоит **после** is/am/are: She is always happy.")),
"en.gr.telling_time": mk("tt",
  X(ch("", "6:15 — it's a quarter ___ six.", ["past", "to", "in"], "past", ["Прошло 15 минут после шести.", "Нужно слово «после»."], 2), "6:15 = a quarter **past** six."),
  X(txt("", "Впиши слово: 8:30 — half ___ eight.", "past", ["Половина после восьми.", "Четыре буквы."], 2, accept=["past"]), "half **past** eight = 8:30.")),
"en.gr.time_prep": mk("tp",
  X(ch("", "We have a holiday ___ summer.", ["in", "on", "at"], "in", ["Summer — время года.", "Как с месяцами."], 1), "Время года — **in**: in summer."),
  X(ch("", "They give presents ___ Christmas.", ["at", "in", "on"], "at", ["Christmas — праздник.", "С праздниками обычно одно слово."], 2), "Праздник — **at**: at Christmas.")),
"en.gr.countable_some_any": mk("cs",
  X(ch("", "There are ___ eggs in the fridge (холодильник).", ["some", "any", "an"], "some", ["Яйца есть.", "Утверждение."], 1), "В утверждении — **some**."),
  X(ch("", "I haven't got ___ sugar (сахар).", ["any", "some", "a"], "any", ["Это отрицание.", "Сахар неисчисляемый."], 2), "В отрицании — **any**.")),
"en.gr.much_many": mk("mm",
  X(ch("", "There isn't ___ milk in the glass.", ["much", "many", "few"], "much", ["Milk — молоко, неисчисляемое.", "Подойдёт слово для «много»."], 2), "Milk неисчисляемое → **much**."),
  X(ch("", "I haven't got ___ friends here.", ["many", "much", "lots"], "many", ["Friends можно посчитать.", "Нужно слово для исчисляемых."], 2), "Friends считаем → **many**.")),
"en.gr.should": mk("sh",
  X(ch("", "You ___ do your homework every day. Это полезно!", ["should", "shouldn't", "are"], "should", ["Совет «стоит».", "Полезно — значит без отрицания."], 1), "Совет «стоит» — **should**."),
  X(sc("", "Как дать совет «Тебе не стоит кричать»?", ["You shouldn't shout.", "You not should shout.", "You don't should shout."], "You shouldn't shout.", ["Отрицание приклеивается к should.", "Don't здесь не нужно."], 2), "**shouldn't** = should not. Don't перед should не ставим.")),
"en.gr.must": mk("mu",
  X(ch("", "Children ___ cross the road alone (нельзя).", ["mustn't", "must", "should"], "mustn't", ["Это запрет.", "Нужно отрицание."], 2), "Запрет — **mustn't**."),
  X(sc("", "Какое предложение — правило?", ["You must wear a helmet.", "You can wear a helmet.", "You may wear a helmet."], "You must wear a helmet.", ["Правило — это обязанность.", "Ищи слово «обязан»."], 2), "must — «обязан», это правило.")),
"en.gr.prepositions": mk("pp",
  X(ch("", "The shop is ___ the bank and the cafe (между).", ["between", "behind", "on"], "between", ["Две вещи по бокам.", "Нужно слово «между»."], 2), "between = между."),
  X(ch("", "The school is ___ the park (напротив).", ["opposite", "under", "in"], "opposite", ["Они друг против друга.", "Слово длинное."], 3), "opposite = напротив.")),
"en.gr.articles": mk("ar",
  X(ch("", "I live in ___ Minsk.", ["—", "the", "a"], "—", ["Это название города.", "С городами артикль не нужен."], 2), "С городами артикль **не нужен**: Minsk."),
  X(ch("", "Can I have ___ orange, please?", ["an", "a", "the"], "an", ["Orange начинается с гласного звука.", "Один апельсин."], 1), "Перед гласным звуком — **an**.")),
"en.gr.because": mk("bc",
  X(ch("", "I like cats ___ I don't like mice.", ["but", "because", "and"], "but", ["Здесь противопоставление.", "Нужно слово «но»."], 2), "but — «но»."),
  X(ch("", "I was happy ___ I got a present.", ["because", "but", "or"], "because", ["Получить подарок — причина.", "Нужно «потому что»."], 1), "Причина радости → **because**.")),
"en.gr.plurals_adj": mk("pa",
  X(ch("", "one woman — two ___.", ["women", "womans", "womens"], "women", ["Это исключение.", "Окончание -s не нужно."], 2), "woman → **women**."),
  X(ch("", "My dog is ___ than your cat (лучше).", ["better", "gooder", "best"], "better", ["Сравниваем двоих.", "У good своя форма."], 3), "good → **better** → the best.")),
"en.gr.future_will": mk("fw",
  X(ch("", "I think it ___ be sunny tomorrow.", ["will", "was", "did"], "will", ["Tomorrow — будущее.", "Слово будущего."], 1), "Будущее: **will** + глагол."),
  X(sc("", "Как сказать «Я не пойду в школу завтра»?", ["I won't go to school tomorrow.", "I don't will go to school tomorrow.", "I willn't go to school tomorrow."], "I won't go to school tomorrow.", ["Отрицание от will — особое сокращение.", "Don't здесь не нужно."], 2), "will not = **won't**.")),
}


def main():
    d = json.loads(P.read_text(encoding="utf-8"))
    n = 0
    for u in d["units"]:
        for t in u["topics"]:
            for s in t.get("skills", []):
                have = {e["key"] for e in s["exercises"]}
                for e in NEW.get(s["key"], []):
                    if e["key"] not in have:
                        s["exercises"].append(e); n += 1
                for e in s["exercises"]:
                    fix_hint1(e)
                    if not e["payload"].get("explain"):
                        e["payload"]["explain"] = auto_explain(e)
    P.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("added", n)


main()
