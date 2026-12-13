"""Детский язык (D-901): английский (объяснения на русском)."""
K = {
"en.gr.have_got": dict(
 h="I have got a cat! А как сказать про друга?",
 s="==have got== — «у меня есть». Для **he / she / it** — ==has got==.",
 a="Have got — как инвентарь в игре: «что у меня в рюкзаке». Про одного другого человека — has got.",
 r="++I / you / we / they have got++ a dog.\n++He / she / it has got++ a dog.\nКоротко: **I've got**, **she's got**.\nНет: ==haven't got / hasn't got==. Вопрос: ==Have you got…?=="),
"en.gr.was_were": dict(
 h="Вчера ты был дома или в парке? По-английски это was или were!",
 s="==was== — для **I, he, she, it**. ==were== — для **you, we, they**.",
 a="am и is в прошлом превращаются в was, а are — в were. Одно «превращение» — и ты уже в прошлом.",
 r="++I was++ at home. ++She was++ happy.\n++We were++ at the park. ++They were++ tired.\nam / is → ==was==, are → ==were==.\nСлова-маячки: **yesterday, last week, ago**."),
"en.gr.was_were_neg_q": dict(
 h="Как спросить «Ты был в кино?» — просто поменяй слова местами!",
 s="Отрицание: ==wasn't / weren't==. Вопрос: **was / were — вперёд**.",
 a="В вопросе was и were «выпрыгивают вперёд»: You were → Were you…? Как будто встают в начало очереди.",
 r="Нет: ++I wasn't++ at school. ++They weren't++ at home.\nВопрос: ==Were you== at the cinema? ==Was she== happy?\nОтвет: ++Yes, I was. / No, I wasn't.++"),
"en.gr.past_regular": dict(
 h="Play → played. Одна приставка -ed — и действие уже в прошлом!",
 s="Правильные глаголы в прошлом: просто добавь ==-ed==.",
 a="-ed — как кнопка «перемотать назад». Нажал — и play стал played.",
 r="++play → played, watch → watched++.\nНа **-e**: только **-d**: ++like → liked++.\nСогласная + **y** → ==-ied==: ++study → studied++.\nКороткие: удвой букву: ++stop → stopped++."),
"en.gr.past_irregular": dict(
 h="Go → went?! У некоторых глаголов «секретная» форма прошлого.",
 s="==Неправильные== глаголы имеют **свою** форму прошлого (V2). Их **запоминаем**.",
 a="Неправильные глаголы — как персонажи со скином: в прошлом у них совсем другой облик. go надевает «скин» went.",
 r="++go → went, see → saw, have → had, eat → ate, swim → swam, buy → bought++.\nЗапоминай **парами**, вслух, по 5 в день.\n!!Не добавляй -ed!!: не goed."),
"en.gr.past_did": dict(
 h="I didn't went? Нет! Есть одна ловушка — сейчас покажу.",
 s="Нет и вопрос в прошлом: ==didn't / Did== + **обычная форма** глагола.",
 a="did — как «машина времени»: она уже переносит в прошлое, поэтому глагол после неё снова обычный.",
 r="Нет: ++I didn't go.++\nВопрос: ++Did you go?++ — ++Yes, I did. / No, I didn't.++\n!!После did — без -ed и без V2!!: не didn't went."),
"en.gr.past_wh": dict(
 h="Where did you go? What did you see? Задаём вопросы, как журналист!",
 s="Вопрос-слово ==Where / What / When / Who== + ==did== + кто + глагол.",
 a="Схема вопроса — как формула: Вопрос-слово + did + you + go? Подставляй разные слова — и вопрос готов.",
 r="==Wh + did + подлежащее + V?==\n++Where did you go?++ ++What did she buy?++\nwhere — где/куда, when — когда, what — что, who — кто, why — почему."),
"en.gr.object_pronouns": dict(
 h="I like he? Нет! Правильно — I like him.",
 s="После глагола или предлога: ==me, you, him, her, it, us, them==.",
 a="I, he, she — «главные» (делают действие). me, him, her — «получатели» (с ними что-то делают).",
 r="I → ==me==, he → ==him==, she → ==her==, we → ==us==, they → ==them==.\n++Help me!++ ++I like him.++ ++Look at them.++"),
"en.gr.adverbs_freq": dict(
 h="Как часто ты играешь в игры? always, often или never?",
 s="Слова частоты ставим **перед глаголом**: I ==often== play. Но **после** am/is/are.",
 a="Шкала: always 100% → usually → often → sometimes → rarely → never 0%. Как батарейка заряда.",
 r="++I always get up at 7.++\n++She never eats meat.++\nС to be — **после**: ++He is often late.++\n==always > usually > often > sometimes > rarely > never=="),
"en.gr.telling_time": dict(
 h="Который час? Говорим по-английски, как в Лондоне!",
 s="==o'clock== — ровно, ==half past== — половина, ==quarter past / to== — четверть после / до.",
 a="Циферблат делим пополам: правая половина — «past» (после), левая — «to» (до следующего часа).",
 r="7:00 — ++seven o'clock++.\n7:30 — ++half past seven++.\n7:15 — ++quarter past seven++.\n7:45 — ++quarter to eight++.\n7:10 — ++ten past seven++."),
"en.gr.countable_some_any": dict(
 h="Can you count milk? Нет! А apples — да. Вот в чём разница.",
 s="==some== — в утверждениях, ==any== — в вопросах и с not, ==no== — «нисколько».",
 a="Исчисляемое — можно посчитать по штукам (apples). Неисчисляемое — только «немного» (milk, water).",
 r="++There is some milk.++ ++There are some apples.++\nВопрос / нет: ++Is there any juice?++ ++There aren't any eggs.++\n==no== = not any: ++There is no bread.++"),
"en.gr.much_many": dict(
 h="Много яблок и много воды — по-английски это разные слова!",
 s="==many== — для **штучного** (apples), ==much== — для **нештучного** (water). ==a lot of== — для всего.",
 a="Можно сосчитать? — many. Нельзя? — much. Не уверен? — a lot of спасёт всегда.",
 r="++How many apples?++ ++How much water?++\n++a lot of friends / a lot of time++.\nmuch и many чаще в **вопросах и отрицаниях**."),
"en.gr.should": dict(
 h="Болит голова? Что тебе посоветовать? You should…",
 s="==should== — совет «тебе стоит», ==shouldn't== — «не стоит».",
 a="should — как добрый друг-советчик: «You should drink water». Не приказывает, а советует.",
 r="++You should go to bed early.++\n++You shouldn't eat a lot of sweets.++\nПосле should — **обычный глагол** без to."),
"en.gr.must": dict(
 h="Правила в городе: must и mustn't!",
 s="==must== — «обязательно надо», ==mustn't== — «**нельзя**».",
 a="must — как правило игры: нарушать нельзя. mustn't — красный знак «стоп».",
 r="++You must stop at the red light.++\n++You mustn't cross the road here.++\n!!mustn't — «нельзя», а не «не обязательно»!!"),
"en.gr.prepositions": dict(
 h="Как объяснить дорогу туристу? Нужны предлоги!",
 s="Места: ==next to, between, opposite, behind==. Направления: ==along, past, over, to==.",
 a="Представь навигатор: «go along the street, turn left, the shop is next to the bank».",
 r="++next to++ — рядом, ++between++ — между, ++opposite++ — напротив, ++behind++ — за, ++in front of++ — перед.\n++go along++ — вдоль, ++past++ — мимо, ++over++ — через (над)."),
"en.gr.articles": dict(
 h="a, the или ничего? Маленькие слова — большая разница!",
 s="==a/an== — «какой-то один», ==the== — «тот самый». Перед многими названиями мест артикля **нет**.",
 a="a — «какая-то кошка», the — «та самая кошка, о которой говорили». A cat → the cat.",
 r="++a cat, an apple++ (перед гласным звуком — an).\n==the== — уже знакомое: ++the cat++, ++the sun++.\nБез артикля: города, страны, континенты: ++London, Belarus, Europe++.\n**С the**: ++the UK, the USA++, реки и моря."),
"en.gr.because": dict(
 h="Почему ты любишь лето? Because…!",
 s="==because== — «потому что», ==and== — «и», ==but== — «но».",
 a="and — добавляет (+), but — поворачивает (↪), because — объясняет (?→!).",
 r="++I like summer because it's warm.++\n++I like cats and dogs.++\n++I like cats but I don't like mice.++"),
"en.gr.plurals_adj": dict(
 h="One mouse — two mouses? Нет: two mice!",
 s="Есть особые множественные: ==man → men, child → children, mouse → mice==. И особые степени: ==good → better → the best==.",
 a="Это «секретные формы» — как скрытые уровни в игре. Их надо просто знать.",
 r="++man → men, woman → women, child → children++.\n++tooth → teeth, foot → feet, mouse → mice, sheep → sheep++.\n==good → better → the best==, ==bad → worse → the worst==."),
"en.gr.future_will": dict(
 h="Что будет завтра? Будущее начинается с will!",
 s="Будущее: ==will== + глагол. Нет — ==won't==. Вопрос — ==Will you…?==",
 a="will — как кнопка «перемотать вперёд». I will go — я пойду.",
 r="++I will go = I'll go.++\n++She won't come.++ (won't = will not)\n++Will you help me? — Yes, I will.++\nСлова-маячки: **tomorrow, next week, soon**."),
"en.gr.time_prep": dict(
 h="Когда твой праздник? on, in или at — у каждого свой случай!",
 s="==on== — с днём и датой, ==in== — с месяцем и годом, ==at== — с праздником и временем.",
 a="Пирамида: in — большое (месяц, год), on — поменьше (день), at — точка (время, праздник).",
 r="==in== ++November, in 2026, in winter++.\n==on== ++Monday, on New Year's Day, on 1st January++.\n==at== ++Christmas, at Easter, at 7 o'clock++.\n!!on New Year's Day, но at New Year!!"),
}
