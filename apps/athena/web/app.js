/* Athena: your letters, bills and scans. Mythstead's own documents app. */
(() => {
'use strict';

/* ================= little helpers ================= */
const P = (d, extra='') => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" ${extra}>${d}</svg>`;
const ICONS = {
  pound: P('<circle cx="12" cy="12" r="9"/><path d="M14.8 9a3 3 0 0 0-2.8-1.6c-1.7 0-3 1-3 2.3 0 3.1 6 1.6 6 4.6 0 1.3-1.3 2.3-3 2.3a3.2 3.2 0 0 1-3-1.8M12 6v1.4M12 16.6V18"/>'),
  logo: P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/>', 'width="22" height="22"'),
  home: P('<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>'),
  docs: P('<path d="M8 3h8l4 4v12a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M15 3v5h5"/><path d="M3 7v12a2 2 0 0 0 2 2"/>'),
  doc: P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5"/>'),
  pound: P('<path d="M17 20H7c2-1.5 3-3.5 3-6V8.5A3.5 3.5 0 0 1 16.5 7M6 13h8"/>'),
  user: P('<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 5-5 8-5s6.5 1 8 5"/>'),
  tag: P('<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.5"/>'),
  search: P('<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>'),
  gear: P('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>'),
  plus: P('<path d="M12 5v14M5 12h14"/>'),
  camera: P('<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>'),
  trash: P('<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>'),
  x: P('<path d="M6 6l12 12M18 6L6 18"/>'),
  check: P('<path d="M5 12l5 5 9-10"/>'),
  dl: P('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>'),
  open: P('<path d="M14 4h6v6M20 4l-9 9M18 14v6H4V6h6"/>'),
  refresh: P('<path d="M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5"/>'),
  back: P('<path d="M15 18l-6-6 6-6"/>'),
  logout: P('<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 17l-5-5 5-5M5 12h11"/>'),
  undo: P('<path d="M9 14L4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>'),
  folder: P('<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'),
  folderIn: P('<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 13h6M12 10l3 3-3 3"/>'),
  folderPlus: P('<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M12 10v6M9 13h6"/>'),
  grid: P('<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>'),
  list: P('<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>'),
  pick: P('<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 12l3 3 5-6"/>'),
  pen: P('<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>'),
  join: P('<path d="M7 3h7l4 4v6"/><path d="M4 9h7l4 4v8H4z"/>'),
  up: P('<path d="M12 19V5M6 11l6-6 6 6"/>'),
  down: P('<path d="M12 5v14M6 13l6 6 6-6"/>'),
};
const icon = (n) => ICONS[n] || '';
const paintIcons = (r=document) => r.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon); el.style.display = 'inline-flex'; el.style.justifyContent = 'center'; });
const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const store = {
  get(k, d=null){ try { const v = localStorage.getItem('athena.'+k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v){ try { localStorage.setItem('athena.'+k, JSON.stringify(v)); } catch {} },
};
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
let toastT;
function toast(m, undo){
  const t = $('#toast');
  t.innerHTML = `<span>${esc(m)}</span>` + (undo ? `<button type="button">${icon('undo')}Undo</button>` : '');
  t.classList.toggle('act', !!undo);
  if (undo) t.querySelector('button').onclick = () => { t.classList.remove('show'); undo(); };
  t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), undo ? 8000 : 2800);
}
const day = (iso) => iso ? new Date(iso + 'T12:00:00') : null;
const nice = (iso) => iso ? day(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '';
function dueText(iso){
  if (!iso) return ['', ''];
  const n = Math.round((day(iso) - day(new Date().toISOString().slice(0, 10))) / 864e5);
  if (n < 0) return [`${-n} day${n === -1 ? '' : 's'} ago`, 'late'];
  if (n === 0) return ['today', 'soon'];
  if (n === 1) return ['tomorrow', 'soon'];
  return [`in ${n} days`, n <= 7 ? 'soon' : ''];
}
const size = (b) => b > 1e6 ? (b / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(b / 1e3)) + ' KB';
const touchy = matchMedia('(hover: none)').matches;

/* ================= talking to the PC ================= */
let me = null, F = { senders: [], kinds: [], years: [], tags: [], bin: 0, all_kinds: [], folders: [], unfiled: 0 };
async function api(path, { method='GET', body } = {}){
  let r;
  try { r = await fetch('/api/' + path, { method, credentials: 'same-origin', headers: body !== undefined ? { 'Content-Type': 'application/json' } : {}, body: body !== undefined ? JSON.stringify(body) : undefined }); }
  catch { throw new Error("Can't reach Athena on the PC."); }
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== 'login') { showLogin(); throw new Error('Sign in again.'); }
  if (!r.ok) throw new Error(j.error || 'That didn’t work.');
  return j;
}
const settings = { shared: store.get('shared', true), view: store.get('view', 'grid') };

/* ================= documents on the page ================= */
const view = () => $('#view');
const DOCS = new Map();               // what's on screen: id → its details
function tick(){ return `<button type="button" class="tick" data-tick tabindex="-1" aria-label="Pick">${icon('check')}</button>`; }
function docCard(d, { snippet = false, pick = true } = {}){
  DOCS.set(d.id, d);
  const by = [d.sender, nice(d.date)].filter(Boolean).join(' · ');
  return `<a class="doc" href="#/doc/${d.id}" ${pick ? `data-id="${d.id}" data-pick draggable="true"` : ''}>
    <span class="pg"><img src="/api/docs/${d.id}/thumb" alt="" loading="lazy" draggable="false" onerror="this.style.visibility='hidden'">
      <span class="kind">${esc(d.kind)}</span>${d.paid ? '<span class="paid">Paid</span>' : ''}${pick ? tick() : ''}</span>
    <span class="ti">${esc(d.title)}</span><span class="me2">${esc(by)}${d.amount ? ' · ' + esc(d.amount) : ''}</span>
    ${snippet && d.snippet ? `<span class="snip">${esc(d.snippet).replace(/\[\[/g, '<mark>').replace(/\]\]/g, '</mark>')}</span>` : ''}
  </a>`;
}
function docRow(d){
  DOCS.set(d.id, d);
  return `<a class="lrow" href="#/doc/${d.id}" data-id="${d.id}" data-pick draggable="true">
    ${tick()}
    <span class="lname"><img src="/api/docs/${d.id}/thumb" alt="" loading="lazy" draggable="false" onerror="this.style.visibility='hidden'">
      <span><b>${esc(d.title)}</b>${d.snippet ? `<small>${esc(d.snippet).replace(/\[\[/g, '<mark>').replace(/\]\]/g, '</mark>')}</small>` : `<small class="mob">${esc([d.sender, nice(d.date)].filter(Boolean).join(' · '))}</small>`}</span></span>
    <span class="lc">${esc(d.sender)}</span><span class="lc">${esc(d.kind)}</span><span class="lc">${esc(nice(d.date))}</span>
    <span class="lc r">${esc(d.amount)}${d.paid ? ' <em class="pd">paid</em>' : ''}</span>
    <span class="lc">${d.folder ? icon('folder') + esc(d.folder) : ''}</span>
  </a>`;
}
function dueCard(d){
  const [when, cls] = dueText(d.due);
  return `<div class="due">
    <div class="top2"><span class="amt">${esc(d.amount || '—')}</span><span class="when ${cls}">due ${esc(when)}</span></div>
    <a class="who" href="#/doc/${d.id}">${esc(d.sender || d.title)} · ${esc(d.kind.toLowerCase())}</a>
    <span class="when">${esc(nice(d.due))}</span>
    <div class="acts"><button class="ghost" data-paid="${d.id}">${icon('check')}Paid</button><a class="ghost" href="#/doc/${d.id}">Open</a></div>
  </div>`;
}
const hermesUrl = () => { const h = me && me.hermes; if (!h) return null; return location.hostname.endsWith('.ts.net') ? `https://${location.hostname}:${h.ts}` : `http://${location.hostname}:${h.port}`; };
const chrysosUrl = () => { const c = me && me.chrysos; if (!c) return null; return location.hostname.endsWith('.ts.net') ? `https://${location.hostname}:${c.ts}` : `http://${location.hostname}:${c.port}`; };
const inDrive = (path) => { const parts = ('Letters & bills/' + path).split('/'); const name = parts.pop(); return `${hermesUrl()}/#/files/${parts.map(encodeURIComponent).join('/')}?open=${encodeURIComponent(name)}`; };
const here = () => new URLSearchParams((location.hash.split('?')[1]) || '');
const currentFolder = () => location.hash.startsWith('#/all') ? here().get('folder') || '' : '';

