/* Clio: audiobooks, e-books and podcasts, in Mythstead's own style. Audiobookshelf keeps the books and
   progress underneath (reached through /abs/ on this same address), so its phone app stays in step. */
(() => {
'use strict';

/* ================= little helpers ================= */
const P = (d, extra='') => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" ${extra}>${d}</svg>`;
const F = (d, extra='') => `<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" ${extra}>${d}</svg>`;
const ICONS = {
  logo: P('<path d="M12 6.5C10 5 7 4.5 3 5v13c4-.5 7 0 9 1.5M12 6.5C14 5 17 4.5 21 5v13c-4-.5-7 0-9 1.5M12 6.5v13"/><path d="M15 10v3M17.5 9v5"/>', 'width="22" height="22"'),
  home: P('<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>'),
  search: P('<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>'),
  clock: P('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
  headphones: P('<path d="M4 15v-3a8 8 0 0 1 16 0v3"/><rect x="3" y="14" width="5" height="7" rx="2"/><rect x="16" y="14" width="5" height="7" rx="2"/>'),
  book: P('<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5M8 7h7"/>'),
  mic: P('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>'),
  folder: P('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'),
  gear: P('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>'),
  play: F('<path d="M7 4l13 8-13 8z"/>'),
  pause: F('<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>'),
  prev: P('<path d="M19 20L9 12l10-8zM5 19V5"/>'),
  next: P('<path d="M5 4l10 8-10 8zM19 5v14"/>'),
  rew: P('<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>', 'width="26" height="26"'),
  ff: P('<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>', 'width="26" height="26"'),
  list: P('<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>'),
  check: P('<path d="M5 12l5 5 9-10"/>'),
  back: P('<path d="M15 18l-6-6 6-6"/>', 'width="24" height="24"'),
  fwdc: P('<path d="M9 18l6-6-6-6"/>', 'width="24" height="24"'),
  down: P('<path d="M6 9l6 6 6-6"/>', 'width="24" height="24"'),
  info: P('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>'),
  type: P('<path d="M4 7V5h12v2M10 5v14M7 19h6M14 13v-1h7v1M17.5 12v7M16 19h3"/>'),
  read: P('<path d="M2 5c3-1 6-1 10 1 4-2 7-2 10-1v14c-3-1-6-1-10 1-4-2-7-2-10-1z"/><path d="M12 6v14"/>'),
  dl: P('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>'),
  trash: P('<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>'),
  x: P('<path d="M6 6l12 12M18 6L6 18"/>'),
  plus: P('<path d="M12 5v14M5 12h14"/>'),
  refresh: P('<path d="M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5"/>'),
  logout: P('<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 17l-5-5 5-5M5 12h11"/>'),
  moon: P('<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>'),
};
const icon = (n) => ICONS[n] || '';
const paintIcons = (r=document) => r.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon); el.style.display = 'inline-flex'; el.style.justifyContent = 'center'; });
const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clamp = (a, x, b) => Math.max(a, Math.min(b, x));
const sleepMs = (ms) => new Promise(r => setTimeout(r, ms));
const store = {
  get(k, d=null){ try { const v = localStorage.getItem('clio.'+k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v){ try { localStorage.setItem('clio.'+k, JSON.stringify(v)); } catch {} },
  del(k){ try { localStorage.removeItem('clio.'+k); } catch {} },
};
let toastT;
function toast(m){ const t = $('#toast'); t.textContent = m; t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), 2600); }
// 3h 12m / 42m / 50s
function dur(s){ s = Math.max(0, Math.round(s || 0)); if (s < 60) return `${s}s`; const m = Math.round(s / 60); return m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m}m`; }
// 1:02:03 / 2:03
function clock(s){ s = Math.max(0, Math.floor(s || 0)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = String(s % 60).padStart(2, '0'); return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}`; }
function when(ms){ if (!ms) return ''; const d = new Date(ms), days = (Date.now() - ms) / 864e5; if (days < 1 && d.getDate() === new Date().getDate()) return 'Today'; if (days < 2) return 'Yesterday'; if (days < 7) return d.toLocaleDateString(undefined, { weekday: 'long' }); return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: days > 300 ? 'numeric' : undefined }); }
const plain = (html) => { const d = document.createElement('div'); d.innerHTML = String(html || '').replace(/<\s*(br|\/p|\/div|\/li)\s*\/?>/gi, '\n'); return (d.textContent || '').replace(/\n{3,}/g, '\n\n').trim(); };

/* ================= settings ================= */
const DEFAULTS = { name: '', accent: '#e0805f', speed: 1, back: 15, fwd: 30, rsize: 100, rtheme: 'dark', rfont: 'serif' };
let settings = { ...DEFAULTS, ...store.get('settings', {}) };
const ACCENTS = [['#e0805f','Coral'],['#e0a85f','Amber'],['#7fb98a','Sage'],['#8fa8e0','Sky'],['#d98aa8','Rose'],['#b59ae0','Lilac']];
function applySettings(){
  document.documentElement.style.setProperty('--accent', settings.accent);
  const n = displayName(); $('#meName').textContent = n; $('#meAv').textContent = (n || '?').charAt(0);
  $$('[data-skip=back]').forEach(e => e.textContent = settings.back);
  $$('[data-skip=fwd]').forEach(e => e.textContent = settings.fwd);
}
const saveSettings = () => { store.set('settings', settings); applySettings(); };
const displayName = () => settings.name || (auth && auth.user && auth.user.username) || '';

/* ================= Audiobookshelf: sign-in that keeps itself fresh ================= */
let auth = store.get('auth');          // { access, refresh, user }
let deviceId = store.get('device');
if (!deviceId) { deviceId = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2)); store.set('device', deviceId); }
const deviceName = () => /Android/i.test(navigator.userAgent) ? 'Phone' : /iPhone|iPad/i.test(navigator.userAgent) ? 'iPhone' : 'Browser';
class HttpError extends Error { constructor(status, msg){ super(msg); this.status = status; } }

function expiresAt(tok){
  try { return JSON.parse(atob(tok.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).exp * 1000; } catch { return 0; }
}
let refreshing = null;
function refreshTokens(){
  if (refreshing) return refreshing;
  refreshing = (async () => {
    // another tab may already have renewed it
    const saved = store.get('auth');
    if (saved && saved.access && saved.access !== auth.access && expiresAt(saved.access) - Date.now() > 120000) { auth = saved; return; }
    if (!auth || !auth.refresh) throw new HttpError(401, 'Sign in again');
    let r;
    try { r = await fetch('/abs/auth/refresh', { method: 'POST', headers: { 'x-refresh-token': auth.refresh } }); }
    catch { throw new HttpError(0, "Can't reach Clio's server"); }
    if (!r.ok) throw new HttpError(r.status === 502 ? 502 : 401, r.status === 502 ? "Can't reach Audiobookshelf" : 'Sign in again');
    const j = await r.json();
    auth.access = j.user.accessToken; if (j.user.refreshToken) auth.refresh = j.user.refreshToken;
    auth.user = slimUser(j.user); store.set('auth', auth);
  })().finally(() => { refreshing = null; });
  return refreshing;
}
async function fresh(){
  if (auth && auth.refresh && expiresAt(auth.access) - Date.now() < 5 * 60000) {
    try { await refreshTokens(); } catch (e) { if (e.status === 401) { logout(true); throw e; } }
  }
}
const tok = () => encodeURIComponent(auth ? auth.access : '');
const slimUser = (u) => ({ id: u.id, username: u.username, type: u.type, permissions: u.permissions || {} });
const isAdmin = () => auth && auth.user && ['root', 'admin'].includes(auth.user.type);
const may = (p) => isAdmin() || !!(auth && auth.user && auth.user.permissions && auth.user.permissions[p]);

async function abs(path, { method='GET', body, params, raw=false, keepalive=false, again=true } = {}){
  const q = params ? '?' + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')).toString() : '';
  if (again) await fresh();
  let res;
  try {
    res = await fetch('/abs' + path + q, { method, keepalive, headers: { Authorization: 'Bearer ' + (auth ? auth.access : ''), ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) }, body: body !== undefined ? JSON.stringify(body) : undefined });
  } catch { setStatus(false); throw new HttpError(0, "Can't reach Clio's server"); }
  if (res.status === 502 || res.status === 504) { setStatus(false); throw new HttpError(502, "Can't reach Audiobookshelf. Is it running?"); }
  setStatus(true);
  if (res.status === 401 && again && auth && auth.refresh) {
    try { await refreshTokens(); } catch (e) { if (e.status === 401) logout(true); throw e; }
    return abs(path, { method, body, params, raw, keepalive, again: false });
  }
  if (res.status === 401) { logout(true); throw new HttpError(401, 'Sign in again'); }
  if (!res.ok) { const t = (await res.text().catch(() => '')).replace(/<[^>]+>/g, '').trim(); throw new HttpError(res.status, t.slice(0, 200) || res.statusText || 'Something went wrong'); }
  if (raw) return res;
  const t = await res.text();
  try { return JSON.parse(t); } catch { return t; }
}
function setStatus(ok){
  const p = $('#status'); if (!p) return;
  p.classList.toggle('bad', !ok); $('#statusText').textContent = ok ? 'Audiobookshelf' : 'Not connected';
}
async function login(u, pw){
  let r;
  try { r = await fetch('/abs/login', { method: 'POST', headers: { 'Content-Type': 'application/json', 'x-return-tokens': 'true' }, body: JSON.stringify({ username: u, password: pw }) }); }
  catch { throw new Error("Can't reach Clio's server."); }
  if (r.status === 401) throw new Error('That username or password isn’t right.');
  if (r.status === 429) throw new Error('Too many tries. Wait a minute, then try again.');
  if (r.status === 502) throw new Error('Audiobookshelf isn’t running on the PC. Start it, then try again.');
  if (!r.ok) throw new Error('Couldn’t sign in (' + r.status + ').');
  const j = await r.json();
  auth = { access: j.user.accessToken || j.user.token, refresh: j.user.refreshToken, user: slimUser(j.user) };
  store.set('auth', auth);
}
function logout(expired=false){
  if (auth && !expired) fetch('/abs/logout', { method: 'POST', headers: { 'x-refresh-token': auth.refresh || '' } }).catch(() => {});
  stopPlayer(true);
  auth = null; store.del('auth'); libs = []; prog = {};
  showLogin();
  if (expired) $('#lerr').textContent = 'Please sign in again.';
}

