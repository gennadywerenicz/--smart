'use strict';
/* Service worker PWA: оболочка cache-first, API network-first.
   Версия в имени кэша обязательна: новая страница = новая версия здесь,
   иначе телефон вечно отдаёт старую оболочку (модуль 36, файл 03).
   Идея: Геннадий Веренич · Реализация: Muse */
const CACHE = 'dashboard-v1';
const SHELL = ['/', '/index.html', '/style.css', '/app.js',
               '/manifest.webmanifest'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(SHELL))
      .then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET') return; /* команды не кэшируем никогда */
  if (url.pathname.startsWith('/api/')) {
    /* Данные: сначала сеть; офлайн страница покажет последние с возрастом. */
    event.respondWith(fetch(event.request));
    return;
  }
  event.respondWith(
    caches.match(event.request).then((hit) => hit || fetch(event.request)));
});
