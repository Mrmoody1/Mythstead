/* Athena: your letters, bills and scans. Mythstead's own documents app. */
(() => {
'use strict';

/* ================= little helpers ================= */
const P = (d, extra='') => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" ${extra}>${d}</svg>`;
const ICONS = {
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
};
const icon = (n) => ICONS[n] || '';
const paintIcons = (r=document) => r.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon); el.style.display = 'inline-flex'; });
const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const store = {
  get(k, d=null){ try { const v = localStorage.getItem('athena.'+k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v){ try { localStorage.setItem('athena.'+k, JSON.stringify(v)); } catch {} },
};
let toastT;
function toast(m){ const t = $('#toast'); t.textContent = m; t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), 2800); }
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

/* ================= talking to the PC ================= */
let me = null, F = { senders: [], kinds: [], years: [], tags: [], bin: 0, all_kinds: [] };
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

/* ================= the page ================= */
const view = () => $('#view');
function docCard(d, { snippet = false } = {}){
  const by = [d.sender, nice(d.date)].filter(Boolean).join(' · ');
  return `<a class="doc" href="#/doc/${d.id}">
    <span class="pg"><img src="/api/docs/${d.id}/thumb" alt="" loading="lazy" onerror="this.style.visibility='hidden'">
      <span class="kind">${esc(d.kind)}</span>${d.paid ? '<span class="paid">Paid</span>' : ''}</span>
    <span class="ti">${esc(d.title)}</span><span class="me2">${esc(by)}${d.amount ? ' · ' + esc(d.amount) : ''}</span>
    ${snippet && d.snippet ? `<span class="snip">${esc(d.snippet).replace(/\[\[/g, '<mark>').replace(/\]\]/g, '</mark>')}</span>` : ''}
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

const routes = {
  async home(){
    const h = await api('home');
    const name = me.user.charAt(0).toUpperCase() + me.user.slice(1);
    let html = `<section class="hello"><div><h1>Hello, ${esc(name)}</h1><p class="sub">${h.count} document${h.count === 1 ? '' : 's'}${h.this_month ? ` · ${h.this_month} added this month` : ''}</p></div></section>
      <div id="readingBox"></div>`;
    if (h.due.length) html += `<section class="sec"><div class="sechead"><h2>Coming up</h2><a href="#/all?unpaid=1">Everything to pay</a></div><div class="dues">${h.due.map(dueCard).join('')}</div></section>`;
    html += h.recent.length
      ? `<section class="sec"><div class="sechead"><h2>Recently added</h2><a href="#/all?sort=added">See all</a></div><div class="grid">${h.recent.map(d => docCard(d)).join('')}</div></section>`
      : `<div class="empty">${icon('doc')}<b>No documents yet</b>Drop letters, bills or scans here, press Add, or use Scan on your phone. Athena reads every word, so you can find anything later.</div>`;
    if (F.kinds.length > 1) html += `<section class="sec"><h2>By type</h2><div class="chips">${F.kinds.map(k => `<a class="chip" href="#/all?kind=${encodeURIComponent(k.name)}">${esc(k.name)} <span class="x">${k.n}</span></a>`).join('')}</div></section>`;
    return html;
  },

  async all(qs){
    const p = new URLSearchParams(qs || '');
    const r = await api('docs?' + p.toString());
    const title = p.get('unpaid') ? 'To pay' : p.get('kind') || (p.get('sender') ? 'From ' + p.get('sender') : '') || (p.get('tag') ? '#' + p.get('tag') : '') || (p.get('q') ? `“${p.get('q')}”` : 'All documents');
    const sel = (k, list, label) => `<select data-f="${k}" aria-label="${label}"><option value="">${label}</option>${list.map(v => `<option ${p.get(k) === v ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select>`;
    const sorts = [['date', 'Newest first'], ['added', 'Recently added'], ['title', 'Name'], ['sender', 'Who it’s from'], ['due', 'Due date']];
    let html = `<div class="toolbar"><div class="l"><h2>${esc(title)}</h2><span class="sub">${r.total} document${r.total === 1 ? '' : 's'}</span></div>
      <div class="filters">${sel('kind', F.kinds.map(k => k.name), 'Any type')}${sel('sender', F.senders.map(s => s.name), 'From anyone')}${sel('year', F.years, 'Any year')}
      ${F.tags.length ? sel('tag', F.tags.map(t => t.name), 'Any tag') : ''}
      <select data-f="sort" aria-label="Sort">${sorts.map(([v, n]) => `<option value="${v}" ${(p.get('sort') || (p.get('q') ? '' : 'date')) === v ? 'selected' : ''}>${n}</option>`).join('')}${p.get('q') ? `<option value="" ${!p.get('sort') ? 'selected' : ''}>Best match</option>` : ''}</select></div></div>`;
    html += r.docs.length ? `<div class="grid">${r.docs.map(d => docCard(d, { snippet: true })).join('')}</div>`
      : `<div class="empty"><b>Nothing here</b>${p.get('q') ? 'No document has those words. Try fewer words, or part of a word.' : 'Nothing matches those filters.'}</div>`;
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
          ${owner ? `<button class="ghost rm" id="del" type="button">${icon('trash')}Delete</button>` : ''}
        </div>
        <p class="sub" style="font-size:11px">${d.pages} page${d.pages === 1 ? '' : 's'} · ${size(d.size)} · added ${new Date(d.added * 1000).toLocaleDateString()}${d.owner ? ' by ' + esc(d.owner) : ''}<br>On the PC: documents/${esc(d.path)}</p>
        <details class="said"><summary>What it says</summary><pre>${esc(d.text || 'No words were found on it.')}</pre></details>
        ${d.related.length ? `<div class="sec"><h2 style="font-size:14px">More from ${esc(d.sender)}</h2><div class="row" style="--w:110px">${d.related.map(x => docCard(x)).join('')}</div></div>` : ''}
        ${list('dlSenders', F.senders.map(s => s.name))}${list('dlKinds', F.all_kinds)}${list('dlTags', F.tags.map(t => t.name))}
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
    return `<div class="toolbar"><h2>Settings</h2></div>
      <section class="set"><h2>New documents you add</h2>
        <div class="seg" data-seg="shared"><button data-v="1" class="${settings.shared ? 'on' : ''}">Everyone at home can see them</button><button data-v="0" class="${!settings.shared ? 'on' : ''}">Just me</button></div>
        <p>You can change this for any document on its page. ${me.admin ? 'As the main account, you can see everything.' : ''}</p></section>
      <section class="set"><h2>Adding documents</h2>
        <p>Drop PDFs or photos onto this page, press <b>Add</b>, or use the <b>Drop letters, bills or scans</b> box in Olympus. On your phone, <b>Scan</b> takes photos of each page and makes them one document.</p>
        <p>Athena reads every word (even on a photo), works out who it's from, what it is, its date, and for bills how much and when it's due. If it gets who it's from wrong, correct it once: letters like it are filed under the right name from then on.</p>
        <p>They're kept on the PC as ordinary PDFs, named and sorted by year, in your <b>documents</b> folder.</p></section>
      <section class="set"><h2>On your phone</h2><p>Open Athena on your phone (its address is on Olympus's Addresses page), then <b>⋮ → Add to Home screen</b>.</p></section>
      <section class="set"><h2>Account</h2><p>Signed in as <b>${esc(me.user)}</b>${me.admin ? ' (main account)' : ''}.</p>
        <div><button class="ghost" id="out">${icon('logout')}Sign out</button></div></section>`;
  },
};

/* ================= moving between pages ================= */
let seq = 0, lastName = '';
async function render(){
  if (!me) return;
  const s = ++seq;
  const raw = location.hash.replace(/^#\/?/, '') || 'home';
  const [path, qs] = raw.split('?');
  const parts = path.split('/');
  const name = routes[parts[0]] ? parts[0] : 'home';
  const key = name === 'all' && new URLSearchParams(qs).get('unpaid') ? 'unpaid' : name === 'all' && new URLSearchParams(qs).get('kind') ? 'kind:' + new URLSearchParams(qs).get('kind') : name === 'all' && new URLSearchParams(qs).get('sender') ? 'sender:' + new URLSearchParams(qs).get('sender') : name;
  $$('[data-route]').forEach(a => a.classList.toggle('on', a.dataset.route === key));
  if (name !== 'all' || !new URLSearchParams(qs).get('q')) { if (document.activeElement !== $('#q')) $('#q').value = ''; }
  if (name !== lastName) view().innerHTML = '<div class="loading">Loading…</div>';
  let html;
  try { html = await routes[name](name === 'all' ? qs : decodeURIComponent(parts[1] || '')); }
  catch (e) { if (s !== seq) return; html = `<div class="empty"><b>Couldn’t open this</b>${esc(e.message)}</div>`; }
  if (s !== seq) return;
  view().innerHTML = html;
  if (name !== lastName || name === 'doc') $('#scroller').scrollTop = 0;
  lastName = name;
  (AFTER[name] || (() => {}))(qs, parts[1]);
}
window.addEventListener('hashchange', render);
let searchT;
$('#q').addEventListener('input', (e) => {
  clearTimeout(searchT);
  searchT = setTimeout(() => { const v = e.target.value.trim(); location.hash = v ? '#/all?q=' + encodeURIComponent(v) : '#/all'; }, 300);
});

const AFTER = {
  home(){ pollActivity(true); },
  all(qs){
    $$('[data-f]').forEach(sel => sel.onchange = () => {
      const p = new URLSearchParams(qs || ''); p.delete('unpaid');
      if (sel.value) p.set(sel.dataset.f, sel.value); else p.delete(sel.dataset.f);
      location.hash = '#/all' + (p.toString() ? '?' + p : '');
    });
    const more = $('#more');
    if (more) {
      let offset = 60;
      more.onclick = async () => {
        const p = new URLSearchParams(qs || ''); p.set('offset', offset);
        const r = await api('docs?' + p); offset += r.docs.length;
        $('.grid').insertAdjacentHTML('beforeend', r.docs.map(d => docCard(d, { snippet: true })).join(''));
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
        if ('sender' in change && change.sender) $('#saved').textContent = `Saved. Letters like this will be filed under ${change.sender} from now on.`;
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
      if (!del.classList.contains('sure')) { del.classList.add('sure'); del.innerHTML = `${icon('trash')}Move to the bin?`; setTimeout(() => { if (del.isConnected) { del.classList.remove('sure'); del.innerHTML = `${icon('trash')}Delete`; } }, 5000); return; }
      try { await api('docs/' + id, { method: 'DELETE' }); toast('In the bin for 30 days'); loadFacets(); history.length > 1 ? history.back() : (location.hash = '#/home'); }
      catch (err) { toast(err.message); }
    };
  },
  bin(){
    $$('[data-restore]').forEach(b => b.onclick = async () => { await api(`docs/${b.dataset.restore}/restore`, { method: 'POST' }); toast('Put back'); loadFacets(); render(); });
    $$('[data-forever]').forEach(b => b.onclick = async () => {
      if (!b.classList.contains('sure')) { b.classList.add('sure'); b.textContent = 'Gone for good?'; return; }
      await api(`docs/${b.dataset.forever}?forever=1`, { method: 'DELETE' }); toast('Deleted'); loadFacets(); render();
    });
  },
  settings(){
    $$('[data-seg=shared] button').forEach(b => b.onclick = () => { settings.shared = b.dataset.v === '1'; store.set('shared', settings.shared); render(); });
    $('#out').onclick = async () => { await api('logout', { method: 'POST' }).catch(() => {}); me = null; showLogin(); };
  },
};

// "Paid" on a bill, from anywhere
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-paid]'); if (!b) return;
  e.preventDefault(); b.disabled = true;
  try { await api('docs/' + b.dataset.paid, { method: 'PATCH', body: { paid: true } }); toast('Marked as paid'); loadFacets(); render(); }
  catch (err) { toast(err.message); b.disabled = false; }
});