/* ================= the library ================= */
let libs = [];            // the Audiobookshelf libraries this account can see
let prog = {};            // "itemId" or "itemId/episodeId" -> progress
const progKey = (id, ep) => ep ? `${id}/${ep}` : id;
async function loadMe(){
  const me = await abs('/api/me');
  auth.user = slimUser(me); store.set('auth', auth);
  prog = {};
  for (const p of me.mediaProgress || []) prog[progKey(p.libraryItemId, p.episodeId)] = p;
}
const meta = (it) => (it.media && it.media.metadata) || {};
const isPod = (it) => it.mediaType === 'podcast';
const hasAudio = (it) => { const m = it.media || {}; return isPod(it) || (m.numAudioFiles || m.numTracks || (m.audioFiles || []).length || (m.tracks || []).length || m.duration) > 0; };
const hasBook = (it) => { const m = it.media || {}; return !isPod(it) && !!(m.ebookFile || m.ebookFormat || m.ebookFileFormat); };
const bookFormat = (it) => { const m = it.media || {}; return String(m.ebookFormat || m.ebookFileFormat || (m.ebookFile && m.ebookFile.ebookFormat) || '').toLowerCase(); };
const titleOf = (it) => meta(it).title || 'Untitled';
const authorOf = (it) => { const m = meta(it); return m.authorName || (m.authors || []).map(a => a.name).join(', ') || m.author || ''; };
const coverOf = (it, w=400) => it && (it.media && it.media.coverPath) ? `/abs/api/items/${it.id}/cover?width=${w}&format=jpeg&ts=${it.updatedAt || ''}&token=${tok()}` : '';
const kindOf = (it) => isPod(it) ? 'Podcast' : hasAudio(it) && hasBook(it) ? 'Audiobook & e-book' : hasAudio(it) ? 'Audiobook' : hasBook(it) ? 'E-book' : 'Book';
function libIcon(l){ return l.mediaType === 'podcast' ? 'mic' : /e-?book|read|comic/i.test(l.name) ? 'book' : 'headphones'; }
const libOf = (id) => libs.find(l => l.id === id);
function pctOf(it, ep){
  const p = prog[progKey(it.id, ep)];
  if (!p) return 0;
  if (p.isFinished) return 100;
  return Math.round(100 * Math.max(p.progress || 0, p.ebookProgress || 0));
}
function leftOf(it, ep){
  const p = prog[progKey(it.id, ep)];
  if (!p || p.isFinished) return '';
  if (p.duration && p.currentTime) return dur(p.duration - p.currentTime) + ' left';
  if (p.ebookProgress) return Math.round(p.ebookProgress * 100) + '% read';
  return '';
}
const fallbackCover = (it) => `<div class="ph">${esc(titleOf(it))}<small>${esc(authorOf(it))}</small></div>`;
const img = (src, alt='') => src ? `<img src="${src}" alt="${esc(alt)}" loading="lazy" onerror="this.remove()">` : '';
// a square frame shows the whole cover (book covers are often tall), over a soft blur of itself
const sqImg = (src, alt='') => src ? `<img class="blur" src="${src}" alt="" aria-hidden="true" loading="lazy" onerror="this.remove()"><img class="whole" src="${src}" alt="${esc(alt)}" loading="lazy" onerror="this.remove()">` : '';

/* ================= cards ================= */
function card(it, { tall=false, ep=null, sub='' } = {}){
  const pc = pctOf(it, ep && ep.id), done = pc >= 100;
  const title = ep ? ep.title : titleOf(it);
  const line = sub || (ep ? titleOf(it) : authorOf(it));
  const tag = !isPod(it) && hasBook(it) && !hasAudio(it) ? '' : !isPod(it) && hasBook(it) ? '<span class="tag">+ e-book</span>' : '';
  const playable = hasAudio(it);
  return `<div class="card${tall ? ' tall' : ''}">
    <div class="cv"><a class="fill" href="#/item/${encodeURIComponent(it.id)}" aria-label="${esc(title)}">${fallbackCover(it)}${tall ? img(coverOf(it)) : sqImg(coverOf(it))}</a>${tag}
      ${done ? `<span class="done">${icon('check')}</span>` : pc > 0 ? `<span class="pbar"><span style="width:${pc}%"></span></span>` : ''}
      ${playable ? `<button class="playov" data-play="${esc(it.id)}" ${ep ? `data-ep="${esc(ep.id)}"` : ''} aria-label="Play ${esc(title)}"><span>${icon('play')}</span></button>`
        : hasBook(it) ? `<button class="playov" data-read="${esc(it.id)}" aria-label="Read ${esc(title)}"><span>${icon('read')}</span></button>` : ''}
    </div>
    <a class="ti" href="#/item/${encodeURIComponent(it.id)}">${esc(title)}</a>
    <span class="me2">${esc(line)}</span>
  </div>`;
}
// e-books are tall, everything that's listened to is square
const tallFor = (items) => items.length > 0 && items.filter(i => !hasAudio(i) && hasBook(i)).length > items.length / 2;
const cards = (items, opts={}) => { const tall = tallFor(items); return items.map(i => card(i, { tall, ...opts })).join(''); };
const rowOf = (title, html, link='') => html ? `<section class="sec"><div class="sechead"><h2>${esc(title)}</h2>${link ? `<a href="${link}">See all</a>` : ''}</div><div class="row">${html}</div></section>` : '';
function authorFace(a, w=200){ return a.imagePath ? img(`/abs/api/authors/${a.id}/image?width=${w}&format=jpeg&ts=${a.updatedAt || ''}&token=${tok()}`, a.name) : esc((a.name || '?').charAt(0)); }
const personCard = (a) => `<a class="person" href="#/author/${encodeURIComponent(a.id)}"><span class="face">${authorFace(a)}</span><b>${esc(a.name)}</b>${a.numBooks ? `<small>${a.numBooks} book${a.numBooks === 1 ? '' : 's'}</small>` : ''}</a>`;

/* ================= nav ================= */
function paintNav(){
  const order = [...libs].sort((a, b) => (a.displayOrder || 0) - (b.displayOrder || 0));
  $('#libNav').innerHTML = `<div class="navlabel">Libraries</div>` + (order.length ? order.map(l =>
    `<a class="nav" href="#/library/${encodeURIComponent(l.id)}" data-route="library/${esc(l.id)}">${icon(libIcon(l))}${esc(l.name)}</a>`).join('')
    : `<span class="sub" style="padding:0 10px;font-size:12px">None yet</span>`);
  const short = (n) => n.length > 9 ? n.slice(0, 8) + '…' : n;
  $('#mnav').innerHTML = `<a href="#/home" data-route="home">${icon('home')}Home</a>` +
    order.slice(0, 3).map(l => `<a href="#/library/${encodeURIComponent(l.id)}" data-route="library/${esc(l.id)}">${icon(libIcon(l))}${esc(short(l.name))}</a>`).join('') +
    `<a href="#/listening" data-route="listening">${icon('clock')}Going</a>`;
}
const noLibraries = () => `<div class="empty" style="margin-top:24px">${icon('book')}<b>No libraries yet</b>
  ${isAdmin() ? 'Add your Audiobooks, E-books and Podcasts folders in Audiobookshelf (Settings › Libraries), then come back here.' : 'Ask whoever runs Clio to give your account a library.'}</div>`;

