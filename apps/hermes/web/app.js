/* Hermes: your files and folders, on every device. Mythstead's own Drive app (Nextcloud underneath, for syncing). */
(() => {
'use strict';

/* ================= little helpers ================= */
const P = (d, extra='') => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" ${extra}>${d}</svg>`;
const ICONS = {
  logo: P('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M8 14h5M11 11l3 3-3 3"/>', 'width="22" height="22"'),
  home: P('<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>'),
  clock: P('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
  star: P('<path d="M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z"/>'),
  starOn: P('<path d="M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z" fill="currentColor"/>'),
  link: P('<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>'),
  search: P('<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>'),
  gear: P('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>'),
  plus: P('<path d="M12 5v14M5 12h14"/>'),
  up: P('<path d="M12 19V6M6 11l6-6 6 6M5 21h14"/>'),
  down: P('<path d="M6 9l6 6 6-6"/>'),
  trash: P('<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>'),
  x: P('<path d="M6 6l12 12M18 6L6 18"/>'),
  check: P('<path d="M5 12l5 5 9-10"/>'),
  dl: P('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>'),
  open: P('<path d="M14 4h6v6M20 4l-9 9M18 14v6H4V6h6"/>'),
  undo: P('<path d="M9 14L4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>'),
  folder: P('<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'),
  folderIn: P('<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 13h6M12 10l3 3-3 3"/>'),
  folderPlus: P('<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M12 10v6M9 13h6"/>'),
  copy: P('<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>'),
  grid: P('<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>'),
  list: P('<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>'),
  pick: P('<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 12l3 3 5-6"/>'),
  pen: P('<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>'),
  back: P('<path d="M15 18l-6-6 6-6"/>'),
  next: P('<path d="M9 18l6-6-6-6"/>'),
  logout: P('<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 17l-5-5 5-5M5 12h11"/>'),
  mail: P('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>'),
  athena: P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/>'),
  money: P('<circle cx="12" cy="12" r="9"/><path d="M14.8 9a3 3 0 0 0-2.8-1.6c-1.7 0-3 1-3 2.3 0 3.1 6 1.6 6 4.6 0 1.3-1.3 2.3-3 2.3a3.2 3.2 0 0 1-3-1.8M12 6v1.4M12 16.6V18"/>'),
  camera: P('<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>'),
  phone: P('<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>'),
  laptop: P('<rect x="4" y="5" width="16" height="11" rx="1"/><path d="M2 19h20"/>'),
  // kinds of file
  'k-img': P('<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-9 9"/>'),
  'k-vid': P('<rect x="3" y="5" width="14" height="14" rx="2"/><path d="M17 10l4-2v8l-4-2"/>'),
  'k-aud': P('<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>'),
  'k-pdf': P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5"/><path d="M9 15h1.5a1.5 1.5 0 0 0 0-3H9v5"/>'),
  'k-doc': P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 12h7M9 16h7"/>'),
  'k-sheet': P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 12h7v5H9zM12.5 12v5"/>'),
  'k-slide': P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5"/><rect x="9" y="12" width="7" height="5"/>'),
  'k-zip': P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M11 6v2M11 10v2M11 14v2"/>'),
  'k-txt': P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 12h6M9 16h4"/>'),
  'k-code': P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M10 12l-2 2 2 2M14 12l2 2-2 2"/>'),
  'k-other': P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5"/>'),
  'k-dir': P('<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'),
};
const icon = (n) => ICONS[n] || '';
const paintIcons = (r=document) => r.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon); el.style.display = 'inline-flex'; el.style.justifyContent = 'center'; });
const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const store = {
  get(k, d=null){ try { const v = localStorage.getItem('hermes.'+k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v){ try { localStorage.setItem('hermes.'+k, JSON.stringify(v)); } catch {} },
};
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
const base = (p) => p.split('/').filter(Boolean).pop() || 'My files';
const parent = (p) => '/' + p.split('/').filter(Boolean).slice(0, -1).join('/');
const join = (a, b) => (a.replace(/\/+$/, '') + '/' + b).replace(/\/+/g, '/');
const size = (b) => b == null ? '' : b < 1024 ? b + ' B' : b < 1048576 ? Math.round(b / 1024) + ' KB' : b < 1073741824 ? (b / 1048576).toFixed(b < 10485760 ? 1 : 0) + ' MB' : b < 1099511627776 ? (b / 1073741824).toFixed(1) + ' GB' : (b / 1099511627776).toFixed(1) + ' TB';
function ago(t){
  if (!t) return '';
  const s = Date.now() / 1000 - t, d = new Date(t * 1000);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400 && new Date().getDate() === d.getDate()) return 'today ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  if (s < 172800) return 'yesterday';
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: s > 300 * 86400 ? 'numeric' : undefined });
}
const touchy = matchMedia('(hover: none)').matches;
const say = (m) => { const s = $('#say'); s.textContent = ''; setTimeout(() => { s.textContent = m; }, 30); };   // for screen readers
let toastT;
function toast(m, undo, link){
  const t = $('#toast');
  t.innerHTML = `<span>${esc(m)}</span>` + (undo ? `<button type="button">${icon('undo')}Undo</button>` : '') + (link ? `<a class="tlink" href="${esc(link.href)}" target="_blank" rel="noopener">${esc(link.label)}</a>` : '');
  t.classList.toggle('act', !!undo || !!link);
  if (undo) t.querySelector('button').onclick = () => { t.classList.remove('show'); undo(); };
  t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), undo || link ? 8000 : 3000);
}
function kind(i){
  if (i.dir) return 'dir';
  const t = i.type || '', n = i.name.toLowerCase();
  if (t.startsWith('image/')) return 'img';
  if (t.startsWith('video/')) return 'vid';
  if (t.startsWith('audio/')) return 'aud';
  if (t === 'application/pdf') return 'pdf';
  if (/\.(zip|7z|rar|tar|gz|bz2|xz)$/.test(n)) return 'zip';
  if (/\.(xlsx?|ods|csv|numbers)$/.test(n)) return 'sheet';
  if (/\.(pptx?|odp|key)$/.test(n)) return 'slide';
  if (/\.(docx?|odt|rtf|pages)$/.test(n)) return 'doc';
  if (/\.(py|js|ts|json|html?|css|sh|ya?ml|xml|c|cpp|h|java|go|rs|php|rb|sql|ini|conf|toml)$/.test(n)) return 'code';
  if (t.startsWith('text/') || /\.(txt|md|log)$/.test(n)) return 'txt';
  return 'other';
}
const KIND_NAME = { dir: 'Folder', img: 'Picture', vid: 'Video', aud: 'Sound', pdf: 'PDF', zip: 'Archive', sheet: 'Spreadsheet', slide: 'Slides', doc: 'Document', code: 'Code', txt: 'Text', other: 'File' };
const ATH = () => (me && me.athena) || null;
const athMount = () => (ATH() && ATH().mount) || null;
const isRO = (p) => !!athMount() && (p === athMount() || p.startsWith(athMount() + '/'));   // Athena's letters: read-only here
const forChrysos = (i) => !i.dir && /\.(csv|ofx|qfx|qif|tsv)$/i.test(i.name);
const chrysosUrl = () => { const c = me && me.chrysos; if (!c) return null; return location.hostname.endsWith('.ts.net') ? `https://${location.hostname}:${c.ts}` : `http://${location.hostname}:${c.port}`; };
const forAthena = (i) => !i.dir && /\.(pdf|jpe?g|png|webp|heic|heif|tiff?)$/i.test(i.name);
const athenaUrl = () => { const a = ATH(); if (!a) return null; return location.hostname.endsWith('.ts.net') ? `https://${location.hostname}:${a.ts}` : `http://${location.hostname}:${a.port}`; };
const fileUrl = (p, dl) => '/api/file?path=' + encodeURIComponent(p) + (dl ? '&dl=1' : '');
const hashOf = (p) => '#/files' + (p === '/' ? '' : p.split('/').map(encodeURIComponent).join('/'));

/* ================= talking to the PC ================= */
let me = null, places = [];
async function api(path, { method='GET', body } = {}){
  let r;
  try { r = await fetch('/api/' + path, { method, credentials: 'same-origin', headers: body !== undefined ? { 'Content-Type': 'application/json' } : {}, body: body !== undefined ? JSON.stringify(body) : undefined }); }
  catch { throw new Error("Can't reach Hermes on the PC."); }
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== 'login') { showLogin(); throw new Error(j.error || 'Sign in again.'); }
  if (!r.ok) throw new Error(j.error || 'That didn’t work.');
  return j;
}
const settings = { view: store.get('view', touchy ? 'list' : 'grid'), sort: store.get('sort', 'name'), desc: store.get('desc', false) };

