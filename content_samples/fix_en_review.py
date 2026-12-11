"""Ревью английских заданий: правки ответов/формулировок, живые пояснения, hint1."""
from __future__ import annotations
import json, re
from pathlib import Path

ROOT = Path(__file__).parent
GENERIC = "Прочитай предложение целиком. Подумай, какое правило здесь работает, и посмотри на слова-подсказки."

HINT1 = {
    "en.gr.have_got": "Посмотри, кто стоит в начале: I, you, we, they — или he, she, it.",
    "en.gr.was_were": "Это прошлое. Посмотри, один это человек (или I/it) или несколько, или you.",
    "en.gr.was_were_neg_q": "Подумай: это вопрос или отрицание? И нужен was или were?",
    "en.gr.past_regular": "Речь о прошлом. Вспомни, как у правильных глаголов появляется окончание.",
    "en.gr.past_irregular": "Это неправильный глагол: форму в прошлом нужно вспомнить, -ed не добавляй.",
    "en.gr.past_did": "Если в предложении уже есть did или didn't, подумай, в какой форме стоит основной глагол.",
    "en.gr.past_wh": "Сначала вопросительное слово, потом помощник прошлого, потом кто и что делал.",
    "en.gr.object_pronouns": "После глагола нужна форма «меня, его, её, нас, их», а не «я, он, она».",
    "en.gr.adverbs_freq": "Это слово про то, как часто что-то бывает. Вспомни его место в предложении.",
    "en.gr.telling_time": "Вспомни слова half, quarter, past и to — они помогают сказать время.",
    "en.gr.time_prep": "Подумай: это день, месяц, праздник или точное время? От этого зависит предлог.",
    "en.gr.countable_some_any": "Посмотри: это утверждение, вопрос или отрицание? И можно ли слово посчитать?",
    "en.gr.much_many": "Можно ли это слово посчитать по штукам?",
    "en.gr.should": "Это совет: стоит так делать или лучше не стоит?",
    "en.gr.must": "Это правило: нужно обязательно или как раз нельзя?",
    "en.gr.prepositions": "Представь картинку: где один предмет относительно другого?",
    "en.gr.articles": "Послушай первый звук слова и подумай: это что-то новое, уже знакомое или имя?",
    "en.gr.because": "Подумай: здесь причина, противопоставление или просто «и»?",
    "en.gr.plurals_adj": "Это особое слово: множественное число или сравнение может быть необычным.",
    "en.gr.future_will": "Если речь о будущем, нужен will или отрицание won't.",
}

# key -> new prompt (answer stays the same)
PROMPT_FIX = {
    "en.gr.ww.ex1": "I ___ at home (дома) last June (в прошлом июне).",
    "en.gr.ww.ex6": "My parents and I ___ abroad (за границей) last year (в прошлом году).",
    "en.gr.wwq.ex2": "We ___ abroad (за границей) last summer (прошлым летом).",
    "en.gr.wwq.ex8": "___ were you last summer? — I was at the seaside.",
    "en.gr.pr.ex2": "Yesterday she ___ the giraffe (жираф).",
    "en.gr.pr.ex3": "We ___ football every day last summer (прошлым летом).",
    "en.gr.pr.ex6": "Yesterday mum ___ a holiday dinner (праздничный ужин).",
    "en.gr.pr.ex7": "Yesterday the children ___ the Christmas tree (ёлку).",
    "en.gr.pi.ex2": "Yesterday Elfin ___ orange juice (апельсиновый сок).",
    "en.gr.pi.ex3": "Yesterday the friends ___ a lot of fun (веселье).",
    "en.gr.pi.ex4": "Yesterday we ___ a good film (фильм) at the cinema (кинотеатр).",
    "en.gr.pi.ex5": "Yesterday she ___ a present (подарок) from her mum.",
    "en.gr.pi.ex6": "Yesterday they ___ lunch (обед) at 2 o'clock.",
    "en.gr.pi.ex7": "Yesterday Mike ___ Elfin to the library (библиотека).",
    "en.gr.pi.ex8": "Last Christmas Santa ___ a big bag (мешок).",
    "en.gr.pd.ex1": "I ___ go to the country (в деревню) yesterday (вчера).",
    "en.gr.fu.ex1": "Tomorrow (завтра) I ___ see a shark (акула).",
    "en.gr.af.m1": "She is ___ late for school (никогда).",
    "en.gr.wq.m5": "Впиши сокращение: They ___ in the park (не были).",
}