/* ================= pages ================= */
const view = () => $('#view');
const b64 = (s) => btoa(unescape(encodeURIComponent(s)));
const routes = {
  async home(){
    if (!libs.length) return noLibraries();
    const [going, ...shelves] = await Promise.all([
      abs('/api/me/items-in-progress', { params: { limit: 20 } }).catch(() => ({ libraryItems: [] })),
      ...libs.map(l => abs(`/api/libraries/${l.id}/personalized`, { params: { limit: 14, include: 'rssfeed' } }).then(s => ({ lib: l, s })).catch(() => ({ lib: l, s: [] }))),
    ]);
    const inProg = (going.libraryItems || []);
    const listening = inProg.filter(it => hasAudio(it) && (isPod(it) ? it.recentEpisode : (prog[it.id] || {}).currentTime > 0));
    const reading = inProg.filter(it => !isPod(it) && hasBook(it) && (prog[it.id] || {}).ebookProgress > 0);
    let html = '';
    // the hero: whatever you were last in the middle of
    const top = inProg[0];
    if (top) {
      const ep = isPod(top) ? top.recentEpisode : null;
      const listen = hasAudio(top) && (!hasBook(top) || (prog[top.id] || {}).currentTime > 0 || !(prog[top.id] || {}).ebookProgress);
      const pc = pctOf(top, ep && ep.id), left = leftOf(top, ep && ep.id);
      const chapter = !ep && listen ? chapterName(top, (prog[top.id] || {}).currentTime) : '';
      html += `<section class="hero">
        <div class="bd" style="background-image:url('${coverOf(top, 200)}')"></div>
        <a class="big${!listen ? ' tall' : ''}" href="#/item/${encodeURIComponent(top.id)}">${fallbackCover(top)}${listen ? sqImg(coverOf(top, 600), titleOf(top)) : img(coverOf(top, 600), titleOf(top))}</a>
        <div class="meta">
          <span class="kind">${listen ? 'Carry on listening' : 'Carry on reading'}</span>
          <h1>${esc(ep ? ep.title : titleOf(top))}</h1>
          <span class="by">${esc(ep ? titleOf(top) : authorOf(top))}</span>
          <div class="facts">${chapter ? `<span>${esc(chapter)}</span>` : ''}${left ? `<span>${esc(left)}</span>` : ''}</div>
          ${pc ? `<div class="hbar"><span style="width:${pc}%"></span></div>` : ''}
          <div class="actions">${listen
            ? `<button class="primary" data-play="${esc(top.id)}" ${ep ? `data-ep="${esc(ep.id)}"` : ''}>${icon('play')}Resume</button>${hasBook(top) ? `<button class="ghost" data-read="${esc(top.id)}">${icon('read')}Read</button>` : ''}`
            : `<button class="primary" data-read="${esc(top.id)}">${icon('read')}Carry on reading</button>`}
            <a class="ghost" href="#/item/${encodeURIComponent(top.id)}">${isPod(top) ? 'Episodes' : 'Details'}</a></div>
        </div></section>`;
    }
    const rest = (arr) => arr.filter(it => it !== top);
    html += rowOf('Continue listening', rest(listening).map(it => card(it, { ep: isPod(it) ? it.recentEpisode : null })).join(''), '#/listening');
    html += rowOf('Continue reading', cards(rest(reading)), '#/listening');
    const seen = new Set([top && top.id]);
    for (const { lib, s } of shelves) {
      for (const sh of s) {
        if (['continue-listening', 'continue-reading'].includes(sh.id) || !sh.entities || !sh.entities.length) continue;
        const label = { 'recently-added': `New in ${lib.name}`, 'newest-episodes': 'New episodes', 'discover': `Discover in ${lib.name}`, 'listen-again': 'Listen again',
          'read-again': 'Read again', 'continue-series': 'Next in your series', 'recent-series': `Series in ${lib.name}`, 'newest-authors': `Authors in ${lib.name}` }[sh.id] || sh.label;
        if (sh.type === 'authors') { html += rowOf(label, sh.entities.map(personCard).join('')); continue; }
        if (sh.type === 'series') {
          html += rowOf(label, sh.entities.map(se => { const b = (se.books || [])[0]; return b ? card(b, { sub: `${se.name}${se.books.length > 1 ? ' · ' + se.books.length + ' books' : ''}` }).replace(/href="#\/item\/[^"]+"/g, `href="#/series/${encodeURIComponent(lib.id)}/${encodeURIComponent(se.id)}"`) : ''; }).join(''));
          continue;
        }
        if (sh.type === 'episode') { html += rowOf(label, sh.entities.map(it => card(it, { ep: it.recentEpisode })).join(''), `#/library/${encodeURIComponent(lib.id)}`); continue; }
        const items = sh.entities.filter(it => sh.id !== 'discover' || !seen.has(it.id));
        items.forEach(it => seen.add(it.id));
        html += rowOf(label, cards(items), `#/library/${encodeURIComponent(lib.id)}`);
      }
    }
    if (!html) html = `<div class="empty" style="margin-top:24px">${icon('book')}<b>Nothing here yet</b>Drop audiobooks or e-books onto this page, or into your Mythstead inbox, and they'll be filed for you.</div>`;
    return html;
  },

  async library(id){
    const lib = libOf(id); if (!lib) return `<div class="empty">That library isn't here any more.</div>`;
    const pod = lib.mediaType === 'podcast';
    const st = libState[id] || (libState[id] = { sort: pod ? 'addedAt' : 'media.metadata.title', show: 'all' });
    const SORTS = pod ? [['addedAt', 'Recently added'], ['media.metadata.title', 'Title']]
      : [['media.metadata.title', 'Title'], ['media.metadata.authorNameLF', 'Author'], ['addedAt', 'Recently added'], ['progress', 'Recently listened'], ['media.duration', 'Length'], ['media.metadata.publishedYear', 'Year']];
    const SHOWS = [['all', 'All'], ['not-started', 'Not started'], ['in-progress', 'In progress'], ['finished', 'Finished']];
    return `<div class="toolbar" style="padding-top:12px"><div class="l"><h2>${icon(libIcon(lib))} ${esc(lib.name)}</h2><span class="sub" id="libCount"></span></div>
      <div class="line">${pod && may('upload') ? `<a class="ghost small" href="#/add/${encodeURIComponent(id)}">${icon('plus')}Add a podcast</a>` : ''}
      <label class="sr" for="libSort">Sort</label><select id="libSort">${SORTS.map(([v, n]) => `<option value="${v}" ${st.sort === v ? 'selected' : ''}>${n}</option>`).join('')}</select></div></div>
      ${pod ? '' : `<div class="tabs" role="tablist">${SHOWS.map(([v, n]) => `<button class="tab${st.show === v ? ' on' : ''}" data-show="${v}" role="tab" aria-selected="${st.show === v}">${n}</button>`).join('')}</div>`}
      <div class="grid" id="libGrid"><div class="loading">Loading…</div></div>
      <button class="ghost small hidden" id="libMore" style="align-self:center">Show more</button>`;
  },

  async item(id){
    const it = await abs(`/api/items/${id}`, { params: { expanded: 1, include: 'progress,authors,series' } });
    if (it.userMediaProgress) prog[progKey(it.id)] = it.userMediaProgress;
    current.item = it;
    return isPod(it) ? podcastPage(it) : bookPage(it);
  },

  async author(id){
    const a = await abs(`/api/authors/${id}`, { params: { include: 'items,series' } });
    const items = a.libraryItems || [];
    return `<div class="pagehead"><span class="face">${authorFace(a, 400)}</span>
      <div class="t"><span class="kind" style="color:var(--muted)">Author</span><h1>${esc(a.name)}</h1><span class="sub">${items.length} book${items.length === 1 ? '' : 's'}</span></div></div>
      ${a.description ? `<p class="about" id="about">${esc(plain(a.description))}</p><button class="more" data-more="about">More</button>` : ''}
      ${(a.series || []).length ? `<section class="sec"><h2>Series</h2><div class="chips">${a.series.map(s => `<a class="chip" href="#/series/${encodeURIComponent(a.libraryId)}/${encodeURIComponent(s.id)}">${esc(s.name)}</a>`).join('')}</div></section>` : ''}
      <section class="sec"><h2>Books</h2><div class="grid">${cards(items)}</div></section>`;
  },

  async series(libId, id){
    const [se, list] = await Promise.all([
      abs(`/api/series/${id}`).catch(() => ({ name: 'Series' })),
      abs(`/api/libraries/${libId}/items`, { params: { filter: 'series.' + b64(id), sort: 'sequence', limit: 200 } }),
    ]);
    const items = list.results || [];
    return `<div class="pagehead"><div class="t"><span class="kind" style="color:var(--muted)">Series</span><h1>${esc(se.name)}</h1><span class="sub">${items.length} book${items.length === 1 ? '' : 's'}</span></div></div>
      ${se.description ? `<p class="about">${esc(plain(se.description))}</p>` : ''}
      <div class="grid">${items.map(it => card(it, { tall: tallFor(items), sub: seqOf(it, id) })).join('')}</div>`;
  },

  async search(q=''){
    q = decodeURIComponent(q || '').trim();
    if ($('#q').value.trim() !== q) $('#q').value = q;
    if (!q) return `<div class="empty" style="margin-top:24px">${icon('search')}<b>Search your books</b>Titles, authors, narrators, series and podcasts.</div>`;
    const res = await Promise.all(libs.map(l => abs(`/api/libraries/${l.id}/search`, { params: { q, limit: 24 } }).then(r => ({ l, r })).catch(() => ({ l, r: {} }))));
    let html = '';
    const books = [], pods = [], authors = [], series = [], narrators = [];
    for (const { l, r } of res) {
      (r.book || []).forEach(x => books.push(x.libraryItem));
      (r.podcast || []).forEach(x => pods.push(x.libraryItem));
      (r.authors || []).forEach(a => authors.push(a));
      (r.series || []).forEach(s => series.push({ ...s, lib: l.id }));
      (r.narrators || []).forEach(n => narrators.push(n.name));
    }
    if (authors.length) html += `<section class="sec"><h2>Authors</h2><div class="row" style="--w:130px">${authors.map(personCard).join('')}</div></section>`;
    if (books.length) html += `<section class="sec"><h2>Books</h2><div class="grid">${cards(books)}</div></section>`;
    if (pods.length) html += `<section class="sec"><h2>Podcasts</h2><div class="grid">${cards(pods)}</div></section>`;
    if (series.length) html += `<section class="sec"><h2>Series</h2><div class="chips">${series.map(s => `<a class="chip" href="#/series/${encodeURIComponent(s.lib)}/${encodeURIComponent((s.series || s).id)}">${esc((s.series || s).name)}</a>`).join('')}</div></section>`;
    if (narrators.length) html += `<section class="sec"><h2>Read by</h2><div class="chips">${[...new Set(narrators)].map(n => `<span class="chip">${esc(n)}</span>`).join('')}</div></section>`;
    return html || `<div class="empty" style="margin-top:24px"><b>Nothing found for “${esc(q)}”</b>Try part of the title or the author's surname.</div>`;
  },

  async listening(){
    const [going, ...fin] = await Promise.all([
      abs('/api/me/items-in-progress', { params: { limit: 100 } }).catch(() => ({ libraryItems: [] })),
      ...libs.filter(l => l.mediaType === 'book').map(l => abs(`/api/libraries/${l.id}/items`, { params: { filter: 'progress.' + b64('finished'), sort: 'progress', desc: 1, limit: 24 } }).catch(() => ({ results: [] }))),
    ]);
    const items = going.libraryItems || [];
    const done = fin.flatMap(f => f.results || []);
    return `<div class="toolbar" style="padding-top:12px"><div class="l"><h2>In progress</h2><span class="sub">What you're listening to and reading, here and on your phone</span></div></div>
      ${items.length ? `<div class="grid">${items.map(it => card(it, { ep: isPod(it) ? it.recentEpisode : null, sub: leftOf(it, isPod(it) && it.recentEpisode ? it.recentEpisode.id : null) || authorOf(it) })).join('')}</div>`
        : `<div class="empty">${icon('headphones')}<b>Nothing on the go</b>Start a book and it'll be here, wherever you left off.</div>`}
      ${done.length ? `<section class="sec"><h2>Finished</h2><div class="grid">${cards(done)}</div></section>` : ''}`;
  },

  async add(libId){
    const lib = libOf(libId);
    if (!lib || lib.mediaType !== 'podcast') return `<div class="empty">Podcasts are added to a podcasts library.</div>`;
    if (!may('upload')) return `<div class="empty">Only the main account can add podcasts.</div>`;
    return `<div class="toolbar" style="padding-top:12px"><div class="l"><h2>Add a podcast</h2><span class="sub">New episodes download to the PC by themselves, so they're ready to play anywhere.</span></div></div>
      <form class="line" id="podFind"><label class="field" style="flex:1 1 320px">Find a podcast<input id="podQ" placeholder="Name of the podcast" autocomplete="off" required></label><button class="primary" type="submit">Search</button></form>
      <div class="opts" id="podRes"></div>
      <details class="set" style="max-width:none"><summary style="cursor:pointer">Have its RSS address?</summary>
        <form class="line" id="podRss" style="margin-top:12px"><label class="field" style="flex:1 1 320px">RSS feed address<input id="podUrl" type="url" placeholder="https://…" required></label><button class="ghost small" type="submit">Add</button></form></details>`;
  },

  async settings(){
    const sp = [0.8, 1, 1.1, 1.2, 1.25, 1.3, 1.5, 1.75, 2];
    return `<div class="toolbar" style="padding-top:12px"><h2>Settings</h2></div>
      <section class="set"><h2>You</h2>
        <label class="field">Your name<input id="sName" value="${esc(settings.name)}" placeholder="${esc(auth.user.username)}"></label>
        <div class="field">Colour<div class="swatches">${ACCENTS.map(([c, n]) => `<button class="sw${settings.accent === c ? ' on' : ''}" style="background:${c}" data-accent="${c}" aria-label="${n}">${settings.accent === c ? icon('check') : ''}</button>`).join('')}</div></div>
      </section>
      <section class="set"><h2>Listening</h2>
        <div class="field">Speed for new books<div class="seg" data-seg="speed">${sp.map(v => `<button data-v="${v}" class="${settings.speed === v ? 'on' : ''}">${v}×</button>`).join('')}</div></div>
        <div class="field">Skip back<div class="seg" data-seg="back">${[10, 15, 30, 60].map(v => `<button data-v="${v}" class="${settings.back === v ? 'on' : ''}">${v}s</button>`).join('')}</div></div>
        <div class="field">Skip forward<div class="seg" data-seg="fwd">${[15, 30, 45, 60].map(v => `<button data-v="${v}" class="${settings.fwd === v ? 'on' : ''}">${v}s</button>`).join('')}</div></div>
        <p>Where you are in a book is saved on the PC every few seconds, so you can carry on in the Audiobookshelf phone app or on another screen.</p>
      </section>
      <section class="set"><h2>Reading</h2>
        <div class="field">Page colour<div class="seg" data-seg="rtheme">${[['dark', 'Dark'], ['sepia', 'Sepia'], ['light', 'Light']].map(([v, n]) => `<button data-v="${v}" class="${settings.rtheme === v ? 'on' : ''}">${n}</button>`).join('')}</div></div>
        <div class="field">Text size<div class="seg" data-seg="rsize">${[80, 90, 100, 115, 130, 150].map(v => `<button data-v="${v}" class="${settings.rsize === v ? 'on' : ''}">${v}%</button>`).join('')}</div></div>
        <div class="field">Font<div class="seg" data-seg="rfont">${[['serif', 'Book'], ['sans', 'Plain'], ['publisher', 'As published']].map(([v, n]) => `<button data-v="${v}" class="${settings.rfont === v ? 'on' : ''}">${n}</button>`).join('')}</div></div>
      </section>
      ${isAdmin() ? `<section class="set"><h2>Library</h2>
        <p>New books dropped in the inbox are filed within 5 minutes and show up here by themselves. If something's missing, look again now.</p>
        <div class="line"><button class="ghost small" id="sScan">${icon('refresh')}Look for new books now</button></div></section>` : ''}
      <section class="set"><h2>On your phone</h2>
        <p>Open Clio on your phone (its Tailscale address is on Olympus's Addresses page), then <b>⋮ → Add to Home screen</b>. For listening offline, the <b>Audiobookshelf</b> app can download books, and it keeps your place in step with Clio.</p></section>
      <section class="set"><h2>Account</h2><p>Signed in as <b>${esc(auth.user.username)}</b>${isAdmin() ? ' (main account)' : ''}.</p>
        <div class="line"><button class="ghost small" id="sOut">${icon('logout')}Sign out</button></div></section>`;
  },
};
const libState = {};
const current = { item: null };
function seqOf(it, seriesId){
  const s = (meta(it).series || []).find(x => !seriesId || x.id === seriesId);
  return s && s.sequence ? `Book ${s.sequence}` : authorOf(it);
}
function chapterName(it, t){
  const ch = (it.media && it.media.chapters) || [];
  const c = ch.find(c => t >= c.start && t < c.end);
  return c ? c.title : '';
}

function bookPage(it){
  const m = meta(it), med = it.media || {}, p = prog[it.id] || {};
  const listen = hasAudio(it), read = hasBook(it), fin = !!p.isFinished;
  const started = (p.currentTime || 0) > 0 && !fin;
  const pc = pctOf(it), left = leftOf(it);
  const authors = (m.authors || []).map(a => `<a href="#/author/${encodeURIComponent(a.id)}">${esc(a.name)}</a>`).join(', ') || esc(m.authorName || '');
  const series = (m.series || []).map(s => `<a href="#/series/${encodeURIComponent(it.libraryId)}/${encodeURIComponent(s.id)}">${esc(s.name)}${s.sequence ? ' · book ' + esc(s.sequence) : ''}</a>`).join(', ');
  const chapters = med.chapters || [];
  const fmt = bookFormat(it);
  const tall = !listen && read;
  return `<section class="hero">
      <div class="bd" style="background-image:url('${coverOf(it, 200)}')"></div>
      <div class="big${tall ? ' tall' : ''}">${fallbackCover(it)}${tall ? img(coverOf(it, 600), m.title) : sqImg(coverOf(it, 600), m.title)}</div>
      <div class="meta">
        <span class="kind">${esc(kindOf(it))}</span>
        <h1>${esc(m.title)}</h1>
        ${m.subtitle ? `<span class="by" style="opacity:.85">${esc(m.subtitle)}</span>` : ''}
        ${authors ? `<span class="by">by ${authors}</span>` : ''}
        <div class="facts">
          ${m.narratorName ? `<span>Read by ${esc(m.narratorName)}</span>` : ''}
          ${listen && med.duration ? `<span>${dur(med.duration)}</span>` : ''}
          ${m.publishedYear ? `<span>${esc(m.publishedYear)}</span>` : ''}
          ${read && fmt ? `<span class="badge">${esc(fmt.toUpperCase())}</span>` : ''}
          ${series ? `<span>${series}</span>` : ''}
        </div>
        ${pc && !fin ? `<div class="hbar"><span style="width:${pc}%"></span></div><span class="facts">${esc(left)}${listen && started ? ' · ' + esc(chapterName(it, p.currentTime)) : ''}</span>` : fin ? `<span class="facts">${icon('check')} Finished${p.finishedAt ? ' ' + esc(when(p.finishedAt).toLowerCase()) : ''}</span>` : ''}
        <div class="actions">
          ${listen ? `<button class="primary" data-play="${esc(it.id)}">${icon('play')}${started ? 'Resume' : fin ? 'Listen again' : 'Listen'}</button>` : ''}
          ${read ? `<button class="${listen ? 'ghost' : 'primary'}" data-read="${esc(it.id)}">${icon('read')}${p.ebookProgress > 0 && !fin ? 'Carry on reading' : 'Read'}</button>` : ''}
          <button class="ghost small${fin ? ' on' : ''}" data-finished="${esc(it.id)}">${icon('check')}${fin ? 'Finished' : 'Mark as finished'}</button>
          ${may('download') ? `<a class="ghost small" href="/abs/api/items/${esc(it.id)}/download?token=${tok()}" download>${icon('dl')}Download</a>` : ''}
          ${may('delete') ? `<button class="ghost small rm" data-remove="${esc(it.id)}">${icon('trash')}Remove</button>` : ''}
        </div>
      </div></section>
    ${m.description ? `<section class="sec"><p class="about" id="about">${esc(plain(m.description))}</p><button class="more" data-more="about">More</button></section>` : ''}
    ${(m.genres || []).length ? `<div class="chips">${m.genres.map(g => `<span class="chip">${esc(g)}</span>`).join('')}</div>` : ''}
    ${listen && chapters.length > 1 ? `<section class="sec"><div class="sechead"><h2>Chapters</h2><span class="sub">${chapters.length}</span></div>
      <div class="list" id="chapList">${chapters.map((c, i) => chapterRow(it, c, i)).join('')}</div></section>` : ''}`;
}
const chapterRow = (it, c, i) => `<button class="li${chapterNow(it.id, c) ? ' now' : ''}" data-play="${esc(it.id)}" data-at="${c.start}" data-ch="${i}">
  <span class="n">${i + 1}</span><span class="t"><b>${esc(c.title || 'Chapter ' + (i + 1))}</b><small>${clock(c.start)}</small></span><span class="r">${dur(c.end - c.start)}</span></button>`;
const chapterNow = (id, c) => PL && PL.id === id && !PL.ep && now() >= c.start && now() < c.end;

function podcastPage(it){
  const m = meta(it), eps = [...((it.media || {}).episodes || [])];
  eps.sort((a, b) => (b.publishedAt || b.addedAt || 0) - (a.publishedAt || a.addedAt || 0));
  return `<section class="hero">
      <div class="bd" style="background-image:url('${coverOf(it, 200)}')"></div>
      <div class="big">${fallbackCover(it)}${sqImg(coverOf(it, 600), m.title)}</div>
      <div class="meta">
        <span class="kind">Podcast</span>
        <h1>${esc(m.title)}</h1>
        ${m.author ? `<span class="by">${esc(m.author)}</span>` : ''}
        <div class="facts"><span>${eps.length} episode${eps.length === 1 ? '' : 's'}</span>${(m.genres || []).slice(0, 3).map(g => `<span>${esc(g)}</span>`).join('')}</div>
        <div class="actions">
          ${eps.length ? `<button class="primary" data-play="${esc(it.id)}" data-ep="${esc((eps.find(e => !(prog[progKey(it.id, e.id)] || {}).isFinished) || eps[0]).id)}">${icon('play')}Play latest</button>` : ''}
          ${may('upload') && m.feedUrl ? `<button class="ghost small" data-checknew="${esc(it.id)}">${icon('refresh')}Look for new episodes</button>` : ''}
          ${may('delete') ? `<button class="ghost small rm" data-remove="${esc(it.id)}">${icon('trash')}Remove</button>` : ''}
        </div>
      </div></section>
    ${m.description ? `<section class="sec"><p class="about" id="about">${esc(plain(m.description))}</p><button class="more" data-more="about">More</button></section>` : ''}
    <section class="sec"><h2>Episodes</h2>
      ${eps.length ? `<div class="list">${eps.map(e => episodeRow(it, e)).join('')}</div>` : `<div class="empty">No episodes downloaded yet.${may('upload') && m.feedUrl ? ' Use “Look for new episodes”.' : ''}</div>`}</section>`;
}
function episodeRow(it, e){
  const p = prog[progKey(it.id, e.id)] || {}, fin = !!p.isFinished;
  const pc = fin ? 100 : Math.round((p.progress || 0) * 100);
  const nowOn = PL && PL.id === it.id && PL.ep === e.id;
  return `<div class="li ep${fin ? ' fin' : ''}${nowOn ? ' now' : ''}">
    <button class="pp" data-play="${esc(it.id)}" data-ep="${esc(e.id)}" aria-label="Play ${esc(e.title)}">${icon(nowOn && !audio.paused ? 'pause' : 'play')}</button>
    <span class="t"><b>${esc(e.title)}</b><small>${esc([when(e.publishedAt || e.addedAt), e.duration ? dur(e.duration) : '', fin ? 'Finished' : p.currentTime ? dur((e.duration || p.duration) - p.currentTime) + ' left' : ''].filter(Boolean).join(' · '))}</small>
      ${e.description ? `<span class="desc">${esc(plain(e.description).slice(0, 300))}</span>` : ''}
      ${pc > 0 && !fin ? `<span class="mini"><span style="width:${pc}%"></span></span>` : ''}</span>
    <button class="x" data-finished="${esc(it.id)}" data-ep="${esc(e.id)}" aria-label="${fin ? 'Mark as not finished' : 'Mark as finished'}" title="${fin ? 'Mark as not finished' : 'Mark as finished'}">${icon(fin ? 'refresh' : 'check')}</button>
    <span class="r"></span></div>`;
}

/* ================= moving between pages ================= */
let renderSeq = 0;
async function render(){
  if (!auth) return;
  const seq = ++renderSeq;
  const parts = (location.hash.replace(/^#\/?/, '') || 'home').split('/');
  const name = routes[parts[0]] ? parts[0] : 'home';
  const key = name === 'library' ? `library/${parts[1]}` : name;
  $$('[data-route]').forEach(a => a.classList.toggle('on', a.dataset.route === key));
  if (name !== 'search' && $('#q').value && document.activeElement !== $('#q')) $('#q').value = '';
  const v = view();
  if (!v.innerHTML || name !== lastRoute) v.innerHTML = '<div class="loading">Loading…</div>';
  let html;
  try { html = await routes[name](...parts.slice(1).map(decodeURIComponent)); }
  catch (e) {
    if (seq !== renderSeq) return;
    html = `<div class="empty" style="margin-top:24px"><b>${e.status === 404 ? 'Not found' : 'Couldn’t load this'}</b>${esc(e.status === 404 ? 'It may have been removed.' : e.message)}<button class="ghost small" onclick="location.reload()">Try again</button></div>`;
  }
  if (seq !== renderSeq) return;
  v.innerHTML = html;
  if (name !== lastRoute) $('#scroller').scrollTop = 0;
  lastRoute = name;
  const after = AFTER[name]; if (after) after(...parts.slice(1).map(decodeURIComponent));
}
let lastRoute = '';
const AFTER = {
  library(id){
    const st = libState[id]; let page = 0;
    const grid = $('#libGrid'), more = $('#libMore');
    async function load(reset){
      if (reset) { page = 0; grid.innerHTML = '<div class="loading">Loading…</div>'; }
      const params = { limit: 60, page, sort: st.sort, desc: ['addedAt', 'progress', 'media.duration', 'media.metadata.publishedYear'].includes(st.sort) ? 1 : 0, minified: 1 };
      if (st.show !== 'all') params.filter = 'progress.' + b64(st.show);
      let r;
      try { r = await abs(`/api/libraries/${id}/items`, { params }); } catch (e) { grid.innerHTML = `<div class="empty">${esc(e.message)}</div>`; return; }
      if (!grid.isConnected) return;
      const items = r.results || [];
      if (reset) { grid.innerHTML = ''; grid.dataset.tall = tallFor(items) ? '1' : ''; }
      grid.insertAdjacentHTML('beforeend', items.map(it => card(it, { tall: grid.dataset.tall === '1' })).join(''));
      if (reset && !items.length) grid.innerHTML = `<div class="empty" style="grid-column:1/-1">${st.show === 'all' ? `${icon(libIcon(libOf(id)))}<b>Nothing in here yet</b>Drop books onto this page, or into your Mythstead inbox, and they're filed for you.` : 'Nothing like that.'}</div>`;
      $('#libCount').textContent = `${r.total} ${libOf(id).mediaType === 'podcast' ? 'podcast' : 'book'}${r.total === 1 ? '' : 's'}`;
      page++;
      more.classList.toggle('hidden', page * 60 >= r.total);
    }
    $('#libSort').onchange = (e) => { st.sort = e.target.value; load(true); };
    $$('[data-show]').forEach(b => b.onclick = () => { st.show = b.dataset.show; $$('[data-show]').forEach(x => { x.classList.toggle('on', x === b); x.setAttribute('aria-selected', x === b); }); load(true); });
    more.onclick = () => load(false);
    load(true);
  },
  settings(){
    $('#sName').onchange = (e) => { settings.name = e.target.value.trim(); saveSettings(); toast('Saved'); };
    $$('[data-accent]').forEach(b => b.onclick = () => { settings.accent = b.dataset.accent; saveSettings(); render(); });
    $$('[data-seg]').forEach(seg => seg.querySelectorAll('button').forEach(b => b.onclick = () => {
      const k = seg.dataset.seg, v = b.dataset.v;
      settings[k] = isNaN(+v) ? v : +v; saveSettings();
      seg.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b));
      if (k === 'speed' && PL) setSpeed(settings.speed);
      if (k.startsWith('r') && R.rendition) lookBook();
    }));
    const scan = $('#sScan');
    if (scan) scan.onclick = async () => {
      scan.disabled = true;
      try { await Promise.all(libs.map(l => abs(`/api/libraries/${l.id}/scan`, { method: 'POST' }))); toast('Looking now. New books show up in a minute or two.'); }
      catch (e) { toast(e.message); }
      scan.disabled = false;
    };
    $('#sOut').onclick = () => logout();
  },
  add(libId){ bindAddPodcast(libId); },
};

/* ================= buttons anywhere on the page ================= */
document.addEventListener('click', async (e) => {
  const t = e.target.closest('[data-play],[data-read],[data-finished],[data-remove],[data-more],[data-checknew]');
  if (!t) return;
  e.preventDefault();
  if (t.dataset.more) { const el = document.getElementById(t.dataset.more); const full = el.classList.toggle('full'); t.textContent = full ? 'Less' : 'More'; return; }
  if (t.dataset.play) {
    const at = t.dataset.at != null ? +t.dataset.at : null;
    if (PL && PL.id === t.dataset.play && (PL.ep || null) === (t.dataset.ep || null) && at == null) { togglePlay(); return; }
    try { await startListening(t.dataset.play, { ep: t.dataset.ep || null, at }); } catch (err) { toast(err.message || 'Couldn’t start that.'); }
    return;
  }
  if (t.dataset.read) { openBook(t.dataset.read); return; }
  if (t.dataset.finished) {
    const id = t.dataset.finished, ep = t.dataset.ep || null, k = progKey(id, ep);
    const was = !!(prog[k] || {}).isFinished;
    try {
      await abs(`/api/me/progress/${id}${ep ? '/' + ep : ''}`, { method: 'PATCH', body: { isFinished: !was } });
      prog[k] = { ...(prog[k] || {}), isFinished: !was, finishedAt: was ? null : Date.now(), currentTime: was ? 0 : (prog[k] || {}).currentTime };
      if (!was) toast(ep ? 'Marked as played' : 'Marked as finished');
      render();
    } catch (err) { toast(err.message); }
    return;
  }
  if (t.dataset.remove) {
    // two steps: the first press asks, the second removes the book and its files from the PC
    if (!t.classList.contains('sure')) {
      t.classList.add('sure'); t.innerHTML = `${icon('trash')}Remove from the PC?`;
      setTimeout(() => { if (t.isConnected) { t.classList.remove('sure'); t.innerHTML = `${icon('trash')}Remove`; } }, 5000);
      return;
    }
    t.disabled = true;
    try {
      if (PL && PL.id === t.dataset.remove) stopPlayer(true);
      await abs(`/api/items/${t.dataset.remove}`, { method: 'DELETE', params: { hard: 1 } });
      toast('Removed'); history.length > 1 ? history.back() : (location.hash = '#/home');
    } catch (err) { t.disabled = false; toast(err.status === 403 ? 'Only the main account can remove books.' : err.message); }
    return;
  }
  if (t.dataset.checknew) {
    t.disabled = true;
    try {
      const r = await abs(`/api/podcasts/${t.dataset.checknew}/checknew`, { params: { limit: 3 } });
      const n = (r.episodes || []).length;
      toast(n ? `Downloading ${n} new episode${n === 1 ? '' : 's'}. They'll show here in a minute.` : 'No new episodes.');
    } catch (err) { toast(err.message); }
    t.disabled = false;
  }
});

/* ================= adding a podcast ================= */
function bindAddPodcast(libId){
  const res = $('#podRes');
  $('#podFind').onsubmit = async (e) => {
    e.preventDefault();
    res.innerHTML = '<div class="loading">Searching…</div>';
    try {
      const list = await abs('/api/search/podcast', { params: { term: $('#podQ').value.trim() } });
      if (!Array.isArray(list) || !list.length) { res.innerHTML = '<div class="empty">No podcasts found with that name.</div>'; return; }
      res.innerHTML = list.slice(0, 15).map((p, i) => `<div class="found">${p.cover ? `<img src="${esc(p.cover)}" alt="" referrerpolicy="no-referrer">` : '<span class="noimg"></span>'}
        <span class="t"><b>${esc(p.title)}</b><small>${esc([p.artistName, p.trackCount ? p.trackCount + ' episodes' : '', (p.genres || [])[0]].filter(Boolean).join(' · '))}</small></span>
        <button class="ghost small" data-addpod="${i}">${icon('plus')}Add</button></div>`).join('');
      res.querySelectorAll('[data-addpod]').forEach(b => b.onclick = () => addPodcast(libId, list[+b.dataset.addpod], b));
    } catch (err) { res.innerHTML = `<div class="empty">${esc(err.status === 500 ? 'Couldn’t search just now. Is the PC online?' : err.message)}</div>`; }
  };
  $('#podRss').onsubmit = (e) => { e.preventDefault(); addPodcast(libId, { feedUrl: $('#podUrl').value.trim() }, e.submitter); };
}
const safeName = (s) => String(s || '').replace(/[\/\?<>\\:\*\|"]/g, '').replace(/[\x00-\x1f\x80-\x9f]/g, '').replace(/^\.+$/, '').replace(/[. ]+$/, '').trim().slice(0, 120) || 'Podcast';
async function addPodcast(libId, found, btn){
  if (btn) { btn.disabled = true; btn.textContent = 'Adding…'; }
  try {
    const feed = await abs('/api/podcasts/feed', { method: 'POST', body: { rssFeed: found.feedUrl } });
    const pm = (feed.podcast || {}).metadata || {};
    const lib = await abs(`/api/libraries/${libId}`);
    const folder = (lib.folders || [])[0];
    if (!folder) throw new Error('That library has no folder on the PC.');
    const title = found.title || pm.title;
    const body = {
      path: folder.fullPath.replace(/\/+$/, '') + '/' + safeName(title), folderId: folder.id, libraryId: libId,
      media: {
        metadata: { title, author: found.artistName || pm.author || '', description: found.description || pm.descriptionPlain || '', releaseDate: found.releaseDate || '',
          genres: found.genres || pm.categories || [], feedUrl: found.feedUrl || pm.feedUrl, imageUrl: found.cover || pm.image || '', itunesPageUrl: found.pageUrl || '',
          itunesId: found.id || '', itunesArtistId: found.artistId || '', language: found.language || pm.language || '', explicit: !!found.explicit, type: found.type || pm.type || 'episodic' },
        autoDownloadEpisodes: true,
      },
    };
    const item = await abs('/api/podcasts', { method: 'POST', body });
    // the three newest episodes now; new ones arrive by themselves from here on
    const eps = ((feed.podcast || {}).episodes || []).slice().sort((a, b) => (b.publishedAt || 0) - (a.publishedAt || 0)).slice(0, 3);
    if (eps.length) await abs(`/api/podcasts/${item.id}/download-episodes`, { method: 'POST', body: eps }).catch(() => {});
    toast(`Added ${title}. Its newest episodes are downloading.`);
    location.hash = '#/item/' + encodeURIComponent(item.id);
  } catch (err) {
    if (btn) { btn.disabled = false; btn.innerHTML = `${icon('plus')}Add`; }
    toast(/exists/i.test(err.message) ? 'That podcast is already in your library.' : (err.message || 'Couldn’t add that podcast.'));
  }
}

/* ================= the sheet: speed, sleep, chapters, contents ================= */
const sheet = $('#sheet');
function openSheet(title, html){ $('#sheetTitle').textContent = title; $('#sheetBody').innerHTML = html; if (!sheet.open) sheet.showModal(); }
function closeSheet(){ if (sheet.open) sheet.close(); }
$('#sheetClose').onclick = closeSheet;
sheet.addEventListener('click', (e) => { if (e.target === sheet) closeSheet(); });

/* ================= listening =================
   One Audiobookshelf "listening session" per book: it says where to start (your place, from any device) and
   which files make up the book; every 15 seconds Clio tells it where you are, so the phone app picks up from there. */
const audio = new Audio();
audio.preload = 'auto';
let PL = null;          // { id, ep, sid, item, tracks, chapters, duration, ti, title, by, listened, lastSync }
const now = () => PL ? (PL.tracks[PL.ti] ? PL.tracks[PL.ti].startOffset : 0) + (audio.currentTime || 0) : 0;
const MIMES = ['audio/mpeg', 'audio/mp4', 'audio/x-m4a', 'audio/aac', 'audio/ogg', 'audio/flac', 'audio/webm', 'audio/wav', 'audio/opus'].filter(t => audio.canPlayType(t));
const mediaUrl = (u) => '/abs' + u + (u.includes('?') ? '&' : '?') + 'token=' + tok();
const speeds = store.get('speeds', {});     // a speed you chose for a particular book
const speedOf = (id) => speeds[id] || settings.speed || 1;

async function openSession(id, ep){
  const body = { deviceInfo: { clientName: 'Clio', clientVersion: '1.0.0', deviceId, manufacturer: '', model: deviceName() },
    forceDirectPlay: true, forceTranscode: false, mediaPlayer: 'html5', supportedMimeTypes: MIMES };
  return abs(`/api/items/${id}/play${ep ? '/' + ep : ''}`, { method: 'POST', body });
}
async function startListening(id, { ep=null, at=null, autoplay=true } = {}){
  await closeSession();
  const s = await openSession(id, ep);
  const item = s.libraryItem || (await abs(`/api/items/${id}`, { params: { expanded: 1 } }));
  const epObj = ep ? ((item.media || {}).episodes || []).find(e => e.id === ep) : null;
  const tracks = (s.audioTracks || []).map(t => ({ ...t, startOffset: t.startOffset || 0, duration: t.duration || 0 }));
  if (!tracks.length) throw new Error('This book has no audio Clio can play.');
  PL = { id, ep, sid: s.id, item, tracks, ti: -1, duration: s.duration || tracks.reduce((n, t) => n + t.duration, 0),
    chapters: (s.chapters && s.chapters.length ? s.chapters : (epObj && epObj.chapters && epObj.chapters.length ? epObj.chapters : null)) || [{ start: 0, end: s.duration, title: epObj ? epObj.title : titleOf(item) }],
    title: epObj ? epObj.title : (s.displayTitle || titleOf(item)), by: epObj ? titleOf(item) : (s.displayAuthor || authorOf(item)),
    listened: 0, lastSync: Date.now() };
  store.set('last', { id, ep });
  let start = at != null ? at : (s.currentTime || 0);
  if (at == null && (start >= PL.duration - 5 || (prog[progKey(id, ep)] || {}).isFinished)) start = 0;    // finished: from the top
  audio.playbackRate = speedOf(id);
  showBar();
  await seekTo(start, autoplay);
  paintMediaSession();
}
function trackAt(t){ const i = PL.tracks.findIndex(tr => t < tr.startOffset + tr.duration - 0.05); return i < 0 ? PL.tracks.length - 1 : i; }
function loaded(){
  return new Promise((ok, no) => {
    const done = () => { audio.removeEventListener('loadedmetadata', done); audio.removeEventListener('error', bad); clearTimeout(tm); ok(); };
    const bad = () => { audio.removeEventListener('loadedmetadata', done); audio.removeEventListener('error', bad); clearTimeout(tm); no(new Error('Couldn’t load the audio.')); };
    const tm = setTimeout(done, 15000);
    audio.addEventListener('loadedmetadata', done); audio.addEventListener('error', bad);
  });
}
async function seekTo(t, autoplay=!audio.paused){
  if (!PL) return;
  t = clamp(0, t, Math.max(0, PL.duration - 0.3));
  const i = trackAt(t), tr = PL.tracks[i];
  if (i !== PL.ti || !audio.src) {
    PL.ti = i; audio.src = mediaUrl(tr.contentUrl);
    const rate = audio.playbackRate; await loaded(); audio.playbackRate = rate;
  }
  audio.currentTime = Math.max(0, t - tr.startOffset);
  if (autoplay) await audio.play().catch(() => toast('Press play to start.'));
  paintPlayer(true);
}
function togglePlay(force){
  if (!PL) { resumeLast(); return; }
  if (!PL.sid && (force == null || force)) { startListening(PL.id, { ep: PL.ep }).catch(e => toast(e.message)); return; }   // finished, or stopped: a fresh start
  const play = force != null ? force : audio.paused;
  if (play) {
    // been away a while? The phone app may have moved on since: pick up from the furthest point
    if (PL.pausedAt && Date.now() - PL.pausedAt > 5 * 60000) return catchUp().then(() => audio.play()).catch(() => audio.play().catch(() => {}));
    audio.play().catch(() => {});
  } else audio.pause();
}
async function catchUp(){
  PL.pausedAt = 0;
  try {
    const p = await abs(`/api/me/progress/${PL.id}${PL.ep ? '/' + PL.ep : ''}`);
    if (p && p.currentTime && Math.abs(p.currentTime - now()) > 20 && p.lastUpdate > PL.lastSync + 2000) {
      await seekTo(p.currentTime, false); toast(`Picked up where you left off on another device: ${clock(p.currentTime)}`);
    }
    await openSession(PL.id, PL.ep).then(s => { PL.sid = s.id; }).catch(() => {});
  } catch {}
}
async function resumeLast(){
  const last = store.get('last'); if (!last) return;
  try { await startListening(last.id, { ep: last.ep }); } catch (e) { toast(e.message); }
}
const skip = (s) => PL && seekTo(now() + s);
function chapIdx(t=now()){ if (!PL) return -1; const i = PL.chapters.findIndex(c => t >= c.start && t < c.end); return i < 0 ? PL.chapters.length - 1 : i; }
function prevChapter(){ if (!PL) return; const i = chapIdx(), c = PL.chapters[i]; seekTo(now() - c.start > 4 || i === 0 ? c.start : PL.chapters[i - 1].start); }
function nextChapter(){ if (!PL) return; const i = chapIdx(); if (i < PL.chapters.length - 1) seekTo(PL.chapters[i + 1].start); }
function setSpeed(v){ audio.playbackRate = v; if (PL) { speeds[PL.id] = v; store.set('speeds', speeds); } paintPlayer(); }

audio.addEventListener('ended', async () => {
  if (!PL) return;
  if (PL.ti < PL.tracks.length - 1) { await seekTo(PL.tracks[PL.ti + 1].startOffset, true); return; }
  // the end of the book
  const { id, ep } = PL;
  await syncNow(PL.duration);
  try { await abs(`/api/me/progress/${id}${ep ? '/' + ep : ''}`, { method: 'PATCH', body: { isFinished: true } }); prog[progKey(id, ep)] = { ...(prog[progKey(id, ep)] || {}), isFinished: true }; } catch {}
  toast(ep ? 'Episode finished' : 'You’ve finished the book');
  await closeSession(); paintPlayer(true);
  if (/^#\/item\//.test(location.hash)) render();
});
audio.addEventListener('play', () => { if (PL) PL.pausedAt = 0; paintPlayer(true); });
audio.addEventListener('pause', () => { if (PL) PL.pausedAt = Date.now(); paintPlayer(true); if (PL && !audio.ended) syncNow(); });
audio.addEventListener('timeupdate', () => paintPlayer());
audio.addEventListener('ratechange', () => paintPlayer());
// the sign-in on the audio's address lasts an hour; if it runs out mid-book, renew it and carry on from the same place
let mediaRetry = 0;
audio.addEventListener('error', async () => {
  if (!PL || !audio.src || Date.now() - mediaRetry < 10000) return;
  mediaRetry = Date.now();
  const at = now(), play = !audio.paused || PL.wantPlay;
  try { await refreshTokens(); PL.ti = -1; await seekTo(at, play); } catch { toast('Lost the connection to the PC.'); }
});

// every second while playing: count the time, keep the place, mind the sleep timer
setInterval(() => {
  if (!PL || audio.paused) return;
  PL.listened++;
  if (PL.listened >= 15) syncNow();
  tickSleep();
}, 1000);
async function syncNow(at){
  if (!PL || !PL.sid) return;
  const body = { currentTime: at != null ? at : now(), timeListened: PL.listened, duration: PL.duration };
  PL.listened = 0; PL.lastSync = Date.now();
  const k = progKey(PL.id, PL.ep); prog[k] = { ...(prog[k] || {}), currentTime: body.currentTime, duration: PL.duration, progress: body.currentTime / (PL.duration || 1), lastUpdate: Date.now() };
  try { await abs(`/api/session/${PL.sid}/sync`, { method: 'POST', body }); }
  catch (e) {
    if (e.status === 404 && PL) { try { const s = await openSession(PL.id, PL.ep); PL.sid = s.id; } catch {} }   // the PC restarted: a new session, same place
  }
}
async function closeSession(keepalive=false){
  if (!PL || !PL.sid) return;
  const sid = PL.sid, body = { currentTime: now(), timeListened: PL.listened, duration: PL.duration };
  PL.sid = null; PL.listened = 0;
  try { await abs(`/api/session/${sid}/close`, { method: 'POST', body, keepalive }); } catch {}
}
function stopPlayer(quiet=false){
  if (PL && !quiet) closeSession();
  audio.pause(); audio.removeAttribute('src'); audio.load();
  PL = null; clearSleep();
  $('#bar').classList.add('hidden'); $('#full').classList.add('hidden');
}
addEventListener('pagehide', () => { if (PL && PL.sid) closeSession(true); });
document.addEventListener('visibilitychange', () => { if (document.hidden && PL && !audio.paused) syncNow(); });

/* sleep timer: minutes, or the end of this chapter; the last ten seconds fade out */
let SL = null;      // { until } or { chapter: index }
function setSleep(v){
  clearSleep();
  if (v === 'chapter' && PL) SL = { chapter: chapIdx() };
  else if (+v > 0) SL = { until: Date.now() + v * 60000 };
  paintPlayer(true);
}
function clearSleep(){ SL = null; audio.volume = 1; }
function tickSleep(){
  if (!SL) return;
  let left;
  if (SL.chapter != null) { const c = PL.chapters[SL.chapter]; left = c ? (c.end - now()) / audio.playbackRate : 0; if (chapIdx() !== SL.chapter) left = 0; }
  else left = (SL.until - Date.now()) / 1000;
  if (left <= 10) audio.volume = clamp(0, left / 10, 1);
  if (left <= 0) { audio.pause(); clearSleep(); if (PL && SL === null) toast('Sleep timer: paused'); }
  paintSleep();
}
function sleepLabel(){
  if (!SL) return 'Sleep';
  if (SL.chapter != null) return 'End of chapter';
  const m = Math.max(0, Math.ceil((SL.until - Date.now()) / 60000)); return `${m} min`;
}
const paintSleep = () => $$('[data-sleep]').forEach(e => { e.textContent = sleepLabel(); e.parentNode.classList.toggle('on', !!SL); });

/* painting the bar and the full screen */
let lastPaint = 0;
function showBar(){ $('#bar').classList.remove('hidden'); }
function paintPlayer(force=false){
  if (!PL) return;
  if (!force && Date.now() - lastPaint < 400) return;
  lastPaint = Date.now();
  const t = now(), ci = chapIdx(t), c = PL.chapters[ci] || { start: 0, end: PL.duration, title: '' };
  const multi = PL.chapters.length > 1;
  const inCh = t - c.start, chLen = Math.max(1, c.end - c.start), rate = audio.playbackRate || 1;
  const coverSmall = coverOf(PL.item, 200), coverBig = coverOf(PL.item, 800);
  const art = $('#npArt'); if (art.dataset.src !== PL.id + coverSmall) { art.dataset.src = PL.id + coverSmall; art.innerHTML = fallbackCover(PL.item) + img(coverSmall, PL.title); }
  $('#npTitle').textContent = PL.title;
  $('#npSub').textContent = multi ? `${c.title} · ${PL.by}` : PL.by;
  $$('[data-t=cur]').forEach(e => e.textContent = clock(inCh));
  $$('[data-t=left]').forEach(e => e.textContent = '-' + clock((chLen - inCh) / rate));
  $$('[data-seek]').forEach(s => { if (document.activeElement !== s) { s.value = Math.round(inCh / chLen * 1000); s.style.setProperty('--p', (inCh / chLen * 100) + '%'); } });
  $$('[data-act=toggle]').forEach(b => { b.innerHTML = icon(audio.paused ? 'play' : 'pause'); b.setAttribute('aria-label', audio.paused ? 'Play' : 'Pause'); });
  $$('[data-speed]').forEach(e => { e.textContent = (+rate.toFixed(2)) + '×'; e.parentNode.classList.toggle('on', rate !== 1); });
  paintSleep();
  $$('[data-act=prevch],[data-act=nextch]').forEach(b => b.disabled = !multi);
  if (!$('#full').classList.contains('hidden')) {
    const fa = $('#fullArt'); if (fa.dataset.src !== PL.id + coverBig) { fa.dataset.src = PL.id + coverBig; fa.innerHTML = fallbackCover(PL.item) + sqImg(coverBig, PL.title); $('#fullBd').style.backgroundImage = coverSmall ? `url('${coverSmall}')` : 'none'; }
    $('#fullTitle').textContent = PL.title; $('#fullBy').textContent = PL.by;
    $('#fullChap').textContent = multi ? `${c.title} · ${ci + 1} of ${PL.chapters.length}` : '';
    $('#fullWhere').textContent = PL.ep ? 'Podcast' : kindOf(PL.item);
    $('#fullBook').href = '#/item/' + encodeURIComponent(PL.id);
    $('#fullWhole').textContent = `${Math.floor(t / PL.duration * 100)}% · ${dur((PL.duration - t) / rate)} left in the ${PL.ep ? 'episode' : 'book'}`;
    $('#fullRead').classList.toggle('hidden', !hasBook(PL.item));
  }
  if (force) {
    // keep the chapter list and episode list on the page in step
    $$('#chapList .li').forEach((row, i) => row.classList.toggle('now', PL.id === (current.item || {}).id && !PL.ep && i === ci));
    $$('.ep').forEach(row => { const b = row.querySelector('[data-ep]'); const on = b && PL.ep === b.dataset.ep && PL.id === b.dataset.play; row.classList.toggle('now', !!on); if (b) b.innerHTML = icon(on && !audio.paused ? 'pause' : 'play'); });
    if ('mediaSession' in navigator) { navigator.mediaSession.playbackState = audio.paused ? 'paused' : 'playing'; paintMediaSession(); }
  }
  if ('mediaSession' in navigator && navigator.mediaSession.setPositionState && c.end > c.start) {
    try { navigator.mediaSession.setPositionState({ duration: chLen, position: clamp(0, inCh, chLen), playbackRate: rate }); } catch {}
  }
}
let msKey = '';
function paintMediaSession(){
  if (!PL || !('mediaSession' in navigator)) return;
  const c = PL.chapters[chapIdx()] || {}, key = PL.id + (PL.ep || '') + (c.title || '');
  if (key === msKey) return; msKey = key;
  const multi = PL.chapters.length > 1;
  navigator.mediaSession.metadata = new MediaMetadata({ title: multi ? c.title : PL.title, artist: PL.by, album: PL.title,
    artwork: [{ src: location.origin + coverOf(PL.item, 512), sizes: '512x512', type: 'image/jpeg' }] });
}
if ('mediaSession' in navigator) {
  const h = { play: () => togglePlay(true), pause: () => togglePlay(false), seekbackward: () => skip(-settings.back), seekforward: () => skip(settings.fwd),
    previoustrack: prevChapter, nexttrack: nextChapter, seekto: (d) => { if (PL) { const c = PL.chapters[chapIdx()]; seekTo(c.start + d.seekTime); } } };
  for (const [k, fn] of Object.entries(h)) { try { navigator.mediaSession.setActionHandler(k, fn); } catch {} }
}

/* the controls (the same ones on the bar and the full screen) */
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-act]'); if (!b) return;
  switch (b.dataset.act) {
    case 'toggle': togglePlay(); break;
    case 'back': skip(-settings.back); break;
    case 'fwd': skip(settings.fwd); break;
    case 'prevch': prevChapter(); break;
    case 'nextch': nextChapter(); break;
    case 'speed': speedSheet(); break;
    case 'sleep': sleepSheet(); break;
    case 'chapters': chapterSheet(); break;
    case 'readthis': if (PL) { const id = PL.id; closeFull(); openBook(id); } break;
  }
});
$$('[data-seek]').forEach(s => {
  s.addEventListener('input', () => { s.style.setProperty('--p', (s.value / 10) + '%'); if (PL) { const c = PL.chapters[chapIdx()]; $$('[data-t=cur]').forEach(e => e.textContent = clock(s.value / 1000 * (c.end - c.start))); } });
  s.addEventListener('change', () => { if (!PL) return; const c = PL.chapters[chapIdx()]; seekTo(c.start + s.value / 1000 * (c.end - c.start)); s.blur(); });
});
function speedSheet(){
  const cur = +(audio.playbackRate || 1).toFixed(2);
  openSheet('Speed', `<div class="opts">${[0.8, 0.9, 1, 1.1, 1.2, 1.25, 1.3, 1.4, 1.5, 1.75, 2, 2.5].map(v => `<button class="opt${cur === v ? ' on' : ''}" data-v="${v}">${v}×${v === 1 ? ' · normal' : ''}${cur === v ? icon('check') : ''}</button>`).join('')}</div><p>Clio remembers the speed for each book.</p>`);
  $$('#sheetBody [data-v]').forEach(b => b.onclick = () => { setSpeed(+b.dataset.v); closeSheet(); });
}
function sleepSheet(){
  const multi = PL && PL.chapters.length > 1;
  openSheet('Sleep timer', `<div class="opts">${[[5, '5 minutes'], [10, '10 minutes'], [15, '15 minutes'], [30, '30 minutes'], [45, '45 minutes'], [60, 'An hour']].map(([v, n]) => `<button class="opt" data-v="${v}">${n}</button>`).join('')}
    ${multi ? '<button class="opt" data-v="chapter">At the end of this chapter</button>' : ''}${SL ? '<button class="opt on" data-v="0">Turn it off</button>' : ''}</div><p>It fades out gently, then pauses.</p>`);
  $$('#sheetBody [data-v]').forEach(b => b.onclick = () => { setSleep(b.dataset.v === 'chapter' ? 'chapter' : +b.dataset.v); closeSheet(); toast(SL ? `Sleep timer: ${sleepLabel().toLowerCase()}` : 'Sleep timer off'); });
}
function chapterSheet(){
  if (!PL) return;
  const ci = chapIdx();
  openSheet(PL.chapters.length > 1 ? 'Chapters' : PL.title, `<div class="list">${PL.chapters.map((c, i) => `<button class="li${i === ci ? ' now' : ''}" data-chap="${i}"><span class="n">${i + 1}</span><span class="t"><b>${esc(c.title || 'Chapter ' + (i + 1))}</b><small>${clock(c.start)}</small></span><span class="r">${dur(c.end - c.start)}</span></button>`).join('')}</div>`);
  const on = $('#sheetBody .now'); if (on) on.scrollIntoView({ block: 'center' });
  $$('#sheetBody [data-chap]').forEach(b => b.onclick = () => { seekTo(PL.chapters[+b.dataset.chap].start, true); closeSheet(); });
}
function openFull(){ if (!PL) return; $('#full').classList.remove('hidden'); paintPlayer(true); history.pushState({ full: 1 }, ''); }
function closeFull(fromPop=false){ if ($('#full').classList.contains('hidden')) return; $('#full').classList.add('hidden'); if (!fromPop && history.state && history.state.full) history.back(); }
$('#npArt').onclick = openFull; $('#npTxt').onclick = openFull;
$('#npArt').onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openFull(); } };
$('#fullClose').onclick = () => closeFull();
$('#fullBook').onclick = () => closeFull(true);
addEventListener('popstate', () => { closeFull(true); if (!$('#reader').classList.contains('hidden')) closeBook(true); });
// space plays and pauses, the arrows skip (not while typing, or reading)
addEventListener('keydown', (e) => {
  if (e.target.closest('input,textarea,select,[contenteditable]') || sheet.open || !$('#reader').classList.contains('hidden')) return;
  if (e.key === ' ' && PL) { e.preventDefault(); togglePlay(); }
  else if (e.key === 'ArrowLeft' && PL && e.shiftKey) skip(-settings.back);
  else if (e.key === 'ArrowRight' && PL && e.shiftKey) skip(settings.fwd);
  else if (e.key === 'Escape') closeFull();
});

