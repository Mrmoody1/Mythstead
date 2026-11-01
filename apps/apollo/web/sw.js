/* Apollo service worker: keeps the app working with no signal.
   - The app itself is cached, so it opens offline.
   - Downloaded songs live in the "apollo-songs" cache and are played from
     there (online or offline), with seeking support.
   - Cover art is cached as you browse so offline pages still look right. */
const VERSION = 'apollo-1.3';
const SHELL = 'apollo-shell-' + VERSION;
const SONGS = 'apollo-songs';      // never versioned: downloads must survive updates
const ART = 'apollo-art';
const FONTS = 'apollo-fonts';
const SHELL_FILES = ['/', '/manifest.webmanifest', '/icon-192.png', '/icon-512.png', '/icon-maskable.png'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys())
      if (k.startsWith('apollo-shell-') && k !== SHELL) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  if (url.origin === location.origin) {
    if (url.pathname.startsWith('/rest/stream')) { e.respondWith(serveSong(req, url)); return; }
    if (url.pathname.startsWith('/rest/getCoverArt')) { e.respondWith(serveArt(req, url)); return; }
    if (url.pathname.startsWith('/rest/') || url.pathname.startsWith('/auth/')) return; // live API
    e.respondWith(serveShell(req, url));
    return;
  }
  if (url.hostname.endsWith('fonts.googleapis.com') || url.hostname.endsWith('fonts.gstatic.com')) {
    e.respondWith(cacheFirst(FONTS, req));
  }
});

/* app shell: network first so updates arrive, cache when offline */
async function serveShell(req, url) {
  const cache = await caches.open(SHELL);
  const key = req.mode === 'navigate' ? '/' : url.pathname;
  try {
    const res = await fetch(req);
    if (res.ok) cache.put(key, res.clone());
    return res;
  } catch {
    return (await cache.match(key)) || (await cache.match('/')) || new Response('Offline', { status: 503 });
  }
}

async function cacheFirst(name, req) {
  const cache = await caches.open(name);
  const hit = await cache.match(req);
  if (hit) return hit;
  try { const res = await fetch(req); if (res.ok || res.type === 'opaque') cache.put(req, res.clone()); return res; }
  catch { return new Response('', { status: 503 }); }
}

/* cover art: keyed by id + size (not the login token), cache first */
async function serveArt(req, url) {
  const key = `/offline/art/${encodeURIComponent(url.searchParams.get('id'))}/${url.searchParams.get('size') || 0}`;
  const cache = await caches.open(ART);
  const hit = await cache.match(key);
  if (hit) return hit;
  try {
    const res = await fetch(req);
    if (res.ok) { cache.put(key, res.clone()); trimArt(cache); }
    return res;
  } catch {
    // any size of the same cover is better than nothing
    const keys = await cache.keys();
    const prefix = `/offline/art/${encodeURIComponent(url.searchParams.get('id'))}/`;
    const any = keys.find(k => new URL(k.url).pathname.startsWith(prefix));
    return any ? cache.match(any) : new Response('', { status: 404 });
  }
}
let trimming = false;
async function trimArt(cache) {
  if (trimming) return; trimming = true;
  try { const keys = await cache.keys(); for (let i = 0; i < keys.length - 2500; i++) await cache.delete(keys[i]); }
  finally { trimming = false; }
}

/* songs: play downloads from the phone, everything else from the PC */
async function serveSong(req, url) {
  const id = url.searchParams.get('id');
  const cache = await caches.open(SONGS);
  const hit = await cache.match('/offline/song/' + encodeURIComponent(id));
  if (!hit) {
    try { return await fetch(req); }
    catch { return new Response('Not downloaded', { status: 504 }); }
  }
  const type = hit.headers.get('Content-Type') || 'audio/mpeg';
  const blob = await hit.blob();
  const size = blob.size;
  const range = req.headers.get('Range');
  if (!range) {
    return new Response(blob, { status: 200, headers: { 'Content-Type': type, 'Content-Length': String(size), 'Accept-Ranges': 'bytes' } });
  }
  const m = /bytes=(\d*)-(\d*)/.exec(range) || [];
  let start, end;
  if (m[1] === '' && m[2]) { start = Math.max(0, size - Number(m[2])); end = size - 1; }
  else { start = Number(m[1] || 0); end = m[2] ? Math.min(Number(m[2]), size - 1) : size - 1; }
  if (start >= size) return new Response('', { status: 416, headers: { 'Content-Range': `bytes */${size}` } });
  return new Response(blob.slice(start, end + 1, type), {
    status: 206,
    headers: { 'Content-Type': type, 'Content-Range': `bytes ${start}-${end}/${size}`, 'Content-Length': String(end - start + 1), 'Accept-Ranges': 'bytes' },
  });
}
