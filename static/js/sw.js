/* Service worker: оболочка приложения и пакет дня (IMP-OFF-1, IMP-OFF-2). */
const SHELL = "masya-shell-v11";
const PAGES = "masya-pages-v2";
const SHELL_URLS = [
  "/static/css/app.css",
  "/static/js/app.js",
  "/static/js/htmx.min.js",
  "/static/js/pwa.js",
  "/static/js/offline-library.js",
  "/static/css/offline-library.css",
  "/static/favicon.svg",
  "/manifest.webmanifest",
  "/home/",
  "/start/",
];

function privateAcademy(input) {
  try {
    const url = new URL(input, self.location.origin);
    const path = decodeURIComponent(url.pathname).replace(/\/{2,}/g, "/");
    return url.origin !== self.location.origin || /^\/(?:api\/)?academy(?:\/|$)/.test(path);
  } catch {
    return true;
  }
}

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_URLS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== SHELL && k !== PAGES).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname === "/sw.js") return;
  if (privateAcademy(req.url)) {
    event.respondWith(fetch(req, { cache: "no-store" }));
    return;
  }
  // «Все уроки без интернета» (D-710): страница — сначала сеть, без сети — из кэша
  if (url.pathname === "/offline/library/") {
    event.respondWith(
      fetch(req).then((res) => {
        if (res.ok && !res.redirected) {
          const copy = res.clone();
          caches.open(PAGES).then((c) => c.put("/offline/library/", copy));
        }
        return res;
      }).catch(() => caches.match("/offline/library/", { ignoreSearch: true }).then((hit) => hit || caches.match("/home/")))
    );
    return;
  }
  // API пакета и синхронизации — только сеть
  if (url.pathname.startsWith("/offline/") || url.pathname.startsWith("/math/book/")) {
    event.respondWith(fetch(req));
    return;
  }
  if (req.mode === "navigate" || (req.headers.get("accept") || "").includes("text/html")) {
    event.respondWith(
      fetch(req).then((res) => {
        const copy = res.clone();
        caches.open(PAGES).then((c) => c.put(req, copy));
        return res;
      }).catch(() => caches.match(req).then((hit) => hit || caches.match("/offline/library/")).then((hit) => hit || caches.match("/home/")))
    );
    return;
  }
  event.respondWith(
    caches.match(req).then((hit) => hit || fetch(req).then((res) => {
      if (req.method === "GET" && res.ok) {
        const copy = res.clone();
        caches.open(SHELL).then((c) => c.put(req, copy));
      }
      return res;
    }).catch(() => caches.match(req, { ignoreSearch: true }).then((hit) => hit || Response.error())))
  );
});

self.addEventListener("sync", (event) => {
  if (event.tag === "masya-sync") {
    event.waitUntil(self.clients.matchAll({ type: "window" }).then((clients) => {
      clients.forEach((c) => c.postMessage({ type: "sync" }));
    }));
  }
});

self.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.type === "cache-urls" && Array.isArray(data.urls)) {
    event.waitUntil(caches.open(PAGES).then((c) => Promise.all(data.urls.filter((u) => !privateAcademy(u)).map((u) => c.add(u).catch(() => {})))));
  }
});