/* ================= what's on screen ================= */
const view = () => $('#view');
const ITEMS = new Map();          // path → details, for what's showing
let shown = [], here = { route: 'files', path: '/' };
function sorted(items){
  const k = settings.sort, d = settings.desc ? -1 : 1;
  return [...items].sort((a, b) => (b.dir - a.dir) || d * (k === 'size' ? a.size - b.size : k === 'mtime' ? a.mtime - b.mtime : a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' })));
}
function pic(i, s = 256){
  const k = kind(i);
  if (i.preview && i.id && ['img', 'vid', 'pdf', 'aud', 'txt', 'doc', 'slide', 'sheet'].includes(k))
    return `<img src="/api/thumb?id=${i.id}&s=${s}&e=${encodeURIComponent(i.etag || '')}" alt="" loading="lazy" draggable="false" onerror="this.replaceWith(Object.assign(document.createElement('span'),{className:'big t-${k}',innerHTML:this.dataset.ic}))" data-ic="${esc(icon('k-' + k))}">`;
  return `<span class="big t-${k}">${icon('k-' + k)}</span>`;
}
function label(i){
  return `${i.name}, ${KIND_NAME[kind(i)]}${i.dir ? '' : ', ' + size(i.size)}${i.mtime ? ', changed ' + ago(i.mtime) : ''}${i.star ? ', starred' : ''}${i.shared ? ', shared' : ''}`;
}
function badges(i){
  return (i.star ? `<span class="st" title="Starred">${icon('starOn')}</span>` : '') + (i.shared ? `<span title="Shared">${icon('link')}</span>` : '');
}
function dropAttr(i){
  if (!i.dir) return '';
  if (i.path === athMount()) return 'data-drop="athena"';
  if (isRO(i.path)) return '';
  return `data-drop="folder:${esc(i.path)}"`;
}
function card(i, { where = false } = {}){
  ITEMS.set(i.path, i);
  const href = i.dir ? hashOf(i.path) : fileUrl(i.path);
  return `<a class="it ${i.dir ? 'dir' : ''}" href="${href}" data-path="${esc(i.path)}" data-pick draggable="true" tabindex="-1" ${dropAttr(i)} aria-label="${esc(label(i))}">
    <span class="tick" aria-hidden="true">${icon('check')}</span>
    <span class="pv">${pic(i)}<span class="badges">${badges(i)}</span></span>
    <span class="nm">${esc(i.name)}</span>
    <span class="mt">${esc(where ? (parent(i.path) === '/' ? 'My files' : base(parent(i.path))) : i.dir ? ago(i.mtime) : size(i.size))}</span></a>`;
}
function row(i, { where = false } = {}){
  ITEMS.set(i.path, i);
  const href = i.dir ? hashOf(i.path) : fileUrl(i.path);
  return `<a class="row" href="${href}" data-path="${esc(i.path)}" data-pick draggable="true" tabindex="-1" ${dropAttr(i)} aria-label="${esc(label(i))}">
    <span class="tick" aria-hidden="true">${icon('check')}</span>
    <span class="rname"><span class="ic">${pic(i, 96)}</span><span><b>${esc(i.name)}${i.star ? `<span class="st">${icon('starOn')}</span>` : ''}${i.shared ? icon('link') : ''}</b><small class="mob">${esc([i.dir ? '' : size(i.size), ago(i.mtime)].filter(Boolean).join(' · '))}</small></span></span>
    ${where ? `<span class="rc">${esc(parent(i.path) === '/' ? 'My files' : parent(i.path).slice(1))}</span>` : ''}
    <span class="rc r">${i.dir ? '' : esc(size(i.size))}</span><span class="rc">${esc(ago(i.mtime))}</span></a>`;
}
function itemsHTML(items, { where = false, sortable = true } = {}){
  shown = sortable ? sorted(items) : items;
  if (settings.view === 'list') {
    const h = (k, n, r = '') => {
      const on = settings.sort === k;
      return `<button type="button" class="${r} ${on ? 'on' : ''}" data-sort="${k}" aria-label="Sort by ${n.toLowerCase()}${on ? (settings.desc ? ', now reversed' : ', now in order') : ''}">${n}${on ? (settings.desc ? ' ↓' : ' ↑') : ''}</button>`;
    };
    return `<div class="list ${where ? 'wide' : ''}" role="group" aria-label="Files and folders"><div class="lhead"><span></span>${h('name', 'Name')}${where ? '<span>Where</span>' : ''}${h('size', 'Size', 'r')}${h('mtime', 'Changed')}</div>${shown.map(i => row(i, { where })).join('')}</div>`;
  }
  return `<div class="files" role="group" aria-label="Files and folders">${shown.map(i => card(i, { where })).join('')}</div>`;
}
function tools({ sort = true } = {}){
  return `<div class="tools">
    ${sort ? `<select id="sortSel" aria-label="Sort by"><option value="name" ${settings.sort === 'name' ? 'selected' : ''}>Name</option><option value="mtime" ${settings.sort === 'mtime' ? 'selected' : ''}>Last changed</option><option value="size" ${settings.sort === 'size' ? 'selected' : ''}>Size</option></select>
    <button class="ghost" id="dirBtn" type="button" aria-label="${settings.desc ? 'Reverse order: on' : 'Reverse order: off'}" title="Reverse the order">${settings.desc ? '↓' : '↑'}</button>` : ''}
    <span class="seg2" role="group" aria-label="Show as"><button type="button" data-view="grid" aria-pressed="${settings.view === 'grid'}" aria-label="Pictures" title="Pictures">${icon('grid')}</button><button type="button" data-view="list" aria-pressed="${settings.view === 'list'}" aria-label="List" title="List">${icon('list')}</button></span>
    <button class="ghost" id="selMode" type="button" aria-pressed="${selecting}">${icon('pick')}Pick</button></div>`;
}
function crumbs(path){
  const parts = path.split('/').filter(Boolean);
  let acc = '', html = `<nav class="crumbs" aria-label="Where you are"><a href="#/files" data-drop="folder:/">My files</a>`;
  parts.forEach((p, i) => {
    acc += '/' + p;
    html += `<span class="sep" aria-hidden="true">/</span>` + (i === parts.length - 1 ? `<span class="cur" aria-current="page">${esc(p)}</span>` : `<a href="${hashOf(acc)}" ${acc === athMount() ? 'data-drop="athena"' : isRO(acc) ? '' : `data-drop="folder:${esc(acc)}"`}>${esc(p)}</a>`);
  });
  return html + '</nav>';
}

const routes = {
  async files(path){
    const [r, recent] = await Promise.all([api('list?path=' + encodeURIComponent(path)), path === '/' && !store.get('noRecent') ? api('recent?n=8').catch(() => ({ items: [] })) : null]);
    if (r.file) { location.replace(hashOf(parent(path))); setTimeout(() => openViewer(r.file.path, [r.file]), 300); return ''; }
    const n = r.items.length;
    let html = `<div class="barline"><div class="l">${crumbs(path)}<span class="sub">${n ? plural(r.items.filter(i => i.dir).length, 'folder') + ' · ' + plural(r.items.filter(i => !i.dir).length, 'file') : ''}</span></div>${tools()}</div>`;
    if (recent && recent.items.length) {
      recent.items.forEach(i => ITEMS.set(i.path, i));
      html += `<section class="sec" aria-label="Recent files"><div class="sechead"><h2 style="font-size:15px">Recent</h2><a href="#/recent">See all</a></div><div class="strip">${recent.items.map(i => card(i, { where: true }).replace('data-pick', 'data-recent').replace('tabindex="-1"', 'tabindex="0"').replace(/<span class="tick"[^]*?<\/span>/, '')).join('')}</div></section>`;
    }
    if (isRO(path)) html += `<div class="tip">${icon('athena')}<span><b>Athena's letters and bills</b>, as Athena files them. They're read-only here: ${touchy ? 'pick some and choose Copy to…' : 'drag them into your own folders'} to keep a copy, or ${touchy ? 'add files here' : 'drop files here'} to send them to Athena. To rename or sort them, use Athena.</span>${athenaUrl() ? `<a class="ghost" href="${esc(athenaUrl())}" target="_blank" rel="noopener">${icon('open')}Open Athena</a>` : ''}</div>`;
    if (!n) html += `<div class="empty">${icon('folder')}<b>${path === '/' ? 'Your Drive is empty' : 'This folder is empty'}</b>${touchy ? 'Tap Add to put files or photos here.' : 'Drop files or whole folders from your computer here, or press Upload.'}</div>`;
    else html += itemsHTML(r.items);
    if (n && !store.get('tipSeen')) html += `<div class="tip">${icon('pick')}<span><b>Tip:</b> ${touchy ? 'press and hold a file to pick it, then tap others. Tap Pick to choose several' : 'drag files onto a folder to move them (hold Ctrl to copy). Ctrl-click or Shift-click to pick several, right-click for more, arrow keys and Space work too'}. Everything can be undone.</span><button class="ibtn" id="tipX" type="button" aria-label="Got it, hide this tip">${icon('x')}</button></div>`;
    return html;
  },
  async recent(){
    const r = await api('recent');
    return `<div class="barline"><div class="l"><h2>Recent</h2><span class="sub">Files changed lately, on any device</span></div>${tools({ sort: false })}</div>` +
      (r.items.length ? itemsHTML(r.items, { where: true, sortable: false }) : `<div class="empty"><b>Nothing yet</b>Files you add or change show up here.</div>`);
  },
  async starred(){
    const r = await api('starred');
    return `<div class="barline"><div class="l"><h2>Starred</h2><span class="sub">Your favourites, on every device</span></div>${tools()}</div>` +
      (r.items.length ? itemsHTML(r.items, { where: true }) : `<div class="empty">${icon('star')}<b>No stars yet</b>${touchy ? 'Pick a file and tap Star.' : 'Right-click a file and choose Star, or drag it onto Starred on the left.'}</div>`);
  },
  async shared(){
    const r = await api('shared');
    return `<div class="barline"><div class="l"><h2>Shared</h2><span class="sub">Files and folders with a link</span></div>${tools()}</div>` +
      (r.items.length ? itemsHTML(r.items, { where: true }) : `<div class="empty">${icon('link')}<b>Nothing shared yet</b>Pick a file or folder and choose Share link.</div>`);
  },
  async search(q){
    const r = await api('search?q=' + encodeURIComponent(q));
    return `<div class="barline"><div class="l"><h2>“${esc(q)}”</h2><span class="sub">${plural(r.items.length, 'match', 'matches')}</span></div>${tools()}</div>` +
      (r.items.length ? itemsHTML(r.items, { where: true, sortable: false }) : `<div class="empty"><b>Nothing called that</b>Try part of the name.</div>`);
  },
  async bin(){
    const r = await api('bin');
    r.items.forEach(i => ITEMS.set('bin:' + i.bin, i));
    return `<div class="barline"><div class="l"><h2>Bin</h2><span class="sub">Deleted files stay here for 30 days, on every device, then go for good.</span></div>
      ${r.items.length ? `<button class="ghost rm" id="emptyBin" type="button">${icon('trash')}Empty the bin</button>` : ''}</div>` +
      (r.items.length ? `<div class="list" role="list" aria-label="Deleted files">${r.items.map(i => `<div class="row brow" role="listitem">
        <span class="rname"><span class="ic"><span class="big t-${kind(i)}">${icon('k-' + kind(i))}</span></span><span><b>${esc(i.name)}</b><small>From ${esc(parent(i.orig) === '/' ? 'My files' : parent(i.orig).slice(1))} · deleted ${esc(ago(i.deleted))}</small></span></span>
        <span class="rc r">${i.dir ? '' : esc(size(i.size))}</span>
        <span class="bacts"><button class="ghost" type="button" data-restore="${esc(i.bin)}" aria-label="Put back ${esc(i.name)}">${icon('undo')}Put back</button><button class="ghost rm" type="button" data-forever="${esc(i.bin)}" aria-label="Delete ${esc(i.name)} now">Delete now</button></span></div>`).join('')}</div>`
        : `<div class="empty">${icon('trash')}<b>The bin is empty</b></div>`);
  },
  async settings(){
    const r = await api('me');
    const addr = r.sync || 'the Drive address from Olympus’s Addresses page';
    return `<div class="barline"><h2>Settings</h2></div>
      <section class="set"><h2>${icon('phone')} On your phone</h2>
        <p>Open Hermes on your phone (its address is on Olympus's Addresses page), then <b>⋮ → Add to Home screen</b>. That's all you need to see, add and share your files.</p>
        <p>To keep a folder on your phone always in step (and work offline), install the free <b>Nextcloud</b> app and sign in at:</p>
        <div class="linkbox"><input class="pickin" readonly value="${esc(addr)}" aria-label="Your Drive's address for the sync apps" id="syncAddr"><button class="ghost" type="button" id="copySync">${icon('copy')}Copy</button></div>
        <p>Your photos already back up to Mnemosyne, so you don't need its photo upload.</p></section>
      <section class="set"><h2>${icon('laptop')} On your computers</h2>
        <p>The <b>Nextcloud desktop</b> app (Windows, Mac or Linux, free from nextcloud.com/install) keeps a folder on the computer in step with your Drive. Sign in with the same address and your Hermes account.</p></section>
      <section class="set"><h2>Organising</h2>
        <p><b>Pick several:</b> Ctrl-click (⌘ on a Mac) or Shift-click, or tick the box on each. On a phone, press and hold one, then tap the others. Ctrl+A picks everything.</p>
        <p><b>Move:</b> drag onto a folder, the path at the top, or a folder on the left. Hold <b>Ctrl</b> while you drop to copy instead. Or use the bar along the bottom, or right-click.</p>
        <p><b>Add:</b> drag files or whole folders from your computer onto the page, or onto a folder to put them straight in it.</p>
        <p><b>Keys:</b> arrows move around, Space picks, Enter opens, Backspace goes up a folder, F2 renames, Delete puts in the Bin, Ctrl+C / Ctrl+X then Ctrl+V copies or moves, Esc lets go. Every change has an Undo.</p></section>
      <section class="set"><h2>Space</h2><p>${r.used != null ? `Your files use <b>${size(r.used)}</b>.` : ''}${r.disk ? ` The PC has <b>${size(r.disk.free)}</b> free of ${size(r.disk.total)}.` : ''}</p></section>
      <section class="set"><h2>Account</h2><p>Signed in as <b>${esc(r.name)}</b>${r.name !== r.user ? ` (${esc(r.user)})` : ''}.</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap"><button class="ghost" id="out" type="button">${icon('logout')}Sign out</button>${r.sync ? `<a class="ghost" href="${esc(r.classic)}" target="_blank" rel="noopener">${icon('open')}Nextcloud's own page</a>` : ''}</div></section>`;
  },
};

/* ================= moving between pages ================= */
let seq = 0, lastKey = '', lastHash = '';
function parseHash(){
  const raw = location.hash.replace(/^#\/?/, '') || 'files';
  const [path, qs] = raw.split('?');
  const parts = path.split('/');
  const route = routes[parts[0]] ? parts[0] : 'files';
  const arg = route === 'files' ? clean('/' + parts.slice(1).map(decodeURIComponent).join('/')) : route === 'search' ? new URLSearchParams(qs).get('q') || '' : '';
  return { route, path: route === 'files' ? arg : null, arg, open: route === 'files' ? new URLSearchParams(qs || '').get('open') : null };
}
const clean = (p) => ('/' + p.split('/').filter(Boolean).join('/'));
function markNav(){
  const key = here.route === 'files' && here.path !== '/' ? 'place:' + '/' + here.path.split('/').filter(Boolean)[0] : here.route;
  $$('[data-route]').forEach(a => { const on = a.dataset.route === key || (a.dataset.route === 'files' && here.route === 'files' && !$(`[data-route="${CSS.escape(key)}"]`)); a.classList.toggle('on', on); on ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); });
}
async function render({ keepFocus = false } = {}){
  if (!me) return;
  const s = ++seq;
  here = parseHash();
  markNav();
  if (here.route !== 'search' && document.activeElement !== $('#q')) $('#q').value = '';
  if (location.hash !== lastHash) { SEL.clear(); if (here.route !== lastKey) selecting = false; }
  const newPage = location.hash !== lastHash;
  lastHash = location.hash;
  const focusPath = keepFocus ? (document.activeElement?.closest?.('[data-pick]')?.dataset.path) : null;
  if (here.route !== lastKey) view().innerHTML = '<div class="loading" role="status">Loading…</div>';
  let html;
  const top = $('#scroller').scrollTop;
  ITEMS.clear();
  try { html = await routes[here.route](here.route === 'files' ? here.path : here.arg); }
  catch (e) { if (s !== seq) return; html = `<div class="empty" role="alert"><b>Couldn’t open this</b>${esc(e.message)}${here.route === 'files' && here.path !== '/' ? `<a class="ghost" href="${hashOf(parent(here.path))}">${icon('back')}Go up a folder</a>` : ''}</div>`; }
  if (s !== seq) return;
  view().innerHTML = html;
  $('#scroller').scrollTop = newPage ? 0 : top;
  lastKey = here.route;
  for (const p of [...SEL]) if (!view().querySelector(`[data-pick][data-path="${CSS.escape(p)}"]`)) SEL.delete(p);
  paintSel(); paintCut();
  (AFTER[here.route] || (() => {}))();
  if (here.open && newPage) { const p = join(here.path, here.open); const el = view().querySelector(`[data-pick][data-path="${CSS.escape(p)}"]`); if (el) { el.focus(); openViewer(p); } }
  AFTER.common();
  // keyboard: one thing in the list can be reached with Tab; arrows move from there
  const items = $$('[data-pick]', view());
  const target = (focusPath && items.find(el => el.dataset.path === focusPath)) || (cameFrom && items.find(el => el.dataset.path === cameFrom)) || items[0];
  if (target) { target.tabIndex = 0; if (focusPath || (cameFrom && target.dataset.path === cameFrom) || (newPage && kbd)) target.focus({ preventScroll: !kbd }); }
  else if (newPage && kbd) view().focus();
  cameFrom = null;
  document.title = here.route === 'files' ? (here.path === '/' ? 'Hermes' : base(here.path) + ' · Hermes') : here.route.charAt(0).toUpperCase() + here.route.slice(1) + ' · Hermes';
}
let cameFrom = null, kbd = false;
addEventListener('keydown', () => { kbd = true; }, true);
addEventListener('pointerdown', () => { kbd = false; }, true);
const refresh = (o) => { loadSide(); return render({ keepFocus: true, ...o }); };
window.addEventListener('hashchange', () => render());
let searchT;
$('#q').addEventListener('input', (e) => {
  clearTimeout(searchT);
  searchT = setTimeout(() => { const v = e.target.value.trim(); if (v) location.hash = '#/search?q=' + encodeURIComponent(v); else if (here.route === 'search') history.back(); }, 300);
});
$('#searchForm').onsubmit = (e) => { e.preventDefault(); const el = $('[data-pick]', view()); if (el) el.focus(); };

const AFTER = {
  common(){
    const ss = $('#sortSel'); if (ss) ss.onchange = () => { settings.sort = ss.value; store.set('sort', ss.value); render({ keepFocus: true }); };
    const db = $('#dirBtn'); if (db) db.onclick = () => { settings.desc = !settings.desc; store.set('desc', settings.desc); render(); };
    $$('[data-sort]').forEach(b => b.onclick = () => { if (settings.sort === b.dataset.sort) settings.desc = !settings.desc; else { settings.sort = b.dataset.sort; settings.desc = b.dataset.sort !== 'name'; } store.set('sort', settings.sort); store.set('desc', settings.desc); render(); });
    $$('[data-view]').forEach(b => b.onclick = () => { settings.view = b.dataset.view; store.set('view', settings.view); render({ keepFocus: true }); });
    const sm = $('#selMode'); if (sm) sm.onclick = () => { selecting = !selecting; if (!selecting) SEL.clear(); sm.setAttribute('aria-pressed', selecting); paintSel(); say(selecting ? 'Picking: tap or press Space on items to pick them' : 'Stopped picking'); };
    const tx = $('#tipX'); if (tx) tx.onclick = () => { store.set('tipSeen', true); tx.closest('.tip').remove(); };
  },
  bin(){
    $$('[data-restore]').forEach(b => b.onclick = async () => {
      try { await api('bin/restore', { method: 'POST', body: { ids: [b.dataset.restore] } }); const i = ITEMS.get('bin:' + b.dataset.restore); toast(`Put back in ${parent(i.orig) === '/' ? 'My files' : base(parent(i.orig))}`); refresh(); } catch (e) { toast(e.message); }
    });
    $$('[data-forever]').forEach(b => b.onclick = async () => {
      if (!b.classList.contains('sure')) { b.classList.add('sure'); b.textContent = 'Gone for good?'; b.setAttribute('aria-label', 'Press again to delete it for good'); say('Press again to delete it for good'); return; }
      try { await api('bin/delete', { method: 'POST', body: { ids: [b.dataset.forever] } }); toast('Deleted for good'); refresh(); } catch (e) { toast(e.message); }
    });
    const eb = $('#emptyBin');
    if (eb) eb.onclick = async () => {
      if (!eb.classList.contains('sure')) { eb.classList.add('sure'); eb.innerHTML = `${icon('trash')}Delete everything in it for good?`; say('Press again to empty the bin for good'); setTimeout(() => { if (eb.isConnected) { eb.classList.remove('sure'); eb.innerHTML = `${icon('trash')}Empty the bin`; } }, 6000); return; }
      try { await api('bin/delete', { method: 'POST', body: { all: true } }); toast('The bin is empty'); refresh(); } catch (e) { toast(e.message); }
    };
  },
  settings(){
    $('#out').onclick = async () => { await api('logout', { method: 'POST' }).catch(() => {}); me = null; showLogin(); };
    $('#copySync').onclick = () => copyText($('#syncAddr').value, 'Address copied');
  },
};
async function copyText(t, msg){
  try { await navigator.clipboard.writeText(t); toast(msg); }
  catch { const i = document.createElement('textarea'); i.value = t; document.body.appendChild(i); i.select(); try { document.execCommand('copy'); toast(msg); } catch { toast('Couldn’t copy: select it and copy it yourself'); } i.remove(); }
}

/* ================= little windows ================= */
const sheet = $('#sheet');
function openSheet(title, html){
  sheet.onclose = null;
  $('#sheetTitle').textContent = title; $('#sheetBody').innerHTML = html; paintIcons($('#sheetBody'));
  if (!sheet.open) sheet.showModal();
}
$('#sheetClose').onclick = () => sheet.close();
function ask(title, value = '', { note = '', button = 'Save', select = null } = {}){
  return new Promise(resolve => {
    openSheet(title, `${note ? `<p>${esc(note)}</p>` : ''}<form id="askF" style="display:flex;flex-direction:column;gap:12px"><label class="sr" for="askIn">${esc(title)}</label><input class="pickin" id="askIn" value="${esc(value)}" maxlength="250" autocomplete="off" spellcheck="false">
      <div class="sheetfoot"><button type="button" class="ghost" id="askNo">Cancel</button><button class="primary">${icon('check')}${esc(button)}</button></div></form>`);
    let finished = false;
    const done = (v) => { if (finished) return; finished = true; sheet.onclose = null; sheet.close(); resolve(v); };
    sheet.onclose = () => done(null);
    $('#askNo').onclick = () => done(null);
    $('#askF').onsubmit = (e) => { e.preventDefault(); done($('#askIn').value.trim() || null); };
    setTimeout(() => { const i = $('#askIn'); i.focus(); const end = select ?? i.value.length; i.setSelectionRange(0, end); }, 30);
  });
}
function choose(title, note, options){
  return new Promise(resolve => {
    openSheet(title, `<p>${note}</p><div class="radio">${options.map(([v, l, d]) => `<button type="button" data-v="${v}"><b>${esc(l)}</b>${d ? `<small>${esc(d)}</small>` : ''}</button>`).join('')}</div>`);
    let finished = false;
    const done = (v) => { if (finished) return; finished = true; sheet.onclose = null; sheet.close(); resolve(v); };
    sheet.onclose = () => done(null);
    $$('.radio [data-v]').forEach(b => b.onclick = () => done(b.dataset.v));
    setTimeout(() => $('.radio [data-v]').focus(), 30);
  });
}
// choosing a folder (for Move / Copy)
function pickFolder(title, start, verb, avoid = []){
  return new Promise(resolve => {
    let at = start, finished = false;
    const done = (v) => { if (finished) return; finished = true; sheet.onclose = null; sheet.close(); resolve(v); };
    const draw = async () => {
      let r;
      try { r = await api('folders?path=' + encodeURIComponent(at)); } catch (e) { toast(e.message); at = '/'; r = await api('folders?path=/'); }
      const parts = at.split('/').filter(Boolean); let acc = '';
      const bad = (p) => avoid.some(a => (p + '/').startsWith(a + '/')) || isRO(p);
      openSheet(title, `<div class="pcrumbs" aria-label="Where">${at === '/' ? '<b>My files</b>' : '<button type="button" data-go="/">My files</button>'}${parts.map((p, i) => { acc += '/' + p; return '<span aria-hidden="true">/</span>' + (i === parts.length - 1 ? `<b>${esc(p)}</b>` : `<button type="button" data-go="${esc(acc)}">${esc(p)}</button>`); }).join('')}</div>
        <div class="picklist" role="list">${at !== '/' ? `<button type="button" class="pickit" data-go="${esc(parent(at))}">${icon('back')}<span>Up to ${esc(base(parent(at)))}</span></button>` : ''}
          ${r.items.map(f => `<button type="button" class="pickit" data-go="${esc(f.path)}" ${bad(f.path) ? 'disabled' : ''}><span class="t-dir">${icon('k-dir')}</span><span>${esc(f.name)}</span>${icon('next')}</button>`).join('') || '<p class="sub" style="padding:10px">No folders in here.</p>'}</div>
        <div class="sheetfoot"><button type="button" class="ghost grow" id="pfNew" style="flex:0 1 auto">${icon('folderPlus')}New folder</button><span class="grow"></span><button type="button" class="ghost" id="pfNo">Cancel</button><button type="button" class="primary" id="pfGo" ${bad(at) ? 'disabled' : ''}>${icon('check')}${esc(verb)} here</button></div>`);
      sheet.onclose = () => done(null);
      $$('[data-go]').forEach(b => b.onclick = () => { at = b.dataset.go; draw(); });
      $('#pfNo').onclick = () => done(null);
      $('#pfGo').onclick = () => done(at);
      $('#pfNew').onclick = () => {                  // a name box at the top of the list
        if ($('#pfF')) return $('#pfIn').focus();
        $('#sheetBody .picklist').insertAdjacentHTML('afterbegin', `<form id="pfF" class="linkbox" style="padding:4px 0 8px"><label class="sr" for="pfIn">Name of the new folder</label><input class="pickin" id="pfIn" value="New folder" maxlength="250"><button class="primary" type="submit">${icon('check')}Make</button></form>`);
        const inp = $('#pfIn'); inp.focus(); inp.select();
        $('#pfF').onsubmit = async (e) => {
          e.preventDefault(); const n = inp.value.trim(); if (!n) return;
          try { const m = await api('mkdir', { method: 'POST', body: { path: join(at, n), unique: true } }); at = m.path; draw(); loadSide(); } catch (err) { toast(err.message); }
        };
      };
      const first = $('#sheetBody .pickit:not(:disabled)') || $('#pfGo'); if (first) first.focus();
    };
    draw();
  });
}

/* ================= picking several, and doing things to them ================= */
const SEL = new Set();
let selecting = false, anchor = null, clip = null;     // clip: {paths, cut} for Ctrl+C / Ctrl+X
const picked = () => [...new Set($$('[data-pick]', view()).map(el => el.dataset.path).filter(p => SEL.has(p)))];
const onScreen = () => [...new Set($$('[data-pick]', view()).map(el => el.dataset.path))];
const them = (ps) => ps.length === 1 ? `“${base(ps[0])}”` : plural(ps.length, 'item');
function paintSel(){
  $$('[data-pick]', view()).forEach(el => { const on = SEL.has(el.dataset.path); el.classList.toggle('sel', on); const i = ITEMS.get(el.dataset.path); if (i) el.setAttribute('aria-label', label(i) + (on ? ', picked' : '')); });
  view().classList.toggle('picking', SEL.size > 0 || selecting);
  const ps = picked();
  $('#selbar').classList.toggle('on', ps.length > 0 || selecting);
  document.body.classList.toggle('barup', ps.length > 0 || selecting);
  $('#selN').textContent = ps.length ? `${ps.length} picked` : 'Tap things to pick them';
  $('#selActs').innerHTML = ps.length ? actionsFor(ps).map(([k, l, ic, cls]) => `<button type="button" class="sbtn ${cls || ''}" data-act="${k}">${icon(ic)}<span>${l}</span></button>`).join('') : '';
}
function paintCut(){ $$('[data-pick]', view()).forEach(el => el.classList.toggle('cut', !!(clip && clip.cut && clip.paths.includes(el.dataset.path)))); }
function actionsFor(ps){
  const one = ps.length === 1, it = ITEMS.get(ps[0]) || {}, allStar = ps.every(p => (ITEMS.get(p) || {}).star);
  const ro = ps.some(isRO), toAth = !!ATH() && !ro && ps.every(p => forAthena(ITEMS.get(p) || { name: p }));
  if (ro) return [one && ['open', it.dir ? 'Open' : 'Look', 'open'], ['copy', 'Copy to…', 'copy'], ['download', ps.length > 1 || it.dir ? 'Download .zip' : 'Download', 'dl'], ['all', 'Pick all', 'pick']].filter(Boolean);
  return [
    one && ['open', it.dir ? 'Open' : 'Look', 'open'],
    one && ['rename', 'Rename', 'pen'],
    ['move', 'Move to…', 'folderIn'],
    ['copy', 'Copy to…', 'copy'],
    toAth && ['athena', 'Send to Athena', 'athena'],
    !!(me && me.chrysos) && ps.every(p => forChrysos(ITEMS.get(p) || { name: p })) && ['chrysos', 'Add to Chrysos', 'money'],
    one && ['share', 'Share link', 'link'],
    ['star', allStar ? 'Unstar' : 'Star', allStar ? 'starOn' : 'star'],
    ['download', ps.length > 1 || it.dir ? 'Download .zip' : 'Download', 'dl'],
    ['delete', 'Bin', 'trash', 'rm'],
    ['all', 'Pick all', 'pick'],
  ].filter(Boolean);
}
function inFolder(){ return here.route === 'files' && !isRO(here.path) ? here.path : '/'; }
async function sendToAthena(ps){
  const files = ps.filter(p => { const i = ITEMS.get(p) || { name: p }; return forAthena(i); });
  if (!files.length) { toast('Athena reads PDFs and photos of letters: pick one of those.'); return; }
  try {
    const r = await api('to-athena', { method: 'POST', body: { paths: files } });
    toast(r.done.length ? `Sent ${plural(r.done.length, 'file')} to Athena: it reads and files ${r.done.length === 1 ? 'it' : 'them'} in a moment (${r.done.length === 1 ? 'it stays' : 'they stay'} here too)` : (r.errors[0] || 'Nothing was sent.'));
  } catch (e) { toast(e.message); }
}
async function moveThem(ps, into, copy = false){
  if (isRO(into) && into !== athMount()) { toast('Athena’s folders are read-only here. Drop files on Letters & bills to send them to Athena.'); return; }
  if (into === athMount()) return sendToAthena(ps);
  if (ps.some(isRO)) copy = true;          // Athena's letters stay where Athena keeps them: you get a copy
  ps = ps.filter(p => p !== into && parent(p) !== into || copy);
  if (!ps.length) { toast(copy ? 'Nothing to copy.' : 'They’re already there.'); return; }
  try {
    const r = await api('move', { method: 'POST', body: { paths: ps, into, copy } });
    if (!r.done.length) { toast(r.errors[0] || 'Nothing changed.'); return; }
    const where = into === '/' ? 'My files' : base(into);
    const renamed = r.done.filter(d => base(d.to) !== base(d.from)).length;
    toast(`${copy ? 'Copied' : 'Moved'} ${plural(r.done.length, 'item')} to ${where}${renamed ? ` (${renamed} renamed so nothing was replaced)` : ''}${r.errors.length ? '. ' + r.errors[0] : ''}`, async () => {
      try {
        if (copy) await api('delete', { method: 'POST', body: { paths: r.done.map(d => d.to) } });
        else await api('move', { method: 'POST', body: { items: r.done.map(d => ({ from: d.to, to: d.from })) } });
        toast('Put back as it was'); refresh();
      } catch (e) { toast(e.message); }
    });
    if (!copy) r.done.forEach(d => SEL.delete(d.from));
    refresh();
  } catch (e) { toast(e.message); }
}
async function binThem(ps){
  try {
    const r = await api('delete', { method: 'POST', body: { paths: ps } });
    if (!r.done.length) { toast(r.errors[0] || 'Nothing was deleted.'); return; }
    r.done.forEach(p => SEL.delete(p));
    toast(`${r.done.length === 1 ? `“${base(r.done[0])}”` : plural(r.done.length, 'item')} moved to the bin`, async () => {
      try { await api('bin/restore', { method: 'POST', body: { ids: r.bin } }); toast('Put back'); refresh(); } catch (e) { toast(e.message); }
    });
    refresh();
  } catch (e) { toast(e.message); }
}
async function rename(p){
  const i = ITEMS.get(p) || { name: base(p), dir: false };
  const dot = i.dir ? -1 : i.name.lastIndexOf('.');
  const v = await ask(`Rename ${i.dir ? 'folder' : 'file'}`, i.name, { select: dot > 0 ? dot : null });
  if (!v || v === i.name) return;
  try {
    const r = await api('move', { method: 'POST', body: { items: [{ from: p, to: join(parent(p), v) }] } });
    if (!r.done.length) { toast(r.errors[0] || 'Couldn’t rename it.'); return; }
    const to = r.done[0].to;
    cameFrom = to; SEL.delete(p);
    toast(`Renamed to “${base(to)}”`, async () => { await api('move', { method: 'POST', body: { items: [{ from: to, to: p }] } }).catch(e => toast(e.message)); cameFrom = p; refresh(); });
    refresh();
  } catch (e) { toast(e.message); }
}
const ACT = {
  open(ps){ const i = ITEMS.get(ps[0]); if (!i) return; if (i.dir) location.hash = hashOf(i.path); else openViewer(i.path); },
  rename: (ps) => rename(ps[0]),
  async move(ps){ const to = await pickFolder(`Move ${them(ps)} to…`, inFolder(), 'Move', ps); if (to != null) moveThem(ps, to); },
  async copy(ps){ const to = await pickFolder(`Copy ${them(ps)} to…`, inFolder(), 'Copy'); if (to != null) moveThem(ps, to, true); },
  share: (ps) => shareSheet(ps[0]),
  async star(ps){
    const on = !ps.every(p => (ITEMS.get(p) || {}).star);
    try { await api('star', { method: 'POST', body: { paths: ps, on } }); toast(on ? `Starred ${them(ps)}` : `Unstarred ${them(ps)}`, async () => { await api('star', { method: 'POST', body: { paths: ps, on: !on } }); refresh(); }); refresh(); }
    catch (e) { toast(e.message); }
  },
  download(ps){
    const one = ps.length === 1 && !(ITEMS.get(ps[0]) || {}).dir;
    const a = document.createElement('a');
    a.href = one ? fileUrl(ps[0], true) : '/api/zip?paths=' + encodeURIComponent(JSON.stringify(ps));
    document.body.appendChild(a); a.click(); a.remove();
    toast(one ? 'Downloading' : 'Making a .zip as it downloads…');
  },
  delete: (ps) => binThem(ps),
  athena: (ps) => sendToAthena(ps),
  async chrysos(ps){
    try {
      const r = await api('to-chrysos', { method: 'POST', body: { paths: ps } });
      if (!r.done.length) { toast(r.errors[0] || 'Nothing was sent.'); return; }
      toast(`Sent to Chrysos. Open it to look through and add ${r.done.length === 1 ? 'it' : 'them'}`, null, { label: 'Open Chrysos', href: chrysosUrl() + '/#/import' });
    } catch (e) { toast(e.message); }
  },
  all: () => { onScreen().forEach(p => SEL.add(p)); paintSel(); say(`Picked all ${SEL.size}`); },
};
$('#selActs').addEventListener('click', (e) => { const b = e.target.closest('[data-act]'); if (b) ACT[b.dataset.act](picked()); });
$('#selX').onclick = () => { SEL.clear(); selecting = false; const m = $('#selMode'); if (m) m.setAttribute('aria-pressed', 'false'); paintSel(); };

// share links
async function shareSheet(p){
  const i = ITEMS.get(p) || { name: base(p) };
  const draw = async () => {
    let r;
    try { r = await api('share?path=' + encodeURIComponent(p)); } catch (e) { toast(e.message); return; }
    const l = r.links[0];
    const who = 'Anyone with the link can open it, if they can reach this PC over Tailscale (your devices, and anyone you’ve shared your Tailscale with).';
    if (!l) {
      openSheet(`Share “${i.name}”`, `<p>Make a link to ${i.dir ? 'this folder' : 'this file'} to send to someone. ${who}</p>
        <div class="sheetfoot"><button type="button" class="ghost" id="shNo">Cancel</button><button type="button" class="primary" id="shMake">${icon('link')}Make a link</button></div>`);
      $('#shNo').onclick = () => sheet.close();
      $('#shMake').onclick = async (e) => { e.currentTarget.disabled = true; try { const n = await api('share', { method: 'POST', body: { path: p } }); await copyText(n.url, 'Link made and copied'); refresh(); draw(); } catch (err) { toast(err.message); } };
      $('#shMake').focus();
      return;
    }
    openSheet(`Share “${i.name}”`, `<div class="linkbox"><label class="sr" for="shUrl">The link</label><input class="pickin" id="shUrl" readonly value="${esc(l.url)}"><button class="primary" type="button" id="shCopy">${icon('copy')}Copy</button></div>
      <p style="font-size:12px">${who}</p>
      <label class="field">Stops working on (optional)<input type="date" id="shExp" value="${esc(l.expires)}" min="${new Date(Date.now() + 864e5).toISOString().slice(0, 10)}"></label>
      <label class="field">Password (optional)<input type="password" id="shPw" placeholder="${l.password ? 'Set: type a new one to change it' : 'None'}" autocomplete="new-password"></label>
      <div class="sheetfoot"><button type="button" class="ghost rm" id="shStop">${icon('x')}Stop sharing</button><span class="grow"></span><span class="sub" id="shSaved" role="status"></span><button type="button" class="ghost" id="shDone">Done</button></div>`);
    $('#shCopy').onclick = () => copyText(l.url, 'Link copied');
    $('#shUrl').onfocus = (e) => e.target.select();
    const upd = async (body, msg) => { try { await api('share', { method: 'PUT', body: { id: l.id, ...body } }); $('#shSaved').textContent = msg; } catch (e) { $('#shSaved').textContent = e.message; } };
    $('#shExp').onchange = (e) => upd({ expires: e.target.value }, e.target.value ? 'Saved: it stops working then' : 'Saved');
    $('#shPw').onchange = (e) => { if (e.target.value) upd({ password: e.target.value }, 'Password set'); };
    $('#shDone').onclick = () => sheet.close();
    const stop = $('#shStop');
    stop.onclick = async () => {
      if (!stop.classList.contains('sure')) { stop.classList.add('sure'); stop.innerHTML = `${icon('x')}The link stops working: sure?`; say('Press again to stop sharing'); return; }
      try { await api('share?id=' + encodeURIComponent(l.id), { method: 'DELETE' }); sheet.close(); toast('Not shared any more'); refresh(); } catch (e) { toast(e.message); }
    };
    $('#shCopy').focus();
  };
  draw();
}

/* ================= clicking, pressing, keys ================= */
let pressed = null, longT = null, justLong = false;
function toggle(p, on){ (on ?? !SEL.has(p)) ? SEL.add(p) : SEL.delete(p); anchor = p; }
view().addEventListener('click', (e) => {
  const el = e.target.closest('[data-pick],[data-recent]'); if (!el) return;
  const p = el.dataset.path;
  if (justLong) { e.preventDefault(); justLong = false; return; }
  if (el.hasAttribute('data-recent')) { e.preventDefault(); const i = ITEMS.get(p); if (i) openViewer(p, [i]); return; }
  const tick = e.target.closest('.tick');
  if (tick || e.ctrlKey || e.metaKey || e.shiftKey || SEL.size || selecting) {
    e.preventDefault();
    if (e.shiftKey && anchor != null) {
      const list = onScreen(), a = list.indexOf(anchor), b = list.indexOf(p);
      if (a >= 0 && b >= 0) list.slice(Math.min(a, b), Math.max(a, b) + 1).forEach(x => SEL.add(x));
    } else toggle(p);
    paintSel(); el.focus({ preventScroll: true }); roving(el);
    return;
  }
  const i = ITEMS.get(p);
  if (i && !i.dir) { e.preventDefault(); openViewer(p); }     // a file: look at it here (the link still opens it in a new tab)
});
view().addEventListener('dblclick', (e) => { const el = e.target.closest('[data-pick]'); if (el && (SEL.size || selecting)) ACT.open([el.dataset.path]); });
view().addEventListener('pointerdown', (e) => {
  if (e.pointerType !== 'touch') return;
  const el = e.target.closest('[data-pick]'); if (!el) return;
  pressed = { x: e.clientX, y: e.clientY };
  clearTimeout(longT);
  longT = setTimeout(() => { justLong = true; toggle(el.dataset.path, true); paintSel(); navigator.vibrate?.(15); say(`Picked ${base(el.dataset.path)}`); }, 450);
});
view().addEventListener('pointermove', (e) => { if (pressed && Math.hypot(e.clientX - pressed.x, e.clientY - pressed.y) > 10) { clearTimeout(longT); pressed = null; } });
['pointerup', 'pointercancel'].forEach(t => view().addEventListener(t, () => { clearTimeout(longT); pressed = null; setTimeout(() => { justLong = false; }, 400); }));

// right-click (and the menu key / Shift+F10)
const ctx = $('#ctx');
function showMenu(x, y, ps, { blank = false } = {}){
  const acts = blank ? [['newfolder', 'New folder', 'folderPlus'], ['upload', 'Upload files', 'up'], clip && ['paste', clip.cut ? `Move ${plural(clip.paths.length, 'item')} here` : `Paste ${plural(clip.paths.length, 'item')} here`, 'copy']].filter(Boolean)
    : actionsFor(ps).filter(a => a[0] !== 'all');
  ctx.innerHTML = `<div class="ctxh">${blank ? esc(base(inFolder())) : esc(them(ps))}</div>` + acts.map(([k, l, ic, cls]) => `<button type="button" role="menuitem" class="${cls || ''}" data-act="${k}">${icon(ic)}${l}</button>`).join('');
  ctx.style.display = 'flex';
  const w = ctx.offsetWidth, h = ctx.offsetHeight;
  ctx.style.left = Math.max(8, Math.min(x, innerWidth - w - 8)) + 'px'; ctx.style.top = Math.max(8, Math.min(y, innerHeight - h - 8)) + 'px';
  ctx.dataset.blank = blank ? '1' : '';
  ctx.querySelector('button').focus();
}
const hideMenu = () => { if (ctx.style.display !== 'none') { ctx.style.display = 'none'; } };
view().addEventListener('contextmenu', (e) => {
  if (touchy || justLong) { if (e.target.closest('[data-pick]')) e.preventDefault(); return; }
  const el = e.target.closest('[data-pick]');
  if (!el) {
    if (here.route !== 'files' || e.target.closest('input,textarea,a,button,select')) return;
    e.preventDefault(); showMenu(e.clientX, e.clientY, [], { blank: true }); return;
  }
  e.preventDefault();
  if (!SEL.has(el.dataset.path)) { SEL.clear(); toggle(el.dataset.path, true); paintSel(); }
  showMenu(e.clientX, e.clientY, picked());
});
ctx.addEventListener('click', (e) => {
  const b = e.target.closest('[data-act]'); if (!b) return;
  hideMenu();
  const k = b.dataset.act;
  if (k === 'newfolder') return newFolder();
  if (k === 'upload') return $('#pickFiles').click();
  if (k === 'paste') return paste();
  ACT[k](picked());
});
ctx.addEventListener('keydown', (e) => {
  const bs = $$('button', ctx), i = bs.indexOf(document.activeElement);
  if (e.key === 'ArrowDown') { e.preventDefault(); bs[(i + 1) % bs.length].focus(); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); bs[(i - 1 + bs.length) % bs.length].focus(); }
  else if (e.key === 'Escape' || e.key === 'Tab') { e.preventDefault(); hideMenu(); const f = $('[data-pick][tabindex="0"]', view()); if (f) f.focus(); }
});
addEventListener('pointerdown', (e) => { if (!ctx.contains(e.target)) hideMenu(); }, true);
addEventListener('scroll', hideMenu, true);

// moving around with the keyboard: one item takes Tab, arrows go between them
function roving(el){ $$('[data-pick][tabindex="0"]', view()).forEach(x => { if (x !== el) x.tabIndex = -1; }); el.tabIndex = 0; }
view().addEventListener('focusin', (e) => { const el = e.target.closest('[data-pick]'); if (el) roving(el); });
function columns(list){
  if (settings.view === 'list' || list.length < 2) return 1;
  const top = list[0].offsetTop; let n = 0;
  for (const el of list) { if (el.offsetTop !== top) break; n++; }
  return Math.max(1, n);
}
view().addEventListener('keydown', (e) => {
  const el = e.target.closest('[data-pick]'); if (!el || e.target.closest('input')) return;
  const list = $$('[data-pick]', view()), i = list.indexOf(el), cols = columns(list);
  const go = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: cols, ArrowUp: -cols, Home: -i, End: list.length - 1 - i, PageDown: cols * 4, PageUp: -cols * 4 }[e.key];
  if (go !== undefined && !(settings.view === 'list' && (e.key === 'ArrowLeft' || e.key === 'ArrowRight'))) {
    e.preventDefault();
    const next = list[Math.max(0, Math.min(list.length - 1, i + go))];
    if (e.shiftKey) { if (anchor == null) anchor = el.dataset.path; const a = onScreen().indexOf(anchor), b = list.indexOf(next); SEL.clear(); list.slice(Math.min(a, b), Math.max(a, b) + 1).forEach(x => SEL.add(x.dataset.path)); paintSel(); }
    next.focus(); next.scrollIntoView({ block: 'nearest' });
    return;
  }
  if (e.key === ' ') { e.preventDefault(); toggle(el.dataset.path); paintSel(); say(SEL.has(el.dataset.path) ? `Picked ${base(el.dataset.path)}. ${SEL.size} picked` : `Let go of ${base(el.dataset.path)}`); return; }
  if (e.key === 'Enter' && !(e.ctrlKey || e.metaKey)) { e.preventDefault(); ACT.open([el.dataset.path]); return; }
  if (e.key === 'ContextMenu' || (e.shiftKey && e.key === 'F10')) {
    e.preventDefault(); if (!SEL.has(el.dataset.path)) { SEL.clear(); toggle(el.dataset.path, true); paintSel(); }
    const r = el.getBoundingClientRect(); showMenu(r.left + 20, r.top + 20, picked());
  }
});
function paste(){
  if (!clip || here.route !== 'files') return;
  const c = clip; if (c.cut) clip = null;
  moveThem(c.paths, here.path, !c.cut); paintCut();
}
addEventListener('keydown', (e) => {
  if (!me || sheet.open || $('#viewer').open || e.target.closest('input,textarea,select,[contenteditable]')) return;
  const ps = picked().length ? picked() : (document.activeElement?.closest?.('[data-pick]') ? [document.activeElement.closest('[data-pick]').dataset.path] : []);
  const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (mod && k === 'a' && onScreen().length) { e.preventDefault(); ACT.all(); }
  else if (e.key === 'Escape') { hideMenu(); if (SEL.size || selecting) { SEL.clear(); selecting = false; paintSel(); say('Let go of everything'); } else if (clip) { clip = null; paintCut(); } }
  else if (e.key === 'Delete' && ps.length) { e.preventDefault(); binThem(ps); }
  else if (e.key === 'F2' && ps.length === 1) { e.preventDefault(); rename(ps[0]); }
  else if (mod && (k === 'c' || k === 'x') && ps.length && !getSelection().toString()) { e.preventDefault(); clip = { paths: ps, cut: k === 'x' }; paintCut(); toast(`${k === 'x' ? 'Ready to move' : 'Copied'} ${them(ps)}. Open a folder and press Ctrl+V`); }
  else if (mod && k === 'v' && clip) { e.preventDefault(); paste(); }
  else if (e.key === 'Backspace' && here.route === 'files' && here.path !== '/') { e.preventDefault(); cameFrom = here.path; location.hash = hashOf(parent(here.path)); }
  else if (e.key === '/' && !mod) { e.preventDefault(); $('#q').focus(); }
  else if (mod && e.shiftKey && k === 'n') { e.preventDefault(); newFolder(); }
});