/* ================= the sidebar ================= */
async function loadFacets(){
  try { F = await api('facets'); } catch { return; }
  const kinds = F.kinds.slice(0, 10), senders = F.senders.slice(0, 8);
  $('#kindNav').innerHTML = kinds.length ? `<div class="navlabel">Types</div>` + kinds.map(k =>
    `<a class="nav" href="#/all?kind=${encodeURIComponent(k.name)}" data-route="kind:${esc(k.name)}">${icon('doc')}${esc(k.name)}<span class="n">${k.n}</span></a>`).join('') : '';
  $('#senderNav').innerHTML = senders.length ? `<div class="navlabel">From</div>` + senders.map(s =>
    `<a class="nav" href="#/all?sender=${encodeURIComponent(s.name)}" data-route="sender:${esc(s.name)}">${icon('user')}${esc(s.name)}<span class="n">${s.n}</span></a>`).join('') : '';
  const total = F.kinds.reduce((n, k) => n + k.n, 0);
  $('#nAll').textContent = total || '';
  $('#nBin').textContent = F.bin || '';
  try { const u = await api('docs?unpaid=1&limit=1'); $('#nDue').textContent = u.total || ''; } catch {}
  const key = $$('[data-route].on')[0];
  if (key) { const k = key.dataset.route; $$('[data-route]').forEach(a => a.classList.toggle('on', a.dataset.route === k)); }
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
      ${busy ? `<b><span class="spin"></span>Reading ${a.reading.length + a.waiting} document${a.reading.length + a.waiting === 1 ? '' : 's'}…</b>${a.reading.map(r => `<span class="ok">${esc(r)}</span>`).join('')}` : '<b>Lately</b>'}
      ${recent.map(x => `<span class="${x.kind === 'problem' ? 'bad' : 'ok'}">${x.kind === 'added' ? '✓' : x.kind === 'same' ? '=' : '✗'} ${x.doc && x.kind !== 'problem' ? `<a href="#/doc/${x.doc}">${esc(x.text)}</a>` : esc(x.text)}</span>`).join('')}
    </div>` : '';
  }
  if (wasBusy && !busy) { loadFacets(); if (/^#\/(home)?$|^$/.test(location.hash) || location.hash.startsWith('#/all')) render(); }
  wasBusy = !!busy;
  if (busy || now) pollT = setTimeout(() => pollActivity(false), busy ? 2500 : 15000);
}

/* ================= adding documents ================= */
async function send(file, { scan = '', page = 0, last = false } = {}){
  const q = new URLSearchParams({ name: file.name || 'scan.jpg', shared: settings.shared ? '1' : '0' });
  if (scan) { q.set('scan', scan); q.set('page', page); if (last) q.set('last', '1'); }
  const r = await fetch('/api/upload?' + q, { method: 'POST', credentials: 'same-origin', body: file });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || 'Couldn’t add it.');
}
async function addFiles(files){
  files = [...files].filter(f => /pdf|image/.test(f.type) || /\.(pdf|jpe?g|png|webp|heic|tiff?)$/i.test(f.name));
  if (!files.length) { toast('Athena reads PDFs and photos of pages.'); return; }
  toast(`Adding ${files.length} document${files.length === 1 ? '' : 's'}…`);
  let ok = 0;
  for (const f of files) { try { await send(f); ok++; } catch (e) { toast(`${f.name}: ${e.message}`); } }
  if (ok) { toast(`Reading ${ok} document${ok === 1 ? '' : 's'}. ${ok === 1 ? 'It' : 'They'}'ll appear in a moment.`); location.hash = '#/home'; pollActivity(true); }
}
$('#addBtn').onclick = () => $('#pick').click();
$('#pick').onchange = (e) => { addFiles(e.target.files); e.target.value = ''; };

