/* «Учимся с Масей» v1.5 — автономная оболочка приложения.
   Уроки и задания лежат внутри APK (/data/library-<класс>.json), ответы проверяются в телефоне
   (static/js/offline-library.js) и всегда сохраняются в телефоне (IndexedDB). Сервер нужен только,
   когда внизу включён «Интернет»: тогда очередь ответов и аватар отправляются на сервер, а свежие
   уроки подтягиваются. Сеть ходит только через приложение (window.MasyaApp.api) — при выключенном
   «Интернете» сетевых запросов нет совсем. */
(function () {
  "use strict";
  const N = window.MasyaApp || null;
  const DB_NAME = "masya-offline";
  const SYNC_BATCH = 100;
  const $ = (id) => document.getElementById(id);

  // ---------- IndexedDB (та же база, что у offline-library.js) ----------
  let dbp = null;
  function idb() {
    if (dbp) return dbp;
    dbp = new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains("kv")) db.createObjectStore("kv");
        if (!db.objectStoreNames.contains("queue")) db.createObjectStore("queue", { keyPath: "client_uuid" });
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    return dbp;
  }
  function tx(store, mode, fn) {
    return idb().then((db) => new Promise((resolve, reject) => {
      const t = db.transaction(store, mode);
      const r = fn(t.objectStore(store));
      t.oncomplete = () => resolve(r && r.result);
      t.onerror = () => reject(t.error);
    }));
  }
  const kvGet = (k) => tx("kv", "readonly", (s) => s.get(k));
  const kvPut = (k, v) => tx("kv", "readwrite", (s) => s.put(v, k));
  const kvDel = (k) => tx("kv", "readwrite", (s) => s.delete(k));
  const queueAll = () => tx("queue", "readonly", (s) => s.getAll());
  const queueCount = () => tx("queue", "readonly", (s) => s.count());
  const queueDelete = (ids) => tx("queue", "readwrite", (s) => { ids.forEach((id) => s.delete(id)); return null; });

  // ---------- Мост к Android ----------
  const pending = {};
  let seq = 0;
  window.__masyaApiCb = function (id, status, text) {
    const p = pending[id];
    if (!p) return;
    delete pending[id];
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = null; }
    if (data && data.__file) {  // большой ответ приложение сохранило в файл — читаем локально
      fetch("/" + data.__file).then((r) => r.json()).then((d) => p({ status, data: d })).catch(() => p({ status: 0, data: null }));
      return;
    }
    p({ status, data });
  };
  function api(method, path, body) {
    return new Promise((resolve) => {
      if (!N || !netOn()) return resolve({ status: 0, data: null });
      const id = String(++seq);
      pending[id] = resolve;
      try { N.api(method, path, body == null ? "" : JSON.stringify(body), id); } catch (e) { delete pending[id]; resolve({ status: 0, data: null }); }
    });
  }
  const netOn = () => !!(N && N.netOn());
  const prefs = {
    get(k, d) { try { const v = localStorage.getItem("masya-app-" + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem("masya-app-" + k, JSON.stringify(v)); } catch (e) { /* */ } },
  };
  function profile() {
    try { return N && N.profile() ? JSON.parse(N.profile()) : null; } catch (e) { return null; }
  }

  // ---------- Шапка, кабинет-лайт ----------
  let me = profile();
  async function avatarSrc() {
    const local = await kvGet("avatar_photo").catch(() => null);
    if (local) return local;
    return `/static/img/avatars/${(me && me.avatar_code) || "fox"}.svg`;
  }
  async function paintHeader() {
    if (!me) return;
    $("app-top").hidden = false;
    $("app-name").textContent = me.name || "";
    $("app-ava").src = await avatarSrc();
    const local = (await kvGet("stats").catch(() => null)) || {};
    $("app-stars").textContent = String((me.stars || 0) + (local.unsynced_correct || 0));
    document.body.dataset.soundOn = prefs.get("sound", me.sound_on !== false) ? "1" : "0";
  }

  // ---------- Нижняя кнопка «Интернет» и статус синхронизации ----------
  let syncing = false;
  async function paintNet(msg) {
    const on = netOn();
    const b = $("net-toggle");
    b.classList.toggle("on", on);
    b.setAttribute("aria-pressed", on ? "true" : "false");
    $("net-label").textContent = on ? "Интернет: вкл" : "Интернет: выкл";
    const st = $("sync-status");
    const n = await queueCount().catch(() => 0);
    const avaWait = !!(await kvGet("avatar_pending").catch(() => null));
    const waiting = n + (avaWait ? 1 : 0);
    st.className = "sync-status";
    if (msg) { st.textContent = msg; return; }
    if (syncing) { st.textContent = "Отправляю…"; return; }
    if (!waiting) { st.textContent = on ? "Синхронизировано ✓" : "Всё сохранено в телефоне"; st.classList.add("ok"); return; }
    st.textContent = on ? `Ждёт отправки: ${waiting}` : `В телефоне, ждёт отправки: ${waiting}`;
    st.classList.add("wait");
  }
  function toggleNet() {
    if (!N) return;
    N.setNet(!netOn());
    paintNet();
    if (netOn()) { syncNow(); refreshProfile(); maybeUpdateLibrary(); checkUpdate(false); }
  }

  async function refreshProfile() {
    if (!netOn() || !me) return;
    const r = await api("GET", "/api/app/me/");
    if (r.status === 200 && r.data && r.data.child) setProfile(r.data.child);
    else if (r.status === 401) needRelogin();
  }
  function setProfile(child) {
    me = Object.assign({}, me || {}, child);
    if (N) N.saveProfile(JSON.stringify(me));
    if (child.photo_url && netOn()) fetchPhoto(child.photo_url);
    if (child.known_topics && window.MasyaLibrary && window.MasyaLibrary.setKnownFromServer) {
      window.MasyaLibrary.setKnownFromServer(child.known_topics.skill_ids || []);
    }
    paintHeader();
  }
  async function fetchPhoto(url) {
    if (await kvGet("avatar_pending").catch(() => null)) return;  // своё новое фото ещё не отправлено
    if (prefs.get("photo_url") === url && await kvGet("avatar_photo").catch(() => null)) return;
    const r = await api("GET", "/api/app/photo/?u=" + encodeURIComponent(url));
    if (r.status === 200 && r.data && r.data.data_url) {
      await kvPut("avatar_photo", r.data.data_url);
      prefs.set("photo_url", url);
      paintHeader();
    }
  }
  let relogin = false;
  function needRelogin() {
    // Токен отозван (родитель сменил PIN или вышли на сайте). Ответы и прогресс остаются в телефоне,
    // после входа тем же ребёнком они отправятся.
    relogin = true;
    if (N) N.logout();
    paintNet("Нужно войти заново — нажми сюда");
  }

  async function syncNow() {
    if (syncing || !netOn() || !me || relogin) return;
    syncing = true;
    paintNet();
    let sent = 0, failed = false;
    try {
      const pend = await kvGet("avatar_pending").catch(() => null);
      if (pend) {
        const r = await api("POST", "/api/app/avatar/", pend.photo ? { image_base64: pend.photo } : { avatar_code: pend.code });
        if (r.status === 200 && r.data && r.data.ok) { await kvDel("avatar_pending"); if (r.data.child) { prefs.set("photo_url", r.data.child.photo_url || ""); setProfile(r.data.child); } }
        else if (r.status === 400) await kvDel("avatar_pending");  // фото не подошло — не повторяем бесконечно
        else failed = true;
        if (r.status === 401) needRelogin();
      }
      let items = (await queueAll()).sort((a, b) => String(a.client_created_at).localeCompare(String(b.client_created_at)));
      while (items.length && netOn()) {
        const batch = items.slice(0, SYNC_BATCH);
        const r = await api("POST", "/api/app/sync/", { items: batch });
        if (r.status !== 200 || !r.data) { failed = true; if (r.status === 401) needRelogin(); break; }
        // Удаляем из очереди только принятые сервером (или уже бывшие там); битые записи тоже убираем,
        // чтобы одна плохая запись не держала очередь вечно. История ответов остаётся в телефоне.
        const done = [];
        (r.data.results || []).forEach((res, i) => {
          if (res.ok || res.error) done.push(batch[i].client_uuid);
        });
        await queueDelete(done);
        sent += done.length;
        if (r.data.child) setProfile(r.data.child);
        if (!done.length) { failed = true; break; }
        items = items.slice(SYNC_BATCH);
      }
      if (!failed) {
        const st = (await kvGet("stats").catch(() => null)) || {};
        st.unsynced_correct = 0;
        await kvPut("stats", st);
      }
    } catch (e) { failed = true; }
    syncing = false;
    await paintHeader();
    await paintNet(failed ? "Не получилось отправить — попробую позже" : (sent ? `Отправлено: ${sent} ✓` : null));
    if (sent && !failed) setTimeout(() => paintNet(), 2500);
  }
  let syncTimer = null;
  function syncSoon() {
    clearTimeout(syncTimer);
    syncTimer = setTimeout(syncNow, 1500);
  }

  // ---------- Уроки: из APK или обновлённые с сервера ----------
  async function loadLibrary() {
    const grade = (me && me.grade) || 5;
    const stored = await kvGet("library").catch(() => null);
    let index = null;
    try { index = await (await fetch("/data/index.json")).json(); } catch (e) { /* */ }
    const g = index && index.grades && index.grades.indexOf(grade) !== -1 ? grade : (index && index.grades && index.grades[0]) || grade;
    if (stored && stored.grade === g && index && stored.generated_at > index.generated_at) return stored;
    try {
      const lib = await (await fetch(`/data/library-${g}.json`)).json();
      if (stored) kvDel("library").catch(() => {});
      return lib;
    } catch (e) { return stored || null; }
  }
  async function maybeUpdateLibrary(force) {
    if (!netOn() || !me) return;
    const day = new Date().toDateString();
    if (!force && prefs.get("lib_checked") === day) return;
    const cur = window.MasyaLibrary && window.MasyaLibrary.state.lib;
    const r = await api("GET", "/api/app/library/?have=" + encodeURIComponent((cur && cur.version) || ""));
    if (r.status !== 200 || !r.data || !r.data.ok) return;
    prefs.set("lib_checked", day);
    if (r.data.same) return;
    if (!r.data.subjects || !r.data.subjects.length) return;
    r.data.saved_at = new Date().toISOString();
    await kvPut("library", r.data);
    const L = window.MasyaLibrary;
    L.state.lib = r.data;
    L.indexLibrary();
    L.route();
    paintNet("Уроки обновлены ✓");
    return "updated";
  }

  // ---------- Обновление приложения по сети ----------
  // Сервер: GET /api/app/version/ → {version_code, version_name, sha256, changelog, apk_path}.
  // Телефон: качает APK с нашего сервера, сверяет sha256 и открывает системный установщик.
  // Данные (вход, ответы, аватар) сохраняются: та же подпись, тот же пакет — Android обновляет «поверх».
  const myCode = () => (N && N.versionCode ? N.versionCode() : 0);
  async function checkUpdate(manual) {
    if (!N || !N.versionCode) return null;
    if (!netOn()) { if (manual) alert("Включи «Интернет» внизу экрана и нажми ещё раз."); return null; }
    const r = await api("GET", "/api/app/version/");
    if (r.status !== 200 || !r.data) { if (manual) alert("Сервер сейчас не отвечает. Попробуй позже."); return null; }
    const v = r.data;
    if (!v.version_code || v.version_code <= myCode()) {
      if (manual) {
        const lib = await maybeUpdateLibrary(true);
        showUpdate(null, lib === "updated" ? "Уроки обновлены! А приложение и так самое новое." : "У тебя самая новая версия. Уроки тоже свежие.");
      }
      return v;
    }
    if (!manual && prefs.get("upd_later") === `${v.version_code}|${new Date().toDateString()}`) return v;
    showUpdate(v);
    return v;
  }
  function showUpdate(v, note) {
    let box = $("app-upd");
    if (!box) { box = document.createElement("div"); box.id = "app-upd"; box.className = "app-upd"; document.body.appendChild(box); }
    box.hidden = false;
    if (!v) {
      box.innerHTML = `<div class="app-upd-card card">${MAS("party", "big", note)}<div class="actions"><button class="btn" data-upd-close>Хорошо</button></div></div>`;
      box.querySelector("[data-upd-close]").addEventListener("click", () => { box.hidden = true; });
      return;
    }
    const log = (v.changelog || []).map((x) => `<li>${esc(x)}</li>`).join("");
    const mb = v.size ? ` · ${(v.size / 1048576).toFixed(1)} МБ` : "";
    box.innerHTML = `<div class="app-upd-card card" role="dialog" aria-modal="true">
      ${MAS("party", "big", `Есть новая версия ${v.version_name}!`)}
      ${FEN("small", "Обновление бесплатное. Ответы, звёзды и вход сохранятся.")}
      ${log ? `<h3>Что нового</h3><ul class="app-upd-log">${log}</ul>` : ""}
      <p class="muted app-small">Сейчас у тебя версия ${esc(N.version())}${mb}</p>
      <div class="app-upd-progress" hidden><div class="bar"><span style="width:0%"></span></div><p class="muted app-small" data-upd-msg>Скачиваю…</p></div>
      <div class="app-upd-perm" hidden></div>
      <div class="actions"><button class="btn secondary" data-upd-later>Позже</button><button class="btn" data-upd-go>Обновить</button></div>
    </div>`;
    const go = box.querySelector("[data-upd-go]");
    box.querySelector("[data-upd-later]").addEventListener("click", () => { prefs.set("upd_later", `${v.version_code}|${new Date().toDateString()}`); box.hidden = true; });
    go.addEventListener("click", () => {
      if (go.dataset.ready) { install(); return; }
      if (!netOn()) { alert("Включи «Интернет» внизу экрана."); return; }
      if (!N.downloadUpdate(v.apk_path, v.sha256)) { alert("Не получилось начать загрузку."); return; }
      go.disabled = true;
      box.querySelector(".app-upd-progress").hidden = false;
    });
    function install() {
      const res = N.installUpdate();
      const perm = box.querySelector(".app-upd-perm");
      if (res === "need_permission") {
        perm.hidden = false;
        perm.innerHTML = `${MAS("hint", "small", "Нужно одно разрешение — это один раз.")}
          <ol class="app-upd-steps"><li>Сейчас откроются настройки телефона.</li><li>Включи переключатель <b>«Разрешить установку из этого источника»</b>.</li><li>Вернись сюда кнопкой «Назад» и нажми <b>«Установить»</b>.</li></ol>`;
      } else if (res === "started") {
        perm.hidden = false;
        perm.innerHTML = `<p class="muted">В окне Android нажми <b>«Обновить»</b> или «Установить». После обновления открой приложение снова.</p>`;
      } else {
        alert("Файл обновления не найден. Нажми «Обновить» ещё раз.");
        delete go.dataset.ready; go.textContent = "Обновить"; go.disabled = false;
      }
    }
    window.__masyaUpdCb = (state, info) => {
      const msg = box.querySelector("[data-upd-msg]");
      const bar = box.querySelector(".app-upd-progress .bar span");
      if (state === "progress") { if (Number(info) >= 0) bar.style.width = info + "%"; msg.textContent = `Скачиваю… ${Number(info) >= 0 ? info + "%" : ""}`; }
      else if (state === "ready") { bar.style.width = "100%"; msg.textContent = "Скачано и проверено ✓"; go.disabled = false; go.dataset.ready = "1"; go.textContent = "Установить"; install(); }
      else {
        go.disabled = false;
        msg.textContent = info === "sha256" ? "Файл повреждён при загрузке — попробуй ещё раз." : (info === "package" ? "Это не наше обновление — установка отменена." : "Не получилось скачать. Проверь интернет и попробуй ещё раз.");
      }
    };
  }
  document.addEventListener("visibilitychange", () => {  // вернулись из настроек «из этого источника»
    const go = document.querySelector("#app-upd:not([hidden]) [data-upd-go][data-ready]");
    if (!document.hidden && go && N && N.canInstall && N.canInstall()) go.textContent = "Установить";
  });

  async function onAnswer(res) {
    const st = (await kvGet("stats").catch(() => null)) || {};
    st.answers = (st.answers || 0) + 1;
    if (res.correct) { st.correct = (st.correct || 0) + 1; st.unsynced_correct = (st.unsynced_correct || 0) + 1; }
    const days = st.days || {};
    const d = new Date().toISOString().slice(0, 10);
    days[d] = (days[d] || 0) + 1;
    st.days = days;
    await kvPut("stats", st).catch(() => {});
    const hist = (await kvGet("history").catch(() => null)) || [];
    const rec = window.MasyaLibrary && window.MasyaLibrary.state.skills[res.skill_id];
    hist.unshift({ t: Date.now(), ok: !!res.correct, skill: rec ? rec.skill.title : "", subj: rec ? rec.subject.title : "" });
    await kvPut("history", hist.slice(0, 200)).catch(() => {});
    paintHeader();
    paintNet();
    if (netOn()) syncSoon();
  }

  // ---------- Экран входа (один раз, с интернетом) ----------
  // Мася и Феня — как на сайте (картинки лежат внутри приложения)
  const MAS = (st, size, say) => `<div class="mascot ${size || ""}"><img src="/static/img/mascot/zubrik-${st}${size === "small" ? "-face" : ""}.svg" alt="Мася">${say ? `<div class="bubble">${esc(say)}</div>` : ""}</div>`;
  const FEN = (size, say) => `<div class="fenya ${size || ""}"><img src="/static/img/fenya/${size === "full" ? "fullbody-cut" : "portrait-cut"}.svg" alt="Директор Феня">${say ? `<div class="bubble fenya-say"><span class="fenya-name">Директор Феня</span>${esc(say)}</div>` : ""}</div>`;
  function screen(html) {
    $("lib-view").hidden = true;
    const s = $("app-screen");
    s.hidden = false;
    s.innerHTML = html;
    return s;
  }
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // D-1200: ребёнок входит сам — логин (или почта/телефон) и пароль; родитель не нужен. Старый PIN подходит как пароль.
  const NET_MSG = (st) => st === 0 ? "Нет связи с сервером. Проверь, что телефон подключён к интернету, и попробуй ещё раз." : "Сервер сейчас не отвечает. Попробуй чуть позже.";
  function needNet() {
    if (netOn()) return false;
    screen(`${MAS("hello", "big", "Привет! Я Мася.")}<div class="card app-login"><h1>Нужен интернет 📶</h1>
      <p>Чтобы <b>войти</b> или <b>зарегистрироваться</b> на этом телефоне, нужен интернет — <b>только один раз</b>.</p>
      <p><b>Включи «Интернет» внизу экрана</b> (и Wi-Fi или мобильный интернет на телефоне). После входа можно заниматься и без интернета — уроки уже внутри приложения.</p>
      <button class="btn" type="button" data-net-on>Включить интернет</button></div>`)
      .querySelector("[data-net-on]").addEventListener("click", () => { if (N && !netOn()) N.setNet(true); paintNet(); showLogin(); });
    return true;
  }
  async function showLogin(err) {
    $("app-bottom").hidden = false;
    paintNet();
    if (needNet()) return;
    const s = screen(`${MAS(err ? "hint" : "hello", "big", err || "Привет! Я Мася. Войди в свой аккаунт — и продолжим учиться.")}<form class="card app-login app-parent" autocomplete="on">
      <h1>Вход</h1>
      <label>Логин, почта или телефон<input id="l-user" name="username" autocomplete="username" autocapitalize="none" spellcheck="false" maxlength="254" required></label>
      <label>Пароль<input id="l-pass" name="password" type="password" autocomplete="current-password" maxlength="128" required></label>
      <p class="muted app-small">Раньше входил(а) по PIN из 4 цифр? Напиши свой логин, а PIN — вместо пароля.</p>
      <p class="app-err" id="l-err"></p>
      <button class="btn" type="submit">Войти</button>
      <div class="app-alt">
        <button type="button" class="btn secondary" data-reg>Нет аккаунта? Зарегистрироваться</button>
        <button type="button" class="btn secondary" data-forgot>Забыл пароль</button>
      </div></form>
      ${FEN("small", "Аккаунт один — входи с любого телефона или с сайта, прогресс везде твой.")}`);
    s.querySelector("[data-reg]").addEventListener("click", showSignup);
    s.querySelector("[data-forgot]").addEventListener("click", showForgot);
    s.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = s.querySelector("button[type=submit]");
      const login = s.querySelector("#l-user").value.trim(), password = s.querySelector("#l-pass").value;
      if (!login || !password) { $("l-err").textContent = "Напиши логин и пароль."; return; }
      if (!netOn()) { needNet(); return; }
      btn.disabled = true; $("l-err").textContent = "Вхожу…";
      const r = await api("POST", "/api/app/login/", { login, password });
      btn.disabled = false;
      if (r.status === 200 && r.data && r.data.ok) { await afterLogin(r.data.child); return; }  // токен приложение забрало себе
      $("l-err").textContent = (r.data && r.data.error) || NET_MSG(r.status);
    });
  }
  function showSignup() {
    if (needNet()) return;
    let ava = "fox";
    const s = screen(`${MAS("party", "small", "Давай знакомиться! Почта не нужна.")}<form class="card app-login app-parent" autocomplete="on">
      <h1>Регистрация</h1>
      <label>Как тебя зовут (имя или прозвище)<input id="s-name" maxlength="20" placeholder="например, Яна" autocomplete="nickname" required></label>
      <label>Придумай логин<input id="s-user" maxlength="30" autocomplete="username" autocapitalize="none" spellcheck="false" placeholder="например, yana2014" required></label>
      <small class="muted app-small">Латинские буквы, цифры и . _ - , начинается с буквы. С ним ты входишь на любом телефоне и на сайте.</small>
      <label>Придумай пароль (от 4 символов)<input id="s-pass" type="password" maxlength="128" autocomplete="new-password" required></label>
      <label>Пароль ещё раз<input id="s-pass2" type="password" maxlength="128" autocomplete="new-password" required></label>
      <p class="app-small" style="margin:6px 0 2px"><b>Аватар</b> (можно потом поменять)</p>
      <div class="app-avas app-avas-small">${AVAS.map((c) => `<button type="button" data-ava="${c}" class="${c === ava ? "on" : ""}"><img src="/static/img/avatars/${c}.svg" alt="${c}"></button>`).join("")}</div>
      <p class="app-err" id="s-err"></p>
      <button class="btn" type="submit">Создать аккаунт</button>
      <p class="muted app-small">Почту или телефон можно привязать потом в кабинете — тогда по ним тоже можно входить.</p>
      <button type="button" class="app-link" data-back>← У меня уже есть аккаунт</button></form>`);
    s.querySelectorAll("[data-ava]").forEach((b) => b.addEventListener("click", () => {
      ava = b.dataset.ava; s.querySelectorAll("[data-ava]").forEach((x) => x.classList.toggle("on", x === b));
    }));
    s.querySelector("[data-back]").addEventListener("click", () => showLogin());
    s.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const name = s.querySelector("#s-name").value.trim(), login = s.querySelector("#s-user").value.trim().toLowerCase();
      const password = s.querySelector("#s-pass").value, password2 = s.querySelector("#s-pass2").value;
      if (!name) { $("s-err").textContent = "Напиши своё имя или прозвище."; return; }
      if (!/^[a-z][a-z0-9._-]{2,29}$/.test(login)) { $("s-err").textContent = "Логин: от 3 символов, латинские буквы, цифры и . _ - , начинается с буквы."; return; }
      if (password.length < 4) { $("s-err").textContent = "Пароль — минимум 4 символа."; return; }
      if (password !== password2) { $("s-err").textContent = "Пароли не совпадают."; return; }
      if (!netOn()) { needNet(); return; }
      const btn = s.querySelector("button[type=submit]"); btn.disabled = true; $("s-err").textContent = "Создаю аккаунт…";
      const r = await api("POST", "/api/app/signup/", { name, login, password, password2, avatar_code: ava });
      btn.disabled = false;
      if (r.status === 200 && r.data && r.data.ok) { await afterLogin(r.data.child); return; }
      $("s-err").textContent = (r.data && r.data.error) || NET_MSG(r.status);
    });
  }
  async function showForgot() {
    const s = screen(`${FEN("small", "Ничего страшного, бывает. Поможем.")}<div class="card app-login app-parent">
      <h1>Забыл пароль?</h1>
      <p id="f-msg">Письма и SMS мы пока отправлять не умеем, поэтому восстановить пароль автоматически нельзя. Попроси взрослого написать администратору сайта: он проверит, что аккаунт твой, и поможет задать новый пароль.</p>
      <p class="muted app-small">Попробуй войти по почте или телефону, если привязывал(а) их в кабинете. А если раньше был PIN из 4 цифр — он подходит вместо пароля.</p>
      <button type="button" class="btn" data-back>← Назад ко входу</button></div>`);
    s.querySelector("[data-back]").addEventListener("click", () => showLogin());
  }
  async function afterLogin(child) {
    const prev = prefs.get("child_id", null);
    if (prev != null && String(prev) !== String(child.id)) {
      // Другой ребёнок на этом телефоне: прогресс и история прежнего — не его. Неотправленное уже ушло при выходе.
      await Promise.all(["library-progress", "stats", "history", "avatar_photo", "avatar_pending", "known-skills"].map((k) => kvDel(k).catch(() => {})));
    }
    prefs.set("child_id", child.id);
    const pendKnown = (await queueAll().catch(() => [])).some((it) => it && it.type === "known_topic");
    if (child.known_topics && !pendKnown) await kvPut("known-skills", child.known_topics.skill_ids || []).catch(() => {});
    me = child;
    if (N) N.saveProfile(JSON.stringify(child));
    location.hash = "#/";
    location.reload();
  }

  // ---------- Кабинет в приложении: результаты, аватар, звук, выход ----------
  const AVAS = ["fox", "owl", "cat", "bear", "hare", "frog", "lion", "panda", "penguin", "unicorn", "dog", "stork"];
  async function renderMe() {
    const L = window.MasyaLibrary;
    const st = (await kvGet("stats").catch(() => null)) || {};
    const hist = (await kvGet("history").catch(() => null)) || [];
    const subj = (L.state.lib ? L.state.lib.subjects : []).map((s) => {
      let total = 0, solved = 0;
      s.units.forEach((u) => u.topics.forEach((t) => t.skills.forEach((sk) => { const x = L.skillStats(sk); total += x.total; solved += x.solved; })));
      return `<div class="app-subj-row"><span>${esc(s.icon || "")} ${esc(s.title)}</span><span>${solved} из ${total}</span></div>`;
    }).join("");
    const ava = await avatarSrc();
    const n = await queueCount().catch(() => 0);
    const soundOn = prefs.get("sound", !me || me.sound_on !== false);
    const pct = st.answers ? Math.round(100 * (st.correct || 0) / st.answers) : 0;
    const v = L.view(`
      ${MAS(st.correct ? "party" : "hello", "small", st.correct ? `Верных ответов: ${st.correct}. Так держать!` : "Это твой кабинет. Здесь видно, как ты растёшь.")}
      <section class="card"><div class="app-me-head"><img class="app-me-ava" src="${esc(ava)}" alt=""><div><h1>${esc(me.name)}</h1><a href="#/avatar" class="lib-back">Сменить аватар</a></div></div>
      <div class="app-stats">
        <div class="app-stat"><b>⭐ ${(me.stars || 0) + (st.unsynced_correct || 0)}</b>звёзд</div>
        <div class="app-stat"><b>${st.correct || 0}</b>верных ответов</div>
        <div class="app-stat"><b>${pct}%</b>точность</div>
        <div class="app-stat"><b>🔥 ${me.streak || 0}</b>дней подряд</div>
      </div></section>
      <h2>Мои предметы</h2><section class="card">${subj || '<p class="muted">Уроки загружаются…</p>'}</section>
      <h2>Последние ответы</h2><section class="card"><ul class="app-hist">${hist.slice(0, 10).map((h) => `<li><span>${h.ok ? "✅" : "❌"} ${esc(h.skill)}</span><small class="muted">${new Date(h.t).toLocaleDateString("ru-RU", { day: "numeric", month: "short" })}</small></li>`).join("") || '<li class="muted">Пока пусто — реши первое задание!</li>'}</ul></section>
      <h2>Вход и безопасность</h2><section class="card">
        <div class="app-row"><span>Логин: <b>${esc(me.login || "—")}</b><br><small class="muted">Почта: ${me.email ? `<b>${esc(me.email)}</b>` : "не привязана"} · Телефон: ${me.phone ? `<b>${esc(me.phone)}</b>` : "не привязан"}</small></span><a class="btn secondary small" href="#/account">Почта, телефон, пароль</a></div>
      </section>
      <h2>Настройки</h2><section class="card">
        <div class="app-row"><span>Звук кнопок: <b>${soundOn ? "включён" : "выключен"}</b></span><button class="btn secondary small" data-sound data-sound-toggle>${soundOn ? "Выключить" : "Включить"}</button></div>
        <div class="app-row"><span class="muted app-note">Версия приложения ${esc(N ? N.version() : "")}</span><button class="btn secondary small" data-upd-check>🔄 Проверить обновления</button></div>
        <div class="app-row"><span class="muted app-note">${n ? ` · не отправлено ответов: ${n}` : ""}</span><button class="btn secondary small" data-logout>Выйти</button></div>
      </section>`);
    v.querySelector("[data-sound]").addEventListener("click", () => { prefs.set("sound", !soundOn); try { localStorage.setItem("masya-sound", !soundOn ? "on" : "off"); } catch (e) { /* */ } paintHeader(); renderMe(); });
    v.querySelector("[data-logout]").addEventListener("click", logout);
    v.querySelector("[data-upd-check]").addEventListener("click", () => checkUpdate(true));
  }
  async function logout() {
    const n = await queueCount().catch(() => 0);
    if (n && !netOn()) { alert(`Есть неотправленные ответы: ${n}. Включи «Интернет», дождись «Синхронизировано ✓» и потом выходи.`); return; }
    if (n) { await syncNow(); if (await queueCount().catch(() => 0)) { alert("Не все ответы отправились. Попробуй ещё раз чуть позже."); return; } }
    if (!confirm("Выйти из аккаунта на этом телефоне? Чтобы войти снова, понадобятся логин, пароль и интернет.")) return;
    await api("POST", "/api/app/logout/", {});
    if (N) N.logout();
    location.hash = "#/";
    location.reload();
  }
  // Почта, телефон и пароль (D-1200): меняются только на сервере, поэтому нужен интернет.
  async function renderAccount(flash, errs) {
    const L = window.MasyaLibrary;
    errs = errs || {};
    const off = !netOn();
    const v = L.view(`<p><a href="#/me" class="lib-back">← Мой кабинет</a></p>
      ${MAS(flash ? "party" : "hello", "small", flash || "Привяжи почту или телефон — и входи по ним на сайте и в приложении вместо логина.")}
      <h1>Вход и безопасность</h1>
      ${off ? `<section class="card"><p class="app-err">Чтобы изменить почту, телефон или пароль, включи «Интернет» внизу экрана.</p></section>` : ""}
      <section class="card"><div class="app-row"><span>Логин: <b>${esc(me.login || "—")}</b></span><small class="muted">его поменять нельзя</small></div></section>
      <h2>Почта</h2><section class="card">
        ${me.email ? `<div class="app-row"><span>Привязана: <b>${esc(me.email)}</b></span><button class="btn secondary small" data-act="remove_email">Отвязать</button></div>` : ""}
        <form class="app-acc-form" data-field="email"><input type="email" name="value" maxlength="254" autocomplete="email" placeholder="${me.email ? "новая почта" : "name@mail.ru"}" required><button class="btn small">${me.email ? "Изменить" : "Привязать"}</button></form>
        <p class="app-err">${esc(errs.email || "")}</p></section>
      <h2>Телефон</h2><section class="card">
        ${me.phone ? `<div class="app-row"><span>Привязан: <b>${esc(me.phone)}</b></span><button class="btn secondary small" data-act="remove_phone">Отвязать</button></div>` : ""}
        <form class="app-acc-form" data-field="phone"><input type="tel" name="value" maxlength="25" autocomplete="tel" placeholder="+375 29 123-45-67" required><button class="btn small">${me.phone ? "Изменить" : "Привязать"}</button></form>
        <p class="app-err">${esc(errs.phone || "")}</p></section>
      <p class="muted app-small">Почта и телефон нужны только для входа. Писем и SMS мы не присылаем.</p>
      <h2>Сменить пароль</h2><form class="card app-login app-parent" data-pw>
        <label>Старый пароль (или прежний PIN)<input type="password" name="old" autocomplete="current-password" required></label>
        <label>Новый пароль (от 4 символов)<input type="password" name="new" autocomplete="new-password" required></label>
        <label>Новый пароль ещё раз<input type="password" name="new2" autocomplete="new-password" required></label>
        <p class="app-err">${esc(errs.password || "")}</p>
        <button class="btn">Сменить пароль</button></form>`);
    async function send(body, key) {
      if (!netOn()) { renderAccount("", { [key]: "Включи «Интернет» внизу экрана и попробуй ещё раз." }); return; }
      const r = await api("POST", "/api/app/account/", body);
      if (r.status === 200 && r.data && r.data.ok) { if (r.data.child) setProfile(r.data.child); renderAccount(r.data.message); return; }
      if (r.status === 401) { needRelogin(); renderAccount("", { [key]: "Нужно войти заново." }); return; }
      renderAccount("", { [key]: (r.data && r.data.error) || NET_MSG(r.status) });
    }
    v.querySelectorAll("[data-act]").forEach((b) => b.addEventListener("click", () => {
      const f = b.dataset.act.slice(7);
      if (confirm(f === "email" ? "Отвязать почту? Входить по ней будет нельзя." : "Отвязать телефон? Входить по нему будет нельзя.")) send({ action: b.dataset.act }, f);
    }));
    v.querySelectorAll(".app-acc-form").forEach((f) => f.addEventListener("submit", (e) => {
      e.preventDefault();
      const field = f.dataset.field, value = f.querySelector("input").value.trim();
      if (!value) return;
      send({ action: "set_" + field, value }, field);
    }));
    v.querySelector("[data-pw]").addEventListener("submit", (e) => {
      e.preventDefault();
      const f = e.target, o = f.querySelector("[name=old]").value, n1 = f.querySelector("[name=new]").value, n2 = f.querySelector("[name=new2]").value;
      if (n1.length < 4) { renderAccount("", { password: "Новый пароль — минимум 4 символа." }); return; }
      if (n1 !== n2) { renderAccount("", { password: "Новые пароли не совпадают." }); return; }
      send({ action: "password", old: o, new: n1, new2: n2 }, "password");
    });
  }
  async function renderAvatar() {
    const L = window.MasyaLibrary;
    const hasPhoto = !!(await kvGet("avatar_photo").catch(() => null));
    const v = L.view(`<p><a href="#/me" class="lib-back">← Мой кабинет</a></p>
      <section class="card"><h2 style="margin-top:0">Выбери зверька</h2><div class="app-avas">${AVAS.map((c) => `<button data-ava="${c}" class="${!hasPhoto && me.avatar_code === c ? "on" : ""}"><img src="/static/img/avatars/${c}.svg" alt="${c}"></button>`).join("")}</div></section>
      <section class="card"><h2 style="margin-top:0">Или своё фото</h2><p class="muted">Выбери фото из галереи телефона. Оно сохранится в телефоне, а при включённом интернете — и на сайте.</p>
        <input class="app-file" type="file" accept="image/*" data-photo><p class="app-err" id="ava-err"></p></section>`);
    v.querySelectorAll("[data-ava]").forEach((b) => b.addEventListener("click", async () => {
      me.avatar_code = b.dataset.ava;
      if (N) N.saveProfile(JSON.stringify(me));
      await kvDel("avatar_photo").catch(() => {});
      await kvPut("avatar_pending", { code: me.avatar_code, t: Date.now() });
      await paintHeader(); paintNet(); if (netOn()) syncSoon();
      location.hash = "#/me";
    }));
    v.querySelector("[data-photo]").addEventListener("change", async (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      $("ava-err").textContent = "Обрабатываю фото…";
      const url = await shrinkPhoto(f);
      if (!url) { $("ava-err").textContent = "Не получилось открыть это фото. Попробуй другое (JPG или PNG)."; return; }
      await kvPut("avatar_photo", url);
      await kvPut("avatar_pending", { photo: url, t: Date.now() });
      await paintHeader(); paintNet(); if (netOn()) syncSoon();
      location.hash = "#/me";
    });
  }
  // Фото с телефона (5–12 МБ, повёрнутое по EXIF) → квадрат 512×512 JPEG ~50 КБ
  function shrinkPhoto(file) {
    const SIDE = 512;
    const draw = (src, w, h) => {
      const c = document.createElement("canvas");
      c.width = SIDE; c.height = SIDE;
      const k = Math.max(SIDE / w, SIDE / h);
      const dw = w * k, dh = h * k;
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, SIDE, SIDE);
      ctx.drawImage(src, (SIDE - dw) / 2, (SIDE - dh) / 2, dw, dh);
      return c.toDataURL("image/jpeg", 0.85);
    };
    if (window.createImageBitmap) {
      return createImageBitmap(file, { imageOrientation: "from-image" }).then((b) => draw(b, b.width, b.height)).catch(() => viaImg());
    }
    return viaImg();
    function viaImg() {
      return new Promise((resolve) => {
        const u = URL.createObjectURL(file);
        const img = new Image();
        img.onload = () => { try { resolve(draw(img, img.naturalWidth, img.naturalHeight)); } catch (e) { resolve(null); } URL.revokeObjectURL(u); };
        img.onerror = () => { resolve(null); URL.revokeObjectURL(u); };
        img.src = u;
      });
    }
  }

  function route(parts) {
    if (!me || relogin && !$("app-screen").hidden) return true;  // пока экран входа — библиотеку не рисуем
    $("app-screen").hidden = true;
    $("lib-view").hidden = false;
    if (parts[0] === "me") { renderMe(); return true; }
    if (parts[0] === "avatar") { renderAvatar(); return true; }
    if (parts[0] === "account") { renderAccount(); return true; }
    return false;
  }

  window.MasyaAppShell = { childName: () => (me && me.name) || "", checkUpdate, loadLibrary, onAnswer, route, syncNow, syncSoon, api, netOn };

  function start() {
    $("net-toggle").addEventListener("click", toggleNet);
    $("sync-status").addEventListener("click", () => { if (relogin) showLogin(); });
    if (netOn()) setTimeout(() => checkUpdate(false), 1500);  // при запуске с включённым интернетом
    if (!me) { showLogin(); return; }
    $("lib").dataset.childId = String(me.id);
    $("app-bottom").hidden = false;
    paintHeader();
    paintNet();
    if (netOn()) { refreshProfile(); syncNow(); setTimeout(maybeUpdateLibrary, 3000); }
    setInterval(() => { if (netOn()) syncNow(); }, 60000);
    window.addEventListener("masya-net", () => { paintNet(); if (netOn()) syncNow(); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