/* ================= reading =================
   E-pubs open right here, page by page, and your place is saved on the PC (so the phone app knows it too).
   PDFs open in the browser's own viewer; other formats (Kindle, comics) can be downloaded. */
const R = { id: null, book: null, rendition: null, saveT: null, total: 0 };
const THEMES = { dark: { bg: '#1f1e1c', fg: '#e8e4dc', link: '#e0a080' }, sepia: { bg: '#f4ecd8', fg: '#433422', link: '#8a4b2a' }, light: { bg: '#ffffff', fg: '#1f1e1c', link: '#a0522d' } };
let libsLoaded = null;
function loadScript(src){ return new Promise((ok, no) => { if (document.querySelector(`script[src="${src}"]`)) return ok(); const s = document.createElement('script'); s.src = src; s.onload = ok; s.onerror = () => no(new Error('Couldn’t load the reader.')); document.head.appendChild(s); }); }
const readerLibs = () => libsLoaded || (libsLoaded = loadScript('/jszip.min.js').then(() => loadScript('/epub.min.js')));
function rmsg(t){ const m = $('#rMsg'); m.innerHTML = t || ''; m.classList.toggle('hidden', !t); }
function paintReaderTheme(){ const th = THEMES[settings.rtheme] || THEMES.dark; const r = $('#reader'); r.style.setProperty('--rbg', th.bg); r.style.setProperty('--rfg', th.fg); }