EXPLAINS = {
# have_got
"en.gr.hg.ex1": "В начале стоит **I** (я). С I, you, we и they говорим ==have got==: ++I have got a brother++.",
"en.gr.hg.ex2": "В начале стоит **She** (она). С he, she и it говорим ==has got==: ++She has got a dog++.",
"en.gr.hg.ex3": "Это слова из тем «дни недели» и «дом»: **Monday** — понедельник, **Tuesday** — вторник, **kitchen** — кухня, **bedroom** — спальня.",
"en.gr.hg.ex4": "«Кошка» по-английски — **cat**. Короткое слово из трёх букв.",
"en.gr.hg.ex5": "«Яблоко» по-английски — **apple**. Пишется так: a-p-p-l-e.",
"en.gr.hg.ex7": "He (он) — как she и it. С ними говорим ==has got==: ++He has got a new bag++.",
"en.gr.hg.ex8": "They (они) — как I, you и we. С ними говорим ==have got==: ++They have got two bikes++.",
"en.gr.hg.ex9": "My mum — это she (она). С she говорим ==has got==: ++My mum has got a car++.",
"en.gr.hg.ex10": "She (она) сочетается с ==has got==, не с have got. Правильно: ++She has got a sister++.",
"en.gr.hg.ex11": "It (оно) — как he и she. С ним говорим ==has got==: ++It has got a long tail++.",
"en.gr.hg.ex12": "Tom — это he (он). С he говорим ==has got==: ++Tom has got a dog++.",
"en.gr.hg.ex13": "You and I — это we (мы). С we говорим ==have got==: ++You and I have got a plan++.",
"en.gr.hg.ex14": "Запомни пары: I, you, we, they — ==have got==. He, she, it — ==has got==.",
# was_were
"en.gr.ww.ex1": "I в прошлом — всегда ==was==: ++I was at home last June++. Were — для you, we и they.",
"en.gr.ww.ex2": "We (мы) — это несколько человек, в прошлом ==were==: ++We were in the mountains++.",
"en.gr.ww.ex3": "She (она) — один человек, в прошлом ==was==: ++She was at summer camp++.",
"en.gr.ww.ex4": "They (они) — несколько человек, в прошлом ==were==: ++They were in town in August++.",
"en.gr.ww.ex5": "It (оно, про погоду) в прошлом — ==was==: ++It was hot and sunny++.",
"en.gr.ww.ex6": "My parents and I — это we (мы). С we в прошлом ==were==: ++we were abroad++.",
"en.gr.ww.ex7": "Lots of books — книг много, поэтому ==there were==. С единственным числом было бы there was.",
"en.gr.ww.ex8": "Food (еда) — неисчисляемое, как одно целое, поэтому ==there was== lots of food.",
"en.gr.ww.ex9": "I в прошлом — ==was==, не were. Правильно: ++I was at the seaside++.",
"en.gr.ww.ex10": "He (он) — один человек, вчера — прошлое, поэтому **was**.",
"en.gr.ww.ex11": "С you в прошлом всегда **were**, даже если «ты» один: ++You were in the park++.",
"en.gr.ww.ex12": "Глагол be в прошлом меняется так: am/is → **was**, are → **were**.",
"en.gr.ww.ex13": "Прозвучало ++I was at the seaside++. I в прошлом — ==was==.",
"en.gr.ww.ex15": "The weather (погода) — как it, одно «оно». В прошлом — ==was==: ++The weather was wonderful++.",
# was_were_neg_q
"en.gr.wwq.ex1": "I в прошлом + отрицание: ==wasn't== (was not). ++I wasn't at the seaside++.",
"en.gr.wwq.ex2": "We в прошлом + отрицание: ==weren't== (were not). ++We weren't abroad last summer++.",
"en.gr.wwq.ex3": "She в прошлом + отрицание: ==wasn't==. ++She wasn't at summer camp++.",
"en.gr.wwq.ex4": "В вопросе глагол be идёт вперёд. С you всегда ==Were==: ++Were you in the country in June?++",
"en.gr.wwq.ex5": "В вопросе be идёт вперёд. С he — ==Was==: ++Was he at the circus yesterday?++",
"en.gr.wwq.ex6": "На вопрос с Were they…? короткий ответ тоже с were: ++Yes, they were++. Did здесь не подходит.",
"en.gr.wwq.ex7": "На вопрос с Was she…? короткий ответ: ++No, she wasn't++. С she берём was, не were.",
"en.gr.wwq.ex8": "Ответ — I was at the seaside, это место. Значит, вопрос начинается с ==Where== (где).",
"en.gr.wwq.ex9": "Устойчивый вопрос про погоду: ++What was the weather like?++ Так и спрашивают.",
"en.gr.wwq.ex10": "Ответ With my parents. Значит, в конце вопроса предлог ==with==: Who were you there with?",
"en.gr.wwq.ex11": "They (они) в прошлом + отрицание: **weren't**. wasn't — только для I/he/she/it.",
"en.gr.wwq.ex12": "It (про погоду) — как he/she, в вопросе ставим **Was**: ++Was it rainy in July?++",
"en.gr.wwq.ex13": "Вопрос о месте в прошлом: ==Where== + were + you: ++Where were you in summer?++",
"en.gr.wwq.ex14": "Вопросы с was/were начинаются с этих слов, а не с did. Сверь перевод с началом вопроса.",
"en.gr.wwq.ex15": "Прозвучало ++I wasn't at the seaside++. I + отрицание в прошлом — wasn't.",
# past_regular
"en.gr.pr.ex1": "Last Sunday — это прошлое. К правильному глаголу visit добавляем **-ed**: ++visited++.",
"en.gr.pr.ex2": "Yesterday — прошлое. like — правильный глагол, добавляем **-ed**: ++liked++.",
"en.gr.pr.ex3": "Last summer — прошлое. play — правильный, добавляем **-ed**: ++played++.",
"en.gr.pr.ex4": "Yesterday — прошлое. listen + **-ed** = ++listened++. Пишем -ed полностью.",
"en.gr.pr.ex5": "Yesterday — прошлое. walk + **-ed** = ++walked++.",
"en.gr.pr.ex6": "Yesterday — прошлое. cook + **-ed** = ++cooked++.",
"en.gr.pr.ex7": "Yesterday — прошлое. decorate + **-ed** = ++decorated++.",
"en.gr.pr.ex8": "У study на конце согласная + y. y меняем на i и добавляем -ed: !!studyed!! нельзя, нужно ++studied++.",
"en.gr.pr.ex9": "У короткого stop перед -ed согласная удваивается: ++stopped++. !!stoped!! — так не пишут.",
"en.gr.pr.ex10": "play — правильный глагол. В прошлом просто добавляем -ed: **played**.",
"en.gr.pr.ex11": "visit — правильный глагол. В прошлом: **visited**.",
"en.gr.pr.ex12": "У правильных глаголов в прошлом появляется **-ed**: visit→visited, like→liked, play→played, watch→watched.",
"en.gr.pr.ex13": "cook — правильный глагол, в прошлом **cooked**.",
"en.gr.pr.ex14": "Прозвучало ++I visited my granny++. visit в прошлом — visited.",
"en.gr.pr.ex15": "Yesterday — прошлое. watch + **-ed** = ++watched++.",
# past_irregular
"en.gr.pi.ex1": "go — неправильный глагол. В прошлом не goed, а ==went==: ++I went to the park last summer++.",
"en.gr.pi.ex2": "drink — неправильный. В прошлом ==drank==, не drinked: ++Elfin drank orange juice++.",
"en.gr.pi.ex3": "have fun в прошлом — ==had== fun. haved не существует.",
"en.gr.pi.ex4": "see — неправильный. В прошлом ==saw==: ++we saw a good film++. seed — это другое слово.",
"en.gr.pi.ex5": "get — неправильный. В прошлом ==got==, не getted: ++she got a present++.",
"en.gr.pi.ex6": "eat — неправильный. В прошлом ==ate==, не eated: ++they ate lunch++.",
"en.gr.pi.ex7": "take — неправильный. В прошлом ==took==, не taked: ++Mike took Elfin to the library++.",
"en.gr.pi.ex8": "have в прошлом — ==had==. Здесь last Christmas, поэтому не have и не has, а ++had++.",
"en.gr.pi.ex9": "Так говорить нельзя: формы **goed** не существует. go — неправильный глагол, в прошлом только ==went==.",
"en.gr.pi.ex10": "go в прошлом — **went**. Это нужно просто запомнить.",
"en.gr.pi.ex11": "see в прошлом — **saw**. Не seeed и не seed.",
"en.gr.pi.ex12": "Неправильные глаголы меняются целиком: go→**went**, have→**had**, drink→**drank**, see→**saw**.",
"en.gr.pi.ex14": "V2 глагола go — **went**. Собери эти четыре буквы.",
"en.gr.pi.ex15": "Прозвучало ++I went to the park++. go в прошлом — went.",
# past_did
"en.gr.pd.ex1": "Отрицание в прошлом: ==didn't== + глагол без изменений. ++I didn't go… yesterday++. don't — это настоящее.",
"en.gr.pd.ex2": "Отрицание в прошлом: ==didn't== + live (начальная форма). weren't live сказать нельзя.",
"en.gr.pd.ex3": "После didn't глагол стоит в начальной форме: didn't **wear**, не wore и не wears.",
"en.gr.pd.ex4": "После didn't — начальная форма: didn't **go**, не went.",
"en.gr.pd.ex5": "Вопрос в прошлом начинается с ==Did==: ++Did you go to the country?++ Was здесь не нужен — есть глагол go.",
"en.gr.pd.ex6": "Вопрос в прошлом: ==Did== + she + stay. Глагол stay не меняется.",
"en.gr.pd.ex7": "На вопрос с Did they…? короткий ответ: ++Yes, they did++. Повторять played не нужно.",
"en.gr.pd.ex8": "Отрицание в прошлом: ==didn't== + go. Правильно: ++I didn't go to the cinema++.",
"en.gr.pd.ex9": "Вопрос в прошлом: ==Did== + he + go: ++Did he go to the library?++",
"en.gr.pd.ex10": "Здесь есть глагол watch, поэтому отрицание — **didn't** watch. wasn't ставят с was, без смыслового глагола.",
"en.gr.pd.ex11": "Есть глагол like, значит вопрос с **Did**: ++Did you like the museum?++ Was — для was/were.",
"en.gr.pd.ex12": "Порядок в вопросе: ==Did== + you + go + … : ++Did you go to the country?++",
"en.gr.pd.ex13": "В прошлом вопросы и отрицания строят через **did/didn't**, а короткий ответ — Yes, I did / No, I didn't.",
"en.gr.pd.ex14": "Прозвучал вопрос ++Did you go to the country?++ Did стоит в начале, глагол go не меняется.",
"en.gr.pd.ex15": "После didn't — начальная форма **find**, не found: ++didn't find the pearl++.",
# past_wh
"en.gr.pw.ex1": "Спрашиваем «что делал?» — это ==What==: ++What did you do in the morning?++",
"en.gr.pw.ex2": "Ответ To the seaside — это место, поэтому ==Where==: ++Where did she go last summer?++",
"en.gr.pw.ex3": "Ответ Because it was cold — это причина, поэтому ==Why==.",
"en.gr.pw.ex4": "Ответ In the morning — это время, поэтому ==When==.",
"en.gr.pw.ex5": "После did глагол в начальной форме: What did he **do**…? Не did и не did did.",
"en.gr.pw.ex6": "После did — начальная форма **make**, не made: ++Where did they make a fire?++",
"en.gr.pw.ex7": "Верный порядок: Where + did + she + go. ++Where did she go?++",
"en.gr.pw.ex8": "Если спрашиваем про be (был/были), берём was/were, не did: ++Where were you?++",
"en.gr.pw.ex9": "Ответ In town — это место, поэтому вопросительное слово **Where**.",
"en.gr.pw.ex10": "Есть смысловой глагол do, поэтому помощник — **did**: ++What did you do yesterday?++",
"en.gr.pw.ex11": "Порядок: What + did + she + do + … : ++What did she do in the morning?++",
"en.gr.pw.ex12": "What — что, where — где/куда, when — когда, why — почему.",
"en.gr.pw.ex13": "Смотри на ответ: место → where, время → when, причина → why, действие → what.",
"en.gr.pw.ex14": "Прозвучало ++What did you do in the morning?++ What спрашивает о деле.",
"en.gr.pw.ex15": "Когда Who — подлежащее (кто сделал?), **did не нужен**: ++Who made a fire?++ не Who did make.",
# object pronouns
"en.gr.op.ex1": "Comedies — это they (они). После глагола they превращается в ==them==: ++I love them++.",
"en.gr.op.ex2": "Mike — это he. После like нужна форма ==him==: ++I like him++.",
"en.gr.op.ex3": "Liz — это she. После like нужна форма ==her==: ++I like her++.",
"en.gr.op.ex4": "We после предлога at становится ==us==: ++Look at us++.",
"en.gr.op.ex5": "«Мне» после to — это ==me==, не I: ++Give the book to me++.",
"en.gr.op.ex6": "Films — это they. После watch ставим ==them==: ++I never watch them++.",
"en.gr.op.ex7": "Bag — это it (один предмет). После find ставим ==it==: ++I can't find it++.",
"en.gr.op.ex8": "После love нужна объектная форма: ++I love them++. I love they — так не говорят.",
"en.gr.op.ex9": "После at нужна объектная форма: ++Look at us++. Look at we — так не говорят.",
"en.gr.op.ex10": "they после глагола становится **them**: ++I see them++.",
"en.gr.op.ex11": "he после глагола становится **him**: ++I know him++.",
"en.gr.op.ex12": "Запомни пары: I→**me**, he→**him**, she→**her**, they→**them**. Их ставят после глагола или предлога.",
"en.gr.op.ex14": "Прозвучало ++I love them++. them — это «их» после глагола.",
"en.gr.op.ex15": "Moldy and Rotty — это they. После asked ставим ==them==: ++asked them++.",
# adverbs
"en.gr.af.ex1": "«Каждый день» — это ==always== (всегда). Ставим его перед глаголом: ++I always watch the news++.",
"en.gr.af.ex2": "«Ни разу» — это ==never== (никогда): ++I never watch horror films++.",
"en.gr.af.ex3": "«Часто, но не всегда» — это ==often==: ++She often watches quiz shows++.",
"en.gr.af.ex4": "«Время от времени» — это ==sometimes==: ++We sometimes watch cartoons++.",
"en.gr.af.ex5": "«Очень редко» — это ==rarely==: ++He rarely watches comedies++.",
"en.gr.af.ex6": "Со смысловым глаголом наречие ставим **перед** ним: ++I always watch++ the news.",
"en.gr.af.ex7": "С глаголом be наречие ставим **после** is/am/are: ++She is always happy++.",
"en.gr.af.ex8": "По частоте: always (всегда) → often (часто) → sometimes (иногда) → rarely (редко) → never (никогда).",
"en.gr.af.ex9": "always — всегда, often — часто, sometimes — иногда, never — никогда.",
"en.gr.af.ex10": "«Никогда» — это **never**. Ставим перед глаголом: ++I never eat crisps at night++.",
"en.gr.af.ex11": "«Всегда» — это **always**. Ставим перед глаголом: ++They always wear a seat belt++.",
"en.gr.af.ex13": "often так и пишется, без -s и без -ly: ++I often watch…++",
"en.gr.af.ex14": "Прозвучало ++I never watch horror films++. never — «никогда», стоит перед watch.",
"en.gr.af.ex15": "Every day значит «каждый день», это ==always==: ++I always watch the news++.",
# telling time
"en.gr.tm.ex1": "Когда на часах ровно 5:00, говорим ++five o'clock++. o'clock — только для ровного часа.",
"en.gr.tm.ex2": "5:30 — это половина после пяти: ++half past five++.",
"en.gr.tm.ex3": "3:15 — четверть после трёх: ++quarter past three++.",
"en.gr.tm.ex4": "1:45 — без четверти два, то есть четверть **до** двух: ++quarter to two++.",
"en.gr.tm.ex5": "Точное время обозначаем предлогом ==at==: ++at 6 o'clock++.",
"en.gr.tm.ex6": "2:30 = половина после двух: ++It's half past two++.",
"en.gr.tm.ex7": "4:45 = без четверти пять: ++It's quarter to five++.",
"en.gr.tm.ex8": "7:15 = четверть после семи: ++It's quarter past seven++.",
"en.gr.tm.ex9": "5:30 — половина после пяти, поэтому слово **half**: ++half past five++.",
"en.gr.tm.ex10": "1:45 — четверть до двух, поэтому слово **to**: ++quarter to two++.",
"en.gr.tm.ex11": "o'clock — ровно, quarter past — четверть после, half past — половина, quarter to — без четверти (до).",
"en.gr.tm.ex12": "У точного времени (и у half past тоже) предлог ==at==: ++The bus leaves at half past five++.",
"en.gr.tm.ex13": "Прозвучало ++It's half past five++. Это 5:30, половина шестого.",
"en.gr.tm.ex14": "What time is it? — это вопрос ==Который час?== Не «какой день» и не «сколько стоит».",
"en.gr.tm.ex15": "quarter past ten — четверть после десяти, это **10:15**.",
# time_prep (only 2 auto)
"en.gr.tp.ex11": "Sunday — день недели, с днями говорим ==on==: ++on Sunday++.",
"en.gr.tp.ex12": "7 o'clock — точное время, с ним говорим ==at==: ++at 7 o'clock++.",
# countable some/any
"en.gr.ca.ex1": "Sandwich — один, исчисляемый, звук согласный, поэтому ==a== sandwich.",
"en.gr.ca.ex2": "Jam (варенье) посчитать по штукам нельзя, в утверждении берём ==some== jam.",
"en.gr.ca.ex3": "Sandwiches — несколько, в утверждении ==some== sandwiches. a сюда не подходит.",
"en.gr.ca.ex4": "Это вопрос, поэтому обычно ==any==: ++Is there any food…?++",
"en.gr.ca.ex5": "Это отрицание (aren't), поэтому ==any==: ++There aren't any apples++.",
"en.gr.ca.ex6": "A sweet — одна конфета, единственное число: ==There is== a sweet.",
"en.gr.ca.ex7": "Sweets — несколько, множественное число: ==There are== some sweets.",
"en.gr.ca.ex8": "Juice (сок) по штукам не считают — это неисчисляемое слово.",
"en.gr.ca.ex9": "Jam неисчисляемое, в утверждении: ++There is some jam++. are здесь не подходит.",
"en.gr.ca.ex10": "Это утверждение (we have), поэтому **some**: ++We have some bread++.",
"en.gr.ca.ex11": "Это вопрос (Have we got…?), поэтому **any**: ++Have we got any milk?++",
"en.gr.ca.ex13": "is + a — одна штука; are + some — несколько; в вопросе и отрицании часто any.",
"en.gr.ca.ex14": "Прозвучал вопрос ++Is there any food in the fridge?++ В вопросе — any.",
"en.gr.ca.ex15": "There's **no** sweet — «нет ни одной конфеты». no уже само делает отрицание.",
# much/many
"en.gr.mm.ex1": "Vegetables можно посчитать, и это совет в утверждении: удобно сказать ==a lot of== vegetables.",
"en.gr.mm.ex2": "Apples считаются по штукам, в вопросе How ==many== apples…?",
"en.gr.mm.ex3": "Juice по штукам не считают, в вопросе How ==much== juice…?",
"en.gr.mm.ex4": "Crisps (чипсы) считаются, поэтому ==many== crisps, не much.",
"en.gr.mm.ex5": "Ice cream обычно неисчисляемое, поэтому ==much== ice cream, не many.",
"en.gr.mm.ex6": "Fruit в учебнике часто неисчисляемое, в утверждении удобно ==a lot of== fruit.",
"en.gr.mm.ex7": "Apples считаются, поэтому вопрос ++How many apples…?++ не How much.",
"en.gr.mm.ex8": "Milk не считают по штукам, поэтому ++How much milk have we got?++",
"en.gr.mm.ex9": "Sandwiches можно посчитать, значит **many**.",
"en.gr.mm.ex10": "Water по штукам не считают, значит **much**.",
"en.gr.mm.ex12": "many — с тем, что считаем (apples, crisps); much — с тем, что не считаем (juice); a lot of можно в утверждении.",
"en.gr.mm.ex13": "Прозвучало ++How much juice…++ Juice неисчисляемый, поэтому much.",
"en.gr.mm.ex14": "Milk неисчисляемое, в утверждении «много» — ==a lot of== milk.",
"en.gr.mm.ex15": "Eggs считаются, и это отрицание: ==There aren't many eggs++. much сюда не подходит.",
# should
"en.gr.sh.ex1": "При болезни дают совет «стоит»: ==should==. ++You should stay in bed++.",
"en.gr.sh.ex2": "С температурой на работу идти не стоит: ==shouldn't==. Это совет «лучше не надо».",
"en.gr.sh.ex3": "После should глагол без to: should **go**, не should to go.",
"en.gr.sh.ex4": "should не меняется и не получает окончаний: He **should** eat…, не shoulds.",
"en.gr.sh.ex5": "Зубная боль — совет идти к врачу: to the ==doctor==, не в кино и не на ферму.",
"en.gr.sh.ex6": "При кашле разумный совет: ++drink warm tea and stay in bed++. Холодный сок и бег не помогут.",
"en.gr.sh.ex7": "После should сразу глагол: ++You should eat vegetables++. to и -ing не нужны.",
"en.gr.sh.ex8": "Много чипсов каждый день — вредно, поэтому совет **shouldn't** (не стоит).",
"en.gr.sh.ex9": "В темноте фликер нужен для безопасности, поэтому **should** (стоит носить).",
"en.gr.sh.ex10": "Совет подбираем к проблеме: что поможет именно в этом случае.",
"en.gr.sh.ex11": "Порядок совета: You + should + go + to the doctor.",
"en.gr.sh.ex12": "Прозвучало ++You should go to the doctor++. should — «стоит».",
"en.gr.sh.ex13": "Совет-вопрос начинается с ==Should==: ++Should I drink more water?++",
"en.gr.sh.ex14": "«Не следует» — это ==shouldn't==: ++You shouldn't watch TV all night++.",
"en.gr.sh.ex15": "Чтобы быть здоровым, стоит делать зарядку: ++do exercises every morning++.",
# must
"en.gr.mu.ex1": "Красный свет — это правило, не совет: ==must== stop. Стоит обязанность.",
"en.gr.mu.ex2": "Играть на дороге нельзя — это запрет: ==mustn't==.",
"en.gr.mu.ex3": "После must глагол без to: must **wear**, не must to wear.",
"en.gr.mu.ex4": "Фликер носят, когда темно: when it's ==dark==. Это правило безопасности.",
"en.gr.mu.ex5": "Водить машину можно с 18 лет, поэтому mustn’t drive if you’re under ==18==.",
"en.gr.mu.ex6": "После must сразу глагол: ++You must stop++. to и -ing не нужны.",
"en.gr.mu.ex7": "should — это совет «стоит». Правило «обязан / нельзя иначе» — это ==must==.",
"en.gr.mu.ex8": "На зелёный переходить можно и нужно по правилам, поэтому **must**.",
"en.gr.mu.ex9": "Если тебе нет 14, по дороге на велосипеде ездить нельзя: **mustn't**.",
"en.gr.mu.ex10": "must — «обязан», mustn't — «нельзя». Сверь с переводом правила.",
"en.gr.mu.ex12": "Прозвучало ++You must stop when the traffic lights are red++. Это правило, поэтому must.",
"en.gr.mu.ex13": "Когда переходишь дорогу, смотри сначала налево, потом ==right== (направо).",
"en.gr.mu.ex14": "Переходить можно, когда светофор ==green== (зелёный). На красный — нельзя.",
"en.gr.mu.ex15": "«Мы должны» — это ==must==: ++We must catch them++. should to так не говорят.",
# prepositions
"en.gr.prp.ex1": "Идти вдоль улицы, по улице — это ==along==: ++Go along Green Street++.",
"en.gr.prp.ex2": "Через мост, сверху — это ==over==: ++Go over the bridge++.",
"en.gr.prp.ex3": "Пройти мимо магазина — это ==past==: ++Go past the bookshop++.",
"en.gr.prp.ex4": "Рядом с почтой — ==next to==: ++The house is next to the post office++.",
"en.gr.prp.ex5": "Напротив парка — ==opposite==: ++The bank is opposite the park++.",
"en.gr.prp.ex6": "Позади церкви — ==behind==: ++The shop is behind the church++.",
"en.gr.prp.ex7": "Повернуть налево — ==turn left==: ++turn left at the traffic lights++.",
"en.gr.prp.ex8": "Идти прямо — ==straight ahead==.",
"en.gr.prp.ex9": "«Дома» по-английски ==at home==, не to home и не on home.",
"en.gr.prp.ex10": "Спросить дорогу можно так: ++How do I get to the nearest bank?++",
"en.gr.prp.ex11": "«Через мост» в этом уроке — предлог **over**. Слово across тоже бывает, но здесь учим over.",
"en.gr.prp.ex12": "«Направо» — одно слово **right**: ++Turn right++.",
"en.gr.prp.ex13": "Сверь английскую фразу с переводом: along, over, past, next to, opposite, behind, left, right.",
"en.gr.prp.ex14": "Прозвучало ++Go straight ahead, then turn left++. Сначала прямо, потом налево.",
"en.gr.prp.ex15": "Сначала движение вдоль улицы (along), потом поворот: ++Go along the street, then turn right++.",
# articles
"en.gr.ar.ex1": "Репортёра видят впервые, слово начинается на согласный звук, поэтому ==a== reporter.",
"en.gr.ar.ex2": "Это уже тот самый репортёр, о котором только что говорили, поэтому ==The== reporter.",
"en.gr.ar.ex3": "Apple начинается на гласный звук [æ], поэтому ==an== apple, не a apple.",
"en.gr.ar.ex4": "Перед названием города артикль не ставят: ++I live in Minsk++. Не in the Minsk.",
"en.gr.ar.ex5": "Названия большинства стран без артикля: ++Belarus++, не the Belarus.",
"en.gr.ar.ex6": "Континенты без артикля: ++Europe++, не the Europe.",
"en.gr.ar.ex7": "У устойчивых названий вроде UK артикль нужен: ==the UK==.",
"en.gr.ar.ex8": "С площадями (Square) обычно **нет артикля**: Pobeda Square, не the Pobeda Square.",
"en.gr.ar.ex9": "С городами артикль не нужен: ++I live in London++. the London и a London — так не говорят.",
"en.gr.ar.ex10": "Hour начинается на гласный звук [aʊ] (h не читается), поэтому **an** hour.",
"en.gr.ar.ex11": "Собаку уже назвали (a dog), второй раз это та самая: **The** dog was black.",
"en.gr.ar.ex13": "a/an — впервые и один из многих; the — уже знакомое или единственное; с городами часто без артикля.",
"en.gr.ar.ex14": "Прозвучало ++I live in Minsk++. Перед Minsk артикль не нужен.",
"en.gr.ar.ex15": "У USA артикль нужен, как у UK: ==the USA==.",
# because
"en.gr.bc.ex1": "Дальше идёт причина (город интересный), поэтому ==because== — «потому что».",
"en.gr.bc.ex2": "Почему не понравился город? Потому что шумно: ==because==.",
"en.gr.bc.ex3": "Почему развели костёр? Потому что было холодно: ==because==.",
"en.gr.bc.ex4": "Устал, **но** всё равно счастлив — это противопоставление, союз ==but==.",
"en.gr.bc.ex5": "Яблоки **и** бананы — просто перечисление, союз ==and==.",
"en.gr.bc.ex6": "Сначала главное предложение, потом because: ++They made a fire because it was cold++.",
"en.gr.bc.ex7": "Почему осталась дома? Потому что была больна — союз **because**.",
"en.gr.bc.ex8": "Люблю комедии, **но** ужасы не смотрю — противопоставление, союз **but**.",
"en.gr.bc.ex9": "because — потому что, but — но, and — и, or — или.",
"en.gr.bc.ex10": "Часть после because должна объяснять причину того, что сказано в начале.",
"en.gr.bc.ex11": "Прозвучало ++They made a fire because it was cold++. because вводит причину.",
"en.gr.bc.ex12": "На вопрос Why? отвечают с ==Because==: ++Because I like history++.",
"en.gr.bc.ex13": "Хотел играть, **но** болела голова — союз ==but==, не причина «потому что».",
"en.gr.bc.ex14": "Причину вводит союз ==because==. and — «и», but — «но».",
"en.gr.bc.ex15": "Сначала факт, потом причина: ++I stayed at home because I was ill++.",
# plurals / adj
"en.gr.pl.ex1": "child — исключение. Множественное число не childs, а ==children==.",
"en.gr.pl.ex2": "man — исключение: один man, два ==men==. Не mans.",
"en.gr.pl.ex3": "woman — исключение: один woman, две ==women==. Не womans.",
"en.gr.pl.ex4": "tooth — исключение: один tooth, два ==teeth==. Не tooths.",
"en.gr.pl.ex5": "foot — исключение: один foot, два ==feet==. Не foots.",
"en.gr.pl.ex6": "sheep в единственном и во множественном звучит одинаково: one sheep — two ==sheep==.",
"en.gr.pl.ex7": "mouse — исключение: один mouse, две ==mice==. Не mouses.",
"en.gr.pl.ex8": "goose — исключение: один goose, два ==geese==. Не gooses.",
"en.gr.pl.ex9": "У good своя сравнительная степень: ==better==, не gooder и не more good.",
"en.gr.pl.ex10": "«Самый хороший» от good — ==the best==, не the goodest и не better без the.",
"en.gr.pl.ex11": "У bad своя сравнительная степень: ==worse==, не badder. worst — это уже «самый».",
"en.gr.pl.ex12": "Это особые множественные: child→children, man→men, tooth→teeth, mouse→mice.",
"en.gr.pl.ex13": "Сверь слово с переводом и запомни особую форму.",
"en.gr.pl.ex14": "Множественное число child — **children**. Окончание -s здесь не подходит.",
"en.gr.pl.ex15": "Прозвучало ++It was the best thing I did++. Высшая степень от good — the best.",
# future will
"en.gr.fu.ex1": "Tomorrow — будущее. Будущее строим так: ==will== + глагол. ++I will see a shark++.",
"en.gr.fu.ex2": "Next summer — будущее, поэтому ==will== travel. wills не бывает.",
"en.gr.fu.ex3": "will + go — правильная пара: ++We will go by plane++. went — это прошлое, going одно не стоит.",
"en.gr.fu.ex4": "Отрицание в будущем: will not = ==won't==. ++I won't forget my passport++.",
"en.gr.fu.ex5": "Вопрос о будущем: ==Will== + you + travel: ++Will you travel tomorrow?++",
"en.gr.fu.ex6": "После will глагол в начальной форме: will **see**, не will sees и не will saw.",
"en.gr.fu.ex7": "После will сразу глагол без to и без -s: ++I will go to England++.",
"en.gr.fu.ex8": "На вопрос с Will they…? короткий ответ: ++Yes, they will++. do и went сюда не подходят.",
"en.gr.fu.ex9": "Tomorrow — будущее, утверждение, поэтому **will**: ++we will visit the museum++.",
"en.gr.fu.ex10": "«Не опоздаю, обещаю» — отрицание в будущем: **won't** (will not).",
"en.gr.fu.ex11": "will — «буду/будет», won't — «не буду», вопрос — Will you…?, короткий ответ — Yes, I will.",
"en.gr.fu.ex12": "В вопросе will выходит вперёд: ++Will you travel tomorrow?++",
"en.gr.fu.ex13": "Прозвучало ++I will see a shark++. will показывает будущее.",
"en.gr.fu.ex14": "next year — типичный указатель будущего времени, как tomorrow и next summer.",
"en.gr.fu.ex15": "«На самолёте» — предлог ==by==: ++go by plane++. Так же: by bus, by train.",
}