/* ================= dragging: items onto folders; files from the computer into Hermes ================= */
const DRAG = 'application/x-hermes-items';
let dragging = null;
view().addEventListener('dragstart', (e) => {
  const el = e.target.closest('[data-pick]'); if (!el) return;
  if (!SEL.has(el.dataset.path)) { SEL.clear(); toggle(el.dataset.path, true); paintSel(); }
  dragging = picked();
  e.dataTransfer.effectAllowed = 'copyMove';
  e.dataTransfer.setData(DRAG, JSON.stringify(dragging));
  e.dataTransfer.setData('text/plain', dragging.map(base).join('\n'));
  if (dragging.length === 1 && !(ITEMS.get(dragging[0]) || {}).dir)        // Chrome/Edge: drop it on your desktop to save a copy
    e.dataTransfer.setData('DownloadURL', `application/octet-stream:${base(dragging[0]).replace(/:/g, ' ')}:${location.origin}${fileUrl(dragging[0], true)}`);
  const g = $('#dragGhost'); g.textContent = dragging.length === 1 ? base(dragging[0]) : `${dragging.length} items`;
  e.dataTransfer.setDragImage(g, 16, 16);
  document.body.classList.add('dragging');
});
view().addEventListener('dragend', () => { dragging = null; document.body.classList.remove('dragging'); $$('.over').forEach(x => x.classList.remove('over')); });
const isItems = (e) => [...(e.dataTransfer?.types || [])].includes(DRAG);
const isFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files') && !isItems(e);
function dropTarget(e){
  const t = e.target.closest?.('[data-drop]');
  if (!t) return null;
  const d = t.dataset.drop;
  if (isItems(e)) {
    if (d.startsWith('folder:') && dragging && dragging.some(p => (d.slice(7) + '/').startsWith(p + '/'))) return null;   // not into itself
    return t;
  }
  if (isFiles(e) && (d.startsWith('folder:') || d === 'athena')) return t;
  return null;
}
document.addEventListener('dragover', (e) => {
  const t = dropTarget(e);
  $$('.over').forEach(x => x !== t && x.classList.remove('over'));
  if (!t) return;
  e.preventDefault();
  const copy = isFiles(e) || e.ctrlKey || e.altKey || e.metaKey;
  e.dataTransfer.dropEffect = copy ? 'copy' : 'move';
  t.classList.add('over');
  if (isFiles(e)) $('#dropText').textContent = t.dataset.drop === 'athena' ? 'Drop to send them to Athena (it reads and files letters and bills)' : `Drop to upload into ${t.dataset.drop.slice(7) === '/' ? 'My files' : base(t.dataset.drop.slice(7))}`;
});
document.addEventListener('drop', async (e) => {
  const t = dropTarget(e);
  $$('.over').forEach(x => x.classList.remove('over'));
  if (!t) return;
  e.preventDefault(); e.stopPropagation(); hideCover();
  const d = t.dataset.drop;
  if (isFiles(e)) { const got = await filesFrom(e.dataTransfer); return d === 'athena' ? uploadAthena(got) : upload(got, d.slice(7)); }
  const ps = JSON.parse(e.dataTransfer.getData(DRAG) || '[]');
  if (!ps.length) return;
  if (d === 'athena') return sendToAthena(ps);
  if (d === 'bin') { if (ps.some(isRO)) { toast('Athena’s letters can only be deleted in Athena.'); return; } return binThem(ps); }
  if (d === 'star') return api('star', { method: 'POST', body: { paths: ps, on: true } }).then(() => { toast(`Starred ${them(ps)}`); refresh(); });
  moveThem(ps, d.slice(7), e.ctrlKey || e.altKey || e.metaKey);
}, true);
// files and folders from the computer, dropped on the page itself: into the folder you're in
let depth = 0;
function hideCover(){ depth = 0; $('#dropCover').classList.remove('on'); }
addEventListener('dragenter', (e) => { if (isFiles(e) && me) { e.preventDefault(); depth++; $('#dropText').textContent = here.route === 'files' && isRO(here.path) ? 'Drop to send them to Athena' : `Drop to upload into ${here.route === 'files' && here.path !== '/' ? base(here.path) : 'My files'}`; $('#dropCover').classList.add('on'); } });
addEventListener('dragleave', (e) => { if (isFiles(e) && --depth <= 0) hideCover(); });
addEventListener('dragover', (e) => { if (isFiles(e)) e.preventDefault(); });
addEventListener('drop', async (e) => { if (!isFiles(e)) return; e.preventDefault(); hideCover(); if (!me) return; const got = await filesFrom(e.dataTransfer); here.route === 'files' && isRO(here.path) ? uploadAthena(got) : upload(got, inFolder()); });