async function openBook(id){
  closeBook(true);
  const r = $('#reader'); r.classList.remove('hidden'); paintReaderTheme();
  history.pushState({ reader: 1 }, '');
  $('#rTitle').textContent = ''; $('#rWhere').textContent = ''; $('#book').innerHTML = ''; $('#rPct').textContent = ''; $('#rLeft').textContent = '';
  rmsg('Opening the book…');
  let it;
  try { it = await abs(`/api/items/${id}`, { params: { expanded: 1, include: 'progress' } }); } catch (e) { rmsg(esc(e.message)); return; }
  R.id = id; R.item = it;
  $('#rTitle').textContent = titleOf(it); $('#rWhere').textContent = authorOf(it);
  const fmt = bookFormat(it), url = `/abs/api/items/${id}/ebook?token=${tok()}`;
  const epub = fmt === 'epub';
  $('#rToc').classList.toggle('hidden', !epub); $('#rLook').classList.toggle('hidden', !epub);
  $('#rPrev').classList.toggle('hidden', !epub); $('#rNext').classList.toggle('hidden', !epub); $('#rFoot').classList.toggle('hidden', !epub);
  if (fmt === 'pdf') {
    rmsg('');
    $('#book').innerHTML = `<iframe class="pdf" src="${url}" title="${esc(titleOf(it))}" style="width:100%;height:100%"></iframe>`;
    markOpened(it);
    return;
  }
  if (!epub) {
    rmsg(`<div><b>This is a ${esc((fmt || 'book').toUpperCase())} file.</b><br>Clio reads e-pubs and PDFs here. This one opens in a reading app (Kindle, or a comic reader).<br><br><a class="primary" href="${url}" download>${icon('dl')}Download it</a></div>`);
    return;
  }
  try {
    await readerLibs();
    const res = await fetch(url);
    if (!res.ok) throw new Error(res.status === 404 ? 'The book’s file isn’t on the PC any more.' : 'Couldn’t open the book (' + res.status + ').');
    const data = await res.arrayBuffer();
    if (R.id !== id) return;
    R.book = ePub(data);
    R.rendition = R.book.renderTo('book', { width: '100%', height: '100%', flow: 'paginated', spread: 'auto', allowScriptedContent: false });
    lookBook();
    const p = it.userMediaProgress || prog[id] || {};
    await R.rendition.display(p.ebookLocation || undefined).catch(() => R.rendition.display());
    rmsg('');
    R.rendition.on('relocated', (loc) => onPage(loc));
    R.rendition.on('keyup', readerKeys);
    R.rendition.on('click', (e) => { const w = e.view ? e.view.innerWidth : 0, x = e.clientX; if (w && !e.target.closest('a')) { if (x < w * 0.25) R.rendition.prev(); else if (x > w * 0.75) R.rendition.next(); } });
    // page numbers for the whole book take a moment to work out, so do it after the first page shows
    R.book.ready.then(() => R.book.locations.generate(1200)).then(() => { if (R.id !== id) return; R.total = R.book.locations.length(); const l = R.rendition.currentLocation(); if (l && l.start) onPage(l); });
    R.book.loaded.navigation.then(nav => { R.toc = nav.toc || []; });
  } catch (e) { rmsg(esc(e.message || 'Couldn’t open this book.')); }
}
function lookBook(){
  if (!R.rendition) return;
  const th = THEMES[settings.rtheme] || THEMES.dark;
  const font = settings.rfont === 'serif' ? 'Georgia, "Iowan Old Style", "Palatino Linotype", serif' : settings.rfont === 'sans' ? 'system-ui, -apple-system, "Segoe UI", sans-serif' : '';
  R.rendition.themes.default({
    'html, body': { background: th.bg + ' !important', color: th.fg + ' !important' },
    'body': { 'line-height': '1.6 !important', ...(font ? { 'font-family': font + ' !important' } : {}) },
    'p, li, span, div': font ? { 'font-family': 'inherit !important', color: 'inherit !important' } : { color: 'inherit !important' },
    'a': { color: th.link + ' !important' },
    'img': { 'max-width': '100% !important' },
  });
  R.rendition.themes.fontSize(settings.rsize + '%');
  paintReaderTheme();
}
function onPage(loc){
  if (!loc || !loc.start || !R.book) return;
  const cfi = loc.start.cfi;
  let pct = R.total ? R.book.locations.percentageFromCfi(cfi) : (loc.start.percentage || 0);
  if (loc.atEnd) pct = 1;
  $('#rPct').textContent = Math.round(pct * 100) + '%';
  const s = $('#rSeek'); if (document.activeElement !== s) { s.value = Math.round(pct * 1000); s.style.setProperty('--p', (pct * 100) + '%'); }
  const ch = chapterOf(loc.start.href); $('#rWhere').textContent = ch || authorOf(R.item);
  if (R.total) { const page = R.book.locations.locationFromCfi(cfi); $('#rLeft').textContent = `${Math.max(1, R.total - page)} pages left`; }
  clearTimeout(R.saveT);
  R.saveT = setTimeout(() => saveReading(cfi, pct), 1500);
}
function chapterOf(href){
  const flat = []; const walk = (l, d) => (l || []).forEach(x => { flat.push(x); walk(x.subitems, d + 1); });
  walk(R.toc, 0);
  const base = (h) => String(h || '').split('#')[0].split('/').pop();
  const hit = flat.find(x => base(x.href) === base(href));
  return hit ? hit.label.trim() : '';
}
async function saveReading(cfi, pct){
  if (!R.id) return;
  const id = R.id;
  try {
    await abs(`/api/me/progress/${id}`, { method: 'PATCH', body: { ebookLocation: cfi, ebookProgress: pct } });
    prog[id] = { ...(prog[id] || {}), ebookLocation: cfi, ebookProgress: pct, lastUpdate: Date.now() };
  } catch {}
}
function markOpened(it){ if (!(prog[it.id] || {}).ebookProgress) abs(`/api/me/progress/${it.id}`, { method: 'PATCH', body: { ebookProgress: 0.01 } }).catch(() => {}); }
function closeBook(fromPop=false){
  const r = $('#reader'); if (r.classList.contains('hidden') && !R.id) return;
  if (R.rendition) { const l = R.rendition.currentLocation(); if (l && l.start) { clearTimeout(R.saveT); saveReading(l.start.cfi, R.total ? R.book.locations.percentageFromCfi(l.start.cfi) : (l.start.percentage || 0)); } }
  try { R.book && R.book.destroy(); } catch {}
  Object.assign(R, { id: null, book: null, rendition: null, total: 0, toc: [], item: null });
  $('#book').innerHTML = ''; r.classList.add('hidden'); rmsg('');
  if (!fromPop && history.state && history.state.reader) history.back();
  if (/^#\/(item|home|listening)/.test(location.hash)) render();
}
function readerKeys(e){
  if (!R.rendition) return;
  if (e.key === 'ArrowLeft' || e.key === 'PageUp') R.rendition.prev();
  else if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ') R.rendition.next();
  else if (e.key === 'Escape') closeBook();
}
addEventListener('keydown', (e) => { if (!$('#reader').classList.contains('hidden') && !sheet.open && !e.target.closest('input')) readerKeys(e); });
$('#rClose').onclick = () => closeBook();
$('#rPrev').onclick = () => R.rendition && R.rendition.prev();
$('#rNext').onclick = () => R.rendition && R.rendition.next();
$('#rSeek').addEventListener('input', (e) => { e.target.style.setProperty('--p', (e.target.value / 10) + '%'); $('#rPct').textContent = Math.round(e.target.value / 10) + '%'; });
$('#rSeek').addEventListener('change', (e) => { if (R.rendition && R.total) R.rendition.display(R.book.locations.cfiFromPercentage(e.target.value / 1000)); e.target.blur(); });
// swipe to turn the page on a phone
{
  let sx = null;
  $('#rPage').addEventListener('touchstart', (e) => { sx = e.touches[0].clientX; }, { passive: true });
  $('#rPage').addEventListener('touchend', (e) => { if (sx == null || !R.rendition) return; const dx = e.changedTouches[0].clientX - sx; sx = null; if (Math.abs(dx) > 50) dx < 0 ? R.rendition.next() : R.rendition.prev(); }, { passive: true });
}
$('#rToc').onclick = () => {
  const rows = []; const walk = (l, d) => (l || []).forEach(x => { rows.push([x, d]); walk(x.subitems, d + 1); });
  walk(R.toc, 0);
  openSheet('Contents', rows.length ? `<div class="toc">${rows.map(([x, d], i) => `<button class="${d ? 'sub2' : ''}" data-toc="${i}">${esc(x.label.trim())}</button>`).join('')}</div>` : '<p>This book has no contents list.</p>');
  $$('#sheetBody [data-toc]').forEach(b => b.onclick = () => { R.rendition.display(rows[+b.dataset.toc][0].href); closeSheet(); });
};
$('#rLook').onclick = () => {
  const seg = (k, opts) => `<div class="seg" data-rseg="${k}">${opts.map(([v, n]) => `<button data-v="${v}" class="${String(settings[k]) === String(v) ? 'on' : ''}">${n}</button>`).join('')}</div>`;
  openSheet('Text', `<div class="field">Size${seg('rsize', [[80, 'A−−'], [90, 'A−'], [100, 'A'], [115, 'A+'], [130, 'A++'], [150, 'A+++']])}</div>
    <div class="field">Page${seg('rtheme', [['dark', 'Dark'], ['sepia', 'Sepia'], ['light', 'Light']])}</div>
    <div class="field">Font${seg('rfont', [['serif', 'Book'], ['sans', 'Plain'], ['publisher', 'As published']])}</div>`);
  $$('#sheetBody [data-rseg]').forEach(sg => sg.querySelectorAll('button').forEach(b => b.onclick = () => {
    const k = sg.dataset.rseg; settings[k] = isNaN(+b.dataset.v) ? b.dataset.v : +b.dataset.v; saveSettings(); lookBook();
    sg.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b));
  }));
};

