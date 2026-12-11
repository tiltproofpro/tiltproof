/* TiltProof offline cache: app shell and solved hands are cached; the page and hand list refresh when online. */
const V = 'tiltproof-v11';
const SHELL = ['./', 'index.html', 'vendor/supabase.js', 'charts.json', 'manifest.json', 'app.webmanifest', 'icons/icon-192.png', 'fonts/barlow-condensed-latin-800-normal.woff2', 'fonts/barlow-condensed-latin-700-normal.woff2', 'fonts/barlow-latin-400-normal.woff2'];
self.addEventListener('install', e => { e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  const fresh = e.request.mode === 'navigate' || /\/(index\.html|manifest\.json)?$/.test(u.pathname) || u.pathname.endsWith('manifest.json');
  if (fresh) {
    e.respondWith(fetch(e.request).then(r => { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); return r; }).catch(() => caches.match(e.request)));
  } else {
    e.respondWith(caches.match(e.request).then(m => m || fetch(e.request).then(r => { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); return r; })));
  }
});