// Scan: photos of each page, one document
let shots = [];
function scanSheet(){
  const body = $('#sheetBody');
  body.innerHTML = `<p>Take a photo of each page. Lay it flat in good light; Athena straightens it and reads it.</p>
    <div class="shots">${shots.map((f, i) => `<div><img src="${URL.createObjectURL(f)}" alt="Page ${i + 1}"><span>${i + 1}</span><button type="button" data-drop="${i}" aria-label="Remove page ${i + 1}">${icon('x')}</button></div>`).join('')}</div>
    <div style="display:flex;gap:10px;flex-wrap:wrap"><button class="ghost" id="shotAdd" type="button">${icon('camera')}${shots.length ? 'Add another page' : 'Take a photo'}</button>
      ${shots.length ? `<button class="primary" id="shotDone" type="button">${icon('check')}Done (${shots.length} page${shots.length === 1 ? '' : 's'})</button>` : ''}</div>`;
  $('#shotAdd').onclick = () => $('#camera').click();
  $$('[data-drop]').forEach(b => b.onclick = () => { shots.splice(+b.dataset.drop, 1); scanSheet(); });
  const done = $('#shotDone');
  if (done) done.onclick = async () => {
    done.disabled = true; done.textContent = 'Sending…';
    const id = Math.random().toString(36).slice(2, 12);
    try {
      for (let i = 0; i < shots.length; i++) await send(shots[i], { scan: id, page: i + 1, last: i === shots.length - 1 });
      shots = []; $('#sheet').close(); toast('Reading your scan…'); location.hash = '#/home'; pollActivity(true);
    } catch (e) { toast(e.message); done.disabled = false; done.textContent = 'Try again'; }
  };
  paintIcons(body);
}
$('#scanBtn').onclick = () => { $('#sheetTitle').textContent = 'Scan a document'; scanSheet(); $('#sheet').showModal(); if (!shots.length) $('#camera').click(); };
$('#camera').onchange = (e) => { if (e.target.files[0]) shots.push(e.target.files[0]); e.target.value = ''; scanSheet(); };
$('#sheetClose').onclick = () => $('#sheet').close();

// drop anywhere
{
  let depth = 0;
  const has = (e) => [...(e.dataTransfer?.types || [])].includes('Files');
  addEventListener('dragenter', (e) => { if (has(e) && me) { e.preventDefault(); depth++; $('#dropCover').classList.add('on'); } });
  addEventListener('dragleave', (e) => { if (has(e) && --depth <= 0) { depth = 0; $('#dropCover').classList.remove('on'); } });
  addEventListener('dragover', (e) => { if (has(e)) e.preventDefault(); });
  addEventListener('drop', (e) => { if (!has(e)) return; e.preventDefault(); depth = 0; $('#dropCover').classList.remove('on'); if (me) addFiles(e.dataTransfer.files); });
}

/* ================= signing in ================= */
function showLogin(){ $('#app').classList.add('hidden'); $('#login').classList.remove('hidden'); setTimeout(() => $('#lu').focus(), 0); }
async function showApp(){
  $('#login').classList.add('hidden'); $('#app').classList.remove('hidden');
  $('#meName').textContent = me.user; $('#meAv').textContent = me.user.charAt(0);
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