# tighter explains for some new items after review
NEW_EXPLAINS = {
    "en.gr.af.m1": "С глаголом be наречие стоит **после** is: ++She is never late++. never — «никогда».",
    "en.gr.ar.m4": "С названиями городов артикль не нужен: ++I live in Minsk++. !!the Minsk!! и !!a Minsk!! так не говорят.",
    "en.gr.tp.m5": "С праздником без слова Day говорим ==at Christmas==. !!on Christmas Day!! — если именно про день.",
    "en.gr.pr.m2": "У study на конце согласная + y. y меняем на **i** и добавляем -ed: ++studied++. !!studyed!! нельзя.",
    "en.gr.cs.m2": "По правилу 5 класса в вопросе обычно ==any==: ++Have you got any milk?++ some чаще в утверждении.",
    "en.gr.wq.m5": "They в прошлом + отрицание: **weren't** (were not). wasn't — для I/he/she/it.",
}


def walk(d):
    for u in (d["units"] if "units" in d else [d]):
        for t in u["topics"]:
            for s in t.get("skills", []):
                for e in s.get("exercises", []):
                    yield s, e


def set_hint1(e, skill_key):
    hs = e["payload"].get("hints") or []
    if not hs:
        return
    if hs[0]["text"] == GENERIC:
        text = HINT1.get(skill_key, hs[0]["text"])
        hs[0]["text"] = text