// what was dropped: files, and the files inside dropped folders (kept in their folders)
async function filesFrom(dt){
  const entries = [...(dt.items || [])].map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
  if (!entries.length) return [...dt.files].map(f => ({ file: f, rel: f.name }));
  const out = [], dirs = [];
  const readAll = (reader) => new Promise(res => { const all = []; const next = () => reader.readEntries(b => { if (!b.length) res(all); else { all.push(...b); next(); } }, () => res(all)); next(); });
  async function walk(entry, at){
    if (entry.isFile) { const f = await new Promise(res => entry.file(res, () => res(null))); if (f) out.push({ file: f, rel: at + f.name }); }
    else if (entry.isDirectory) { dirs.push(at + entry.name); for (const c of await readAll(entry.createReader())) await walk(c, at + entry.name + '/'); }
  }
  for (const en of entries) await walk(en, '');
  out.dirs = dirs;
  return out;
}

/* ================= uploading ================= */
const PIECE = 32 * 1024 * 1024, SMALL = 32 * 1024 * 1024;
const UPS = [];       // {name, folder, size, sent, state: waiting|sending|done|failed|skipped|cancelled, xhr, err}
let upWorkers = 0;
function xhr(method, url, body, onProgress, job){
  return new Promise((res, rej) => {
    const x = new XMLHttpRequest(); job.xhr = x;
    x.open(method, url); x.withCredentials = true;
    if (body && !(body instanceof Blob)) x.setRequestHeader('Content-Type', 'application/json');
    x.upload.onprogress = (e) => onProgress && onProgress(e.loaded);
    x.onload = () => { let j = {}; try { j = JSON.parse(x.responseText || '{}'); } catch {} x.status >= 200 && x.status < 300 ? res(j) : rej(new Error(j.error || `Failed (${x.status})`)); };
    x.onerror = () => rej(new Error('The connection dropped'));
    x.onabort = () => rej(new Error('cancelled'));
    x.send(body instanceof Blob ? body : body ? JSON.stringify(body) : null);
  });
}
async function sendOne(job){
  const f = job.file, mtime = Math.floor((f.lastModified || Date.now()) / 1000);
  if (job.athena) { await xhr('PUT', '/api/athena-upload?' + new URLSearchParams({ name: f.name }), f, (n) => { job.sent = n; paintUps(); }, job); return; }
  if (f.size <= SMALL) {
    const q = new URLSearchParams({ folder: job.folder, name: f.name, conflict: job.conflict, mtime });
    const r = await xhr('PUT', '/api/upload?' + q, f, (n) => { job.sent = n; paintUps(); }, job);
    if (r.skipped) { job.state = 'skipped'; return; }
    job.saved = r.path;
    return;
  }
  const st = await xhr('POST', '/api/upload/start', { folder: job.folder, name: f.name, size: f.size, conflict: job.conflict }, null, job);
  if (st.skipped) { job.state = 'skipped'; return; }
  job.upId = st.id;
  for (let off = 0, n = 1; off < f.size; off += PIECE, n++) {
    const piece = f.slice(off, off + PIECE);
    const q = new URLSearchParams({ id: st.id, n, path: st.path, total: f.size });
    for (let tries = 0; ; tries++) {           // a dropped piece is tried again, three times
      try { await xhr('PUT', '/api/upload/chunk?' + q, piece, (s) => { job.sent = off + s; paintUps(); }, job); break; }
      catch (e) { if (e.message === 'cancelled' || tries >= 2) throw e; await new Promise(r => setTimeout(r, 2000 * (tries + 1))); }
    }
  }
  job.sent = f.size; paintUps();
  const r = await xhr('POST', '/api/upload/finish', { id: st.id, path: st.path, total: f.size, mtime }, null, job);
  job.saved = r.path;
}
async function worker(){
  upWorkers++;
  try {
    for (;;) {
      const job = UPS.find(j => j.state === 'waiting');
      if (!job) break;
      job.state = 'sending'; paintUps();
      try { await sendOne(job); if (job.state === 'sending') job.state = 'done'; }
      catch (e) {
        if (e.message === 'cancelled') { job.state = 'cancelled'; if (job.upId) api('upload/cancel', { method: 'POST', body: { id: job.upId } }).catch(() => {}); }
        else { job.state = 'failed'; job.err = e.message; }
      }
      paintUps();
    }
  } finally {
    upWorkers--;
    if (!upWorkers) uploadsDone();
  }
}
function startWorkers(){
  const want = Math.min(3, UPS.filter(j => j.state === 'waiting').length) - upWorkers;
  for (let i = 0; i < want; i++) worker();
}
let lastBatchAt = 0, upsHideT = null;
function uploadsDone(){
  const done = UPS.filter(j => j.state === 'done' && j.batch === lastBatchAt).length, bad = UPS.filter(j => j.state === 'failed' && j.batch === lastBatchAt).length;
  if (done || bad) say(`Upload finished: ${plural(done, 'file')} added${bad ? `, ${bad} didn't` : ''}`);
  refresh();
  // all went well: tidy the box away after a moment (it stays if anything failed, to try again)
  clearTimeout(upsHideT);
  if (!UPS.some(j => j.state === 'failed')) upsHideT = setTimeout(() => { if (!UPS.some(j => j.state === 'waiting' || j.state === 'sending')) { UPS.length = 0; $('#ups').classList.remove('on'); } }, 4000);
}
function uploadAthena(got){
  const ok = (got || []).filter(g => forAthena({ name: g.file.name }));
  if (!ok.length) { toast('Athena reads PDFs and photos of letters: those weren’t any.'); return; }
  if (ok.length < got.length) toast(`${plural(got.length - ok.length, 'file')} skipped: Athena reads PDFs and photos`);
  const batch = lastBatchAt = Date.now();
  ok.forEach(g => UPS.push({ file: g.file, name: g.file.name, folder: 'Athena', size: g.file.size, sent: 0, state: 'waiting', athena: true, batch }));
  clearTimeout(upsHideT); $('#ups').classList.add('on'); $('#ups').classList.remove('min');
  paintUps(); say(`Sending ${plural(ok.length, 'file')} to Athena`); startWorkers();
}
async function upload(got, folder){
  if (!got || (!got.length && !(got.dirs || []).length)) return;
  folder = folder || '/';
  // folders that were dropped: make them first (keeps their shape)
  const dirs = new Set(got.dirs || []);
  for (const g of got) { const d = g.rel.split('/').slice(0, -1).join('/'); if (d) dirs.add(d); }
  // already there? ask once, for the lot
  const tops = [...new Set(got.map(g => g.rel.split('/')[0]))];
  let conflict = 'keep';
  try {
    const r = await api('conflicts', { method: 'POST', body: { folder, names: tops } });
    const files = r.taken.filter(n => got.some(g => g.rel === n));
    if (files.length) {
      const c = await choose(files.length === 1 ? `“${files[0]}” is already here` : `${files.length} of these are already here`,
        `${esc(folder === '/' ? 'My files' : base(folder))} already has ${files.length === 1 ? 'a file' : 'files'} with ${files.length === 1 ? 'that name' : 'those names'}.`,
        files.length === 1 ? [['replace', 'Replace it', 'The new one takes its place (Nextcloud keeps the old one as an earlier version)'], ['keep', 'Keep both', `The new one gets a number, like “${files[0].replace(/(\.[^.]+)?$/, ' (2)$1')}”`], ['skip', 'Skip it', 'Leave the one that’s there']]
          : [['replace', 'Replace them', 'The new ones take their place (Nextcloud keeps the old ones as earlier versions)'], ['keep', 'Keep both', 'The new ones get a number, like “photo (2).jpg”'], ['skip', 'Skip them', 'Only add the ones that aren’t here yet']]);
      if (!c) return;
      conflict = c;
    }
  } catch {}
  try { for (const d of [...dirs].sort((a, b) => a.length - b.length)) await api('mkdir', { method: 'POST', body: { path: join(folder, d), parents: true } }); }
  catch (e) { toast(e.message); return; }
  const batch = lastBatchAt = Date.now();
  for (const g of got) {
    const sub = g.rel.split('/').slice(0, -1).join('/');
    UPS.push({ file: g.file, name: g.file.name, folder: sub ? join(folder, sub) : folder, size: g.file.size, sent: 0, state: 'waiting', conflict: sub ? 'keep' : conflict, batch });
  }
  clearTimeout(upsHideT); $('#ups').classList.add('on'); $('#ups').classList.remove('min');
  paintUps();
  say(`Uploading ${plural(got.length, 'file')} to ${folder === '/' ? 'My files' : base(folder)}`);
  if (!got.length) refresh();
  startWorkers();
}
function paintUps(){
  const list = UPS.slice(-200);
  const live = UPS.filter(j => j.state === 'waiting' || j.state === 'sending');
  const total = UPS.filter(j => j.batch >= (live[0] || UPS[UPS.length - 1] || {}).batch);
  const all = total.reduce((n, j) => n + j.size, 0), sent = total.reduce((n, j) => n + (j.state === 'done' || j.state === 'skipped' ? j.size : j.sent), 0);
  const failed = UPS.filter(j => j.state === 'failed').length;
  $('#upsTitle').textContent = live.length ? `Uploading ${plural(live.length, 'file')}… ${all ? Math.floor(100 * sent / all) : 0}%` : failed ? `${plural(failed, 'file')} didn’t upload` : 'Uploads finished';
  $('#upsBar').style.width = (all ? 100 * sent / all : 100) + '%';
  $('#upsList').innerHTML = list.slice().reverse().map((j) => {
    const idx = UPS.indexOf(j);
    const st = { waiting: 'Waiting', sending: `${size(j.sent)} of ${size(j.size)}`, done: '✓ Added', failed: j.err || 'Didn’t upload', skipped: 'Skipped (already there)', cancelled: 'Cancelled' }[j.state];
    return `<div class="up"><span>${esc(j.name)}</span>${j.state === 'sending' || j.state === 'waiting' ? `<button type="button" data-cancel="${idx}" aria-label="Cancel ${esc(j.name)}">Cancel</button>` : j.state === 'failed' ? `<button type="button" data-retry="${idx}" aria-label="Try ${esc(j.name)} again">Try again</button>` : '<span></span>'}
      <small class="${j.state === 'failed' ? 'bad' : j.state === 'done' ? 'ok' : ''}">${esc(j.athena && j.state === 'done' ? '✓ Sent: Athena reads it next' : st)} · ${esc(j.athena ? 'to Athena' : j.folder === '/' ? 'My files' : base(j.folder))}</small>
      ${j.state === 'sending' ? `<span class="pbar"><i style="width:${j.size ? 100 * j.sent / j.size : 0}%"></i></span>` : ''}</div>`;
  }).join('');
}
$('#upsList').addEventListener('click', (e) => {
  const c = e.target.closest('[data-cancel]'), r = e.target.closest('[data-retry]');
  if (c) { const j = UPS[+c.dataset.cancel]; if (j.state === 'waiting') j.state = 'cancelled'; else if (j.xhr) j.xhr.abort(); paintUps(); }
  if (r) { const j = UPS[+r.dataset.retry]; j.state = 'waiting'; j.sent = 0; j.err = ''; paintUps(); startWorkers(); }
});
$('#upsMin').onclick = () => { const m = $('#ups').classList.toggle('min'); $('#upsMin').setAttribute('aria-label', m ? 'Show more' : 'Show less'); };
$('#upsX').onclick = () => {
  if (UPS.some(j => j.state === 'waiting' || j.state === 'sending')) { $('#ups').classList.add('min'); toast('Still uploading: it carries on in the background'); return; }
  UPS.length = 0; $('#ups').classList.remove('on');
};
addEventListener('beforeunload', (e) => { if (UPS.some(j => j.state === 'waiting' || j.state === 'sending')) { e.preventDefault(); e.returnValue = ''; } });

// buttons that add things
async function newFolder(){
  if (here.route === 'files' && isRO(here.path)) { toast('Athena keeps its own folders: make yours in My files.'); location.hash = '#/files'; return; }
  const v = await ask('New folder', 'New folder', { note: here.route === 'files' && here.path !== '/' ? `In ${base(here.path)}` : 'In My files', button: 'Make it' });
  if (!v) return;
  try { const r = await api('mkdir', { method: 'POST', body: { path: join(inFolder(), v), unique: true } }); cameFrom = r.path; toast(`Made “${r.name}”`); if (here.route !== 'files') location.hash = hashOf(inFolder()); refresh(); }
  catch (e) { toast(e.message); }
}
$('#newBtn').onclick = newFolder;
$('#upBtn').onclick = (e) => {
  const r = e.currentTarget.getBoundingClientRect();
  ctx.innerHTML = `<div class="ctxh">Upload to ${esc(base(inFolder()))}</div><button type="button" role="menuitem" data-up="files">${icon('k-other')}Files</button><button type="button" role="menuitem" data-up="folder">${icon('folder')}A whole folder</button>`;
  ctx.style.display = 'flex'; ctx.dataset.blank = '';
  ctx.style.left = Math.min(r.right - ctx.offsetWidth, innerWidth - ctx.offsetWidth - 8) + 'px'; ctx.style.top = (r.bottom + 6) + 'px';
  ctx.querySelector('button').focus();
};
ctx.addEventListener('click', (e) => { const b = e.target.closest('[data-up]'); if (!b) return; hideMenu(); $(b.dataset.up === 'folder' ? '#pickFolder' : '#pickFiles').click(); });
$('#mUp').onclick = () => {
  openSheet(`Add to ${base(inFolder())}`, `<div class="radio"><button type="button" data-m="files"><b>${icon('k-other')} Files</b><small>From your phone</small></button><button type="button" data-m="camera"><b>${icon('camera')} Take a photo or video</b></button><button type="button" data-m="folder"><b>${icon('folderPlus')} New folder</b></button></div>`);
  $$('[data-m]').forEach(b => b.onclick = () => { sheet.close(); ({ files: () => $('#pickFiles').click(), camera: () => $('#camera').click(), folder: newFolder })[b.dataset.m](); });
};
const fromInput = (inp) => () => {
  const files = [...inp.files]; inp.value = '';
  const got = files.map(f => ({ file: f, rel: f.webkitRelativePath || f.name }));
  upload(got, inFolder());
};
$('#pickFiles').onchange = fromInput($('#pickFiles'));
$('#pickFolder').onchange = fromInput($('#pickFolder'));
$('#camera').onchange = fromInput($('#camera'));

/* ================= looking at a file ================= */
const viewer = $('#viewer');
let vList = [], vAt = 0;
function openViewer(p, list){
  vList = (list || shown).filter(i => !i.dir);
  vAt = Math.max(0, vList.findIndex(i => i.path === p));
  if (!vList.length) { const i = ITEMS.get(p); if (!i) return; vList = [i]; vAt = 0; }
  if (!viewer.open) viewer.showModal();
  showFile();
}
function showFile(){
  const i = vList[vAt], k = kind(i), url = fileUrl(i.path);
  $('#vTitle').textContent = i.name;
  $('#vN').textContent = vList.length > 1 ? `${vAt + 1} of ${vList.length}` : size(i.size);
  $('#vDl').href = fileUrl(i.path, true);
  const b = $('#vBody');
  let inner;
  if (k === 'img' && !/heic|heif|tiff/.test(i.type)) inner = `<img src="${url}" alt="${esc(i.name)}">`;
  else if (k === 'img') inner = `<img src="/api/thumb?id=${i.id}&s=1024&e=${encodeURIComponent(i.etag || '')}" alt="${esc(i.name)}">`;
  else if (k === 'vid') inner = `<video src="${url}" controls autoplay playsinline></video>`;
  else if (k === 'aud') inner = `<div class="other"><span class="big t-aud">${icon('k-aud')}</span><b>${esc(i.name)}</b><audio src="${url}" controls autoplay></audio></div>`;
  else if (k === 'pdf' && !touchy) inner = `<iframe src="${url}" title="${esc(i.name)}"></iframe>`;
  else if ((k === 'txt' || k === 'code') && i.size < 2e6) inner = `<pre tabindex="0" aria-label="${esc(i.name)}">Loading…</pre>`;
  else inner = `<div class="other"><span class="big t-${k}">${icon('k-' + k)}</span><b>${esc(i.name)}</b><span>${esc(KIND_NAME[k])} · ${esc(size(i.size))} · changed ${esc(ago(i.mtime))}</span>
    <span style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center"><a class="primary" href="${fileUrl(i.path, true)}">${icon('dl')}Download</a>${k === 'pdf' ? `<a class="ghost" href="${url}" target="_blank" rel="noopener">${icon('open')}Open</a>` : ''}</span></div>`;
  b.innerHTML = `<button class="vnav l" type="button" id="vPrev" aria-label="Previous" ${vAt ? '' : 'disabled'}>${icon('back')}</button>${inner}<button class="vnav r" type="button" id="vNext" aria-label="Next" ${vAt < vList.length - 1 ? '' : 'disabled'}>${icon('next')}</button>`;
  $('#vPrev').onclick = () => step(-1); $('#vNext').onclick = () => step(1);
  const pre = b.querySelector('pre');
  if (pre) fetch(url, { credentials: 'same-origin' }).then(r => r.text()).then(t => { pre.textContent = t; }).catch(() => { pre.textContent = 'Couldn’t open it.'; });
  say(`${i.name}${vList.length > 1 ? `, ${vAt + 1} of ${vList.length}` : ''}`);
}
function step(d){ const n = vAt + d; if (n < 0 || n >= vList.length) return; vAt = n; showFile(); }
$('#vX').onclick = () => viewer.close();
$('#vShare').onclick = () => { const p = vList[vAt].path; viewer.close(); shareSheet(p); };
viewer.addEventListener('close', () => { $('#vBody').innerHTML = ''; const el = view().querySelector(`[data-path="${CSS.escape((vList[vAt] || {}).path || '')}"]`); if (el) el.focus({ preventScroll: true }); });
viewer.addEventListener('keydown', (e) => {
  if (e.target.closest('video,audio') && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) return;
  if (e.key === 'ArrowRight') { e.preventDefault(); step(1); } else if (e.key === 'ArrowLeft') { e.preventDefault(); step(-1); }
});
{ let sx = null; viewer.addEventListener('touchstart', (e) => { sx = e.touches[0].clientX; }, { passive: true }); viewer.addEventListener('touchend', (e) => { if (sx == null) return; const dx = e.changedTouches[0].clientX - sx; if (Math.abs(dx) > 60) step(dx < 0 ? 1 : -1); sx = null; }); }

/* ================= the sidebar ================= */
async function loadSide(){
  try { places = (await api('folders?path=/')).items; } catch {}
  $('#placeNav').innerHTML = `<div class="navlabel">Folders<button class="lbtn" id="sideNew" type="button" title="New folder" aria-label="New folder">${icon('plus')}</button></div>` +
    places.filter(f => f.path !== athMount()).slice(0, 14).map(f => `<a class="nav" href="${hashOf(f.path)}" data-route="place:${esc(f.path)}" data-drop="folder:${esc(f.path)}">${icon('folder')}<span class="nm">${esc(f.name)}</span></a>`).join('');
  $('#sideNew').onclick = newFolder;
  const a = ATH(), li = $('#athNav');
  if (a && li) {
    li.classList.remove('hidden');
    li.href = a.mount ? hashOf(a.mount) : athenaUrl();
    if (a.mount) { li.removeAttribute('target'); li.dataset.route = 'place:' + a.mount; } else li.target = '_blank';
  }
  markNav();
  try {
    const m = await api('me');
    const total = m.free != null ? m.used + m.free : m.disk ? m.used + m.disk.free : null;
    $('#store').innerHTML = m.used != null ? `<span>${size(m.used)} used${total ? ` · ${size(total - m.used)} free` : ''}</span>${total ? `<span class="meter" role="meter" aria-valuenow="${Math.round(100 * m.used / total)}" aria-valuemin="0" aria-valuemax="100" aria-label="Space used"><i style="width:${Math.max(1, 100 * m.used / total)}%"></i></span>` : ''}` : '';
  } catch {}
}

/* ================= signing in ================= */
function showLogin(){ $('#app').classList.add('hidden'); $('#login').classList.remove('hidden'); setTimeout(() => $('#lu').focus(), 0); }
async function showApp(){
  $('#login').classList.add('hidden'); $('#app').classList.remove('hidden');
  $('#meName').textContent = me.name || me.user; $('#meAv').textContent = (me.name || me.user).charAt(0);
  try { const m = await api('me'); me.athena = m.athena; me.chrysos = m.chrysos; } catch {}
  await render();
  loadSide();
}
$('#loginForm').onsubmit = async (e) => {
  e.preventDefault(); $('#lerr').textContent = ''; $('#lbtn').disabled = true;
  try { me = await api('login', { method: 'POST', body: { username: $('#lu').value.trim(), password: $('#lp').value } }); $('#lp').value = ''; showApp(); }
  catch (err) { $('#lerr').textContent = err.message; }
  $('#lbtn').disabled = false;
};
$('#skip').onclick = (e) => { e.preventDefault(); const f = $('[data-pick][tabindex="0"]', view()); (f || view()).focus(); };
if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('/sw.js').catch(() => {});
paintIcons();
api('me').then(r => { me = { user: r.user, name: r.name }; showApp(); }).catch(() => showLogin());
})();