const routes = {
  async home(){
    const h = await api('home');
    const name = me.user.charAt(0).toUpperCase() + me.user.slice(1);
    let html = `<section class="hello"><div><h1>Hello, ${esc(name)}</h1><p class="sub">${plural(h.count, 'document')}${h.this_month ? ` · ${h.this_month} added this month` : ''}</p></div></section>
      <div id="readingBox"></div>`;
    if (h.due.length) html += `<section class="sec"><div class="sechead"><h2>Coming up</h2><a href="#/all?unpaid=1">Everything to pay</a></div><div class="dues">${h.due.map(dueCard).join('')}</div></section>`;
    html += h.recent.length
      ? `<section class="sec"><div class="sechead"><h2>Recently added</h2><a href="#/all?sort=added">See all</a></div><div class="grid">${h.recent.map(d => docCard(d)).join('')}</div></section>`
      : `<div class="empty">${icon('doc')}<b>No documents yet</b>Drop letters, bills or scans here, press Add, or use Scan on your phone. Athena reads every word, so you can find anything later.</div>`;
    if (F.folders.length) html += `<section class="sec"><h2>Folders</h2><div class="folders">${F.folders.map(f => `<a class="fcard" href="#/all?folder=${encodeURIComponent(f.name)}" data-drop="folder:${esc(f.name)}">${icon('folder')}<span>${esc(f.name)}</span><span class="n">${f.n}</span></a>`).join('')}</div></section>`;
    if (F.kinds.length > 1) html += `<section class="sec"><h2>By type</h2><div class="chips">${F.kinds.map(k => `<a class="chip" href="#/all?kind=${encodeURIComponent(k.name)}">${esc(k.name)} <span class="x">${k.n}</span></a>`).join('')}</div></section>`;
    if (h.recent.length && !store.get('tipSeen')) html += `<div class="tip">${icon('pick')}<span><b>Organising:</b> ${touchy ? 'press and hold a document to pick it, then tap others' : 'Ctrl-click or Shift-click documents to pick several, then drag them onto a folder, type or sender on the left. Right-click for more'}. Everything can be undone.</span><button class="ibtn" id="tipX" aria-label="Got it">${icon('x')}</button></div>`;
    return html;
  },

  async all(qs){
    const p = new URLSearchParams(qs || '');
    const r = await api('docs?' + p.toString());
    const folder = p.get('folder');
    const title = folder || (p.get('unfiled') ? 'Not in a folder' : '') || (p.get('unpaid') ? 'To pay' : '') || p.get('kind') || (p.get('sender') ? 'From ' + p.get('sender') : '') || (p.get('tag') ? '#' + p.get('tag') : '') || (p.get('q') ? `“${p.get('q')}”` : 'All documents');
    const sel = (k, list, label) => `<select data-f="${k}" aria-label="${label}"><option value="">${label}</option>${list.map(v => `<option ${p.get(k) === v ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select>`;
    const sorts = [['date', 'Newest first'], ['oldest', 'Oldest first'], ['added', 'Recently added'], ['title', 'Name'], ['sender', 'Who it’s from'], ['kind', 'Type'], ['due', 'Due date']];
    const sortNow = p.get('sort') || (p.get('q') ? '' : 'date');
    let html = `<div class="toolbar"><div class="l"><h2>${folder ? icon('folder') : ''}${esc(title)}</h2><span class="sub">${plural(r.total, 'document')}</span></div>
      <div class="filters">${folder ? `<button class="ghost" id="fRename">${icon('pen')}Rename folder</button><button class="ghost rm" id="fRemove">${icon('trash')}Remove folder</button>` : ''}
      ${F.folders.length && !folder ? sel('folder', F.folders.map(f => f.name), 'Any folder') : ''}${sel('kind', F.kinds.map(k => k.name), 'Any type')}${sel('sender', F.senders.map(s => s.name), 'From anyone')}${sel('year', F.years, 'Any year')}
      ${F.tags.length ? sel('tag', F.tags.map(t => t.name), 'Any tag') : ''}
      <select data-f="sort" aria-label="Sort">${sorts.map(([v, n]) => `<option value="${v}" ${sortNow === v ? 'selected' : ''}>${n}</option>`).join('')}${p.get('q') ? `<option value="" ${!p.get('sort') ? 'selected' : ''}>Best match</option>` : ''}</select>
      <span class="seg2"><button class="${settings.view === 'grid' ? 'on' : ''}" data-view="grid" aria-label="Pages" title="Pages">${icon('grid')}</button><button class="${settings.view === 'list' ? 'on' : ''}" data-view="list" aria-label="List" title="List">${icon('list')}</button></span>
      <button class="ghost ${selecting ? 'on' : ''}" id="selMode">${icon('pick')}Pick</button></div></div>`;
    if (folder && !r.total && !Object.keys(Object.fromEntries(p)).some(k => !['folder', 'sort'].includes(k)))
      html += `<div class="empty">${icon('folder')}<b>${esc(folder)} is empty</b>${touchy ? 'Pick documents anywhere, then Move to put them here.' : 'Drag documents onto it on the left, or drop files from your PC here to add them straight into it.'}</div>`;
    else if (!r.docs.length) html += `<div class="empty"><b>Nothing here</b>${p.get('q') ? 'No document has those words. Try fewer words, or part of a word.' : 'Nothing matches those filters.'}</div>`;
    else if (settings.view === 'list') {
      const h = (k, n) => `<button data-sort="${k}" class="${sortNow === k ? 'on' : ''}">${n}</button>`;
      html += `<div class="list"><div class="lhead"><span></span>${h('title', 'Name')}${h('sender', 'From')}${h('kind', 'Type')}${h('date', 'Date')}<span class="r">Amount</span>${h('folder', 'Folder')}</div>${r.docs.map(docRow).join('')}</div>`;
    } else html += `<div class="grid">${r.docs.map(d => docCard(d, { snippet: true })).join('')}</div>`;
    if (r.total > r.docs.length) html += `<button class="ghost" id="more" style="align-self:center">Show more</button>`;
    return html;
  },

  async doc(id){
    const d = await api('docs/' + id);
    const pages = Array.from({ length: d.pages }, (_, i) => `<img src="/api/docs/${d.id}/page/${i + 1}" alt="Page ${i + 1}" loading="${i < 2 ? 'eager' : 'lazy'}" data-page="${i + 1}">`).join('');
    const owner = me.admin || d.owner === me.user;
    const list = (id, items) => `<datalist id="${id}">${items.map(v => `<option value="${esc(v)}">`).join('')}</datalist>`;
    return `<div class="docview">
      <div class="pages" id="pages">${pages}</div>
      <aside class="side2" id="docSide" data-id="${d.id}">
        <a class="sub" href="javascript:history.back()" style="font-size:12px">${icon('back')} Back</a>
        <h1 id="dTitle">${esc(d.title)}</h1>
        ${d.problem ? `<div class="warn">${esc(d.problem.charAt(0).toUpperCase() + d.problem.slice(1))}.</div>` : ''}
        <label class="field">Name<input data-k="title" value="${esc(d.title)}" maxlength="300"></label>
        <label class="field">From<input data-k="sender" value="${esc(d.sender)}" list="dlSenders" maxlength="300" placeholder="Who sent it"></label>
        <div class="row2"><label class="field">Type<input data-k="kind" value="${esc(d.kind)}" list="dlKinds" maxlength="60"></label>
          <label class="field">Date<input data-k="date" type="date" value="${esc(d.date)}"></label></div>
        <div class="row2"><label class="field">Amount<input data-k="amount" value="${esc(d.amount)}" placeholder="£0.00" maxlength="30"></label>
          <label class="field">Due<input data-k="due" type="date" value="${esc(d.due)}"></label></div>
        ${d.due || /bill|council tax/i.test(d.kind) ? `<label class="field" style="flex-direction:row;align-items:center;gap:10px"><input type="checkbox" data-k="paid" ${d.paid ? 'checked' : ''} style="width:20px;min-height:20px"> Paid</label>` : ''}
        <label class="field">Folder<input data-k="folder" value="${esc(d.folder)}" list="dlFolders" maxlength="60" placeholder="Not in a folder"></label>
        <div class="field">Tags<div class="tagbox" id="tagbox">${d.tags.map(t => `<span class="chip">${esc(t)}<button type="button" data-untag="${esc(t)}" aria-label="Remove ${esc(t)}">${icon('x')}</button></span>`).join('')}
          <input id="tagIn" list="dlTags" placeholder="Add a tag…" maxlength="40"></div></div>
        <label class="field">Notes<textarea data-k="notes" maxlength="5000" placeholder="Anything to remember about it">${esc(d.notes)}</textarea></label>
        ${owner ? `<label class="field" style="flex-direction:row;align-items:center;gap:10px"><input type="checkbox" data-k="shared" ${d.shared ? 'checked' : ''} style="width:20px;min-height:20px"> Everyone at home can see it</label>` : ''}
        <span class="saved" id="saved"></span>
        <div class="acts">
          <a class="ghost" href="/api/docs/${d.id}/file" target="_blank" rel="noopener">${icon('open')}Open PDF</a>
          <a class="ghost" href="/api/docs/${d.id}/file?download=1">${icon('dl')}Download</a>
          ${d.original ? `<a class="ghost" href="/api/docs/${d.id}/original">${icon('dl')}As added</a>` : ''}
          <button class="ghost" id="reread" type="button">${icon('refresh')}Read again</button>
          ${chrysosUrl() && (d.amount || /bill|council tax|receipt|payslip/i.test(d.kind)) ? `<a class="ghost" href="${esc(chrysosUrl() + (d.due && !d.paid ? '/#/bills' : '/#/payments?month=all&q=' + encodeURIComponent(d.sender || '')))}" target="_blank" rel="noopener" title="Chrysos, your budget: bills here are ticked off when the payment comes in">${icon('pound')}${d.due && !d.paid ? 'In your bills' : 'Payments to ' + esc(d.sender || 'them')}</a>` : ''}
          ${hermesUrl() && me.admin ? `<a class="ghost" href="${esc(inDrive(d.path))}" target="_blank" rel="noopener" title="Hermes shows Athena's letters in Letters &amp; bills: copy this one into any of your folders there">${icon('folderIn')}Open in your Drive</a>` : ''}
          ${owner ? `<button class="ghost rm" id="del" type="button">${icon('trash')}Delete</button>` : ''}
        </div>
        <p class="sub" style="font-size:11px">${plural(d.pages, 'page')} · ${size(d.size)} · added ${new Date(d.added * 1000).toLocaleDateString()}${d.owner ? ' by ' + esc(d.owner) : ''}<br>On the PC: <span id="onPc">documents/${esc(d.path)}</span></p>
        <details class="said"><summary>What it says</summary><pre>${esc(d.text || 'No words were found on it.')}</pre></details>
        ${d.related.length ? `<div class="sec"><h2 style="font-size:14px">More from ${esc(d.sender)}</h2><div class="row" style="--w:110px">${d.related.map(x => docCard(x, { pick: false })).join('')}</div></div>` : ''}
        ${list('dlSenders', F.senders.map(s => s.name))}${list('dlKinds', F.all_kinds)}${list('dlTags', F.tags.map(t => t.name))}${list('dlFolders', F.folders.map(f => f.name))}
      </aside></div>`;
  },

  async bin(){
    const r = await api('bin');
    return `<div class="toolbar"><div class="l"><h2>Bin</h2><span class="sub">Deleted documents stay here for 30 days, then go for good.</span></div></div>` +
      (r.docs.length ? `<div class="grid">${r.docs.map(d => `<div class="doc"><span class="pg"><img src="/api/docs/${d.id}/thumb" alt="" loading="lazy"></span>
        <span class="ti">${esc(d.title)}</span><span class="me2">${esc(d.sender)}</span>
        <span style="display:flex;gap:6px;flex-wrap:wrap"><button class="ghost" data-restore="${d.id}">${icon('undo')}Put back</button><button class="ghost rm" data-forever="${d.id}">Delete now</button></span></div>`).join('')}</div>`
        : `<div class="empty"><b>The bin is empty</b></div>`);
  },

  async settings(){
    const n = await api('naming');
    const opt = (key, list) => list.map(o => `<button type="button" class="nopt ${n[key] === o.id ? 'on' : ''}" data-naming="${key}" data-v="${o.id}" ${n.admin ? '' : 'disabled'}><span class="dot2"></span><code>${esc(o.example)}</code></button>`).join('');
    return `<div class="toolbar"><h2>Settings</h2></div>
      <section class="set"><h2>How documents are named on the PC</h2>
        <p>Every document is kept as an ordinary PDF in your <b>documents</b> folder. Pick how they're named and sorted: Athena renames them all to match, straight away.${n.admin ? '' : ' Only the main account can change this.'}</p>
        <div class="nlabel">The file's name</div><div class="nopts">${opt('name', n.names)}</div>
        <div class="nlabel">The folders it goes in</div><div class="nopts">${opt('layout', n.layouts)}</div>
        <p>Your own folders (like <i>Car</i> or <i>House</i>) go around these, so a car insurance letter in <i>Car</i> would be <code>Car/2025/…</code>.</p>
        <span class="saved" id="nSaved"></span></section>
      <section class="set"><h2>New documents you add</h2>
        <div class="seg" data-seg="shared"><button data-v="1" class="${settings.shared ? 'on' : ''}">Everyone at home can see them</button><button data-v="0" class="${!settings.shared ? 'on' : ''}">Just me</button></div>
        <p>You can change this for any document on its page. ${me.admin ? 'As the main account, you can see everything.' : ''}</p></section>
      <section class="set"><h2>Organising</h2>
        <p><b>Pick several:</b> Ctrl-click (⌘ on a Mac) or Shift-click documents, or tick the box on each. On a phone, press and hold one, then tap the others. Ctrl+A picks everything on the page.</p>
        <p><b>Move them:</b> drag picked documents onto a folder, a type, a sender or the Bin on the left. Or use the bar along the bottom, or right-click, to move, rename, tag, join or download them.</p>
        <p><b>Join:</b> pages of one letter added separately? Pick them in order and press Join.</p>
        <p><b>Keys:</b> F2 renames, Delete puts in the Bin, Esc lets go. Every change has an Undo.</p></section>
      <section class="set"><h2>Adding documents</h2>
        <p>Drop PDFs or photos onto this page, press <b>Add</b>, or use the <b>Drop letters, bills or scans</b> box in Olympus. Drop them on a folder to add them straight into it. On your phone, <b>Scan</b> takes photos of each page and makes them one document.</p>
        <p>Athena reads every word (even on a photo), works out who it's from, what it is, its date, and for bills how much and when it's due. If it gets who it's from wrong, correct it once: letters like it are filed under the right name from then on.</p></section>
      <section class="set"><h2>On your phone</h2><p>Open Athena on your phone (its address is on Olympus's Addresses page), then <b>⋮ → Add to Home screen</b>.</p></section>
      <section class="set"><h2>Account</h2><p>Signed in as <b>${esc(me.user)}</b>${me.admin ? ' (main account)' : ''}.</p>
        <div><button class="ghost" id="out">${icon('logout')}Sign out</button></div></section>`;
  },
};

/* ================= moving between pages ================= */
let seq = 0, lastName = '', lastHash = '';
async function render(){
  if (!me) return;
  const s = ++seq;
  const raw = location.hash.replace(/^#\/?/, '') || 'home';
  const [path, qs] = raw.split('?');
  const parts = path.split('/');
  const name = routes[parts[0]] ? parts[0] : 'home';
  const p = new URLSearchParams(qs);
  markNav();
  if (name !== 'all' || !p.get('q')) { if (document.activeElement !== $('#q')) $('#q').value = ''; }
  if (location.hash !== lastHash) { SEL.clear(); if (name !== 'all') selecting = false; }
  lastHash = location.hash;
  $('#addLabel').textContent = currentFolder() ? 'Add to ' + currentFolder() : 'Add';
  if (name !== lastName) view().innerHTML = '<div class="loading">Loading…</div>';
  let html;
  const top = $('#scroller').scrollTop;
  try { html = await routes[name](name === 'all' ? qs : decodeURIComponent(parts[1] || '')); }
  catch (e) { if (s !== seq) return; html = `<div class="empty"><b>Couldn’t open this</b>${esc(e.message)}</div>`; }
  if (s !== seq) return;
  view().innerHTML = html;
  $('#scroller').scrollTop = name !== lastName || name === 'doc' ? 0 : top;
  lastName = name;
  for (const id of [...SEL]) if (!view().querySelector(`[data-pick][data-id="${id}"]`)) SEL.delete(id);
  paintSel();
  (AFTER[name] || (() => {}))(qs, parts[1]);
}
const refresh = () => { loadFacets(); render(); };
function markNav(){
  const name = (location.hash.replace(/^#\/?/, '').split(/[/?]/)[0]) || 'home', p = here();
  const key = name !== 'all' ? name : p.get('folder') ? 'folder:' + p.get('folder') : p.get('unfiled') ? 'unfiled' : p.get('unpaid') ? 'unpaid'
    : p.get('kind') ? 'kind:' + p.get('kind') : p.get('sender') ? 'sender:' + p.get('sender') : 'all';
  $$('[data-route]').forEach(a => a.classList.toggle('on', a.dataset.route === key));
}
window.addEventListener('hashchange', render);
let searchT;
$('#q').addEventListener('input', (e) => {
  clearTimeout(searchT);
  searchT = setTimeout(() => { const v = e.target.value.trim(); location.hash = v ? '#/all?q=' + encodeURIComponent(v) : '#/all'; }, 300);
});

const AFTER = {
  home(){
    pollActivity(true);
    const x = $('#tipX'); if (x) x.onclick = () => { store.set('tipSeen', true); x.closest('.tip').remove(); };
  },
  all(qs){
    const go = (k, v) => { const p = new URLSearchParams(qs || ''); p.delete('offset'); if (v) p.set(k, v); else p.delete(k); location.hash = '#/all' + (p.toString() ? '?' + p : ''); };
    $$('[data-f]').forEach(sel => sel.onchange = () => go(sel.dataset.f, sel.value));
    $$('[data-sort]').forEach(b => b.onclick = (e) => { e.preventDefault(); go('sort', b.dataset.sort); });
    $$('[data-view]').forEach(b => b.onclick = () => { settings.view = b.dataset.view; store.set('view', settings.view); render(); });
    $('#selMode').onclick = () => { selecting = !selecting; if (!selecting) SEL.clear(); $('#selMode').classList.toggle('on', selecting); paintSel(); };
    const folder = new URLSearchParams(qs || '').get('folder');
    if (folder) {
      $('#fRename').onclick = async () => {
        const v = await ask('Rename folder', folder, 'Its documents are moved on the PC to match.');
        if (!v || v === folder) return;
        try { const r = await api('folders/' + encodeURIComponent(folder), { method: 'PATCH', body: { name: v } });
          toast(r.joined ? `Joined into ${r.name}` : `Renamed to ${r.name}`, async () => { await api('folders/' + encodeURIComponent(r.name), { method: 'PATCH', body: { name: folder } }).catch(e => toast(e.message)); location.hash = '#/all?folder=' + encodeURIComponent(folder); loadFacets(); });
          loadFacets(); location.hash = '#/all?folder=' + encodeURIComponent(r.name); }
        catch (e) { toast(e.message); }
      };
      const rm = $('#fRemove');
      rm.onclick = async () => {
        if (!rm.classList.contains('sure')) { rm.classList.add('sure'); rm.innerHTML = `${icon('trash')}Remove? Documents stay`; setTimeout(() => { if (rm.isConnected) { rm.classList.remove('sure'); rm.innerHTML = `${icon('trash')}Remove folder`; } }, 5000); return; }
        try {
          const ids = (await api('docs?limit=1000&folder=' + encodeURIComponent(folder))).docs.map(d => d.id);
          await api('folders/' + encodeURIComponent(folder), { method: 'DELETE' });
          toast(`Removed ${folder}. Its documents are still in All documents`, async () => {
            await api('folders', { method: 'POST', body: { name: folder } });
            if (ids.length) await api('bulk', { method: 'POST', body: { ids, change: { folder } } });
            loadFacets(); location.hash = '#/all?folder=' + encodeURIComponent(folder);
          });
          loadFacets(); location.hash = '#/all';
        } catch (e) { toast(e.message); }
      };
    }
    const more = $('#more');
    if (more) {
      let offset = 60;
      more.onclick = async () => {
        const p = new URLSearchParams(qs || ''); p.set('offset', offset);
        const r = await api('docs?' + p); offset += r.docs.length;
        const box = $('.grid') || $('.list');
        box.insertAdjacentHTML('beforeend', r.docs.map(d => box.classList.contains('list') ? docRow(d) : docCard(d, { snippet: true })).join(''));
        paintSel();
        if (offset >= r.total) more.remove();
      };
    }
  },
  doc(_, id){
    const side = $('#docSide');
    let saveT, pending = {};
    const save = async () => {
      const change = pending; pending = {};
      if (!Object.keys(change).length) return;
      $('#saved').textContent = 'Saving…';
      try {
        const d = await api('docs/' + id, { method: 'PATCH', body: change });
        $('#dTitle').textContent = d.title; $('#saved').textContent = 'Saved';
        $('#onPc').textContent = 'documents/' + d.path;
        if ('sender' in change && change.sender) $('#saved').textContent = `Saved. Letters like this will be filed under ${change.sender} from now on.`;
        if ('folder' in change) { $('[data-k=folder]').value = d.folder; $('#saved').textContent = d.folder ? `Moved to ${d.folder}` : 'Taken out of its folder'; }
        loadFacets();
      } catch (e) { $('#saved').textContent = e.message; }
    };
    side.querySelectorAll('[data-k]').forEach(el => {
      const go = () => { pending[el.dataset.k] = el.type === 'checkbox' ? el.checked : el.value; clearTimeout(saveT); saveT = setTimeout(save, el.type === 'checkbox' || el.type === 'date' ? 0 : 700); };
      el.addEventListener(el.type === 'checkbox' || el.type === 'date' || el.tagName === 'INPUT' && el.list ? 'change' : 'input', go);
    });
    // tags
    const tags = () => $$('#tagbox .chip').map(c => c.firstChild.textContent);
    const setTags = async (list) => { pending.tags = list; clearTimeout(saveT); await save(); render(); };
    $('#tagIn').addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); const v = e.target.value.trim(); if (v) setTags([...tags(), v]); }
    });
    $('#tagIn').addEventListener('change', (e) => { const v = e.target.value.trim(); if (v && F.tags.some(t => t.name === v)) setTags([...tags(), v]); });
    $$('[data-untag]').forEach(b => b.onclick = () => setTags(tags().filter(t => t !== b.dataset.untag)));
    // pages, bigger
    $$('#pages img').forEach(im => im.onclick = () => {
      const z = document.createElement('div'); z.className = 'zoom'; z.innerHTML = `<img src="/api/docs/${id}/page/${im.dataset.page}?w=big" alt="">`;
      z.onclick = () => z.remove(); document.body.appendChild(z);
    });
    $('#reread').onclick = async (e) => {
      const b = e.currentTarget; b.disabled = true; b.innerHTML = `<span class="spin"></span>Reading…`;
      try { const r = await api(`docs/${id}/reread`, { method: 'POST' }); toast(r.problem ? 'Read again, but ' + r.problem : 'Read again'); render(); }
      catch (err) { toast(err.message); b.disabled = false; }
    };
    const del = $('#del');
    if (del) del.onclick = async () => {
      try {
        await api('docs/' + id, { method: 'DELETE' });
        toast('Moved to the bin', async () => { await api(`docs/${id}/restore`, { method: 'POST' }); loadFacets(); location.hash = '#/doc/' + id; });
        loadFacets(); history.length > 1 ? history.back() : (location.hash = '#/home');
      } catch (err) { toast(err.message); }
    };
  },
  bin(){
    $$('[data-restore]').forEach(b => b.onclick = async () => { await api(`docs/${b.dataset.restore}/restore`, { method: 'POST' }); toast('Put back'); refresh(); });
    $$('[data-forever]').forEach(b => b.onclick = async () => {
      if (!b.classList.contains('sure')) { b.classList.add('sure'); b.textContent = 'Gone for good?'; return; }
      await api(`docs/${b.dataset.forever}?forever=1`, { method: 'DELETE' }); toast('Deleted'); refresh();
    });
  },
  settings(){
    $$('[data-seg=shared] button').forEach(b => b.onclick = () => { settings.shared = b.dataset.v === '1'; store.set('shared', settings.shared); render(); });
    $$('[data-naming]').forEach(b => b.onclick = async () => {
      $('#nSaved').innerHTML = '<span class="spin"></span>Renaming your documents…';
      try { const r = await api('naming', { method: 'POST', body: { [b.dataset.naming]: b.dataset.v } }); await render(); $('#nSaved').textContent = r.renamed ? `Done: ${plural(r.renamed, 'document')} renamed to match.` : 'Done.'; }
      catch (e) { $('#nSaved').textContent = e.message; }
    });
    $('#out').onclick = async () => { await api('logout', { method: 'POST' }).catch(() => {}); me = null; showLogin(); };
  },
};

// "Paid" on a bill, from anywhere
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-paid]'); if (!b) return;
  e.preventDefault(); b.disabled = true;
  try { await api('docs/' + b.dataset.paid, { method: 'PATCH', body: { paid: true } }); toast('Marked as paid', () => api('docs/' + b.dataset.paid, { method: 'PATCH', body: { paid: false } }).then(refresh)); refresh(); }
  catch (err) { toast(err.message); b.disabled = false; }
});

/* ================= little windows: pick from a list, or type a name ================= */
const sheet = $('#sheet');
function openSheet(title, html){
  sheet.onclose = null;
  $('#sheetTitle').textContent = title; $('#sheetBody').innerHTML = html; paintIcons($('#sheetBody'));
  if (!sheet.open) sheet.showModal();
}
function pick({ title, items, current = null, placeholder = 'Find or make one…', allowNew = true, note = '' }){
  return new Promise(resolve => {
    openSheet(title, `${note ? `<p>${note}</p>` : ''}<input class="pickin" id="pickIn" placeholder="${esc(placeholder)}" maxlength="60" autocomplete="off"><div class="picklist" id="pickList"></div>`);
    let finished = false;
    const done = (v) => { if (finished) return; finished = true; sheet.onclose = null; sheet.close(); resolve(v); };
    sheet.onclose = () => done(null);
    const draw = () => {
      const f = $('#pickIn').value.trim(), fl = f.toLowerCase();
      const shown = items.filter(i => !fl || i.label.toLowerCase().includes(fl));
      const exact = items.some(i => i.label.toLowerCase() === fl);
      $('#pickList').innerHTML = shown.map(i => `<button type="button" class="pickit ${i.value === current ? 'on' : ''}" data-v="${esc(i.value)}">${icon(i.icon || 'doc')}<span>${esc(i.label)}</span>${i.n != null ? `<span class="n">${i.n}</span>` : ''}</button>`).join('')
        + (allowNew && f && !exact ? `<button type="button" class="pickit new" data-v="${esc(f)}">${icon('plus')}<span>New: “${esc(f)}”</span></button>` : '')
        + (!shown.length && !f ? `<p class="sub">None yet. Type a name above to make one.</p>` : '');
      $$('#pickList [data-v]').forEach(b => b.onclick = () => done(b.dataset.v));
    };
    $('#pickIn').oninput = draw;
    $('#pickIn').onkeydown = (e) => {
      if (e.key !== 'Enter') return;
      e.preventDefault();
      const f = e.target.value.trim(), m = items.find(i => i.label.toLowerCase() === f.toLowerCase());
      if (m) done(m.value); else if (allowNew && f) done(f); else { const first = $('#pickList [data-v]'); if (first) done(first.dataset.v); }
    };
    draw();
    if (!touchy) setTimeout(() => $('#pickIn').focus(), 30);
  });
}
function ask(title, value = '', note = ''){
  return new Promise(resolve => {
    openSheet(title, `${note ? `<p>${esc(note)}</p>` : ''}<form id="askF" style="display:flex;flex-direction:column;gap:12px"><input class="pickin" id="askIn" value="${esc(value)}" maxlength="300" autocomplete="off">
      <div style="display:flex;gap:10px;justify-content:flex-end"><button type="button" class="ghost" id="askNo">Cancel</button><button class="primary">${icon('check')}Save</button></div></form>`);
    let finished = false;
    const done = (v) => { if (finished) return; finished = true; sheet.onclose = null; sheet.close(); resolve(v); };
    sheet.onclose = () => done(null);
    $('#askNo').onclick = () => done(null);
    $('#askF').onsubmit = (e) => { e.preventDefault(); done($('#askIn').value.trim() || null); };
    setTimeout(() => { const i = $('#askIn'); i.focus(); i.select(); }, 30);
  });
}

/* ================= picking several, and doing things to them ================= */
const SEL = new Set();
let selecting = false, anchor = null;
const picked = () => $$('[data-pick]', view()).map(el => +el.dataset.id).filter(id => SEL.has(id)).filter((v, i, a) => a.indexOf(v) === i);
const onScreen = () => [...new Set($$('[data-pick]', view()).map(el => +el.dataset.id))];
const them = (ids) => ids.length === 1 ? `“${(DOCS.get(ids[0]) || {}).title || 'it'}”` : plural(ids.length, 'document');

function paintSel(){
  $$('[data-pick]', view()).forEach(el => el.classList.toggle('sel', SEL.has(+el.dataset.id)));
  view().classList.toggle('picking', SEL.size > 0 || selecting);
  const bar = $('#selbar'), ids = picked();
  bar.classList.toggle('on', ids.length > 0 || selecting);
  document.body.classList.toggle('barup', ids.length > 0 || selecting);
  $('#selN').textContent = ids.length ? `${ids.length} picked` : 'Tap documents to pick them';
  $('#selActs').innerHTML = ids.length ? actionsFor(ids).map(([k, label, ic, cls]) => `<button type="button" class="sbtn ${cls || ''}" data-act="${k}">${icon(ic)}<span>${label}</span></button>`).join('') : '';
}
function actionsFor(ids){
  const one = ids.length === 1, owned = ids.every(id => me.admin || (DOCS.get(id) || {}).owner === me.user || !(DOCS.get(id) || {}).owner);
  const billish = ids.some(id => { const d = DOCS.get(id) || {}; return !d.paid && (d.due || /bill|council tax/i.test(d.kind || '')); });
  return [
    one && ['open', 'Open', 'open'],
    one && ['rename', 'Rename', 'pen'],
    ['move', 'Move to folder', 'folderIn'],
    ['sender', 'From…', 'user'],
    ['kind', 'Type…', 'doc'],
    ['tag', 'Tag…', 'tag'],
    billish && ['paid', 'Paid', 'check'],
    !one && owned && ['join', 'Join into one', 'join'],
    ['download', 'Download', 'dl'],
    owned && ['delete', 'Bin', 'trash', 'rm'],
    ['all', 'Pick all', 'pick'],
  ].filter(Boolean);
}
async function change(ids, ch, msg){
  try {
    const r = await api('bulk', { method: 'POST', body: { ids, change: ch } });
    if (!r.done) { toast(r.errors[0] || 'Nothing changed.'); return; }
    toast(msg(r.done) + (r.errors.length ? ` (${r.errors[0]})` : ''), async () => {
      try { await api('bulk', { method: 'POST', body: { items: r.before } }); toast('Put back as it was'); refresh(); } catch (e) { toast(e.message); }
    });
    refresh();
  } catch (e) { toast(e.message); }
}
async function binThem(ids){
  try {
    const r = await api('bulk', { method: 'POST', body: { action: 'delete', ids } });
    if (!r.done) { toast(r.errors[0] || 'Nothing was deleted.'); return; }
    ids.forEach(id => SEL.delete(id));
    toast(`${plural(r.done, 'document')} moved to the bin`, async () => { await api('bulk', { method: 'POST', body: { action: 'restore', ids: r.before.map(b => b.id) } }); toast('Put back'); refresh(); });
    if (location.hash.startsWith('#/doc/')) history.back(); else refresh();
  } catch (e) { toast(e.message); }
}
const ACT = {
  open: (ids) => { location.hash = '#/doc/' + ids[0]; },
  async rename(ids){
    const d = DOCS.get(ids[0]); const v = await ask('Rename', d.title, 'Its file on the PC is renamed to match.');
    if (v && v !== d.title) change(ids, { title: v }, () => `Renamed to “${v}”`);
  },
  async move(ids, folder){
    const v = folder ?? await pick({ title: `Move ${them(ids)} to…`, placeholder: 'Find or make a folder…', current: ids.length === 1 ? (DOCS.get(ids[0]) || {}).folder : null,
      items: [{ value: '', label: 'Not in a folder', icon: 'docs' }, ...F.folders.map(f => ({ value: f.name, label: f.name, n: f.n, icon: 'folder' }))] });
    if (v === null) return;
    change(ids, { folder: v }, (n) => v ? `Moved ${plural(n, 'document')} to ${v}` : `Took ${plural(n, 'document')} out of folders`);
  },
  async sender(ids, v){
    v = v ?? await pick({ title: `Who ${ids.length === 1 ? 'is it' : 'are they'} from?`, placeholder: 'Find or type a name…', note: 'Athena learns from this: letters like these will be filed under this name from now on.',
      items: F.senders.map(s => ({ value: s.name, label: s.name, n: s.n, icon: 'user' })) });
    if (v) change(ids, { sender: v }, (n) => `${plural(n, 'document')} now from ${v}`);
  },
  async kind(ids, v){
    const all = [...new Set([...F.kinds.map(k => k.name), ...F.all_kinds])];
    v = v ?? await pick({ title: 'What kind of document?', placeholder: 'Find or type a type…', items: all.map(k => ({ value: k, label: k, n: (F.kinds.find(x => x.name === k) || {}).n, icon: 'doc' })) });
    if (v) change(ids, { kind: v }, (n) => `${plural(n, 'document')} now ${v}`);
  },
  async tag(ids){
    const v = await pick({ title: `Tag ${them(ids)}`, placeholder: 'Find or make a tag…', items: F.tags.map(t => ({ value: t.name, label: t.name, n: t.n, icon: 'tag' })) });
    if (v) change(ids, { add_tags: [v] }, (n) => `Tagged ${plural(n, 'document')} “${v}”`);
  },
  paid: (ids) => change(ids, { paid: true }, (n) => `${plural(n, 'bill')} marked as paid`),
  join: (ids) => joinSheet(ids),
  download(ids){
    const a = document.createElement('a');
    a.href = ids.length === 1 ? `/api/docs/${ids[0]}/file?download=1` : `/api/zip?ids=${ids.join(',')}`;
    document.body.appendChild(a); a.click(); a.remove();
    toast(ids.length === 1 ? 'Downloading' : `Downloading ${ids.length} documents in one .zip`);
  },
  delete: (ids) => binThem(ids),
  all: () => { onScreen().forEach(id => SEL.add(id)); paintSel(); },
};
function joinSheet(ids){
  let order = [...ids];
  const draw = () => {
    openSheet('Join into one document', `<p>The pages go in this order. The new document keeps the first one's details; the separate ones go to the Bin.</p>
      <div class="jlist">${order.map((id, i) => { const d = DOCS.get(id) || {}; return `<div class="jrow"><img src="/api/docs/${id}/thumb" alt=""><span><b>${esc(d.title)}</b><small>${plural(d.pages || 1, 'page')}</small></span>
        <button type="button" class="ibtn" data-mv="${i}" data-d="-1" ${i ? '' : 'disabled'} aria-label="Earlier">${icon('up')}</button><button type="button" class="ibtn" data-mv="${i}" data-d="1" ${i < order.length - 1 ? '' : 'disabled'} aria-label="Later">${icon('down')}</button></div>`; }).join('')}</div>
      <div style="display:flex;gap:10px;justify-content:flex-end"><button type="button" class="ghost" id="jNo">Cancel</button><button type="button" class="primary" id="jGo">${icon('join')}Join ${order.length}</button></div>`);
    $$('[data-mv]').forEach(b => b.onclick = () => { const i = +b.dataset.mv, j = i + +b.dataset.d; [order[i], order[j]] = [order[j], order[i]]; draw(); });
    $('#jNo').onclick = () => sheet.close();
    $('#jGo').onclick = async (e) => {
      e.currentTarget.disabled = true; e.currentTarget.innerHTML = '<span class="spin"></span>Joining…';
      try {
        const r = await api('merge', { method: 'POST', body: { ids: order } });
        sheet.close(); SEL.clear(); loadFacets();
        toast(`Joined into one ${plural(r.pages, 'page')} document`, async () => {
          await api('bulk', { method: 'POST', body: { action: 'delete', ids: [r.id], forever: true } });
          await api('bulk', { method: 'POST', body: { action: 'restore', ids: r.parts } });
          toast('Put back as it was'); refresh();
        });
        location.hash = '#/doc/' + r.id;
      } catch (err) { toast(err.message); sheet.close(); }
    };
  };
  draw();
}
$('#selActs').addEventListener('click', (e) => { const b = e.target.closest('[data-act]'); if (b) ACT[b.dataset.act](picked()); });
$('#selX').onclick = () => { SEL.clear(); selecting = false; const m = $('#selMode'); if (m) m.classList.remove('on'); paintSel(); };

// clicking: open it, or pick it (Ctrl/⌘, Shift, its tick, or while picking)
let pressed = null, longT = null, justLong = false;
view().addEventListener('click', (e) => {
  const card = e.target.closest('[data-pick]'); if (!card) return;
  const id = +card.dataset.id;
  if (justLong) { e.preventDefault(); justLong = false; return; }
  const ticked = e.target.closest('[data-tick]');
  if (!(ticked || e.ctrlKey || e.metaKey || e.shiftKey || SEL.size || selecting)) return;   // a plain click opens it
  e.preventDefault();
  if (e.shiftKey && anchor != null) {
    const list = onScreen(), a = list.indexOf(anchor), b = list.indexOf(id);
    if (a >= 0 && b >= 0) list.slice(Math.min(a, b), Math.max(a, b) + 1).forEach(x => SEL.add(x));
  } else {
    SEL.has(id) ? SEL.delete(id) : SEL.add(id);
    anchor = id;
  }
  paintSel();
});
view().addEventListener('dblclick', (e) => { const card = e.target.closest('[data-pick]'); if (card && (SEL.size || selecting)) location.hash = '#/doc/' + card.dataset.id; });
// phones: press and hold to pick
view().addEventListener('pointerdown', (e) => {
  if (e.pointerType !== 'touch') return;
  const card = e.target.closest('[data-pick]'); if (!card) return;
  pressed = { x: e.clientX, y: e.clientY };
  clearTimeout(longT);
  longT = setTimeout(() => { justLong = true; SEL.add(+card.dataset.id); anchor = +card.dataset.id; paintSel(); navigator.vibrate?.(15); }, 450);
});
view().addEventListener('pointermove', (e) => { if (pressed && Math.hypot(e.clientX - pressed.x, e.clientY - pressed.y) > 10) { clearTimeout(longT); pressed = null; } });
['pointerup', 'pointercancel'].forEach(t => view().addEventListener(t, () => { clearTimeout(longT); pressed = null; setTimeout(() => { justLong = false; }, 400); }));

// right-click: the same things, by the mouse
const ctx = $('#ctx');
view().addEventListener('contextmenu', (e) => {
  const card = e.target.closest('[data-pick]'); if (!card) return;
  e.preventDefault();
  if (touchy || justLong) return;
  const id = +card.dataset.id;
  if (!SEL.has(id)) { SEL.clear(); SEL.add(id); anchor = id; paintSel(); }
  const ids = picked();
  ctx.innerHTML = `<div class="ctxh">${esc(them(ids))}</div>` + actionsFor(ids).filter(a => a[0] !== 'all').map(([k, label, ic, cls]) => `<button type="button" class="${cls || ''}" data-act="${k}">${icon(ic)}${label}</button>`).join('');
  ctx.style.display = 'flex';
  const w = ctx.offsetWidth, h = ctx.offsetHeight;
  ctx.style.left = Math.min(e.clientX, innerWidth - w - 8) + 'px'; ctx.style.top = Math.min(e.clientY, innerHeight - h - 8) + 'px';
});
ctx.addEventListener('click', (e) => { const b = e.target.closest('[data-act]'); if (!b) return; ctx.style.display = 'none'; ACT[b.dataset.act](picked()); });
addEventListener('pointerdown', (e) => { if (!ctx.contains(e.target)) ctx.style.display = 'none'; }, true);
addEventListener('scroll', () => { ctx.style.display = 'none'; }, true);

// keys
addEventListener('keydown', (e) => {
  if (!me || sheet.open || e.target.closest('input,textarea,select,[contenteditable]')) return;
  const ids = picked();
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a' && onScreen().length) { e.preventDefault(); ACT.all(); }
  else if (e.key === 'Escape') { ctx.style.display = 'none'; if (SEL.size || selecting) { SEL.clear(); selecting = false; paintSel(); } }
  else if ((e.key === 'Delete' || e.key === 'Backspace') && ids.length && actionsFor(ids).some(a => a[0] === 'delete')) { e.preventDefault(); binThem(ids); }
  else if (e.key === 'F2' && ids.length === 1) { e.preventDefault(); ACT.rename(ids); }
  else if (e.key === 'Enter' && ids.length === 1) { e.preventDefault(); ACT.open(ids); }
});

/* ================= dragging documents onto folders, types, senders, the bin ================= */
const DRAG = 'application/x-athena-docs';
let dragging = null;
view().addEventListener('dragstart', (e) => {
  const card = e.target.closest('[data-pick]'); if (!card) return;
  const id = +card.dataset.id;
  if (!SEL.has(id)) { SEL.clear(); SEL.add(id); anchor = id; paintSel(); }
  dragging = picked();
  e.dataTransfer.effectAllowed = 'copyMove';
  e.dataTransfer.setData(DRAG, JSON.stringify(dragging));
  e.dataTransfer.setData('text/plain', dragging.map(i => (DOCS.get(i) || {}).title).join('\n'));
  if (dragging.length === 1) {               // Chrome/Edge: drop it on your desktop to save a copy
    const d = DOCS.get(dragging[0]) || {};
    e.dataTransfer.setData('DownloadURL', `application/pdf:${(d.title || 'document').replace(/[:\\/]/g, ' ')}.pdf:${location.origin}/api/docs/${dragging[0]}/file?download=1`);
  }
  const g = $('#dragGhost'); g.textContent = dragging.length === 1 ? (DOCS.get(dragging[0]) || {}).title || '1 document' : `${dragging.length} documents`;
  e.dataTransfer.setDragImage(g, 16, 16);
  document.body.classList.add('dragdocs');
});
view().addEventListener('dragend', () => { dragging = null; document.body.classList.remove('dragdocs'); $$('.over').forEach(x => x.classList.remove('over')); });

const isDocs = (e) => [...(e.dataTransfer?.types || [])].includes(DRAG);
const isFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files');
function target(e){
  const t = e.target.closest?.('[data-drop]');
  if (!t) return null;
  if (isDocs(e)) return t;
  if (isFiles(e) && /^(folder:|newfolder)/.test(t.dataset.drop)) return t;   // files from the PC: into a folder
  return null;
}
document.addEventListener('dragover', (e) => {
  const t = target(e);
  $$('.over').forEach(x => x !== t && x.classList.remove('over'));
  if (t) { e.preventDefault(); e.dataTransfer.dropEffect = isDocs(e) ? 'move' : 'copy'; t.classList.add('over'); }
});
document.addEventListener('drop', async (e) => {
  const t = target(e);
  $$('.over').forEach(x => x.classList.remove('over'));
  if (!t) return;
  e.preventDefault(); e.stopPropagation();
  hideCover();
  const files = isFiles(e) && !isDocs(e) ? [...e.dataTransfer.files] : null;   // read now: they're gone after the drop
  const ids = isDocs(e) ? JSON.parse(e.dataTransfer.getData(DRAG) || '[]') : [];
  const [what, ...rest] = t.dataset.drop.split(':'), value = rest.join(':');
  let folder = value;
  if (what === 'newfolder') {
    folder = await ask('New folder', '', isDocs(e) ? 'The documents you dragged go in it.' : 'The files you dropped go in it.');
    if (!folder) return;
    await api('folders', { method: 'POST', body: { name: folder } }).catch(err => toast(err.message));
    loadFacets();
  }
  if (files) return addFiles(files, folder);
  if (!ids.length) return;
  if (what === 'folder' || what === 'newfolder' || what === 'unfiled') ACT.move(ids, what === 'unfiled' ? '' : folder);
  else if (what === 'kind') ACT.kind(ids, value);
  else if (what === 'sender') ACT.sender(ids, value);
  else if (what === 'bin') binThem(ids);
}, true);

/* ================= the sidebar ================= */
async function loadFacets(){
  try { F = await api('facets'); } catch { return; }
  const kinds = F.kinds.slice(0, 10), senders = F.senders.slice(0, 8);
  $('#folderNav').innerHTML = `<div class="navlabel">Folders<button class="lbtn" id="newFolder" data-drop="newfolder" title="New folder" aria-label="New folder">${icon('plus')}</button></div>`
    + F.folders.map(f => `<a class="nav" href="#/all?folder=${encodeURIComponent(f.name)}" data-route="folder:${esc(f.name)}" data-drop="folder:${esc(f.name)}">${icon('folder')}<span class="nm">${esc(f.name)}</span><span class="n">${f.n || ''}</span></a>`).join('')
    + (F.folders.length ? `<a class="nav dim" href="#/all?unfiled=1" data-route="unfiled" data-drop="unfiled">${icon('docs')}<span class="nm">Not in a folder</span><span class="n">${F.unfiled || ''}</span></a>`
      : `<button class="nav dim" id="newFolder2" data-drop="newfolder">${icon('folderPlus')}<span class="nm">New folder</span></button>`);
  $('#kindNav').innerHTML = kinds.length ? `<div class="navlabel">Types</div>` + kinds.map(k =>
    `<a class="nav" href="#/all?kind=${encodeURIComponent(k.name)}" data-route="kind:${esc(k.name)}" data-drop="kind:${esc(k.name)}">${icon('doc')}<span class="nm">${esc(k.name)}</span><span class="n">${k.n}</span></a>`).join('') : '';
  $('#senderNav').innerHTML = senders.length ? `<div class="navlabel">From</div>` + senders.map(s =>
    `<a class="nav" href="#/all?sender=${encodeURIComponent(s.name)}" data-route="sender:${esc(s.name)}" data-drop="sender:${esc(s.name)}">${icon('user')}<span class="nm">${esc(s.name)}</span><span class="n">${s.n}</span></a>`).join('') : '';
  const newFolder = async () => {
    const v = await ask('New folder', '', 'Like Car, House, Work or Pets. Then drag documents onto it.');
    if (!v) return;
    try { const r = await api('folders', { method: 'POST', body: { name: v } }); await loadFacets(); location.hash = '#/all?folder=' + encodeURIComponent(r.name); } catch (e) { toast(e.message); }
  };
  $('#newFolder').onclick = newFolder; const n2 = $('#newFolder2'); if (n2) n2.onclick = newFolder;
  const total = F.kinds.reduce((n, k) => n + k.n, 0);
  $('#nAll').textContent = total || '';
  $('#nBin').textContent = F.bin || '';
  try { const u = await api('docs?unpaid=1&limit=1'); $('#nDue').textContent = u.total || ''; } catch {}
  markNav();
}

/* ================= what's being read ================= */
let pollT = null, wasBusy = false;
async function pollActivity(now){
  clearTimeout(pollT);
  let a;
  try { a = await api('activity'); } catch { return; }
  const busy = a.reading.length || a.waiting;
  const box = $('#readingBox');
  if (box) {
    const recent = a.recent.filter(x => Date.now() / 1000 - x.at < 600).slice(0, 6);
    box.innerHTML = busy || recent.length ? `<div class="reading">
      ${busy ? `<b><span class="spin"></span>Reading ${plural(a.reading.length + a.waiting, 'document')}…</b>${a.reading.map(r => `<span class="ok">${esc(r)}</span>`).join('')}` : '<b>Lately</b>'}
      ${recent.map(x => `<span class="${x.kind === 'problem' ? 'bad' : 'ok'}">${x.kind === 'added' ? '✓' : x.kind === 'same' ? '=' : '✗'} ${x.doc && x.kind !== 'problem' ? `<a href="#/doc/${x.doc}">${esc(x.text)}</a>` : esc(x.text)}</span>`).join('')}
    </div>` : '';
  }
  if (wasBusy && !busy) { loadFacets(); if (/^#\/(home)?$|^$/.test(location.hash) || location.hash.startsWith('#/all')) render(); }
  wasBusy = !!busy;
  if (busy || now) pollT = setTimeout(() => pollActivity(false), busy ? 2500 : 15000);
}

/* ================= adding documents ================= */
async function send(file, { scan = '', page = 0, last = false, folder = '' } = {}){
  const q = new URLSearchParams({ name: file.name || 'scan.jpg', shared: settings.shared ? '1' : '0' });
  if (folder) q.set('folder', folder);
  if (scan) { q.set('scan', scan); q.set('page', page); if (last) q.set('last', '1'); }
  const r = await fetch('/api/upload?' + q, { method: 'POST', credentials: 'same-origin', body: file });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || 'Couldn’t add it.');
}
async function addFiles(files, folder = currentFolder()){
  files = [...files].filter(f => /pdf|image/.test(f.type) || /\.(pdf|jpe?g|png|webp|heic|tiff?)$/i.test(f.name));
  if (!files.length) { toast('Athena reads PDFs and photos of pages.'); return; }
  toast(`Adding ${plural(files.length, 'document')}${folder ? ' to ' + folder : ''}…`);
  let ok = 0;
  for (const f of files) { try { await send(f, { folder }); ok++; } catch (e) { toast(`${f.name}: ${e.message}`); } }
  if (!ok) return;
  toast(`Reading ${plural(ok, 'document')}${folder ? ' for ' + folder : ''}. ${ok === 1 ? 'It' : 'They'}'ll appear in a moment.`);
  if (!currentFolder() || currentFolder() !== folder) location.hash = '#/home';
  pollActivity(true);
}
$('#addBtn').onclick = () => $('#pick').click();
$('#pick').onchange = (e) => { addFiles(e.target.files); e.target.value = ''; };

// Scan: photos of each page, one document
let shots = [];
function scanSheet(){
  openSheet('Scan a document', `<p>Take a photo of each page. Lay it flat in good light; Athena straightens it and reads it.</p>
    <div class="shots">${shots.map((f, i) => `<div><img src="${URL.createObjectURL(f)}" alt="Page ${i + 1}"><span>${i + 1}</span><button type="button" data-drop-shot="${i}" aria-label="Remove page ${i + 1}">${icon('x')}</button></div>`).join('')}</div>
    <div style="display:flex;gap:10px;flex-wrap:wrap"><button class="ghost" id="shotAdd" type="button">${icon('camera')}${shots.length ? 'Add another page' : 'Take a photo'}</button>
      ${shots.length ? `<button class="primary" id="shotDone" type="button">${icon('check')}Done (${plural(shots.length, 'page')})</button>` : ''}</div>`);
  $('#shotAdd').onclick = () => $('#camera').click();
  $$('[data-drop-shot]').forEach(b => b.onclick = () => { shots.splice(+b.dataset.dropShot, 1); scanSheet(); });
  const done = $('#shotDone');
  if (done) done.onclick = async () => {
    done.disabled = true; done.textContent = 'Sending…';
    const id = Math.random().toString(36).slice(2, 12), folder = currentFolder();
    try {
      for (let i = 0; i < shots.length; i++) await send(shots[i], { scan: id, page: i + 1, last: i === shots.length - 1, folder });
      shots = []; sheet.close(); toast('Reading your scan…'); if (!folder) location.hash = '#/home'; pollActivity(true);
    } catch (e) { toast(e.message); done.disabled = false; done.textContent = 'Try again'; }
  };
}
$('#scanBtn').onclick = () => { scanSheet(); if (!shots.length) $('#camera').click(); };
$('#camera').onchange = (e) => { if (e.target.files[0]) shots.push(e.target.files[0]); e.target.value = ''; scanSheet(); };
$('#sheetClose').onclick = () => sheet.close();

// files from the PC dropped anywhere (onto a folder: into that folder, handled above)
let depth = 0;
function hideCover(){ depth = 0; $('#dropCover').classList.remove('on'); document.body.classList.remove('dragfiles'); }
addEventListener('dragenter', (e) => { if (isFiles(e) && !isDocs(e) && me) { e.preventDefault(); depth++; $('#dropCover').classList.add('on'); document.body.classList.add('dragfiles'); } });
addEventListener('dragleave', (e) => { if (isFiles(e) && --depth <= 0) hideCover(); });
addEventListener('dragover', (e) => { if (isFiles(e)) e.preventDefault(); });
addEventListener('drop', (e) => { if (!isFiles(e) || isDocs(e)) return; e.preventDefault(); hideCover(); if (me) addFiles(e.dataTransfer.files); });

/* ================= signing in ================= */
function showLogin(){ $('#app').classList.add('hidden'); $('#login').classList.remove('hidden'); setTimeout(() => $('#lu').focus(), 0); }
async function showApp(){
  $('#login').classList.add('hidden'); $('#app').classList.remove('hidden');
  $('#meName').textContent = me.user; $('#meAv').textContent = me.user.charAt(0);
  if (!('hermes' in me)) { try { me = { ...me, ...(await api('me')) }; } catch {} }
  const hn = $('#hermesNav'); if (hn && hermesUrl()) { hn.href = hermesUrl(); hn.classList.remove('hidden'); }
  await loadFacets();
  render();
}
$('#loginForm').onsubmit = async (e) => {
  e.preventDefault(); $('#lerr').textContent = ''; $('#lbtn').disabled = true;
  try { me = await api('login', { method: 'POST', body: { username: $('#lu').value.trim(), password: $('#lp').value } }); $('#lp').value = ''; showApp(); }
  catch (err) { $('#lerr').textContent = err.message; }
  $('#lbtn').disabled = false;
};
if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('/sw.js').catch(() => {});
paintIcons();
api('me').then(r => { if (r.user) { me = r; showApp(); } else showLogin(); }).catch(() => showLogin());
})();
