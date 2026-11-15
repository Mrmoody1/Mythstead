/* Clio service worker: caches the app itself so it opens instantly, even with no signal.
   Books, covers and progress always come fresh from the PC (/abs/). */
const SHELL = 'clio-shell-1.0-f';
const FILES = ['/', '/app.js', '/epub.min.js', '/jszip.min.js', '/manifest.webmanifest', '/icon-192.png', '/icon-512.png', '/fonts/fonts.css', '/fonts/jetbrains-mono-latin.woff2', '/fonts/jetbrains-mono-latin-ext.woff2'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES)).then(() => self.skipWaiting())); });
self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k.startsWith('clio-shell-') && k !== SHELL) await caches.delete(k);
    await self.clients.claim();
  })());
});
self.addEventListener('fetch', (e) => {
  const req = e.request; const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== location.origin) return;
  if (url.pathname.startsWith('/abs/') || url.pathname.startsWith('/api/')) return;
  e.respondWith((async () => {
    const cache = await caches.open(SHELL);
    const key = req.mode === 'navigate' ? '/' : url.pathname;
    try { const res = await fetch(req); if (res.ok) cache.put(key, res.clone()); return res; }
    catch { return (await cache.match(key)) || (await cache.match('/')) || new Response('Offline', { status: 503 }); }
  })());
});