/* ================= starting up ================= */
let searchT;
$('#q').addEventListener('input', (e) => { clearTimeout(searchT); const v = e.target.value; searchT = setTimeout(() => { location.hash = '#/search/' + encodeURIComponent(v.trim()); }, 300); });
window.addEventListener('hashchange', () => { closeFull(true); render(); });

$('#loginForm').addEventListener('submit', async (e) => {
  e.preventDefault(); const b = $('#lbtn'); b.disabled = true; $('#lerr').textContent = '';
  try { await login($('#lu').value.trim(), $('#lp').value); $('#lp').value = ''; showApp(); }
  catch (err) { $('#lerr').textContent = err.message; }
  finally { b.disabled = false; }
});
function showLogin(){ $('#app').classList.add('hidden'); $('#login').classList.remove('hidden'); setTimeout(() => $('#lu').focus(), 0); }
async function showApp(){
  $('#login').classList.add('hidden'); $('#app').classList.remove('hidden');
  applySettings();
  try {
    await loadMe();
    libs = ((await abs('/api/libraries')).libraries || []);
  } catch (e) { if (!auth) return; toast(e.message); }
  paintNav(); applySettings();
  render();
  // the bar offers to carry on with what was last playing
  const last = store.get('last');
  if (last && !PL) {
    try {
      const it = await abs(`/api/items/${last.id}`, { params: { expanded: 1 } });
      const ep = last.ep ? ((it.media || {}).episodes || []).find(e => e.id === last.ep) : null;
      const p = prog[progKey(last.id, last.ep)] || {};
      if (!p.isFinished && hasAudio(it)) {
        $('#bar').classList.remove('hidden');
        $('#npArt').innerHTML = fallbackCover(it) + img(coverOf(it, 200), titleOf(it));
        $('#npTitle').textContent = ep ? ep.title : titleOf(it);
        $('#npSub').textContent = p.currentTime ? `Carry on from ${clock(p.currentTime)} · ${ep ? titleOf(it) : authorOf(it)}` : (ep ? titleOf(it) : authorOf(it));
        $$('[data-act=toggle]').forEach(b => b.innerHTML = icon('play'));
      }
    } catch {}
  }
}
// your place moves on when you listen on the phone too: catch up when Clio comes back into view
let lastMe = Date.now();
document.addEventListener('visibilitychange', async () => {
  if (document.hidden || !auth || Date.now() - lastMe < 60000) return;
  lastMe = Date.now();
  try { await loadMe(); if (!PL || audio.paused) { if (/^#\/(home|listening|item)|^$/.test(location.hash)) render(); } } catch {}
});
// keep the sign-in fresh while Clio is open (it lasts an hour; this renews it in the background)
setInterval(() => { if (auth) fresh().catch(() => {}); }, 10 * 60000);

if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('/sw.js').catch(() => {});

paintIcons();
applySettings();
auth ? showApp() : showLogin();

/* ---------- drop audiobooks or e-books onto Clio: they go to the inbox and are filed for you ---------- */
{
  const BOOK = /\.(epub|pdf|mobi|azw3?|cbz|cbr|fb2|djvu)$/i, AUDIO = /\.(m4b|mp3|m4a|aac|ogg|opus|flac|wma|wav)$/i, EXTRA = /\.(jpe?g|png|webp|cue|nfo|opf)$/i;
  const cover = $('#dropCover'), panel = $('#dropPanel');
  let depth = 0, busy = false;
  const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files');
  addEventListener('dragenter', (e) => { if (!hasFiles(e)) return; e.preventDefault(); depth++; if (auth && !busy) cover.classList.add('on'); });
  addEventListener('dragleave', (e) => { if (!hasFiles(e)) return; if (--depth <= 0) { depth = 0; cover.classList.remove('on'); } });
  addEventListener('dragover', (e) => { if (hasFiles(e)) { e.preventDefault(); e.dataTransfer.dropEffect = auth && !busy ? 'copy' : 'none'; } });
  addEventListener('drop', async (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault(); depth = 0; cover.classList.remove('on');
    if (!auth) { toast('Sign in first, then drop it again.'); return; }
    if (!may('upload')) { toast('Only the main account can add books.'); return; }
    if (busy) return;
    const items = [];
    async function walk(entry, path){
      if (entry.isFile) { const f = await new Promise((ok, no) => entry.file(ok, no)); items.push({ file: f, path: path + f.name }); return; }
      const reader = entry.createReader(); let batch;
      do { batch = await new Promise((ok, no) => reader.readEntries(ok, no)); for (const x of batch) await walk(x, path + entry.name + '/'); } while (batch.length);
    }
    const entries = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
    if (entries.length) { for (const en of entries) await walk(en, ''); } else for (const f of e.dataTransfer.files) items.push({ file: f, path: f.name });
    const books = items.filter(i => BOOK.test(i.file.name) || AUDIO.test(i.file.name) || EXTRA.test(i.file.name));
    if (!books.some(i => BOOK.test(i.file.name) || AUDIO.test(i.file.name))) { toast('Only audiobooks and e-books can go in Clio. Music goes in Apollo, films in Phantasos.'); return; }
    busy = true;
    const total = books.reduce((n, i) => n + i.file.size, 0) || 1; let done = 0; const rows = [];
    for (const [n, item] of books.entries()) {
      panel.classList.remove('hidden');
      panel.innerHTML = `<b>Adding ${n + 1} of ${books.length}</b><div class="bar"><i id="dropBarI"></i></div><div class="left">${esc(item.file.name)}</div>`;
      // audio dropped here is an audiobook, never music: the "Audiobooks" folder tells the inbox so
      const path = (AUDIO.test(item.file.name) || EXTRA.test(item.file.name) ? 'Audiobooks/' : 'Books/') + item.path;
      await fresh().catch(() => {});
      const r = await new Promise((resolve) => {
        const x = new XMLHttpRequest();
        x.open('PUT', '/api/inbox/upload?path=' + encodeURIComponent(path));
        x.setRequestHeader('X-Abs-Token', auth.access);
        x.upload.onprogress = (ev) => { const i = $('#dropBarI'); if (i) i.style.width = Math.min(100, Math.round((done + ev.loaded) / total * 100)) + '%'; };
        x.onload = () => resolve({ ok: x.status === 200, status: x.status, msg: (x.responseText.match(/<p>Message: ([^<]+)/) || [])[1] || x.statusText });
        x.onerror = () => resolve({ ok: false, status: 0, msg: 'the connection dropped' });
        x.send(item.file);
      });
      done += item.file.size;
      if (!r.ok) { rows.push(['left', `✗ ${item.file.name}: ${r.status === 401 ? 'only the main account can add books' : r.msg}`]); if ([401, 403, 507].includes(r.status)) break; }
    }
    panel.innerHTML = '<b>Filing…</b><div class="left">working out the author and title, and putting them in the right place</div>';
    try {
      const j = await (await fetch('/api/inbox/file', { method: 'POST', headers: { 'X-Abs-Token': auth.access } })).json();
      for (const l of j.lines || []) {
        if (/^✓ /.test(l) && /book|ebook|audiobook|e-book/i.test(l)) rows.push(['ok', l]);
        else if (/^= Already/.test(l)) rows.push(['ok', l]);
        else if (/^· Left in inbox: /.test(l) && (BOOK.test(l.split(': ')[1] || '') || AUDIO.test(l.split(': ')[1] || '') || /Audiobooks\/|Books\//.test(l))) rows.push(['left', '· ' + l.slice(17)]);
      }
    } catch { rows.push(['left', "Couldn't file them just now. They'll be filed within 5 minutes."]); }
    busy = false;
    const added = rows.some(r => r[0] === 'ok');
    if (added) Promise.all(libs.filter(l => l.mediaType === 'book').map(l => abs(`/api/libraries/${l.id}/scan`, { method: 'POST' }).catch(() => {})));
    panel.innerHTML = `<b>${added ? 'Added. Showing here in a minute or two.' : 'Your books'}</b>` + (rows.length ? rows : [['left', 'Nothing new was filed.']]).map(([c, t]) => `<div class="${c}">${esc(t)}</div>`).join('') + '<button type="button" id="dropHide">Close</button>';
    $('#dropHide').onclick = () => panel.classList.add('hidden');
  });
}
})();
