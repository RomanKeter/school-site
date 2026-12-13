/* Пружинка и мягкий «поп» при нажатии кнопок. Работает и после подстановки HTMX. */
(function () {
  "use strict";
  if (window.__masyaPopInit) return;
  window.__masyaPopInit = true;

  var STORAGE_KEY = "masya-sound";
  var SELECTOR = [
    "button",
    "a.btn",
    "a.iconbtn",
    "a.tile",
    "[role=button]",
    ".btn",
    ".iconbtn",
    ".opt",
    "[data-key]",
    "[data-choice]",
    ".btn-erase"
  ].join(",");
  var TOGGLE_SEL = [
    "[data-sound-toggle]",
    "#sound-toggle",
    ".sound-toggle",
    "header [data-sfx]",
    "header .sound-btn"
  ].join(",");

  var audioCtx = null;
  var lastSoundAt = 0;
  var lastPointerId = null;

  function prefersReducedMotion() {
    var ds = (document.body && document.body.dataset.reduceMotion)
      || (document.documentElement && document.documentElement.dataset.reduceMotion);
    if (ds === "1" || ds === "true" || ds === "on") return true;
    if (document.body && (document.body.classList.contains("reduce-motion") || document.body.classList.contains("reduced-motion"))) {
      return true;
    }
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function findSoundToggle() {
    return document.querySelector(TOGGLE_SEL);
  }

  function isSoundOn() {
    if (document.documentElement.classList.contains("sound-off") || (document.body && document.body.classList.contains("sound-off"))) {
      return false;
    }
    var ds = (document.body && document.body.dataset.soundOn)
      || (document.documentElement && document.documentElement.dataset.soundOn);
    if (ds === "0" || ds === "false" || ds === "off") return false;

    var toggle = findSoundToggle();
    if (toggle) {
      if (toggle.matches("input[type=checkbox], input[type=radio]")) return !!toggle.checked;
      if (toggle.classList.contains("off") || toggle.classList.contains("muted") || toggle.classList.contains("is-off")) {
        return false;
      }
      var pressed = toggle.getAttribute("aria-pressed");
      var label = (toggle.getAttribute("aria-label") || "").toLowerCase();
      if (/выключ|без звука|звук выкл|\bmute\b|\bsound off\b/.test(label) && pressed === "true") {
        return false;
      }
      if (pressed === "true") return true;
      if (pressed === "false") return false;
      var val = (toggle.getAttribute("data-sound") || toggle.getAttribute("data-sound-toggle") || "").toLowerCase();
      if (val === "off" || val === "0" || val === "false") return false;
      if (val === "on" || val === "1" || val === "true") return true;
    }

    try {
      var stored = localStorage.getItem(STORAGE_KEY);
      if (stored === "off" || stored === "0" || stored === "false") return false;
      if (stored === "on" || stored === "1" || stored === "true") return true;
    } catch (e) { /* private mode */ }

    return true;
  }

  function getCtx() {
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    if (!audioCtx) audioCtx = new AC();
    return audioCtx;
  }

  function playPop() {
    if (!isSoundOn()) return;
    var nowMs = Date.now();
    if (nowMs - lastSoundAt < 30) return;
    lastSoundAt = nowMs;

    var ctx = getCtx();
    if (!ctx) return;
    if (ctx.state === "suspended") {
      try { ctx.resume(); } catch (e) { /* */ }
    }

    var t = ctx.currentTime;
    var pitch = 0.92 + Math.random() * 0.16;
    var osc = ctx.createOscillator();
    var osc2 = ctx.createOscillator();
    var gain = ctx.createGain();
    var filter = ctx.createBiquadFilter();

    osc.type = "sine";
    osc.frequency.setValueAtTime(920 * pitch, t);
    osc.frequency.exponentialRampToValueAtTime(260 * pitch, t + 0.05);

    osc2.type = "triangle";
    osc2.frequency.setValueAtTime(460 * pitch, t);
    osc2.frequency.exponentialRampToValueAtTime(180 * pitch, t + 0.045);

    filter.type = "lowpass";
    filter.frequency.setValueAtTime(2000, t);
    filter.frequency.exponentialRampToValueAtTime(900, t + 0.06);

    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(0.1, t + 0.007);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.08);

    osc.connect(filter);
    osc2.connect(filter);
    filter.connect(gain);
    gain.connect(ctx.destination);
    osc.start(t);
    osc2.start(t);
    osc.stop(t + 0.09);
    osc2.stop(t + 0.09);
  }

  function addRipple(el, ev) {
    if (prefersReducedMotion()) return;
    var rect = el.getBoundingClientRect();
    var x = (ev && ev.clientX != null && ev.clientX !== 0 ? ev.clientX : rect.left + rect.width / 2) - rect.left;
    var y = (ev && ev.clientY != null && ev.clientY !== 0 ? ev.clientY : rect.top + rect.height / 2) - rect.top;
    var cs = window.getComputedStyle(el);
    if (cs.position === "static") el.classList.add("pop-rel");
    var span = document.createElement("span");
    span.className = "pop-ripple";
    span.setAttribute("aria-hidden", "true");
    span.style.left = x + "px";
    span.style.top = y + "px";
    el.appendChild(span);
    var done = function () {
      if (span.parentNode) span.parentNode.removeChild(span);
    };
    span.addEventListener("animationend", done);
    setTimeout(done, 500);
  }

  function animate(el) {
    if (prefersReducedMotion()) return;
    el.classList.remove("pop-press");
    void el.offsetWidth;
    el.classList.add("pop-press");
    var finished = false;
    var done = function (ev) {
      if (ev && ev.target !== el) return;
      if (finished) return;
      finished = true;
      el.classList.remove("pop-press");
      el.removeEventListener("animationend", done);
    };
    el.addEventListener("animationend", done);
    setTimeout(function () { done(null); }, 450);
  }

  function isDisabled(el) {
    if (el.disabled || el.getAttribute("aria-disabled") === "true") return true;
    if (el.classList.contains("disabled")) return true;
    return false;
  }

  function isSoundToggle(el) {
    return !!(el.closest && el.closest(TOGGLE_SEL));
  }

  var lastPressAt = 0;

  function onPointerDown(e) {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    if (e.isPrimary === false) return;
    var el = e.target && e.target.closest ? e.target.closest(SELECTOR) : null;
    if (!el || isDisabled(el)) return;

    var now = Date.now();
    // Один и тот же указатель не должен давать двойной звук; разные кнопки можно жать подряд.
    if (e.pointerId != null && lastPointerId === e.pointerId && now - lastPressAt < 40) return;
    lastPressAt = now;
    if (e.pointerId != null) lastPointerId = e.pointerId;

    animate(el);
    addRipple(el, e);
    if (!isSoundToggle(el)) playPop();
  }

  document.addEventListener("pointerdown", onPointerDown, { capture: false, passive: true });

  window.masyaPop = {
    isSoundOn: isSoundOn,
    prefersReducedMotion: prefersReducedMotion
  };
})();
