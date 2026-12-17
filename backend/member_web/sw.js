// Service worker: makes the app installable and opens it instantly.
// The app shell is served from the cache straight away and refreshed in the background, so the next open has the
// latest version. Change SHELL whenever app.css / app.js change so old copies are dropped. API data is always live.
const SHELL = 'shell-v5';
const FILES = ['/app/', '/app/app.css', '/app/app.js', '/app/icon.svg', '/app/manifest.webmanifest'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES)));
  self.skipWaiting();
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k !== SHELL).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin || !FILES.includes(url.pathname)) return;
  e.respondWith(caches.open(SHELL).then(async cache => {
    const cached = await cache.match(e.request);
    const fresh = fetch(e.request)
      .then(r => { if (r.ok) cache.put(e.request, r.clone()); return r; })
      .catch(() => cached);
    if (cached) { e.waitUntil(fresh); return cached; }
    return fresh;
  }));
});

 


