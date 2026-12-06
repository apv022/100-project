// PillPal service worker: lets the app install on a phone and open instantly.
// The app shell is cached; live data (/api) always comes from the Pi.
const CACHE = 'pillpal-v1';
const SHELL = ['/', '/static/style.css', '/static/app.js', '/static/alpine.min.js',
               '/static/icons/icon-192.png', '/static/icons/icon.svg'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api/')) return;
  if (e.request.mode === 'navigate') {
    // the page: fresh from the Pi when it answers, the saved copy when it doesn't
    e.respondWith(fetch(e.request).then(r => {
      const copy = r.clone();
      caches.open(CACHE).then(c => c.put('/', copy));
      return r;
    }).catch(() => caches.match('/')));
    return;
  }
  // styles, scripts, icons: saved copy at once, refreshed in the background
  e.respondWith(caches.match(e.request).then(hit => {
    const net = fetch(e.request).then(r => {
      if (r.ok) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
      return r;
    }).catch(() => hit);
    return hit || net;
  }));
});