def main():
    stats = {"prompt": 0, "explain": 0, "hint1": 0, "other": 0}
    for fname in ("en_words.json", "en_program.json"):
        path = ROOT / fname
        d = json.loads(path.read_text(encoding="utf-8"))
        for s, e in walk(d):
            k, p = e["key"], e["payload"]
            if k in PROMPT_FIX:
                p["prompt"] = PROMPT_FIX[k]
                stats["prompt"] += 1
            if k == "en.gr.pd.m5":
                for o in p["options"]:
                    if o["text"] == "I didn't read-ed this book.":
                        o["text"] = "I didn't readed this book."
                        stats["other"] += 1
            if k == "en.gr.pr.m2":
                for h in p.get("hints", []):
                    h["text"] = h["text"].replace("на согласная + y", "на согласную + y")
                stats["other"] += 1
            if k == "en.gr.hg.m3":
                p["hints"][0]["text"] = "В вопросе слово «иметь» встаёт в самое начало, перед тем, кого спрашивают."
                stats["other"] += 1
            if k == "en.gr.pd.m3":
                p["hints"][0]["text"] = "Сначала поставь помощник прошлого времени, потом кто и что делал."
                stats["other"] += 1
            if k == "en.gr.ar.m4":
                e["type"] = "single_choice"
                p["prompt"] = "Как правильно сказать «Я живу в Минске»?"
                p["options"] = [
                    {"id": "a", "text": "I live in Minsk."},
                    {"id": "b", "text": "I live in the Minsk."},
                    {"id": "c", "text": "I live in a Minsk."},
                ]
                e["answer"] = {"correct": ["a"]}
                p["hints"] = [
                    {"level": 1, "text": "Это название города."},
                    {"level": 2, "text": "С городами артикль обычно не нужен."},
                ]
                stats["other"] += 1
            if k == "en.gr.prp.ex11":
                acc = set(e["answer"].get("accept") or [e["answer"]["value"]])
                acc.update(["over", "across"])
                e["answer"]["accept"] = sorted(acc)
                stats["other"] += 1
            if k in EXPLAINS:
                p["explain"] = EXPLAINS[k]
                stats["explain"] += 1
            if k in NEW_EXPLAINS:
                p["explain"] = NEW_EXPLAINS[k]
                stats["explain"] += 1
            before = (p.get("hints") or [{}])[0].get("text")
            set_hint1(e, s["key"])
            after = (p.get("hints") or [{}])[0].get("text")
            if before != after:
                stats["hint1"] += 1
        path.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(stats)
    # leftover auto explains?
    left = []
    harsh = []
    from apps.ai.safety import has_harsh, has_stopword  # may fail if not on path
    # check later in wrapper


if __name__ == "__main__":
    main()
