/* «Все уроки без интернета» (D-710): библиотека тем в IndexedDB, проверка ответов на устройстве,
   очередь попыток → POST /offline/sync/ при появлении сети (та же очередь, что у pwa.js). */
(function () {
  "use strict";
  const DB_NAME = "masya-offline";
  const DB_VER = 1;
  const LIB_KEY = "library";
  const PROG_KEY = "library-progress";
  const AUTO_NEXT_MS = 1000;
  // ---------- Персонажи: Мася (зубрик) и директор Феня — те же картинки и разметка, что на сайте ----------
  const IMG = "/static/img/";
  function mascotHtml(st, size, say) {
    return `<div class="mascot ${size || ""}"><img src="${IMG}mascot/zubrik-${st || "hello"}${size === "small" ? "-face" : ""}.svg" alt="Мася">${say ? `<div class="bubble">${esc(say)}</div>` : ""}</div>`;
  }
  function fenyaHtml(size, say) {
    const img = size === "full" ? `<img src="${IMG}fenya/fullbody-cut.svg" alt="Директор Феня" width="107" height="320">`
      : `<img src="${IMG}fenya/portrait-cut.svg" alt="Директор Феня" width="120" height="129">`;
    return `<div class="fenya ${size || ""}">${img}${say ? `<div class="bubble fenya-say"><span class="fenya-name">Директор Феня</span>${esc(say)}</div>` : ""}</div>`;
  }
  const PRAISE = ["Верно! Молодец!", "Отлично!", "Так держать!", "Ура, получилось!", "Здорово! Идём дальше.", "Точно! Ты справился."];
  const pick = (arr) => arr[Math.floor(Math.random() * arr.length)];

  // ---------- IndexedDB (та же база, что в pwa.js) ----------
  function idb() {
    return new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, DB_VER);
      req.onupgradeneeded = function () {
        const db = req.result;
        if (!db.objectStoreNames.contains("kv")) db.createObjectStore("kv");
        if (!db.objectStoreNames.contains("queue")) db.createObjectStore("queue", { keyPath: "client_uuid" });
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }
  function tx(store, mode, fn) {
    return idb().then((db) => new Promise((resolve, reject) => {
      const r = fn(db.transaction(store, mode).objectStore(store));
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
    }));
  }
  const kvGet = (k) => tx("kv", "readonly", (s) => s.get(k));
  const kvPut = (k, v) => tx("kv", "readwrite", (s) => s.put(v, k));
  const queuePut = (item) => tx("queue", "readwrite", (s) => s.put(item));
  const queueCount = () => tx("queue", "readonly", (s) => s.count());

  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    const b = new Uint8Array(16);
    crypto.getRandomValues(b);
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    const h = Array.from(b).map((x) => x.toString(16).padStart(2, "0")).join("");
    return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
  }

  // ---------- Текст: экранирование и цветовая разметка (как rich_text на сервере) ----------
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function rich(s) {
    return esc(s)
      .replace(/==(.+?)==/g, '<span class="hl-rule">$1</span>')
      .replace(/\+\+(.+?)\+\+/g, '<span class="hl-good">$1</span>')
      .replace(/!!(.+?)!!/g, '<span class="hl-warn">$1</span>')
      .replace(/\*\*(.+?)\*\*/g, '<strong class="hl-emph">$1</strong>')
      .replace(/\n/g, "<br>");
  }
  function plain(s) {
    return String(s == null ? "" : s).replace(/==|\+\+|!!|\*\*/g, "");
  }
  function el(html) {
    const t = document.createElement("template");
    t.innerHTML = html.trim();
    return t.content.firstElementChild;
  }
  function shuffle(a) {
    const r = a.slice();
    for (let i = r.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [r[i], r[j]] = [r[j], r[i]];
    }
    return r;
  }

  // ---------- Проверка ответов: порт apps/learning/checkers.py и ru_types.py ----------
  function normalizeText(s, keepYo) {
    let t = String(s == null ? "" : s).trim().toLowerCase();
    if (!keepYo) t = t.replace(/ё/g, "е");
    return t.replace(/,/g, ".").replace(/\s+/g, " ");
  }
  function num(v) {
    if (v == null) return null;
    const s = String(v).trim().replace(/,/g, ".").replace(/[\s\u00a0]/g, "");
    if (!/^[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?$/i.test(s)) return null;
    return parseFloat(s);
  }
  function parseFraction(raw) {
    const s = normalizeText(String(raw)).replace(/ /g, "");
    let m = s.match(/^(-?\d+)\/(-?\d+)$/);
    if (m) {
      const a = parseInt(m[1], 10), b = parseInt(m[2], 10);
      return b === 0 ? null : [a, b];
    }
    m = normalizeText(String(raw)).match(/^(-?\d+)[+ ](-?\d+)\/(-?\d+)$/);
    if (m) {
      const w = parseInt(m[1], 10), a = parseInt(m[2], 10), b = parseInt(m[3], 10);
      if (b === 0) return null;
      const sign = w < 0 ? -1 : 1;
      return [sign * (Math.abs(w) * b + a), b];
    }
    const n = num(s);
    return n != null && n === Math.trunc(n) ? [Math.trunc(n), 1] : null;
  }
  const R = (correct, partial, distractor) => ({ correct: !!correct, partial: partial == null ? (correct ? 1 : 0) : partial, distractor: distractor || "" });

  function checkChoice(p, a, g) {
    const ids = (a.correct || []).map(String);
    return R(ids.indexOf(String(g && g.id)) !== -1);
  }
  function checkNumber(p, a, g) {
    const e = num(a.value), got = num(g && g.value);
    if (e == null || got == null) return R(false);
    return R(Math.abs(e - got) <= Number(a.tolerance || 0) + 1e-9);
  }
  function checkFraction(p, a, g) {
    let raw = g && g.value;
    if (g && g.num != null && g.den != null) raw = `${g.num}/${g.den}`;
    const fb = (p && p.distractor_feedback) || {};
    const got = parseFraction(raw || ""), exp = parseFraction(a.value || "");
    if (!got || !exp) return R(false, 0, fb[normalizeText(raw || "")] || fb[String(raw || "")] || "");
    const ok = a.require_reduced ? (got[0] === exp[0] && got[1] === exp[1]) : got[0] * exp[1] === exp[0] * got[1];
    return ok ? R(true) : R(false, 0, fb[`${got[0]}/${got[1]}`] || "");
  }
  function checkText(p, a, g) {
    const accept = a.accept || [a.value || ""];
    const n = normalizeText(g && g.value, !!a.keep_yo);
    return R(accept.some((x) => normalizeText(x, !!a.keep_yo) === n));
  }
  function checkMatching(p, a, g) {
    const exp = a.pairs || {}, pairs = (g && g.pairs) || {};
    const keys = Object.keys(exp);
    if (!keys.length) return R(false);
    const good = keys.filter((k) => String(pairs[k]) === String(exp[k])).length;
    return R(good === keys.length, good / keys.length);
  }
  function checkOrder(p, a, g) {
    const exp = (a.order || []).map(String), got = ((g && g.order) || []).map(String);
    return R(JSON.stringify(exp) === JSON.stringify(got));
  }
  function checkCategorize(p, a, g) {
    const exp = a.buckets || {}, got = (g && g.buckets) || {};
    const items = {};
    Object.keys(exp).forEach((b) => (exp[b] || []).forEach((i) => { items[String(i)] = String(b); }));
    const keys = Object.keys(items);
    if (!keys.length) return R(false);
    let good = 0;
    keys.forEach((it) => {
      const gb = Object.keys(got).find((b) => (got[b] || []).map(String).indexOf(it) !== -1);
      if (gb === items[it]) good++;
    });
    return R(good === keys.length, good / keys.length);
  }
  function checkTiles(p, a, g) {
    return R(normalizeText(g && g.value) === normalizeText(a.value || p.word || ""));
  }
  function checkSteps(p, a, g) {
    const steps = a.steps || p.steps || [];
    const got = (g && g.steps) || [];
    if (!steps.length) return R(false);
    let good = 0;
    steps.forEach((st, i) => {
      const exp = st && typeof st === "object" ? st.answer : st;
      const gv = got[i];
      let ok;
      if (typeof exp === "number" || num(exp) != null) ok = num(gv) != null && Math.abs(num(gv) - num(exp)) < 1e-6;
      else ok = normalizeText(gv || "") === normalizeText(exp);
      if (ok) good++;
    });
    return R(good === steps.length, good / steps.length);
  }
  function checkPunctuation(p, a, g) {
    const got = new Set(((g && g.commas) || []).map(Number));
    const need = new Set((a.commas || []).map(Number));
    const same = got.size === need.size && [...got].every((x) => need.has(x));
    if (same) return R(true);
    const missing = [...need].some((x) => !got.has(x)), extra = [...got].some((x) => !need.has(x));
    let d = "";
    if (missing && !extra) d = "Почти! Запятых должно быть больше.";
    else if (extra && !missing) d = "Почти! Одна запятая лишняя.";
    return R(false, 0, d);
  }
  const MORPH = { p: "приставка", k: "корень", s: "суффикс", o: "окончание" };
  function checkMorphemes(p, a, g) {
    const need = a.labels || "", zero = !!a.zero;
    const got = (g && g.labels) || "", gz = !!(g && g.zero);
    if (got.length !== need.length || got.indexOf("-") !== -1) return R(false, 0, "Отметь каждую букву слова.");
    if (got === need && gz === zero) return R(true);
    const wrong = "pkso".split("").filter((m) => [...got].some((c, i) => (c === m) !== (need[i] === m))).map((m) => MORPH[m]);
    if (gz !== zero && wrong.indexOf("окончание") === -1) wrong.push("окончание");
    return R(false, 0, "Проверь: " + wrong.join(", ") + ".");
  }
  function dictTokens(text, fold) {
    let t = String(text || "").toLowerCase().replace(/–/g, "—").replace(/ - /g, " — ").replace(/[’ʼ]/g, "'");
    if (fold) t = t.replace(/ё/g, "е");
    return t.match(/[а-яёіўa-z0-9'-]+|[,:;!?—]/gi) || [];
  }
  function checkDictation(p, a, g) {
    const fold = !String((p && p.lang) || "").startsWith("be");
    const need = dictTokens(a.value, fold), got = dictTokens(g && g.value, fold);
    if (JSON.stringify(need) === JSON.stringify(got)) return R(true);
    const isWord = (t) => /^[а-яёіўa-z0-9]/i.test(t);
    const wn = need.filter(isWord), wg = got.filter(isWord);
    const bad = [];
    wn.forEach((w, i) => { if (i >= wg.length || wg[i] !== w) bad.push(i + 1); });
    if (!bad.length && wg.length === wn.length) return R(false, 0.9, "Слова написаны верно — проверь знаки препинания.");
    const tip = wg.length !== wn.length ? `Проверь, все ли слова записаны: их должно быть ${wn.length}.`
      : "Проверь " + (bad.length === 1 ? "слово № " : "слова № ") + bad.slice(0, 4).join(", ") + ".";
    return R(false, (wn.length - bad.length) / Math.max(wn.length, 1), tip);
  }
  const CHECKERS = {
    single_choice: checkChoice, fill_blank_choice: checkChoice, audio_text_choice: checkChoice, fill_letters: checkChoice,
    number_input: checkNumber, equation: checkNumber, fraction_input: checkFraction, text_input: checkText,
    matching: checkMatching, drag_order: checkOrder, categorize: checkCategorize, letter_tiles: checkTiles,
    step_by_step: checkSteps, punctuation: checkPunctuation, morphemes: checkMorphemes, dictation: checkDictation,
  };
  function check(type, payload, answer, given) {
    const fn = CHECKERS[type];
    return fn ? fn(payload || {}, answer || {}, given || {}) : R(false);
  }

  // ---------- Правильный ответ текстом (для «Почему так?») ----------
  function optText(p, id) {
    const o = (p.options || []).find((x) => String(x.id) === String(id));
    return o ? o.text : String(id);
  }
  function answerText(ex) {
    const p = ex.payload || {}, a = ex.answer || {};
    switch (ex.type) {
      case "single_choice": case "fill_blank_choice": case "audio_text_choice":
        return (a.correct || []).map((id) => optText(p, id)).join(" / ");
      case "fill_letters": {
        const parts = p.parts || ["", ""];
        let r = (a.correct || [""])[0];
        if (r === "0") r = "";
        return `${parts[0] || ""}${r}${parts[1] || ""}`;
      }
      case "number_input": case "equation": case "text_input": case "fraction_input": case "letter_tiles": case "dictation":
        return String(a.value != null ? a.value : (a.accept || [""])[0]);
      case "matching": {
        const L = {}, Rt = {};
        (p.left || []).forEach((x) => { L[x.id] = x.text; });
        (p.right || []).forEach((x) => { Rt[x.id] = x.text; });
        return Object.keys(a.pairs || {}).map((k) => `${L[k] || k} — ${Rt[a.pairs[k]] || a.pairs[k]}`).join("\n");
      }
      case "drag_order": {
        const T = {};
        (p.items || []).forEach((x) => { T[x.id] = x.text; });
        return (a.order || []).map((id) => T[id] || id).join(" ");
      }
      case "categorize": {
        const T = {}, B = {};
        (p.items || []).forEach((x) => { T[x.id] = x.text; });
        (p.buckets || []).forEach((x) => { B[x.id] = x.title; });
        return Object.keys(a.buckets || {}).map((b) => `${B[b] || b}: ${(a.buckets[b] || []).map((i) => T[i] || i).join(", ")}`).join("\n");
      }
      case "step_by_step":
        return (p.steps || []).map((s, i) => `${plain(s.ask || "Шаг " + (i + 1))} → ${((a.steps || [])[i] || {}).answer != null ? a.steps[i].answer : s.answer}`).join("\n");
      case "punctuation": {
        const c = new Set((a.commas || []).map(Number));
        return (p.words || []).map((w, i) => w + (c.has(i) ? "," : "")).join(" ");
      }
      case "morphemes": {
        const w = p.word || "", lb = a.labels || "";
        const segs = [];
        let cur = "", cl = null;
        for (let i = 0; i < w.length; i++) {
          if (lb[i] !== cl && cur) { segs.push([cl, cur]); cur = ""; }
          cl = lb[i]; cur += w[i];
        }
        if (cur) segs.push([cl, cur]);
        const names = segs.map(([m, t]) => `${MORPH[m] || m} ${t}`);
        if (a.zero) names.push("нулевое окончание");
        return segs.map((s) => s[1]).join("-") + (a.zero ? "-□" : "") + ` (${names.join(", ")})`;
      }
      default:
        return "";
    }
  }

  // ---------- Озвучка (работает без сети, если в телефоне есть голос) ----------
  function speak(text, lang, slow) {
    if (!("speechSynthesis" in window)) return false;
    try {
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(plain(text));
      u.lang = lang || "ru-RU";
      u.rate = slow ? 0.6 : 0.95;
      speechSynthesis.speak(u);
      return true;
    } catch (e) { return false; }
  }

  // ---------- Состояние ----------
  const state = { lib: null, progress: {}, skills: {}, order: [], known: new Set() };
  // ---------- Знакомые темы: «Знаю, пропустить» (без теста и без звёзд; см. known-topics/CONTRACT.md) ----------
  const KNOWN_KEY = "known-skills";
  const isKnown = (id) => state.known.has(Number(id));
  async function pendingKnown() {
    try { return (await tx("queue", "readonly", (st) => st.getAll())).some((it) => it && it.type === "known_topic"); } catch (e) { return false; }
  }
  // Набор с сервера принимаем, только если в телефоне нет неотправленных отметок (не затираем свои изменения)
  async function setKnownFromServer(ids) {
    if (!Array.isArray(ids) || await pendingKnown()) return;
    state.known = new Set(ids.map(Number));
    kvPut(KNOWN_KEY, [...state.known]).catch(() => {});
  }
  async function setKnown(ids, on) {
    const now = new Date().toISOString();
    for (const raw of ids) {
      const id = Number(raw);
      if (on) state.known.add(id); else state.known.delete(id);
      // один ключ на тему: повторное нажатие заменяет прежнюю отметку в очереди, порядок не важен
      try { await queuePut({ client_uuid: "known-" + id, type: "known_topic", skill_id: id, known: !!on, client_created_at: now }); } catch (e) { /* */ }
    }
    await kvPut(KNOWN_KEY, [...state.known]).catch(() => {});
    refreshStatus();
    if (window.MasyaAppShell && window.MasyaAppShell.syncSoon) window.MasyaAppShell.syncSoon();
    else if (window.MasyaPWA && navigator.onLine) window.MasyaPWA.flushQueue();
  }
  const $ = (id) => document.getElementById(id);

  function indexLibrary() {
    state.skills = {};
    state.order = [];
    if (!state.lib) return;
    state.lib.subjects.forEach((subj) => subj.units.forEach((u) => u.topics.forEach((t) => t.skills.forEach((sk) => {
      state.skills[sk.id] = { skill: sk, topic: t, unit: u, subject: subj };
      state.order.push(sk.id);
    }))));
  }
  function plural(n, one, few, many) {
    const m10 = n % 10, m100 = n % 100;
    if (m10 === 1 && m100 !== 11) return one;
    if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few;
    return many;
  }
  function fmtDate(iso) {
    try { return new Date(iso).toLocaleString("ru-RU", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }); } catch (e) { return iso; }
  }

  async function refreshStatus() {
    const st = $("lib-status"), btn = $("lib-download");
    if (!st) return;
    const host = $("lib");
    if (state.lib) {
      const c = state.lib.counts || {};
      st.textContent = `Скачано: ${c.exercises} ${plural(c.exercises, "задание", "задания", "заданий")}, ${c.skills} ${plural(c.skills, "тема", "темы", "тем")} · ${fmtDate(state.lib.saved_at || state.lib.generated_at)}`;
      const fresh = host && host.dataset.libVersion && host.dataset.libVersion === state.lib.version;
      btn.textContent = fresh ? "Обновить уроки" : "Скачать новые уроки";
      btn.classList.toggle("secondary", !!fresh);
    } else {
      st.textContent = navigator.onLine ? "Уроки ещё не скачаны. Нажми кнопку — и можно заниматься без интернета." : "Уроки ещё не скачаны. Подключись к интернету и нажми «Скачать все уроки».";
      btn.textContent = "Скачать все уроки";
    }
    btn.disabled = !navigator.onLine;
    try {
      const n = await queueCount();
      const q = $("lib-queue");
      q.hidden = !n;
      q.textContent = n ? `Ответов ждут отправки: ${n}. Отправятся сами, когда появится интернет.` : "";
    } catch (e) { /* */ }
  }

  function setBar(frac) {
    const bar = $("lib-bar");
    if (!bar) return;
    bar.hidden = frac == null;
    if (frac != null) bar.firstElementChild.style.width = Math.round(frac * 100) + "%";
  }

  async function download() {
    const btn = $("lib-download"), st = $("lib-status");
    if (!navigator.onLine) { st.textContent = "Нет интернета. Подключись и попробуй ещё раз."; return; }
    btn.disabled = true;
    st.textContent = "Скачиваю уроки…";
    setBar(0.05);
    try {
      const res = await fetch("/offline/library/data/", { credentials: "same-origin", cache: "no-store" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const lib = await res.json();
      setBar(0.5);
      lib.saved_at = new Date().toISOString();
      await kvPut(LIB_KEY, lib);
      state.lib = lib;
      if (lib.child && lib.child.known_topics) await setKnownFromServer(lib.child.known_topics.skill_ids);
      indexLibrary();
      st.textContent = "Сохраняю картинки и оформление…";
      const assets = lib.assets || [];
      let done = 0;
      // Через fetch: на сайте файл кладёт в кэш service worker, в приложении для Android — само приложение.
      await Promise.all(assets.map((u) => fetch(u, { credentials: "same-origin" }).catch(() => null).then(() => { done++; setBar(0.5 + 0.5 * done / assets.length); })));
      if (navigator.serviceWorker && navigator.serviceWorker.controller) {
        navigator.serviceWorker.controller.postMessage({ type: "cache-urls", urls: assets });
      }
      if (window.MasyaApp && window.MasyaApp.markDownloaded) {
        try { window.MasyaApp.markDownloaded(String((lib.counts || {}).exercises || 0)); } catch (e) { /* */ }
      }
      setBar(null);
      await refreshStatus();
      st.textContent = "Готово! " + st.textContent + ". Теперь можно заниматься без интернета.";
      route();
    } catch (e) {
      setBar(null);
      st.textContent = "Не получилось скачать. Проверь интернет и попробуй ещё раз.";
    } finally {
      btn.disabled = !navigator.onLine;
    }
  }

  // ---------- Экраны ----------
  function view(html) {
    const v = $("lib-view");
    v.innerHTML = html;
    return v;
  }
  function skillStats(sk) {
    const pr = state.progress[sk.id] || {};
    const solved = sk.exercises.filter((e) => pr[e.id] === 1).length;
    return { solved, total: sk.exercises.length };
  }

  function nextSkill() {
    for (const id of state.order) {
      const rec = state.skills[id];
      if (!rec || isKnown(id)) continue;
      const x = skillStats(rec.skill);
      if (x.total && x.solved < x.total) return rec;
    }
    return null;
  }
  function renderHome() {
    if (!state.lib) {
      view(`<section class="hero"><div class="hero-main"><span class="chip">Все уроки</span><p>Здесь появятся все темы: правило, пример и задания. Скачай их один раз — дальше интернет не нужен.</p></div>${mascotHtml("hello", "big", "Привет! Я Мася. Скачаем уроки — и можно заниматься где угодно.")}</section>`);
      return;
    }
    let allTotal = 0, allSolved = 0;
    const html = state.lib.subjects.map((s) => {
      let total = 0, solved = 0;
      s.units.forEach((u) => u.topics.forEach((t) => t.skills.forEach((sk) => { const x = skillStats(sk); total += x.total; solved += x.solved; })));
      allTotal += total; allSolved += solved;
      return `<a class="tile lib-subj" href="#/s/${esc(s.code)}"><span class="ico">${esc(s.icon || "📘")}</span><span>${esc(s.title)}<small class="muted">Решено ${solved} из ${total}</small></span></a>`;
    }).join("");
    const shell = window.MasyaAppShell;
    const name = shell && shell.childName ? shell.childName() : "";
    const h = new Date().getHours();
    const hello = h < 12 ? "Доброе утро" : (h < 18 ? "Добрый день" : "Добрый вечер");
    const nx = nextSkill();
    let btn = "", sub = "", fenya;
    if (nx) {
      const x = skillStats(nx.skill);
      const firstUnsolved = Math.max(0, nx.skill.exercises.findIndex((e) => (state.progress[nx.skill.id] || {})[e.id] !== 1));
      const pct = x.total ? Math.round(100 * x.solved / x.total) : 0;
      sub = `<div class="hero-topic">${esc(nx.subject.title)} · ${esc(nx.skill.title)}</div>
        <div class="bar" aria-hidden="true" style="margin-left:0"><span style="width:${pct}%"></span></div>
        <div class="muted" style="margin-bottom:16px">Решено ${x.solved} из ${x.total}</div>`;
      btn = `<a class="btn" href="#/k/${nx.skill.id}${x.solved ? "/" + firstUnsolved : ""}" data-continue>${x.solved ? "Продолжить" : "Начать"} ${"→"}</a>`;
      fenya = allSolved ? "Хорошо идёшь. Каждый день понемногу — и всё получится." : "Начнём с первой темы. Я слежу, чтобы было по силам.";
    } else {
      btn = `<a class="btn" href="#/s/${esc(state.lib.subjects[0].code)}">Свободная практика →</a>`;
      fenya = "Все темы пройдены. Можно повторить любую — это полезно.";
    }
    const say = `${hello}${name ? ", " + name : ""}! ${allSolved ? `Уже решено ${allSolved} ${plural(allSolved, "задание", "задания", "заданий")}.` : "Я Мася. Давай учиться вместе!"}`;
    view(`<section class="hero lib-hero">
        <div class="hero-main">
          <span class="chip">Занятие дня</span>
          ${sub}${btn}
          ${fenyaHtml("greet", fenya)}
        </div>
        ${mascotHtml(allSolved ? "party" : "hello", "big", say)}
      </section>
      <h2 class="section-title">Предметы</h2><section class="tiles lib-tiles">${html}
        ${shell ? `<a class="tile" href="#/me"><span class="ico">🏅</span><span>Мой кабинет<small class="muted">Звёзды, результаты, аватар</small></span></a>` : ""}
      </section>`);
  }


  const PER_PAGE = 12;
  // Компактный список: одна тема — одна строка, по 12 на страницу (как на сайте), заголовок раздела — тонкая строка
  function renderSubject(code, page) {
    const s = state.lib && state.lib.subjects.find((x) => x.code === code);
    if (!s) return renderHome();
    const rows = [];
    s.units.forEach((u) => u.topics.forEach((t) => t.skills.forEach((sk) => rows.push({ u, t, sk }))));
    const pages = Math.max(1, Math.ceil(rows.length / PER_PAGE));
    let pg = Number(page) || 0;
    if (pg === 0) {  // открываем страницу с первой нерешённой темой
      const firstOpen = rows.findIndex((r) => { const x = skillStats(r.sk); return !isKnown(r.sk.id) && (!x.total || x.solved < x.total); });
      pg = firstOpen > 0 ? Math.floor(firstOpen / PER_PAGE) + 1 : 1;
    }
    pg = Math.min(Math.max(1, pg), pages);
    const slice = rows.slice((pg - 1) * PER_PAGE, pg * PER_PAGE);
    let lastTopic = null;
    const items = slice.map((r) => {
      const x = skillStats(r.sk);
      const done = x.total && x.solved === x.total;
      const known = isKnown(r.sk.id);
      const head = r.t !== lastTopic ? `<li class="lib-row-topic">${esc(r.t.title)}</li>` : "";
      lastTopic = r.t;
      return `${head}<li><a class="lib-skill lib-row${done ? " done" : ""}${known ? " known" : ""}" href="#/k/${r.sk.id}"><span class="lib-row-t">${esc(r.sk.title)}</span>${known ? '<small class="lib-row-known">Знаю</small>' : `<small class="lib-row-n">${done ? "✓" : `${x.solved}/${x.total}`}</small>`}</a></li>`;
    }).join("");
    const nav = pages > 1 ? `<nav class="lib-pager">
        ${pg > 1 ? `<a class="btn secondary small" href="#/s/${esc(code)}/${pg - 1}">← Назад</a>` : "<span></span>"}
        <span class="muted">${pg} из ${pages}</span>
        ${pg < pages ? `<a class="btn secondary small" href="#/s/${esc(code)}/${pg + 1}">Дальше →</a>` : "<span></span>"}
      </nav>` : "";
    view(`<div class="lib-subj-head"><a href="#/" class="lib-back">←</a><h2 class="lib-subj-title">${esc(s.icon || "")} ${esc(s.title)}</h2></div>${mascotHtml("hint", "small", pg === 1 ? "Выбери тему: сначала правило и пример, потом задания." : `Страница ${pg} из ${pages}. Выбирай тему!`)}<ul class="lib-rows">${items}</ul>${nav}`);
  }

  // ---------- Учебник математики: картинки заданий и страниц ----------
  // В приложении картинки лежат внутри APK (/static/book/<имя>.webp), на сайте — по ссылке с входом ребёнка.
  function bookImgUrl(name) {
    return window.MasyaApp ? `/static/book/${encodeURIComponent(name)}.webp` : `/math/book/image/${encodeURIComponent(name)}/`;
  }
  function bookImgHtml(name, alt) {
    return name ? `<img class="book-page-image" src="${bookImgUrl(name)}" alt="${esc(alt || "Страница учебника")}" lang="be" loading="lazy">` : "";
  }
  function bookRef(tb) {
    if (!tb) return "";
    const parts = [tb.part ? `Часть ${tb.part}` : "", tb.paragraph ? `§ ${tb.paragraph}` : "", tb.page ? `с. ${tb.page}` : ""].filter(Boolean).join(" · ");
    return parts + (tb.number ? ` · № ${tb.number}` : "");
  }

  function renderSkill(id) {
    const rec = state.skills[id];
    if (!rec) return renderHome();
    const sk = rec.skill, we = sk.worked_example || {};
    const x = skillStats(sk);
    const steps = (we.steps || []).map((s) => `<li>${rich(s)}</li>`).join("");
    const deeper = we.deeper && we.deeper.rule ? `<details class="lib-deeper"><summary>Подробнее</summary><p>${rich(we.deeper.rule)}</p></details>` : "";
    const firstUnsolved = Math.max(0, sk.exercises.findIndex((e) => (state.progress[sk.id] || {})[e.id] !== 1));
    view(`
      <p><a href="#/s/${esc(rec.subject.code)}" class="lib-back">← ${esc(rec.subject.title)}</a></p>
      ${mascotHtml("think", "small", we.hook ? "Сначала разберёмся, а потом потренируемся!" : "Прочитай правило — и вперёд к заданиям!")}
      <article class="card lib-theory">
        <div class="muted">${esc(rec.unit.title)} · ${esc(rec.topic.title)}</div>
        <h2>${esc(sk.title)}</h2>
        ${we.textbook ? `<p class="muted">Урок по учебнику · ${esc(bookRef(we.textbook))}</p>${bookImgHtml(we.textbook.image, sk.title + ", страница учебника")}` : ""}
        ${we.hook ? `<p class="lib-hook">${rich(we.hook)}</p>` : ""}
        ${sk.rule_card ? `<div class="lib-rule">${rich(sk.rule_card)}</div>` : ""}
        ${steps ? `<h3>${esc(we.title || "Разберём пример")}</h3><ol class="lib-steps">${steps}</ol>` : ""}
        ${deeper}
      </article>
      <div class="actions lib-start">
        ${sk.exercises.length ? `<a class="btn" href="#/k/${sk.id}/${firstUnsolved}" data-start>${x.solved ? "Продолжить задания" : "Начать задания"} (${x.solved}/${x.total})</a>` : '<span class="muted">В этой теме пока только правило.</span>'}
      </div>
      <div class="card lib-know">${isKnown(sk.id)
        ? `<p class="lib-know-on">✓ Отмечено: знаю эту тему</p><button type="button" class="btn secondary small" data-know="0">Вернуть в обучение</button>`
        : `<p class="muted">Уже знаешь эту тему? Отметь — и она будет пропущена. Без теста и без звёзд, отметку можно снять.</p>
           <button type="button" class="btn secondary small" data-know="1">Знаю, пропустить</button>
           <button type="button" class="lib-know-until" data-know-until>Знаю все темы до этой</button>`}</div>`);
    const v = $("lib-view");
    const kb = v.querySelector("[data-know]");
    if (kb) kb.addEventListener("click", async () => {
      await setKnown([sk.id], kb.dataset.know === "1");
      if (kb.dataset.know === "1") location.hash = `#/s/${rec.subject.code}`; else renderSkill(id);
    });
    const ku = v.querySelector("[data-know-until]");
    if (ku) ku.addEventListener("click", async () => {
      const ids = [];
      const subj = state.lib.subjects.find((x) => x.code === rec.subject.code);
      outer: for (const u of subj.units) for (const t of u.topics) for (const k of t.skills) { ids.push(k.id); if (String(k.id) === String(sk.id)) break outer; }
      if (!confirm(`Отметить как знакомые ${ids.length} ${plural(ids.length, "тему", "темы", "тем")}?`)) return;
      await setKnown(ids, true);
      location.hash = `#/s/${rec.subject.code}`;
    });
  }

  // ---------- Отрисовка задания по типу ----------
  function renderInput(ex) {
    const p = ex.payload || {};
    const t = ex.type;
    if (t === "single_choice" || t === "fill_blank_choice" || t === "audio_text_choice") {
      const sayBtn = t === "audio_text_choice" ? `<p class="center"><button type="button" class="btn secondary small" data-say="${esc(p.audio_text || "")}" data-lang="en-GB">🔊 Послушать</button></p>` : "";
      return sayBtn + `<div class="options">${shuffle(p.options || []).map((o) => `<button type="button" class="opt" data-choice="${esc(o.id)}">${rich(o.text)}</button>`).join("")}</div>`;
    }
    if (t === "fill_letters") {
      const parts = p.parts || ["", ""];
      return `<p class="ru-word center">${esc(parts[0])}<span class="gap">_</span>${esc(parts[1] || "")}</p><div class="options ru-letters">${(p.options || []).map((o) => `<button type="button" class="opt" data-choice="${esc(o.id)}">${esc(o.text || "∅")}</button>`).join("")}</div>`;
    }
    if (t === "number_input" || t === "equation") {
      return '<div class="answerrow"><input class="bigin" name="value" inputmode="decimal" autocomplete="off" aria-label="Ответ"></div>';
    }
    if (t === "text_input") {
      return '<div class="answerrow"><input class="bigin" name="value" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="Ответ"></div>';
    }
    if (t === "dictation") {
      const lang = p.lang || "ru-RU";
      return `<p class="center"><button type="button" class="btn secondary small" data-say="${esc(p.say || "")}" data-lang="${esc(lang)}">🔊 Послушать</button> <button type="button" class="btn secondary small" data-say="${esc(p.say || "")}" data-lang="${esc(lang)}" data-slow="1">🐢 Медленно</button></p><div class="answerrow"><textarea class="bigin" name="value" rows="2" autocomplete="off" spellcheck="false" aria-label="Что услышал"></textarea></div>`;
    }
    if (t === "fraction_input") {
      return `${stripSvg(p.model)}<div class="answerrow lib-frac"><input class="bigin" name="num" inputmode="numeric" aria-label="Числитель"><span class="line"></span><input class="bigin" name="den" inputmode="numeric" aria-label="Знаменатель"></div>`;
    }
    if (t === "letter_tiles") {
      return `<p class="built center" data-built></p><div class="letters center">${(p.letters || []).map((l, i) => `<button type="button" class="opt lib-tile" data-tile="${i}">${esc(l)}</button>`).join("")}</div><p class="center"><button type="button" class="btn secondary small" data-tiles-reset>Стереть</button></p>`;
    }
    if (t === "matching") {
      return `<p class="muted">Нажми слева, потом справа — получится пара.</p><div class="match"><div class="col">${shuffle(p.left || []).map((o) => `<button type="button" class="opt" data-left="${esc(o.id)}">${rich(o.text)}</button>`).join("")}</div><div class="col">${shuffle(p.right || []).map((o) => `<button type="button" class="opt" data-right="${esc(o.id)}">${rich(o.text)}</button>`).join("")}</div></div>`;
    }
    if (t === "drag_order") {
      return `<p class="muted">Нажимай по порядку.</p><p class="built lib-order" data-built></p><div class="options">${shuffle(p.items || []).map((o) => `<button type="button" class="opt" data-item="${esc(o.id)}">${rich(o.text)}</button>`).join("")}</div><p class="center"><button type="button" class="btn secondary small" data-order-reset>Сначала</button></p>`;
    }
    if (t === "categorize") {
      const bs = p.buckets || [];
      return `<p class="muted">Для каждого выбери, куда оно относится.</p><div class="lib-cat">${shuffle(p.items || []).map((it) => `<div class="lib-cat-row" data-cat-item="${esc(it.id)}"><span class="lib-cat-text">${rich(it.text)}</span><span class="lib-cat-btns">${bs.map((b) => `<button type="button" class="opt small" data-bucket="${esc(b.id)}">${esc(b.title)}</button>`).join("")}</span></div>`).join("")}</div>`;
    }
    if (t === "step_by_step") {
      return `<ol class="steps-list">${(p.steps || []).map((s, i) => `<li><div>${rich(s.ask || "")}</div><input class="bigin" name="step${i}" autocomplete="off" aria-label="Шаг ${i + 1}"></li>`).join("")}</ol>`;
    }
    if (t === "punctuation") {
      const ws = p.words || [];
      return `<p class="ru-sentence">${ws.map((w, i) => `<span class="w">${esc(w)}</span>${i < ws.length - 1 ? `<button type="button" class="gapbtn" data-gap="${i}" aria-pressed="false" aria-label="Запятая после «${esc(w)}»">,</button>` : ""}`).join("")}</p>`;
    }
    if (t === "morphemes") {
      const w = p.word || "";
      return `<div class="morph"><div class="morph-tools" role="group" aria-label="Чем отмечаем">
        <button type="button" class="mtool m-p" data-tool="p"><span class="sym">⌐</span> приставка</button>
        <button type="button" class="mtool m-k sel" data-tool="k"><span class="sym">⌒</span> корень</button>
        <button type="button" class="mtool m-s" data-tool="s"><span class="sym">^</span> суффикс</button>
        <button type="button" class="mtool m-o" data-tool="o"><span class="sym">□</span> окончание</button></div>
        <p class="morph-word">${[...w].map((ch, i) => `<button type="button" class="mletter" data-i="${i}">${esc(ch)}</button>`).join("")}<button type="button" class="mzero" data-zero aria-pressed="false" aria-label="Нулевое окончание">□</button></p>
        <p class="muted center">Выбери морфему вверху и нажимай на её буквы.</p></div>`;
    }
    return '<p class="muted">Это задание можно сделать только на сайте.</p>';
  }

  function stripSvg(model) {
    if (!model || model.kind !== "strip") return "";
    const n = parseInt(model.n || 1, 10), shades = ["#2F6FDB", "#E8A317", "#7A4FD6"];
    const colors = [];
    (model.parts || []).forEach((cnt, pi) => { for (let i = 0; i < cnt; i++) colors.push(shades[pi % shades.length]); });
    const w = 560, h = 64, cw = w / n;
    let cells = "";
    for (let i = 0; i < n; i++) cells += `<rect x="${(i * cw + 2).toFixed(1)}" y="2" width="${(cw - 4).toFixed(1)}" height="${h - 4}" rx="8" fill="${colors[i] || "#FFFFFF"}" stroke="#2B2B33" stroke-width="2"/>`;
    return `<svg class="vmodel" viewBox="0 0 ${w} ${h}" role="img" aria-label="Полоска из ${n} равных частей">${cells}</svg>`;
  }

  // Состояние ответа внутри карточки задания
  function wireInput(box, ex, submit) {
    const t = ex.type;
    const st = { pairs: {}, left: null, order: [], tiles: [], buckets: {}, labels: [], zero: false, tool: "k", commas: new Set() };
    box.querySelectorAll("[data-say]").forEach((b) => b.addEventListener("click", () => {
      if (!speak(b.dataset.say, b.dataset.lang, !!b.dataset.slow)) b.textContent = "Озвучка недоступна";
    }));
    box.querySelectorAll("[data-choice]").forEach((b) => b.addEventListener("click", () => {
      box.querySelectorAll("[data-choice]").forEach((x) => x.classList.remove("sel"));
      b.classList.add("sel");
      submit({ id: b.dataset.choice });
    }));
    box.querySelectorAll("input,textarea").forEach((inp) => inp.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(collect()); }
    }));
    // letter_tiles
    const built = box.querySelector("[data-built]");
    box.querySelectorAll("[data-tile]").forEach((b) => b.addEventListener("click", () => {
      if (b.disabled) return;
      b.disabled = true;
      st.tiles.push(b.textContent);
      built.textContent = st.tiles.join("");
    }));
    const tr = box.querySelector("[data-tiles-reset]");
    if (tr) tr.addEventListener("click", () => { st.tiles = []; built.textContent = ""; box.querySelectorAll("[data-tile]").forEach((b) => { b.disabled = false; }); });
    // drag_order (нажатиями)
    box.querySelectorAll("[data-item]").forEach((b) => b.addEventListener("click", () => {
      if (b.disabled) return;
      b.disabled = true;
      st.order.push(b.dataset.item);
      built.innerHTML = st.order.map((id) => `<span class="chip">${rich(((ex.payload.items || []).find((x) => String(x.id) === id) || {}).text || id)}</span>`).join(" ");
    }));
    const orr = box.querySelector("[data-order-reset]");
    if (orr) orr.addEventListener("click", () => { st.order = []; built.innerHTML = ""; box.querySelectorAll("[data-item]").forEach((b) => { b.disabled = false; }); });
    // matching
    let pairNo = 0;
    box.querySelectorAll("[data-left]").forEach((b) => b.addEventListener("click", () => {
      box.querySelectorAll("[data-left]").forEach((x) => x.classList.remove("sel"));
      b.classList.add("sel");
      st.left = b.dataset.left;
    }));
    box.querySelectorAll("[data-right]").forEach((b) => b.addEventListener("click", () => {
      if (!st.left) return;
      const l = st.left;
      // снять прежние пары этих кнопок
      Object.keys(st.pairs).forEach((k) => { if (st.pairs[k] === b.dataset.right) delete st.pairs[k]; });
      st.pairs[l] = b.dataset.right;
      pairNo++;
      const lb = box.querySelector(`[data-left="${CSS.escape(l)}"]`);
      lb.classList.remove("sel");
      lb.dataset.pair = b.dataset.pair = String(pairNo);
      [lb, b].forEach((x) => { x.classList.add("paired"); x.setAttribute("data-pair-mark", String(pairNo)); });
      st.left = null;
    }));
    // categorize
    box.querySelectorAll("[data-cat-item]").forEach((row) => row.querySelectorAll("[data-bucket]").forEach((b) => b.addEventListener("click", () => {
      row.querySelectorAll("[data-bucket]").forEach((x) => x.classList.remove("sel"));
      b.classList.add("sel");
      st.buckets[row.dataset.catItem] = b.dataset.bucket;
    })));
    // punctuation
    box.querySelectorAll("[data-gap]").forEach((b) => b.addEventListener("click", () => {
      const i = Number(b.dataset.gap);
      if (st.commas.has(i)) st.commas.delete(i); else st.commas.add(i);
      b.setAttribute("aria-pressed", st.commas.has(i) ? "true" : "false");
      b.classList.toggle("on", st.commas.has(i));
    }));
    // morphemes
    if (t === "morphemes") st.labels = [...(ex.payload.word || "")].map(() => "-");
    box.querySelectorAll("[data-tool]").forEach((b) => b.addEventListener("click", () => {
      box.querySelectorAll("[data-tool]").forEach((x) => x.classList.remove("sel"));
      b.classList.add("sel");
      st.tool = b.dataset.tool;
    }));
    box.querySelectorAll(".mletter").forEach((b) => b.addEventListener("click", () => {
      const i = Number(b.dataset.i);
      st.labels[i] = st.labels[i] === st.tool ? "-" : st.tool;
      b.className = "mletter" + (st.labels[i] !== "-" ? " m-" + st.labels[i] : "");
    }));
    const mz = box.querySelector("[data-zero]");
    if (mz) mz.addEventListener("click", () => { st.zero = !st.zero; mz.setAttribute("aria-pressed", String(st.zero)); mz.classList.toggle("sel", st.zero); });

    function collect() {
      const val = (n) => { const i = box.querySelector(`[name="${n}"]`); return i ? i.value : ""; };
      switch (t) {
        case "number_input": case "equation": case "text_input": case "dictation": return { value: val("value") };
        case "fraction_input": return { num: val("num").trim(), den: val("den").trim(), value: `${val("num").trim()}/${val("den").trim()}` };
        case "letter_tiles": return { value: st.tiles.join("") };
        case "matching": return { pairs: Object.assign({}, st.pairs) };
        case "drag_order": return { order: st.order.slice() };
        case "categorize": {
          const out = {};
          Object.keys(st.buckets).forEach((it) => { (out[st.buckets[it]] = out[st.buckets[it]] || []).push(it); });
          return { buckets: out };
        }
        case "step_by_step": return { steps: (ex.payload.steps || []).map((_, i) => val("step" + i)) };
        case "punctuation": return { commas: [...st.commas].sort((a, b) => a - b) };
        case "morphemes": return { labels: st.labels.join(""), zero: st.zero };
        default: return {};
      }
    }
    return collect;
  }

  const CHOICE_TYPES = ["single_choice", "fill_blank_choice", "audio_text_choice", "fill_letters"];

  function renderExercise(skillId, idx) {
    const rec = state.skills[skillId];
    if (!rec) return renderHome();
    const sk = rec.skill, list = sk.exercises;
    if (idx >= list.length) return renderSkillDone(skillId);
    const ex = list[idx], p = ex.payload || {};
    const hints = (p.hints || []).slice().sort((a, b) => (a.level || 0) - (b.level || 0));
    const v = view(`
      <div class="lib-exhead">
        <a href="#/k/${sk.id}" class="lib-back">← ${esc(sk.title)}</a>
        <span class="muted" data-progress>Задание ${idx + 1} из ${list.length}</span>
      </div>
      <div class="progressdots lib-dots" aria-hidden="true"><span style="width:${Math.round(100 * idx / list.length)}%"></span></div>
      <div class="task card lib-task" data-ex-id="${ex.id}" data-type="${esc(ex.type)}">
        ${p.textbook ? `<p class="muted">${esc(bookRef(p.textbook))}</p>${bookImgHtml(p.textbook.image, p.prompt)}` : ""}
        ${ex.type === "notebook"
          ? '<p>Реши в тетради.</p>'
          : `<div class="condition-box"${p.textbook ? ' lang="be"' : ""}>${rich(p.prompt || "")}</div>`}
        <div class="lib-input"></div>
        <div class="lib-hints" aria-live="polite"></div>
        <div class="lib-feedback" aria-live="polite"></div>
        <div class="actions task-actions lib-actions-row">
          ${hints.length ? '<button type="button" class="btn secondary small" data-hint>💡 Подсказка</button>' : "<span></span>"}
          ${ex.type === "notebook"
            ? `${(p.solution_steps || []).length ? '<button type="button" class="btn secondary small" data-solution>Показать решение</button>' : ""}<button type="button" class="btn" data-notebook-next>Дальше →</button>`
            : CHOICE_TYPES.indexOf(ex.type) === -1 ? '<button type="button" class="btn" data-check>Проверить ✓</button>' : ""}
        </div>
      </div>`);
    const box = v.querySelector(".lib-input");
    box.innerHTML = ex.type === "notebook" ? "" : renderInput(ex);
    const fb = v.querySelector(".lib-feedback");
    const hintBox = v.querySelector(".lib-hints");
    let attempt = 0, hintsUsed = 0, finished = false;
    const started = Date.now();
    const next = () => { location.hash = `#/k/${sk.id}/${idx + 1}`; };

    const hb = v.querySelector("[data-hint]");
    if (hb) hb.addEventListener("click", () => {
      if (hintsUsed >= hints.length) return;
      const h = hints[hintsUsed++];
      hintBox.insertAdjacentHTML("beforeend", `<p class="lib-hint">💡 ${rich(h.text || "")} <small class="muted">${hintsUsed} из ${hints.length}</small></p>`);
      if (hintsUsed >= hints.length) { hb.disabled = true; }
    });

    async function submit(given) {
      if (finished) return;
      attempt++;
      const res = check(ex.type, p, ex.answer, given);
      try {
        await queuePut({
          client_uuid: uuid(),
          client_created_at: new Date().toISOString(),
          exercise_id: ex.id,
          answer: given,
          attempt_no: attempt,
          hints_used: hintsUsed,
          duration_ms: Date.now() - started,
          client_correct: res.correct,
          client_final: true,  // ошибка сразу итоговая, как на сайте
          context: "free",
          skill_id: sk.id,
        });
      } catch (e) { /* очередь недоступна — ответ всё равно засчитан на экране */ }
      if (window.MasyaAppShell) window.MasyaAppShell.onAnswer({ correct: res.correct, exercise_id: ex.id, skill_id: sk.id });
      const pr = state.progress[sk.id] = state.progress[sk.id] || {};
      if (res.correct) pr[ex.id] = 1; else if (pr[ex.id] !== 1) pr[ex.id] = 0;
      kvPut(PROG_KEY, state.progress).catch(() => {});
      refreshStatus();
      if (res.correct) {
        finished = true;
        v.querySelector(".lib-task").classList.add("is-correct");
        fb.innerHTML = `<div class="lib-ok lib-praise" role="status">${mascotHtml("party", "small", `${pick(PRAISE)} ${idx + 1 < list.length ? "Следующее задание…" : "Тема пройдена!"}`)}</div>`;
        setTimeout(() => { if (location.hash === `#/k/${sk.id}/${idx}`) next(); }, AUTO_NEXT_MS);
        if (window.MasyaPWA && navigator.onLine && !window.MasyaAppShell) window.MasyaPWA.flushQueue();
        return;
      }
      v.querySelector(".lib-task").classList.add("is-wrong");
      finished = true;  // ошибка сразу итоговая, как на сайте: без «Ещё раз»
      fb.innerHTML = `
        <div class="lib-bad" role="status">Не совсем так.${res.distractor ? " " + esc(res.distractor) : ""}</div>
        ${fenyaHtml("small", "Спокойно. Разберём по шагам — и ты увидишь, как это решается.")}
        <div class="actions lib-wrong-actions">
          <button type="button" class="btn secondary small" data-why>❓ Почему так?</button>
          <button type="button" class="btn" data-next>Дальше →</button>
        </div>
        <div class="lib-why" hidden></div>`;
      const checkBtn = v.querySelector("[data-check]");
      if (checkBtn) checkBtn.disabled = true;
      fb.querySelector("[data-next]").addEventListener("click", () => next());
      fb.querySelector("[data-why]").addEventListener("click", () => {
        const why = fb.querySelector(".lib-why");
        const steps = (p.solution_steps || []).filter((s) => s && s !== p.explain);
        const lastHint = hints.length ? hints[hints.length - 1].text : "";
        const expl = [p.explain, ...steps].filter(Boolean);
        if (!expl.length && lastHint) expl.push(lastHint);
        why.innerHTML = `${mascotHtml("hint", "small", "Смотри, как надо:")}<p><b>Правильный ответ:</b><br>${rich(answerText(ex))}</p>${expl.map((s) => `<p>${rich(s)}</p>`).join("")}${sk.rule_card ? `<details><summary>Правило</summary><p>${rich(sk.rule_card)}</p></details>` : ""}`;
        why.hidden = false;
      });
    }
    if (ex.type === "notebook") {
      // Задание из учебника, решается в тетради: без проверки ответа. «Дальше» — просто отметка, что задание просмотрено.
      const sb = v.querySelector("[data-solution]");
      if (sb) sb.addEventListener("click", () => {
        fb.innerHTML = `<div class="lib-why">${mascotHtml("hint", "small", "Смотри, как решать:")}${(p.solution_steps || []).map((t) => `<p>${rich(t)}</p>`).join("")}</div>`;
        sb.disabled = true;
      });
      v.querySelector("[data-notebook-next]").addEventListener("click", () => {
        const pr = state.progress[sk.id] = state.progress[sk.id] || {};
        pr[ex.id] = 1;
        kvPut(PROG_KEY, state.progress).catch(() => {});
        refreshStatus();
        next();
      });
      return;
    }
    const collect = wireInput(box, ex, submit);
    const cb = v.querySelector("[data-check]");
    if (cb) cb.addEventListener("click", () => submit(collect()));
    const first = box.querySelector("input,textarea");
    if (first && window.matchMedia && !window.matchMedia("(pointer:coarse)").matches) first.focus();
  }

  function renderSkillDone(skillId) {
    const rec = state.skills[skillId];
    const x = skillStats(rec.skill);
    const pos = state.order.indexOf(Number(skillId));
    const nextId = state.order[pos + 1];
    const nextRec = nextId && state.skills[nextId];
    view(`<div class="card lib-done center">
      ${mascotHtml("party", "big", "Тема пройдена! Ура!")}
      ${fenyaHtml("full", x.solved === x.total ? "Все задания решены верно. Отличная работа!" : "Хорошая работа. Ошибки можно исправить — пройди тему ещё раз.")}
      <p>Верно решено: <b>${x.solved} из ${x.total}</b></p>
      <div class="actions">
        ${x.solved < x.total ? `<a class="btn secondary" href="#/k/${rec.skill.id}/0">Пройти ещё раз</a>` : ""}
        ${nextRec ? `<a class="btn" href="#/k/${nextId}" data-next-skill>Следующая тема: ${esc(nextRec.skill.title)} →</a>` : `<a class="btn" href="#/s/${esc(rec.subject.code)}">К списку тем</a>`}
      </div></div>`);
  }

  function route() {
    const h = location.hash.replace(/^#\/?/, "");
    const parts = h.split("/").filter(Boolean);
    window.scrollTo(0, 0);
    // В теме и в задании шапку «Скачать» прячем: на телефоне задание сразу на первом экране
    const head = $("lib");
    if (head && !window.MasyaAppShell) head.hidden = parts[0] === "k";
    if (window.MasyaAppShell && window.MasyaAppShell.route && window.MasyaAppShell.route(parts)) return;
    if (parts[0] === "s" && parts[1]) return renderSubject(decodeURIComponent(parts[1]), parts[2]);
    if (parts[0] === "k" && parts[1] && parts[2] != null) return renderExercise(Number(parts[1]), Number(parts[2]));
    if (parts[0] === "k" && parts[1]) return renderSkill(Number(parts[1]));
    return renderHome();
  }

  async function init() {
    const host = $("lib");
    if (!host) return;
    const shell = window.MasyaAppShell;
    try {
      // Приложение для Android: уроки уже внутри APK (или обновлены с сервера) — ничего не скачиваем
      const lib = shell ? await shell.loadLibrary() : await kvGet(LIB_KEY);
      // Пакет другого ребёнка на этом устройстве не показываем
      if (lib && (shell || !host.dataset.childId || String(lib.child && lib.child.id) === host.dataset.childId)) state.lib = lib;
      state.progress = (await kvGet(PROG_KEY)) || {};
      const kn = await kvGet(KNOWN_KEY);
      if (Array.isArray(kn)) state.known = new Set(kn.map(Number));
      else if (state.lib && state.lib.child && state.lib.child.known_topics) await setKnownFromServer(state.lib.child.known_topics.skill_ids);
    } catch (e) { /* IndexedDB недоступна */ }
    indexLibrary();
    if (!shell) $("lib-download").addEventListener("click", download);
    window.addEventListener("hashchange", route);
    window.addEventListener("online", refreshStatus);
    window.addEventListener("offline", refreshStatus);
    await refreshStatus();
    route();
  }

  window.MasyaLibrary = { mascotHtml, fenyaHtml, setKnownFromServer, setKnown, isKnown, check, answerText, normalizeText, download, state, view, esc, rich, skillStats, plural, route, indexLibrary, kvGet, kvPut, idb };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
