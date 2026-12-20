/* Офлайн + самообновление: отдаём из кэша сразу, в фоне тянем свежую
   копию и кладём в кэш — следующее открытие уже с новой версией.
   Раньше был чистый cache-first: забыл поднять версию кэша при
   обновлении методик — люди навсегда остались на первой версии. */
const CACHE = "nbdiag-v2";
const ASSETS = ["./", "index.html", "app.js", "data.js", "manifest.webmanifest",
                "icons/icon.svg"];
self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ASSETS)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys =>
    Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET" || new URL(e.request.url).origin !== location.origin) return;
  const cacheP = caches.open(CACHE);
  const hitP = cacheP.then(c => c.match(e.request, {ignoreSearch: true}));
  /* no-cache = проверка по ETag: без изменений сервер отвечает 304,
     тяжёлый data.js заново не качается при каждом открытии. */
  const freshP = fetch(e.request, {cache: "no-cache"}).then(async r => {
    if (r.ok) (await cacheP).put(e.request, r.clone());
    return r;
  });
  e.waitUntil(freshP.catch(() => {}));
  e.respondWith(hitP.then(async hit => {
    if (hit) return hit;
    try { return await freshP; }
    catch (err) {
      if (e.request.mode === "navigate") return (await cacheP).match("index.html");
      throw err;
    }
  }));
});
