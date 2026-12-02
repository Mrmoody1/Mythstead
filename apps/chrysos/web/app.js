/* Chrysos: your money, at home. Mythstead's own budget app (works with Athena's letters and Hermes's files). */
(() => {
'use strict';

/* ================= little helpers ================= */
const P = (d, extra='') => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" ${extra}>${d}</svg>`;
const ICONS = {
  logo: P('<circle cx="12" cy="12" r="9"/><path d="M14.8 9a3 3 0 0 0-2.8-1.6c-1.7 0-3 1-3 2.3 0 3.1 6 1.6 6 4.6 0 1.3-1.3 2.3-3 2.3a3.2 3.2 0 0 1-3-1.8M12 6v1.4M12 16.6V18"/>', 'width="22" height="22"'),
  home: P('<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>'),
  list: P('<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>'),
  calendar: P('<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>'),
  target: P('<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>'),
  bank: P('<path d="M3 10l9-6 9 6M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 21h18"/>'),
  upload: P('<path d="M12 16V4M7 9l5-5 5 5M5 20h14"/>'),
  letter: P('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/>'),
  folder: P('<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'),
  olympus: P('<path d="M3 21h18M5 21V10M9.5 21V10M14.5 21V10M19 21V10M2 10h20L12 3z"/>'),
  open: P('<path d="M14 4h6v6M20 4l-9 9M18 14v6H4V6h6"/>'),
  gear: P('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>'),
  plus: P('<path d="M12 5v14M5 12h14"/>'),
  back: P('<path d="M15 18l-6-6 6-6"/>'),
  next: P('<path d="M9 18l6-6-6-6"/>'),
  x: P('<path d="M6 6l12 12M18 6L6 18"/>'),
  check: P('<path d="M5 12l5 5 9-10"/>'),
  trash: P('<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>'),
  undo: P('<path d="M9 14L4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>'),
  search: P('<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>'),
  tag: P('<path d="M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9z"/><circle cx="8" cy="8" r="1.5"/>'),
  pen: P('<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>'),
  pick: P('<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 12l3 3 5-6"/>'),
  link: P('<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>'),
  alert: P('<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18v.5"/>'),
  info: P('<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>'),
  dl: P('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>'),
  logout: P('<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 17l-5-5 5-5M5 12h11"/>'),
  chart: P('<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>'),
  repeat: P('<path d="M17 2l4 4-4 4"/><path d="M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4"/><path d="M21 13v2a3 3 0 0 1-3 3H3"/>'),
  // categories
  landmark: P('<path d="M3 10l9-6 9 6M5 10v8M19 10v8M10 10v8M14 10v8M3 21h18"/>'),
  bolt: P('<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>'),
  drop: P('<path d="M12 3s7 7.5 7 12a7 7 0 0 1-14 0c0-4.5 7-12 7-12z"/>'),
  wifi: P('<path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19.5" r=".8"/>'),
  shield: P('<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>'),
  basket: P('<path d="M3 10h18l-2 10H5zM7 10l4-6M17 10l-4-6M9 14v3M15 14v3"/>'),
  cup: P('<path d="M4 8h13v5a6 6 0 0 1-6 6h-1a6 6 0 0 1-6-6zM17 10h1.5a2.5 2.5 0 0 1 0 5H17M8 2v3M12 2v3"/>'),
  bus: P('<rect x="4" y="3" width="16" height="15" rx="3"/><path d="M4 11h16M8 21v-3M16 21v-3"/><circle cx="8" cy="14.5" r=".8"/><circle cx="16" cy="14.5" r=".8"/>'),
  fuel: P('<path d="M4 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16M3 21h12M4 10h10M14 8l3 2v8a1.5 1.5 0 0 0 3 0V9l-3-3"/>'),
  bag: P('<path d="M5 8h14l-1 13H6zM9 8V6a3 3 0 0 1 6 0v2"/>'),
  heart: P('<path d="M12 20s-8-4.6-8-10.2A4.5 4.5 0 0 1 12 7a4.5 4.5 0 0 1 8 2.8C20 15.4 12 20 12 20z"/>'),
  ticket: P('<path d="M3 8a2 2 0 0 0 0 4v0a2 2 0 0 0 0 4v2h18v-2a2 2 0 0 1 0-4 2 2 0 0 1 0-4V6H3zM14 6v12" stroke-dasharray="0"/>'),
  plane: P('<path d="M10.5 13.5L3 11l1.5-1.5 8 1 4.5-4.5a2 2 0 0 1 3 3L15.5 13.5l1 8L15 23l-2.5-7.5L9 19v2.5L7.5 23 6 18l-5-1.5L2.5 15H5z"/>'),
  gift: P('<rect x="3" y="8" width="18" height="4"/><path d="M5 12v9h14v-9M12 8v13M12 8S10 3 7.5 4.5 9 8 12 8zM12 8s2-5 4.5-3.5S15 8 12 8z"/>'),
  paw: P('<circle cx="6" cy="10" r="2"/><circle cx="10" cy="6" r="2"/><circle cx="14" cy="6" r="2"/><circle cx="18" cy="10" r="2"/><path d="M8 17c0-3 2-5 4-5s4 2 4 5a2.5 2.5 0 0 1-4 2 2.5 2.5 0 0 1-4-2z"/>'),
  sofa: P('<path d="M4 11V8a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3v3M2 13a2 2 0 0 1 4 0v2h12v-2a2 2 0 0 1 4 0v5H2zM5 18v2M19 18v2"/>'),
  piggy: P('<path d="M19 9.5c1 .7 2 1.5 2 2.5h-1.5c-.4 1.4-1.3 2.6-2.5 3.4V19h-3v-2h-4v2H7v-3.6A6.5 6.5 0 0 1 10.5 5H14a6.4 6.4 0 0 1 4 1.4L20 5v4.5z"/><circle cx="15.5" cy="10" r=".8"/>'),
  card: P('<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20M6 15h4"/>'),
  receipt: P('<path d="M5 3h14v18l-3-2-2 2-2-2-2 2-2-2-3 2zM9 8h6M9 12h6M9 16h3"/>'),
  cash: P('<rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="2.5"/><path d="M6 12h.01M18 12h.01"/>'),
  dots: P('<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>'),
  wallet: P('<path d="M3 7a2 2 0 0 1 2-2h13v4"/><path d="M3 7v11a2 2 0 0 0 2 2h15V9H5a2 2 0 0 1-2-2zM16 14.5h.01"/>'),
  swap: P('<path d="M7 4L3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"/>'),
  question: P('<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17.5v.5"/>'),
};
const ICON_CHOICES = ['home', 'landmark', 'bolt', 'drop', 'wifi', 'shield', 'repeat', 'basket', 'cup', 'bus', 'fuel', 'bag', 'heart', 'ticket', 'plane', 'gift', 'paw', 'sofa', 'piggy', 'card', 'receipt', 'cash', 'wallet', 'plus', 'swap', 'dots', 'chart', 'letter'];
const icon = (n) => ICONS[n] || ICONS.dots;
const paintIcons = (r=document) => r.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon); el.style.display = 'inline-flex'; el.style.justifyContent = 'center'; });
const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const store = {
  get(k, d=null){ try { const v = localStorage.getItem('chrysos.'+k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v){ try { localStorage.setItem('chrysos.'+k, JSON.stringify(v)); } catch {} },
};
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
const GBP = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' });
const GBP0 = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', maximumFractionDigits: 0 });
const fmt = (p) => GBP.format((p || 0) / 100);
const fmtR = (p) => Math.abs(p) >= 100000 ? GBP0.format(Math.round((p || 0) / 100)) : fmt(p);     // big numbers without pence
const signed = (p) => (p > 0 ? '+' : p < 0 ? '−' : '') + fmt(Math.abs(p));
const toPence = (s) => { const v = parseFloat(String(s || '').replace(/[£,\s]/g, '')); return isFinite(v) ? Math.round(v * 100) : null; };
const pounds = (p) => p ? (p / 100).toFixed(2).replace(/\.00$/, '') : '';
const today = () => new Date().toLocaleDateString('en-CA');
const thisMonth = () => today().slice(0, 7);
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const monthName = (m, short) => { const [y, mo] = m.split('-').map(Number); const n = MONTHS[mo - 1]; return (short ? n.slice(0, 3) : n) + (y !== new Date().getFullYear() || short === 'y' ? ' ' + y : ''); };
const shiftMonth = (m, n) => { const [y, mo] = m.split('-').map(Number); const d = new Date(y, mo - 1 + n, 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };
function dayName(d){
  const t = new Date(today()), x = new Date(d), n = Math.round((x - t) / 86400000);
  if (n === 0) return 'Today'; if (n === -1) return 'Yesterday'; if (n === 1) return 'Tomorrow';
  return x.toLocaleDateString('en-GB', { weekday: n > -7 && n < 7 ? 'long' : undefined, day: 'numeric', month: 'short', year: x.getFullYear() !== t.getFullYear() ? 'numeric' : undefined });
}
function dueIn(d){
  const n = Math.round((new Date(d) - new Date(today())) / 86400000);
  if (n < -1) return `${-n} days late`; if (n === -1) return 'a day late'; if (n === 0) return 'due today'; if (n === 1) return 'due tomorrow';
  if (n < 14) return `in ${n} days`; return new Date(d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
}
const EVERY = { week: 'Weekly', fortnight: 'Every 2 weeks', month: 'Monthly', quarter: 'Every 3 months', year: 'Yearly', once: 'Once' };
const say = (m) => { const s = $('#say'); s.textContent = ''; setTimeout(() => { s.textContent = m; }, 30); };
let toastT;
function toast(m, undo){
  const t = $('#toast');
  t.innerHTML = `<span>${esc(m)}</span>` + (undo ? `<button type="button">${icon('undo')}Undo</button>` : '');
  t.classList.toggle('act', !!undo);
  if (undo) t.querySelector('button').onclick = () => { t.classList.remove('show'); undo(); };
  t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), undo ? 8000 : 3500);
}
const appUrl = (k, path = '') => { const l = me && me.links && me.links[k]; if (!l) return '#'; return (location.hostname.endsWith('.ts.net') ? `https://${location.hostname}:${l.ts}` : `http://${location.hostname}:${l.port}`) + path; };
const letterUrl = (id) => appUrl('athena', '/#/doc/' + id);

/* ================= talking to the PC ================= */
let me = null, CATS = [], ACCTS = [];
async function api(path, { method='GET', body, raw } = {}){
  let r;
  try {
    r = await fetch('/api/' + path, { method, credentials: 'same-origin',
      headers: raw ? { 'Content-Type': 'application/octet-stream' } : body !== undefined ? { 'Content-Type': 'application/json' } : {},
      body: raw || (body !== undefined ? JSON.stringify(body) : undefined) });
  } catch { throw new Error("Can't reach Chrysos on the PC."); }
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== 'login') { showLogin(); throw new Error(j.error || 'Sign in again.'); }
  if (!r.ok) { const e = new Error(j.error || 'That didn’t work.'); e.data = j; e.status = r.status; throw e; }
  return j;
}
async function loadCats(){ CATS = (await api('categories?month=' + month)).categories; }
async function loadAccts(){ ACCTS = (await api('accounts')).accounts; }
const catOf = (id) => CATS.find(c => c.id === id);
const accOf = (id) => ACCTS.find(a => a.id === id);
const cicClass = (c) => !c ? 'none' : c.kind === 'income' ? 'inc' : c.kind === 'transfer' ? 'tr' : '';
const cic = (c) => `<span class="cic ${cicClass(c)}" aria-hidden="true">${icon(c ? c.icon : 'question')}</span>`;
const catBtn = (t) => { const c = catOf(t.cat); return `<button type="button" class="catbtn ${c ? '' : 'none'}" data-cat-for="${t.id}" aria-label="Category: ${esc(c ? c.name : 'not sorted yet')}. Change it">${icon(c ? c.icon : 'tag')}<span>${esc(c ? c.name : 'Sort')}</span></button>`; };

/* ================= sheets ================= */
const sheet = $('#sheet');
function openSheet(title, html, after){
  $('#sheetTitle').textContent = title; $('#sheetBody').innerHTML = html; paintIcons($('#sheetBody'));
  if (!sheet.open) sheet.showModal();
  if (after) after($('#sheetBody'));
  const f = $('#sheetBody [autofocus]'); if (f) setTimeout(() => f.focus(), 30);
}
const closeSheet = () => { if (sheet.open) sheet.close(); };
$('#sheetClose').onclick = closeSheet;
sheet.addEventListener('click', (e) => { if (e.target === sheet) closeSheet(); });

/* the category picker */
function pickCategory({ title = 'Pick a category', current = null, kinds = ['spend', 'income', 'transfer'], none = true } = {}){
  return new Promise((resolve) => {
    let done = false;
    const list = (q='') => {
      const groups = {};
      CATS.filter(c => kinds.includes(c.kind) && (!c.hidden || c.id === current) && (!q || c.name.toLowerCase().includes(q))).forEach(c => (groups[c.grp] = groups[c.grp] || []).push(c));
      return Object.entries(groups).map(([g, cs]) => `<div class="pickgrp">${esc(g)}</div>` + cs.map(c => `<button type="button" class="pickit ${c.id === current ? 'on' : ''}" data-c="${c.id}">${cic(c)}<span>${esc(c.name)}</span>${c.id === current ? icon('check') : ''}</button>`).join('')).join('')
        + (none && !q ? `<div class="pickgrp">Not sure yet</div><button type="button" class="pickit" data-c="">${cic(null)}<span>Leave it unsorted</span></button>` : '')
        + (q ? `<button type="button" class="pickit" data-new="${esc(q)}">${cic({ icon: 'plus' })}<span>New category “${esc(q)}”</span></button>` : '');
    };
    openSheet(title, `<input class="field-in" id="cq" type="search" placeholder="Find or make a category…" aria-label="Find a category" style="min-height:42px;padding:0 12px;border:1px solid var(--line);border-radius:10px;background:var(--raised);color:var(--text);font:inherit;outline:none" autofocus>
      <div class="picklist" id="cl">${list()}</div>`, (b) => {
      $('#cq', b).oninput = (e) => { $('#cl', b).innerHTML = list(e.target.value.trim().toLowerCase()); };
      $('#cl', b).onclick = async (e) => {
        const it = e.target.closest('.pickit'); if (!it) return;
        if (it.dataset.new) {
          try { const r = await api('categories', { method: 'POST', body: { name: it.dataset.new } }); await loadCats(); done = true; closeSheet(); resolve(r.id); }
          catch (err) { toast(err.message); }
          return;
        }
        done = true; closeSheet(); resolve(it.dataset.c ? +it.dataset.c : null);
      };
    });
    sheet.addEventListener('close', () => { if (!done) resolve(undefined); }, { once: true });
  });
}

/* Athena: link a letter or receipt */
function pickLetter(amount){
  return new Promise((resolve) => {
    let done = false;
    const row = (L) => `<button type="button" class="pickit" data-l="${L.id}">${cic({ icon: 'letter' })}<span>${esc(L.title)}<br><small>${esc([L.sender, L.date, L.amount].filter(Boolean).join(' · '))}${L.paid ? ' · paid' : ''}</small></span>${amount && L.pence === Math.abs(amount) ? '<span class="badge gold">Same amount</span>' : ''}</button>`;
    const load = async (q='') => { const r = await api('letters?q=' + encodeURIComponent(q)).catch(() => ({ letters: [] })); $('#ll').innerHTML = r.letters.map(row).join('') || '<p>No letters found.</p>'; };
    openSheet('Link a letter or receipt', `<p>From Athena: the bill or receipt this payment was for. You can open it from the payment later.</p>
      <input id="lq" type="search" placeholder="Search letters by who, what or amount…" aria-label="Search letters" style="min-height:42px;padding:0 12px;border:1px solid var(--line);border-radius:10px;background:var(--raised);color:var(--text);font:inherit;outline:none" autofocus>
      <div class="picklist" id="ll"><p>Loading…</p></div>`, (b) => {
      let t; $('#lq', b).oninput = (e) => { clearTimeout(t); t = setTimeout(() => load(e.target.value.trim()), 250); };
      $('#ll', b).onclick = (e) => { const it = e.target.closest('[data-l]'); if (!it) return; done = true; closeSheet(); resolve(+it.dataset.l); };
      load();
    });
    sheet.addEventListener('close', () => { if (!done) resolve(undefined); }, { once: true });
  });
}

/* ================= quick add ================= */
function quickAdd(pre = {}){
  const usedCats = CATS.filter(c => c.kind === 'spend' && !c.hidden);
  let dir = pre.amount > 0 ? 'in' : 'out', cat = pre.cat || null;
  const accs = ACCTS.filter(a => !a.closed);
  const lastAcc = store.get('lastAcc');
  const grid = () => CATS.filter(c => !c.hidden && (dir === 'in' ? c.kind === 'income' : c.kind === 'spend')).map(c => `<button type="button" class="cg" data-c="${c.id}" aria-pressed="${c.id === cat}">${cic(c)}<span>${esc(c.name)}</span></button>`).join('');
  openSheet(pre.title || 'Add a payment', `<form class="qa" id="qaForm" style="display:flex;flex-direction:column;gap:14px">
    <div class="dir" role="group" aria-label="Money out or in"><button type="button" data-d="out" aria-pressed="${dir === 'out'}">Spent</button><button type="button" data-d="in" aria-pressed="${dir === 'in'}">Received</button></div>
    <label class="amtin"><span aria-hidden="true">£</span><span class="sr">Amount in pounds</span><input id="qaAmt" inputmode="decimal" autocomplete="off" placeholder="0.00" value="${esc(pounds(Math.abs(pre.amount || 0)))}" autofocus required></label>
    <div class="cgrid" id="qaCats" role="group" aria-label="Category">${grid()}</div>
    <div class="row2">
      <label class="field">Who to (optional)<input id="qaPayee" list="qaPayees" value="${esc(pre.payee || '')}" autocomplete="off" placeholder="e.g. Costa"></label>
      <label class="field">When<input id="qaDate" type="date" value="${esc(pre.date || today())}" max="${today()}"></label>
    </div>
    ${accs.length > 1 ? `<label class="field">Paid from<select id="qaAcc">${accs.map(a => `<option value="${a.id}" ${a.id === (pre.account || lastAcc) ? 'selected' : ''}>${esc(a.name)}</option>`).join('')}</select></label>` : ''}
    <label class="field">Note (optional)<input id="qaNote" autocomplete="off"></label>
    ${pre.letter ? `<p>${icon('letter')} Linked to the letter “${esc(pre.letterTitle || 'from Athena')}”, which will be ticked off as paid.</p>` : ''}
    <datalist id="qaPayees"></datalist>
    <div class="sfoot"><button type="button" class="ghost" id="qaCancel">Cancel</button><button class="primary" type="submit" id="qaSave">${icon('check')}Add it</button></div>
  </form>`, (b) => {
    api('tx?limit=60').then(r => { const seen = [...new Set(r.tx.map(t => t.payee))]; $('#qaPayees').innerHTML = seen.map(p => `<option value="${esc(p)}">`).join(''); }).catch(() => {});
    $('.dir', b).onclick = (e) => { const x = e.target.closest('[data-d]'); if (!x) return; dir = x.dataset.d; cat = null; $$('.dir button', b).forEach(y => y.setAttribute('aria-pressed', y === x)); $('#qaCats', b).innerHTML = grid(); paintIcons(b); };
    $('#qaCats', b).onclick = (e) => { const x = e.target.closest('[data-c]'); if (!x) return; cat = +x.dataset.c === cat ? null : +x.dataset.c; $$('#qaCats .cg', b).forEach(y => y.setAttribute('aria-pressed', +y.dataset.c === cat)); };
    $('#qaPayee', b).onchange = async (e) => {           // a payee you've used before: its usual category
      if (cat || !e.target.value) return;
      const r = await api('tx?limit=1&q=' + encodeURIComponent(e.target.value)).catch(() => null);
      const t = r && r.tx[0]; if (t && t.cat && catOf(t.cat) && catOf(t.cat).kind === (dir === 'in' ? 'income' : 'spend')) { cat = t.cat; $$('#qaCats .cg', b).forEach(y => y.setAttribute('aria-pressed', +y.dataset.c === cat)); }
    };
    $('#qaCancel', b).onclick = closeSheet;
    $('#qaForm', b).onsubmit = async (e) => {
      e.preventDefault();
      const p = toPence($('#qaAmt').value);
      if (!p || p <= 0) { toast('How much was it?'); $('#qaAmt').focus(); return; }
      const btn = $('#qaSave'); btn.disabled = true;
      try {
        const acc = $('#qaAcc') ? +$('#qaAcc').value : (accs[0] && accs[0].id) || null;
        const r = await api('tx', { method: 'POST', body: { amount: dir === 'in' ? p : -p, cat, payee: $('#qaPayee').value.trim(), date: $('#qaDate').value, account: acc, note: $('#qaNote').value.trim(), letter: pre.letter || null } });
        if (acc) store.set('lastAcc', acc);
        closeSheet();
        const c = catOf(cat);
        toast(`Added ${fmt(p)}${c ? ' to ' + c.name : ''}${r.bills ? ' and ticked off the bill' : ''}`, async () => { await api('tx/' + r.tx.id, { method: 'DELETE' }); refresh(); });
        if (!ACCTS.length) await loadAccts();
        refresh();
      } catch (err) { toast(err.message); btn.disabled = false; }
    };
  });
}
$('#qaBtn').onclick = () => quickAdd();
$('#mAdd').onclick = () => quickAdd();

/* ================= editing one payment ================= */
async function editTx(t){
  const c = catOf(t.cat), a = accOf(t.account);
  openSheet('Payment', `<form id="txForm" style="display:flex;flex-direction:column;gap:14px">
    <div class="row2">
      <label class="field">Who<input id="tPayee" value="${esc(t.payee)}" required></label>
      <label class="field">Amount (£, minus for money out)<input id="tAmt" inputmode="decimal" value="${esc((t.amount / 100).toFixed(2))}" required></label>
    </div>
    <div class="row2">
      <label class="field">When<input id="tDate" type="date" value="${esc(t.date)}" required></label>
      <label class="field">Account<select id="tAcc">${ACCTS.map(x => `<option value="${x.id}" ${x.id === t.account ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>
    </div>
    <div class="field">Category<button type="button" class="pickit" id="tCat" style="border:1px solid var(--line);background:var(--raised)">${cic(c)}<span>${esc(c ? c.name : 'Not sorted yet')}</span>${icon('next')}</button></div>
    <label class="field">Note<input id="tNote" value="${esc(t.note || '')}"></label>
    <div class="field">Letter or receipt
      <div id="tLetter" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">${t.letter ? `<a class="ghost sm" href="${letterUrl(t.letter)}" target="_blank" rel="noopener">${icon('letter')}${esc(t.letterTitle || 'Open the letter')}</a><button type="button" class="ghost sm" id="tUnlink">Unlink</button>` : (me.athena ? `<button type="button" class="ghost sm" id="tLink">${icon('link')}Link one from Athena</button>` : '<small>Athena isn’t on this PC.</small>')}</div>
    </div>
    ${t.raw ? `<p><small>As the bank wrote it: ${esc(t.raw)}</small></p>` : ''}
    <div class="sfoot"><button type="button" class="ghost rm" id="tDel">${icon('trash')}Remove</button><span class="grow"></span><button type="button" class="ghost" id="tCancel">Cancel</button><button class="primary" type="submit">${icon('check')}Save</button></div>
  </form>`, (b) => {
    let cat = t.cat, letter = t.letter;
    $('#tCancel', b).onclick = closeSheet;
    $('#tCat', b).onclick = async () => {
      const keep = { payee: $('#tPayee').value, amt: $('#tAmt').value, date: $('#tDate').value, acc: $('#tAcc').value, note: $('#tNote').value };
      const n = await pickCategory({ current: cat });
      editTx({ ...t, payee: keep.payee, amount: toPence(keep.amt) ?? t.amount, date: keep.date, account: +keep.acc, note: keep.note, cat: n === undefined ? cat : n, letter });
    };
    const link = $('#tLink', b); if (link) link.onclick = async () => { const id = await pickLetter(t.amount); editTx({ ...t, letter: id === undefined ? letter : id, letterTitle: '' }); };
    const un = $('#tUnlink', b); if (un) un.onclick = () => editTx({ ...t, letter: null });
    $('#tDel', b).onclick = async () => {
      await api('tx/' + t.id, { method: 'DELETE' }); closeSheet(); refresh();
      toast('Payment removed', async () => { await api(`tx/${t.id}/restore`, { method: 'POST' }); refresh(); });
    };
    $('#txForm', b).onsubmit = async (e) => {
      e.preventDefault();
      const amount = toPence($('#tAmt').value);
      if (amount === null) { toast('That amount doesn’t look right.'); return; }
      try {
        const r = await api('tx/' + t.id, { method: 'PATCH', body: { payee: $('#tPayee').value.trim(), amount, date: $('#tDate').value, account: +$('#tAcc').value, note: $('#tNote').value.trim(), cat: t.cat === undefined ? null : t.cat, letter: t.letter || null } });
        closeSheet(); toast(r.alsoSorted ? `Saved. ${plural(r.alsoSorted, 'other payment')} from there sorted too` : 'Saved'); refresh();
      } catch (err) { toast(err.message); }
    };
  });
}

async function setCategory(t){
  const n = await pickCategory({ current: t.cat, title: `Category for ${t.payee}` });
  if (n === undefined || n === t.cat) return;
  try {
    const r = await api('tx/' + t.id, { method: 'PATCH', body: { cat: n } });
    const c = catOf(n);
    toast(c ? `${t.payee} → ${c.name}${r.alsoSorted ? ` (and ${plural(r.alsoSorted, 'other')} from there). From now on too` : '. Next time too'}` : 'Left unsorted',
      async () => { await api('tx/' + t.id, { method: 'PATCH', body: { cat: t.cat, learn: false } }); refresh(); });
    refresh();
  } catch (err) { toast(err.message); }
}

/* ================= pages ================= */
let month = thisMonth(), route = 'home', arg = null, query = new URLSearchParams();
const view = () => $('#view');
const TX = new Map();
function txRow(t, { pick = false, showDate = false } = {}){
  TX.set(t.id, t);
  const c = catOf(t.cat), a = accOf(t.account);
  const bits = [showDate ? dayName(t.date) : '', ACCTS.length > 1 && a ? a.name : '', t.note].filter(Boolean);
  return `<div class="li click ${SEL.has(t.id) ? 'sel' : ''}" data-tx="${t.id}">
    ${pick ? `<span class="tick" aria-hidden="true">${icon('check')}</span>` : cic(c)}
    <button type="button" class="tx" ${pick ? `aria-pressed="${SEL.has(t.id)}"` : ''} aria-label="${esc(`${t.payee}, ${signed(t.amount)}, ${dayName(t.date)}${pick ? '' : '. Open'}`)}"><b>${esc(t.payee)}</b><small>${esc(bits.join(' · '))}${t.letter ? `${icon('letter')}<span>${esc(t.letterTitle || 'letter')}</span>` : ''}${t.bill ? icon('repeat') : ''}</small></button>
    ${catBtn(t)}
    <span class="amt num ${t.amount > 0 ? 'in' : ''}" aria-hidden="true">${signed(t.amount)}</span></div>`;
}
function wireTx(root){
  root.addEventListener('click', (e) => {
    const cb = e.target.closest('[data-cat-for]');
    if (cb) { e.stopPropagation(); setCategory(TX.get(+cb.dataset.catFor)); return; }
    const r = e.target.closest('[data-tx]'); if (!r) return;
    const id = +r.dataset.tx;
    if (picking) { SEL.has(id) ? SEL.delete(id) : SEL.add(id); r.classList.toggle('sel', SEL.has(id)); const tb = r.querySelector('button.tx'); if (tb) tb.setAttribute('aria-pressed', SEL.has(id)); selbar(); return; }
    editTx(TX.get(id));
  });
}
function catCard(c){
  const pct = c.limit ? Math.min(100, Math.round(c.spent * 100 / c.limit)) : 0;
  const cls = !c.limit ? '' : c.spent > c.limit ? 'over' : pct >= 85 ? 'warn' : '';
  const left = c.limit - c.spent;
  return `<a class="cat ${c.limit ? '' : 'nolim'}" href="#/cat/${c.id}" aria-label="${esc(`${c.name}: ${fmt(c.spent)} spent${c.limit ? `, ${left >= 0 ? fmt(left) + ' left' : fmt(-left) + ' over'} of ${fmt(c.limit)}` : ''}`)}">
    <span class="t">${cic(c)}<b>${esc(c.name)}</b><span class="v num">${fmt(c.spent)}</span></span>
    ${c.limit ? `<span class="bar"><i class="${cls}" style="width:${pct}%"></i>${month === thisMonth() ? `<u style="left:${Math.round(paceFrac() * 100)}%"></u>` : ''}</span>
    <span class="s"><span>${left >= 0 ? fmt(left) + ' left' : `<span class="neg">${fmt(-left)} over</span>`}</span><span>of ${fmt(c.limit)}</span></span>` : `<span class="s"><span>${plural(c.n, 'payment')} · no limit</span></span>`}</a>`;
}
let OV = null;
const paceFrac = () => OV ? Math.max(0, Math.min(1, 1 - OV.daysLeft / OV.daysIn)) : 0;

const routes = {
  async home(){
    const [o, inv] = await Promise.all([api('overview?month=' + month), me.investments ? api('investments').catch(() => null) : null]);
    OV = o; badges(o);
    if (me.fresh && !o.accounts.length) return welcome();
    const now = month === thisMonth();
    const over = o.left < 0, hasLimits = o.budget > 0;
    const perDay = now && o.daysLeft > 0 && o.left > 0 ? Math.floor(o.left / o.daysLeft / 10) * 10 : 0;
    const pct = hasLimits ? Math.min(100, Math.round(o.spentLimited * 100 / o.budget)) : 0;
    const groups = {};
    o.cats.forEach(c => (groups[c.grp] = groups[c.grp] || []).push(c));
    const shown = Object.entries(groups).map(([g, cs]) => [g, cs.filter(c => c.limit || c.spent)]).filter(([, cs]) => cs.length);
    const quiet = o.cats.filter(c => !c.limit && !c.spent).length;
    const net = o.accounts.filter(a => !a.closed).reduce((s, a) => s + a.balance, 0) + (inv && inv.total ? inv.total : 0);
    return `
      ${o.unsorted.n ? `<a class="note gold" href="#/payments?cat=none&month=${month}">${icon('tag')}<span><b>${plural(o.unsorted.n, 'payment')} to sort</b> (${fmt(o.unsorted.out)} out${o.unsorted.in ? `, ${fmt(o.unsorted.in)} in` : ''}). Pick a category once and Chrysos remembers it.</span>${icon('next')}</a>` : ''}
      ${o.waiting ? `<a class="note gold" href="#/import">${icon('upload')}<span><b>${plural(o.waiting, 'statement')} waiting</b>, sent from your Drive. Have a look and add it.</span>${icon('next')}</a>` : ''}
      <section class="hero" aria-label="This month">
        <div class="big">
          ${hasLimits ? `<span class="lbl">${now ? 'Left to spend this month' : over ? 'Over your limits' : 'Left over'}</span>
            <span class="amt num ${over ? 'over' : ''}">${fmt(Math.abs(o.left))}${over ? ' over' : ''}</span>
            <span class="bar" aria-hidden="true"><i class="${over ? 'over' : pct > paceFrac() * 100 + 10 ? 'warn' : ''}" style="width:${pct}%"></i>${now ? `<u style="left:${Math.round(paceFrac() * 100)}%" title="Where you'd be spending evenly"></u>` : ''}</span>
            <span class="meta">${fmt(o.spentLimited)} of ${fmt(o.budget)} spent${now && o.daysLeft ? ` · ${plural(o.daysLeft, 'day')} to go${perDay ? ` · about <b>${fmt(perDay)}</b> a day` : ''}` : ''}${now && !over && pct > paceFrac() * 100 + 10 ? '<br>A little ahead of the month: easy does it.' : ''}</span>`
          : `<span class="lbl">Spent ${now ? 'so far this month' : 'in ' + monthName(month)}</span><span class="amt num">${fmt(o.spent)}</span>
            <span class="meta">Set a monthly limit for the things you want to keep an eye on, and this shows what’s left.</span>
            <a class="ghost" href="#/limits" style="align-self:flex-start">${icon('target')}Set monthly limits</a>`}
        </div>
        <div class="stats">
          <div class="stat"><small>Money in</small><b class="num in">${fmt(o.income)}</b><i>${month === thisMonth() ? 'this month' : monthName(month)}</i></div>
          <div class="stat"><small>Spent, everything</small><b class="num">${fmt(o.spent)}</b><i>${o.usual ? (o.spent <= o.usual ? `${fmt(o.usual - o.spent)} less than usual` : `${fmt(o.spent - o.usual)} more than usual`) + (now ? ' by now' : '') : 'incl. bills'}</i></div>
          <a class="stat" href="#/accounts"><small>In your accounts</small><b class="num">${fmtR(o.accounts.filter(a => !a.closed).reduce((s, a) => s + a.balance, 0))}</b><i>${plural(o.accounts.filter(a => !a.closed).length, 'account')}</i></a>
          <a class="stat" href="#/accounts"><small>${inv && inv.total ? 'Everything, with investments' : 'Savings & investments'}</small><b class="num">${inv && inv.total ? fmtR(net) : '—'}</b><i>${inv && inv.total ? fmtR(inv.total) + ' invested' : me.investments ? 'not reachable' : 'not set up'}</i></a>
        </div>
      </section>
      <div class="two">
        <section class="sec"><div class="sechead"><h2>Coming up</h2><a href="#/bills">All bills</a></div>
          ${o.upcoming.length ? `<div class="list" id="upList">${o.upcoming.map(billRow).join('')}</div>` : `<div class="empty">Nothing due in the next few weeks.<br><small>Letters Athena reads with a due date, and your regular payments, show here.</small></div>`}</section>
        <section class="sec"><div class="sechead"><h2>Latest payments</h2><a href="#/payments">All payments</a></div>
          ${o.recent.length ? `<div class="list" id="recent">${o.recent.map(t => txRow(t, { showDate: true })).join('')}</div>` : `<div class="empty">No payments yet.<br><a class="ghost" href="#/import">${icon('upload')}Add a bank statement</a></div>`}</section>
      </div>
      <section class="sec"><div class="sechead"><h2>Where it went</h2><a href="#/limits">Monthly limits</a></div>
        ${shown.length ? shown.map(([g, cs]) => `<div class="grp">${esc(g)}</div><div class="cats">${cs.map(catCard).join('')}</div>`).join('') : '<div class="empty">Nothing spent yet this month.</div>'}
        ${quiet ? `<p class="sub">${plural(quiet, 'other category', 'other categories')} with nothing spent.</p>` : ''}
      </section>`;
  },

  async cat(id){
    const c = CATS.find(x => x.id === +id);
    if (!c) return '<div class="empty">That category isn’t here any more.</div>';
    const [t, tr] = await Promise.all([api(`tx?month=${month}&cat=${c.id}`), api('trends?cat=' + c.id)]);
    const max = Math.max(1, ...tr.cat.map(x => Math.max(x.spent, x.limit)));
    return `<div class="sechead" style="padding-top:8px"><h2 style="display:flex;gap:12px;align-items:center">${cic(c)}${esc(c.name)}</h2><a href="#/">Back to the month</a></div>
      <section class="hero"><div class="big"><span class="lbl">${monthName(month)}</span><span class="amt num">${fmt(-t.sum)}</span>
        ${c.kind === 'spend' ? `<label class="field" style="max-width:260px">Monthly limit (from ${monthName(month)} on)<span class="lim" style="padding:0;border:none;display:block"><span class="money"><span aria-hidden="true">£</span><input id="cLim" inputmode="decimal" value="${esc(pounds(c.limit))}" placeholder="No limit" aria-label="Monthly limit in pounds"></span></span></label>` : ''}</div>
        <div class="card"><small class="sub">The last 12 months${c.kind === 'spend' ? ' (dashes are the limit)' : ''}</small>
          <div class="spark" role="img" aria-label="Spending in ${esc(c.name)} by month">${tr.cat.map(x => `<div class="${x.month === month ? 'now' : ''}" title="${esc(monthName(x.month, 'y'))}: ${fmt(x.spent)}${x.limit ? ' of ' + fmt(x.limit) : ''}"><span class="col"><i style="height:${Math.max(2, Math.round(Math.max(0, x.spent) / max * 100))}%"></i>${x.limit ? `<b class="lim" style="bottom:${Math.round(x.limit / max * 100)}%"></b>` : ''}</span><small>${MONTHS[+x.month.slice(5) - 1][0]}</small></div>`).join('')}</div></div></section>
      <section class="sec"><div class="sechead"><h2>Payments in ${monthName(month)}</h2><span class="sub">${plural(t.n, 'payment')}</span></div>
        ${t.tx.length ? `<div class="list" id="txList">${t.tx.map(x => txRow(x, { showDate: true })).join('')}</div>` : '<div class="empty">None this month.</div>'}</section>`;
  },

  async payments(){
    const q = query;
    const m = q.get('month') ?? month;
    const params = new URLSearchParams({ limit: 300 });
    if (m && m !== 'all') params.set('month', m);
    ['account', 'cat', 'q'].forEach(k => { if (q.get(k)) params.set(k, q.get(k)); });
    const r = await api('tx?' + params);
    let html = '', day = '';
    for (const t of r.tx) {
      if (t.date !== day) { day = t.date; html += `<div class="day"><span>${esc(dayName(t.date))}</span></div>`; }
      html += txRow(t, { pick: picking });
    }
    const opt = (v, n, cur) => `<option value="${esc(v)}" ${String(cur ?? '') === String(v) ? 'selected' : ''}>${esc(n)}</option>`;
    const months = Array.from({ length: 24 }, (_, i) => shiftMonth(thisMonth(), -i));
    return `<div class="sechead" style="padding-top:8px"><h2>Payments</h2>
        <button class="ghost sm" type="button" id="pickBtn" aria-pressed="${picking}">${icon('pick')}${picking ? 'Done picking' : 'Pick several'}</button></div>
      <div class="filters">
        <form class="search grow" role="search" id="pSearch">${icon('search')}<label class="sr" for="pq">Search payments</label><input id="pq" type="search" placeholder="Search who, notes or amount…" value="${esc(q.get('q') || '')}"></form>
        <select id="fMonth" aria-label="Month">${opt('all', 'All time', m)}${months.map(x => opt(x, monthName(x, 'y'), m)).join('')}</select>
        ${ACCTS.length > 1 ? `<select id="fAcc" aria-label="Account">${opt('', 'All accounts', q.get('account'))}${ACCTS.map(a => opt(a.id, a.name, q.get('account'))).join('')}</select>` : ''}
        <select id="fCat" aria-label="Category">${opt('', 'All categories', q.get('cat'))}${opt('none', 'Not sorted yet', q.get('cat'))}${CATS.map(c => opt(c.id, c.name, q.get('cat'))).join('')}</select>
      </div>
      <div class="sumline"><span>${plural(r.n, 'payment')}</span><span>Total ${signed(r.sum)}</span>${q.get('cat') === 'none' && r.n ? '<span>Pick a category for one and the others from the same place follow.</span>' : ''}</div>
      ${r.tx.length ? `<div class="list" id="txList">${html}</div>${r.more ? '<p class="sub">Showing the latest 300. Search or pick a month to see others.</p>' : ''}` :
        `<div class="empty">${q.get('cat') === 'none' ? '<b>All sorted.</b> Nice.' : 'No payments here.'}<br><a class="ghost" href="#/import">${icon('upload')}Add a bank statement</a></div>`}`;
  },

  async bills(){
    const r = await api('bills');
    const regular = r.bills;
    return `<div class="sechead" style="padding-top:8px"><h2>Bills</h2><button class="primary" type="button" id="addBill">${icon('plus')}Add a regular payment</button></div>
      <p class="sub">Letters with an amount and a due date come from Athena by themselves. When a payment comes in that matches, the bill is ticked off (in Athena too).</p>
      <section class="sec"><div class="sechead"><h2>Coming up</h2><span class="sub">next two months</span></div>
        ${r.upcoming.length ? `<div class="list" id="upList">${r.upcoming.map(billRow).join('')}</div>` : '<div class="empty">Nothing due.</div>'}</section>
      ${r.suggestions.length ? `<section class="sec"><div class="sechead"><h2>These look regular</h2><span class="sub">from your payments</span></div>
        <div class="list">${r.suggestions.map(s => `<div class="li">${cic(catOf(s.cat) || { icon: 'repeat' })}<span class="tx"><b>${esc(s.name)}</b><small>About ${fmt(s.amount)} a month · ${s.times} times lately</small></span>
          <span class="acts"><button class="ghost sm" type="button" data-hide="${esc(s.key)}">Not a bill</button><button class="ghost sm ok" type="button" data-sug='${esc(JSON.stringify(s))}'>${icon('plus')}Add</button></span></div>`).join('')}</div></section>` : ''}
      <section class="sec"><div class="sechead"><h2>Your regular payments</h2>${regular.length ? `<span class="sub">about ${fmt(Math.round(r.monthly))} a month</span>` : ''}</div>
        ${regular.length ? `<div class="list" id="regList">${regular.map(b => `<button type="button" class="li" data-bill="${b.id}">${cic(catOf(b.cat) || { icon: 'repeat' })}<span class="tx"><b>${esc(b.name)}</b><small>${esc(EVERY[b.every] || '')} · next ${esc(dayName(b.next))}${b.last ? ' · last paid ' + esc(dayName(b.last)) : ''}${b.letterTitle ? ' · ' + esc(b.letterTitle) : ''}</small></span><span class="amt num">${b.amount ? fmt(b.amount) : 'varies'}</span></button>`).join('')}</div>`
          : '<div class="empty">Rent, phone, subscriptions… add the ones you pay regularly and they show up before they’re due.</div>'}</section>`;
  },

  async limits(){
    const r = await api('limits/suggest');
    const groups = {};
    CATS.filter(c => c.kind === 'spend').forEach(c => (groups[c.grp] = groups[c.grp] || []).push(c));
    const total = CATS.filter(c => c.kind === 'spend').reduce((s, c) => s + (c.limit || 0), 0);
    const usualAny = Object.keys(r.usual).length;
    return `<div class="sechead" style="padding-top:8px"><h2>Monthly limits</h2><span class="sub">Total <b class="num" id="limTotal">${fmt(total)}</b> a month</span></div>
      <p class="sub">How much you want to spend on each thing in a month. Leave one empty for no limit. A change counts from ${monthName(month)} on; earlier months keep theirs.</p>
      <div class="filters">${usualAny ? `<button class="ghost" type="button" id="useUsual">${icon('chart')}Fill the empty ones with what I usually spend</button>` : ''}<button class="ghost" type="button" id="newCat">${icon('plus')}New category</button></div>
      ${Object.entries(groups).map(([g, cs]) => `<section class="sec"><div class="grp">${esc(g)}</div><div class="list">${cs.map(c => `<div class="lim ${c.hidden ? 'hid' : ''}">
        <span class="nm">${cic(c)}<b>${esc(c.name)}</b>${c.hidden ? '<span class="badge">hidden</span>' : ''}</span>
        <span class="money"><span aria-hidden="true">£</span><input inputmode="decimal" data-lim="${c.id}" value="${esc(pounds(c.limit))}" placeholder="No limit" aria-label="Monthly limit for ${esc(c.name)}, in pounds"></span>
        <span class="usual">${r.usual[c.id] ? `usually <button type="button" data-use="${c.id}" data-v="${r.usual[c.id]}">${fmt(r.usual[c.id])}</button>` : ''}</span>
        <button class="ibtn x" type="button" data-editcat="${c.id}" aria-label="Change ${esc(c.name)}">${icon('pen')}</button></div>`).join('')}</div></section>`).join('')}
      <section class="sec"><div class="grp">Money in and moving</div><div class="list">${CATS.filter(c => c.kind !== 'spend').map(c => `<div class="lim"><span class="nm">${cic(c)}<b>${esc(c.name)}</b></span><span></span><span class="usual">${c.kind === 'income' ? 'income' : 'not counted as spending'}</span><button class="ibtn x" type="button" data-editcat="${c.id}" aria-label="Change ${esc(c.name)}">${icon('pen')}</button></div>`).join('')}</div></section>`;
  },

  async accounts(){
    const [r, inv] = await Promise.all([api('accounts'), me.investments ? api('investments').catch(() => null) : null]);
    ACCTS = r.accounts;
    const open = r.accounts.filter(a => !a.closed), closed = r.accounts.filter(a => a.closed);
    const KIND = { current: 'Current account', savings: 'Savings', credit: 'Credit card', cash: 'Cash' };
    const acc = (a) => `<button type="button" class="li" data-acc="${a.id}">${cic({ icon: a.kind === 'credit' ? 'card' : a.kind === 'savings' ? 'piggy' : a.kind === 'cash' ? 'cash' : 'bank' })}<span class="tx"><b>${esc(a.name)}</b><small>${esc(KIND[a.kind] || '')}${a.shared ? '' : ' · only you'}${a.lastImport ? ' · statement added ' + esc(dayName(new Date(a.lastImport * 1000).toLocaleDateString('en-CA'))) : a.last ? ' · last payment ' + esc(dayName(a.last)) : ''}</small></span><span class="amt num ${a.balance < 0 ? 'neg' : ''}">${fmt(a.balance)}</span></button>`;
    const total = open.reduce((s, a) => s + a.balance, 0);
    return `<div class="sechead" style="padding-top:8px"><h2>Accounts &amp; savings</h2><button class="primary" type="button" id="addAcc">${icon('plus')}Add an account</button></div>
      <section class="hero"><div class="big"><span class="lbl">Everything you have</span><span class="amt num">${fmtR(total + (inv && inv.total ? inv.total : 0))}</span>
        <span class="meta">${fmt(total)} in your accounts${inv && inv.total ? ` + ${fmt(inv.total)} invested` : ''}</span></div>
        <div class="card"><p class="sub">Balances here are what the payments add up to. If one doesn’t match your bank, open it and type what the bank says: the difference is added as a correction.</p></div></section>
      <section class="sec"><div class="sechead"><h2>Your accounts</h2><span class="sub num">${fmt(total)}</span></div>
        ${open.length ? `<div class="list" id="accList">${open.map(acc).join('')}</div>` : '<div class="empty">No accounts yet. Add one, or add a bank statement and pick “a new account”.</div>'}
        ${closed.length ? `<details><summary class="sub" style="cursor:pointer">${plural(closed.length, 'closed account')}</summary><div class="list" id="accList2" style="margin-top:10px">${closed.map(acc).join('')}</div></details>` : ''}</section>
      <section class="sec inv"><div class="sechead"><h2>Savings &amp; investments</h2>${me.investments ? `<a href="${appUrl('investments')}" target="_blank" rel="noopener">Open the investments page ${icon('open')}</a>` : ''}</div>
        ${!me.investments ? '<div class="empty">Your investments aren’t connected yet. In a terminal on the PC: <b>mythstead balances</b><br>(Trading 212 by itself, plus balances you keep up to date, like a Lifetime ISA).</div>'
          : !inv || inv.error ? `<div class="empty">${esc((inv && inv.error) || 'Couldn’t reach your investments right now.')}</div>`
          : `<div class="list">${inv.accounts.map(a => `<div class="li">${cic({ icon: 'chart' })}<span class="tx"><b>${esc(a.name)}</b><small>${a.manual ? 'You keep this one up to date' : 'Updates by itself'}${a.platform ? ' · ' + esc(a.platform) : ''}</small></span><span class="amt num">${fmt(a.value)}</span>${a.manual ? `<button class="ghost sm" type="button" data-manual="${esc(a.id)}" data-name="${esc(a.name)}" data-v="${a.value}">Update</button>` : ''}</div>`).join('')}</div>
             ${inv.ytd != null ? `<p class="sub">This year so far: <b class="${inv.ytd >= 0 ? 'in' : 'neg'}">${signed(inv.ytd)}</b>${inv.ytdPct != null ? ` (${(inv.ytdPct * 100).toFixed(1)}%)` : ''}</p>` : ''}`}</section>`;
  },

  async import(){
    const w = await api('inbox');
    return `<div class="sechead" style="padding-top:8px"><h2>Add a statement</h2></div>
      ${w.files.length ? `<section class="sec"><div class="sechead"><h2>Waiting</h2><span class="sub">sent from your Drive</span></div><div class="list">${w.files.map(f => `<div class="li">${cic({ icon: 'letter' })}<span class="tx"><b>${esc(f.name)}</b><small>added ${esc(dayName(new Date(f.added * 1000).toLocaleDateString('en-CA')))}</small></span><span class="acts"><button class="ghost sm" type="button" data-skipfile="${esc(f.name)}">Not this one</button><button class="ghost sm ok" type="button" data-look="${esc(f.name)}">Look through</button></span></div>`).join('')}</div></section>` : ''}
      <div class="drop" id="drop">${icon('upload')}<div><b>Drop a statement here</b>, or <button type="button" class="ghost sm" id="choose">choose a file</button></div>
        <div class="banks">CSV, OFX or QIF from your bank’s app or website: Monzo, Starling, Barclays, HSBC, Lloyds, Halifax, Nationwide, NatWest, Santander, Revolut, Chase, Amex and others.<br>
        Usually under <b>Statements</b> → <b>Download</b> or <b>Export</b> → <b>CSV</b>. Payments already here are skipped, so overlapping dates are fine.</div></div>
      ${me.athena || me.links ? `<div class="note">${icon('folder')}<span>On your phone? Save the file to your Drive (Hermes), then choose <b>Add to Chrysos</b> on it. It waits here for you.</span></div>` : ''}
      <div id="prev"></div>`;
  },

  async settings(){
    const fa = me.fromActual;
    return `<div class="sechead" style="padding-top:8px"><h2>Settings</h2></div>
      <div class="set"><h2>You</h2><p>Signed in as <b>${esc(me.user)}</b>${me.admin ? ' (admin)' : ''}. Chrysos uses the same account as Olympus and Apollo.</p>
        <div class="filters"><button class="ghost" type="button" id="logout">${icon('logout')}Sign out</button></div></div>
      <div class="set"><h2>Your payments as a spreadsheet</h2><p>Every payment you can see, with categories, in a file Excel, Numbers or Google Sheets opens.</p>
        <div class="filters"><a class="ghost" href="/api/export">${icon('dl')}Download (CSV)</a></div></div>
      <div class="set"><h2>From Actual Budget</h2>
        ${fa ? `<p>Brought across “${esc(fa.name)}”: ${plural(fa.tx, 'payment')} from ${plural(fa.accounts, 'account')}, ${esc(new Date(fa.at * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }))}.</p>`
          : me.actual ? `<p>Your Actual budget is on this PC, ready to bring across: accounts, payments, categories and limits.</p><div class="filters"><button class="primary" type="button" id="actualGo" ${me.admin ? '' : 'disabled'}>${icon('upload')}Bring it across</button></div>`
          : `<p>Used Actual before? In Actual: Settings → Export data. Then add that .zip here.</p>`}
        ${!fa ? `<div class="filters"><button class="ghost" type="button" id="actualFile" ${me.admin ? '' : 'disabled'}>${icon('upload')}Add an export from Actual</button></div>` : ''}
        ${!me.admin ? '<p><small>Only an admin can do this.</small></p>' : ''}</div>
      <div class="set"><h2>Together with</h2><p><b>Athena</b> reads your letters: bills with a due date appear under Bills and are ticked off when the payment comes in. Receipts can be linked to payments.<br><b>Hermes</b>, your Drive: a bank statement saved there can be sent here with <b>Add to Chrysos</b>.<br><b>Olympus</b> shows this month on its home page.</p></div>`;
  },

  async more(){
    return `<div class="sechead" style="padding-top:8px"><h2>More</h2></div><div class="list">
      ${[['#/limits', 'target', 'Monthly limits'], ['#/accounts', 'bank', 'Accounts & savings'], ['#/import', 'upload', 'Add a statement'], ['#/settings', 'gear', 'Settings']].map(([h, i, n]) => `<a class="li" href="${h}">${cic({ icon: i })}<span class="tx"><b>${esc(n)}</b></span>${icon('next')}</a>`).join('')}
      ${me.athena ? `<a class="li" href="${appUrl('athena')}" target="_blank" rel="noopener">${cic({ icon: 'letter' })}<span class="tx"><b>Letters &amp; bills</b><small>Athena</small></span>${icon('open')}</a>` : ''}
      <a class="li" href="${appUrl('hermes')}" target="_blank" rel="noopener">${cic({ icon: 'folder' })}<span class="tx"><b>Your Drive</b><small>Hermes</small></span>${icon('open')}</a>
      <a class="li" href="${appUrl('olympus')}" target="_blank" rel="noopener">${cic({ icon: 'olympus' })}<span class="tx"><b>Olympus</b></span>${icon('open')}</a></div>`;
  },
};

function billRow(u){
  const c = catOf(u.cat);
  return `<div class="li" data-up="${u.type}:${u.id}">${cic(u.type === 'letter' ? { icon: 'letter' } : c || { icon: 'repeat' })}
    <span class="tx"><b>${esc(u.name)}</b><small><span class="badge ${u.late ? 'late' : ''}">${esc(dueIn(u.due))}</span>${u.type === 'letter' ? `<a href="${letterUrl(u.letter)}" target="_blank" rel="noopener" style="text-decoration:underline dotted">${esc(u.title || 'letter')}</a>` : esc(EVERY[u.every] || '')}${u.letter && u.type === 'bill' ? `<a href="${letterUrl(u.letter)}" target="_blank" rel="noopener" aria-label="Open the letter">${icon('letter')}</a>` : ''}</small></span>
    <span class="amt num">${u.amount ? fmt(u.amount) : ''}</span>
    <span class="acts">${u.type === 'letter' ? `<button class="ghost sm hide-m" type="button" data-regular="${u.id}" title="It comes every month: add it as a regular payment">${icon('repeat')}</button>` : ''}<button class="ghost sm" type="button" data-paid="${u.type}:${u.id}" aria-label="Mark ${esc(u.name)} paid">${icon('check')}<span class="lbl">Paid</span></button></span></div>`;
}

/* bills: paid, make regular, add, edit */
async function billAction(e){
  const paid = e.target.closest('[data-paid]');
  if (paid) {
    const [type, id] = paid.dataset.paid.split(':');
    const row = paid.closest('[data-up]');
    const u = (OV && OV.upcoming || []).find(x => `${x.type}:${x.id}` === paid.dataset.paid) || lastBills.find(x => `${x.type}:${x.id}` === paid.dataset.paid);
    openSheet('Mark it paid', `<p>Has <b>${esc(u ? u.name : 'this')}</b> been paid?</p>
      <div class="list"><button type="button" class="li" id="pdAdd">${cic({ icon: 'plus' })}<span class="tx"><b>Yes, and add the payment</b><small>If it won’t be on a bank statement here (cash, another card)</small></span></button>
      <button type="button" class="li" id="pdOnly">${cic({ icon: 'check' })}<span class="tx"><b>Yes, just tick it off</b><small>The payment is (or will be) on a statement</small></span></button></div>`, (b) => {
      $('#pdOnly', b).onclick = async () => {
        try { await api(type === 'bill' ? 'bills/' + id : `letters/${id}/paid`, { method: type === 'bill' ? 'PATCH' : 'POST', body: type === 'bill' ? { paid: true } : {} }); closeSheet(); toast('Ticked off' + (type === 'letter' || (u && u.letter) ? ', in Athena too' : '')); refresh(); }
        catch (err) { toast(err.message); }
      };
      $('#pdAdd', b).onclick = () => {
        closeSheet();
        quickAdd({ title: 'Paid: ' + (u ? u.name : ''), amount: u ? -u.amount : 0, payee: u ? u.name : '', cat: u && u.cat, letter: u && u.letter, letterTitle: u && u.title });
        if (type === 'bill') api('bills/' + id, { method: 'PATCH', body: { paid: true } }).catch(() => {});
      };
    });
    return true;
  }
  const reg = e.target.closest('[data-regular]');
  if (reg) {
    const u = [...(OV && OV.upcoming || []), ...lastBills].find(x => x.type === 'letter' && x.id === +reg.dataset.regular);
    if (u) editBill({ name: u.name, amount: u.amount, next: u.due, every: 'month', letter: u.letter, letterTitle: u.title });
    return true;
  }
  return false;
}
let lastBills = [];
function editBill(b = {}){
  openSheet(b.id ? b.name : 'A regular payment', `<form id="bForm" style="display:flex;flex-direction:column;gap:14px">
    <div class="row2"><label class="field">Who to<input id="bName" value="${esc(b.name || '')}" required autofocus placeholder="e.g. Rent, Netflix"></label>
      <label class="field">How much (£)<input id="bAmt" inputmode="decimal" value="${esc(pounds(b.amount))}" placeholder="Leave empty if it varies"></label></div>
    <div class="row2"><label class="field">How often<select id="bEvery">${Object.entries(EVERY).map(([k, n]) => `<option value="${k}" ${k === (b.every || 'month') ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
      <label class="field">Next one due<input id="bNext" type="date" value="${esc(b.next || today())}" required></label></div>
    <label class="field">Category<select id="bCat"><option value="">—</option>${CATS.filter(c => c.kind === 'spend').map(c => `<option value="${c.id}" ${c.id === b.cat ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select></label>
    <label class="field">How it shows on your statement (optional)<input id="bMatch" value="${esc(b.match || '')}" placeholder="e.g. VIRGIN MEDIA"></label>
    ${b.letter ? `<p>${icon('letter')} From the letter “${esc(b.letterTitle || '')}”</p>` : ''}
    <div class="sfoot">${b.id ? `<button type="button" class="ghost rm" id="bDel">${icon('trash')}Stop tracking</button>` : ''}<span class="grow"></span><button type="button" class="ghost" id="bCancel">Cancel</button><button class="primary" type="submit">${icon('check')}Save</button></div></form>`, (s) => {
    $('#bCancel', s).onclick = closeSheet;
    const del = $('#bDel', s); if (del) del.onclick = async () => { await api('bills/' + b.id, { method: 'DELETE' }); closeSheet(); toast('No longer tracked'); refresh(); };
    $('#bForm', s).onsubmit = async (e) => {
      e.preventDefault();
      const body = { name: $('#bName').value.trim(), amount: toPence($('#bAmt').value) || 0, every: $('#bEvery').value, next: $('#bNext').value, cat: $('#bCat').value ? +$('#bCat').value : null, match: $('#bMatch').value.trim() || $('#bName').value.trim(), letter: b.letter || null, key: b.key };
      try { await api(b.id ? 'bills/' + b.id : 'bills', { method: b.id ? 'PATCH' : 'POST', body }); closeSheet(); toast('Saved'); refresh(); }
      catch (err) { toast(err.message); }
    };
  });
}

function welcome(){
  return `<section class="hero"><div class="big"><span class="lbl">Welcome to Chrysos</span><span class="amt" style="font-size:28px">Let’s see where your money goes</span>
      <span class="meta">Three steps, a few minutes. Nothing leaves this PC.</span></div>
    <div class="card" style="display:flex;flex-direction:column;gap:10px">
      ${me.actual ? `<a class="note gold" href="#/settings">${icon('upload')}<span><b>Your Actual budget is here.</b> Bring it across in one go: accounts, payments, categories and limits.</span>${icon('next')}</a>` : ''}
      <a class="note" href="#/import">${icon('upload')}<span><b>1. Add a bank statement</b> (CSV from your banking app). Payments are sorted into categories for you.</span>${icon('next')}</a>
      <a class="note" href="#/limits">${icon('target')}<span><b>2. Set a few monthly limits</b>: groceries, eating out, fun. Only what you want to watch.</span>${icon('next')}</a>
      <a class="note" href="#/bills">${icon('calendar')}<span><b>3. Your bills</b> come from Athena’s letters by themselves. Add rent and subscriptions too.</span>${icon('next')}</a>
    </div></section>`;
}

/* ================= the statement import ================= */
let PV = null, PVcats = {}, PVskip = new Set();
async function previewFile(raw, name, { account, mapping, inbox } = {}){
  const box = $('#prev'); if (box) box.innerHTML = '<p class="loading">Reading it…</p>';
  try {
    const qs = new URLSearchParams({ name }); if (account) qs.set('account', account); if (mapping) qs.set('mapping', JSON.stringify(mapping));
    PV = inbox ? await api('inbox/preview?' + qs, { method: 'POST' }) : await api('import/preview?' + qs, { method: 'POST', raw });
    PV.raw = raw; PV.inbox = inbox; PVcats = {}; PVskip = new Set();
    PV.rows.forEach((r, i) => { if (r.state === 'have') PVskip.add(i); });
    paintPreview();
  } catch (err) { if (box) box.innerHTML = `<div class="empty">${esc(err.message)}</div>`; }
}
function paintPreview(){
  const box = $('#prev'); if (!box || !PV) return;
  if (PV.problem) {
    const cols = (PV.header || []).map((h, i) => `<option value="${i}">${esc(h || 'Column ' + (i + 1))}${PV.sample && PV.sample[0] && PV.sample[0][i] ? ' (e.g. ' + esc(String(PV.sample[0][i]).slice(0, 18)) + ')' : ''}</option>`).join('');
    box.innerHTML = `<section class="sec"><div class="note gold">${icon('info')}<span>${esc(PV.problem)}</span></div><div class="card" style="display:flex;flex-direction:column;gap:12px">
      <div class="row3"><label class="field">Date<select id="mDate">${cols}</select></label><label class="field">Who / description<select id="mPayee">${cols}</select></label><label class="field">Amount (one column)<select id="mAmt"><option value="">— two columns —</option>${cols}</select></label></div>
      <div class="row2"><label class="field">Money out (if separate)<select id="mOut"><option value="">—</option>${cols}</select></label><label class="field">Money in (if separate)<select id="mIn"><option value="">—</option>${cols}</select></label></div>
      <div class="sfoot"><button class="primary" type="button" id="mGo">Try again</button></div></div></section>`;
    $('#mGo').onclick = () => {
      const m = { date: +$('#mDate').value, payee: +$('#mPayee').value };
      if ($('#mAmt').value !== '') m.amount = +$('#mAmt').value; if ($('#mOut').value !== '') m.out = +$('#mOut').value; if ($('#mIn').value !== '') m.in = +$('#mIn').value;
      previewFile(PV.raw, PV.name, { mapping: m, inbox: PV.inbox });
    };
    return;
  }
  const n = PV.rows.length - PVskip.size;
  const accOpts = ACCTS.filter(a => !a.closed).map(a => `<option value="${a.id}" ${a.id === PV.account ? 'selected' : ''}>${esc(a.name)}</option>`).join('');
  box.innerHTML = `<section class="sec prev"><div class="sechead"><h2>${esc(PV.name)}</h2><span class="sub">${plural(PV.count, 'payment')}${PV.from ? `, ${esc(dayName(PV.from))} to ${esc(dayName(PV.to))}` : ''}</span></div>
    ${PV.flipped ? `<div class="note">${icon('info')}<span>A card statement: its spending is shown as money out.</span></div>` : ''}
    <div class="card" style="display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end">
      <label class="field" style="flex:1 1 220px">Which account is this?<select id="pvAcc">${accOpts}<option value="new" ${!PV.account ? 'selected' : ''}>A new account…</option></select></label>
      <label class="field ${PV.account ? 'hidden' : ''}" id="pvNewWrap" style="flex:1 1 220px">Its name<input id="pvNew" placeholder="e.g. Monzo, Barclays card"></label>
      <button class="primary" type="button" id="pvGo" ${n ? '' : 'disabled'}>${icon('check')}Add ${plural(n, 'payment')}</button></div>
    <p class="sub">${PV.new} new${PV.have ? `, ${PV.have} already here (skipped)` : ''}. Check the categories: tap one to change it, and Chrysos learns it for next time.</p>
    <div class="list" id="pvList">${PV.rows.map((r, i) => { const c = catOf(PVcats[i] !== undefined ? PVcats[i] : r.cat); const skip = PVskip.has(i);
      return `<div class="li ${skip ? 'skip' : ''}"><button type="button" class="tick" data-skip="${i}" style="${skip ? '' : 'background:var(--accent);border-color:var(--accent);color:var(--accent-ink)'}" aria-pressed="${!skip}" aria-label="${skip ? 'Add' : 'Skip'} ${esc(r.payee)}">${icon('check')}</button>
        <span class="tx"><b>${esc(r.payee)}</b><small>${esc(dayName(r.date))}${r.state === 'have' ? ' · already here' : r.state === 'added' ? ' · matches one already here (added by hand): this fills in the bank’s details' : ''}${r.note ? ' · ' + esc(r.note) : ''}</small></span>
        <button type="button" class="catbtn ${c ? '' : 'none'}" data-pvcat="${i}">${icon(c ? c.icon : 'tag')}<span>${esc(c ? c.name : 'Sort')}</span></button>
        <span class="amt num ${r.amount > 0 ? 'in' : ''}">${signed(r.amount)}</span></div>`; }).join('')}</div></section>`;
  $('#pvAcc').onchange = (e) => { $('#pvNewWrap').classList.toggle('hidden', e.target.value !== 'new'); if (e.target.value !== 'new') previewFile(PV.raw, PV.name, { account: e.target.value, inbox: PV.inbox }); };
  $('#pvList').onclick = async (e) => {
    const s = e.target.closest('[data-skip]'); if (s) { const i = +s.dataset.skip; PVskip.has(i) ? PVskip.delete(i) : PVskip.add(i); paintPreview(); return; }
    const cb = e.target.closest('[data-pvcat]'); if (!cb) return;
    const i = +cb.dataset.pvcat; const r = PV.rows[i];
    const n2 = await pickCategory({ current: PVcats[i] !== undefined ? PVcats[i] : r.cat, title: `Category for ${r.payee}` });
    if (n2 === undefined) return;
    // the same place elsewhere in this statement follows
    PV.rows.forEach((x, j) => { if (j === i || (x.payee === r.payee && PVcats[j] === undefined)) PVcats[j] = n2; });
    paintPreview();
  };
  $('#pvGo').onclick = async () => {
    const b = $('#pvGo'); b.disabled = true;
    try {
      let acc = $('#pvAcc').value;
      if (acc === 'new') {
        const name = $('#pvNew').value.trim(); if (!name) { toast('Give the account a name.'); $('#pvNew').focus(); b.disabled = false; return; }
        acc = (await api('accounts', { method: 'POST', body: { name, kind: /card|amex|credit/i.test(name) ? 'credit' : /sav|isa|pot/i.test(name) ? 'savings' : 'current' } })).id;
        await loadAccts();
      }
      const r = await api('import', { method: 'POST', body: { token: PV.token, account: +acc, skip: [...PVskip], cats: PVcats } });
      const bits = [r.added ? `${plural(r.added, 'payment')} added` : 'Nothing new', r.filled ? `${r.filled} you’d added by hand filled in` : '', r.bills + r.letters ? `${plural(r.bills + r.letters, 'bill')} ticked off` : '', r.transfers ? `${plural(r.transfers, 'transfer')} between your accounts spotted` : ''].filter(Boolean);
      toast(bits.join(' · ')); PV = null; await loadAccts();
      const ov = await api('overview?month=' + month); badges(ov);
      location.hash = ov.unsorted.n ? `#/payments?cat=none&month=all` : '#/';
    } catch (err) { toast(err.message); b.disabled = false; }
  };
}
function readFile(f){
  if (!f) return;
  if (f.size > 20e6) { toast('That file is over 20 MB.'); return; }
  const go = () => f.arrayBuffer().then(buf => previewFile(buf, f.name));
  if (route !== 'import') { location.hash = '#/import'; setTimeout(go, 250); } else go();
}
$('#pickFile').onchange = (e) => { readFile(e.target.files[0]); e.target.value = ''; };
$('#pickActual').onchange = async (e) => {
  const f = e.target.files[0]; e.target.value = ''; if (!f) return;
  toast('Bringing it across…');
  try { const r = await api('actual', { method: 'POST', raw: await f.arrayBuffer() }); toast(`Brought across ${plural(r.transactions, 'payment')} from ${plural(r.accounts, 'account')}`); await boot(true); }
  catch (err) { toast(err.message); }
};
// drop a statement anywhere
let dragN = 0;
addEventListener('dragenter', (e) => { if (!me || ![...(e.dataTransfer.types || [])].includes('Files')) return; dragN++; $('#dropCover').classList.add('on'); });
addEventListener('dragleave', () => { if (--dragN <= 0) { dragN = 0; $('#dropCover').classList.remove('on'); } });
addEventListener('dragover', (e) => { if ([...(e.dataTransfer.types || [])].includes('Files')) e.preventDefault(); });
addEventListener('drop', (e) => { if (!e.dataTransfer.files.length) return; e.preventDefault(); dragN = 0; $('#dropCover').classList.remove('on'); readFile(e.dataTransfer.files[0]); });

/* ================= picking several payments ================= */
const SEL = new Set(); let picking = false;
function selbar(){
  const on = SEL.size > 0;
  $('#selbar').classList.toggle('on', on); document.body.classList.toggle('barup', on);
  $('#selN').textContent = plural(SEL.size, 'payment') + ' picked';
}
$('#selX').onclick = () => { SEL.clear(); picking = false; selbar(); refresh(); };
$('#selCat').onclick = async () => {
  const n = await pickCategory({ title: `Category for ${plural(SEL.size, 'payment')}` }); if (n === undefined) return;
  const r = await api('bulk', { method: 'POST', body: { ids: [...SEL], cat: n } });
  toast(`${plural(r.n, 'payment')} → ${n ? catOf(n).name : 'unsorted'}`, async () => { await api('bulk', { method: 'POST', body: { ids: r.before.map(x => x.id), undo: r.before } }); refresh(); });
  SEL.clear(); picking = false; selbar(); refresh();
};
$('#selDel').onclick = async () => {
  const r = await api('bulk', { method: 'POST', body: { ids: [...SEL], delete: true } });
  toast(`${plural(r.n, 'payment')} removed`, async () => { await api('bulk', { method: 'POST', body: { ids: r.before.map(x => x.id), undo: r.before } }); refresh(); });
  SEL.clear(); picking = false; selbar(); refresh();
};

/* ================= drawing a page ================= */
function badges(o){
  const s = (el, n) => { el.textContent = n || ''; el.classList.toggle('hidden', !n); };
  s($('#nUnsorted'), o.unsorted.n); s($('#nWaiting'), o.waiting);
  const late = o.upcoming.filter(u => u.late).length; s($('#nLate'), late); $('#nLate').title = late ? `${late} late` : '';
}
let drawing = 0;
async function render(){
  const raw = location.hash.replace(/^#\/?/, '');
  const [path, qs] = raw.split('?');
  const parts = path.split('/').filter(Boolean);
  const prevRoute = route;
  route = parts[0] || 'home'; arg = parts[1] || null; query = new URLSearchParams(qs || '');
  if (!routes[route]) { route = 'home'; }
  if (route !== 'payments' && prevRoute === 'payments') { SEL.clear(); picking = false; selbar(); }
  $$('[data-route]').forEach(a => a.classList.toggle('on', a.dataset.route === route || (route === 'cat' && a.dataset.route === 'home')));
  $('#monthNav').style.visibility = ['home', 'cat', 'payments', 'limits'].includes(route) ? 'visible' : 'hidden';
  $('#mName').textContent = monthName(month, 'y');
  $('#mNext').disabled = month >= thisMonth();
  const my = ++drawing;
  if (!view().innerHTML) view().innerHTML = '<p class="loading">Loading…</p>';
  try {
    const html = await routes[route](arg);
    if (my !== drawing) return;
    view().innerHTML = html; paintIcons(view());
    after();
    if (route !== 'home') api('overview?month=' + thisMonth()).then(badges).catch(() => {});
    if (query.get('add') === '1') { history.replaceState(null, '', '#/'); quickAdd(); }
  } catch (err) { if (my === drawing) view().innerHTML = `<div class="empty">${esc(err.message)}</div>`; }
}
const refresh = () => render();
addEventListener('hashchange', () => { render(); $('#scroller').scrollTop = 0; });
$('#mPrev').onclick = () => { month = shiftMonth(month, -1); if (route === 'payments' && query.get('month')) { query.set('month', month); location.hash = '#/payments?' + query; } else render(); loadCats(); };
$('#mNext').onclick = () => { if (month >= thisMonth()) return; month = shiftMonth(month, 1); if (route === 'payments' && query.get('month')) { query.set('month', month); location.hash = '#/payments?' + query; } else render(); loadCats(); };

function after(){
  const v = view();
  ['#txList', '#recent'].forEach(s => { const l = $(s, v); if (l) wireTx(l); });
  if (route === 'payments') {
    const go = (k, val) => { if (val) query.set(k, val); else query.delete(k); location.hash = '#/payments?' + query; };
    $('#fMonth').onchange = (e) => go('month', e.target.value);
    const fa = $('#fAcc'); if (fa) fa.onchange = (e) => go('account', e.target.value);
    $('#fCat').onchange = (e) => go('cat', e.target.value);
    let t; $('#pq').oninput = (e) => { clearTimeout(t); t = setTimeout(() => go('q', e.target.value.trim()), 350); };
    $('#pSearch').onsubmit = (e) => e.preventDefault();
    if (query.get('q')) { const i = $('#pq'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }
    $('#pickBtn').onclick = () => { picking = !picking; if (!picking) SEL.clear(); selbar(); render(); };
  }
  if (route === 'cat') {
    const l = $('#cLim'); if (l) l.onchange = async () => { await api('categories/' + arg, { method: 'PATCH', body: { limit: toPence(l.value) || 0, month } }); await loadCats(); toast(toPence(l.value) ? `Limit set: ${fmt(toPence(l.value))} a month` : 'No limit'); };
  }
  if (route === 'bills') {
    lastBills = [];
    api('bills').then(r => { lastBills = r.upcoming; }).catch(() => {});
    $('#addBill').onclick = () => editBill();
    v.querySelectorAll('[data-sug]').forEach(b => b.onclick = () => { const s = JSON.parse(b.dataset.sug); editBill({ ...s, key: s.key }); });
    v.querySelectorAll('[data-hide]').forEach(b => b.onclick = async () => { await api('suggestions/hide', { method: 'POST', body: { key: b.dataset.hide } }); refresh(); });
    const rl = $('#regList'); if (rl) rl.onclick = async (e) => { const x = e.target.closest('[data-bill]'); if (!x) return; const r = await api('bills'); editBill(r.bills.find(b => b.id === +x.dataset.bill)); };
  }
  if (route === 'limits') {
    const save = async (inp) => {
      const id = +inp.dataset.lim, val = toPence(inp.value) || 0;
      try { await api('categories/' + id, { method: 'PATCH', body: { limit: val, month } }); const c = catOf(id); if (c) c.limit = val; $('#limTotal').textContent = fmt(CATS.filter(c => c.kind === 'spend').reduce((s, c) => s + (c.limit || 0), 0)); inp.value = pounds(val); say('Saved'); }
      catch (err) { toast(err.message); }
    };
    v.querySelectorAll('[data-lim]').forEach(i => { i.onchange = () => save(i); i.onkeydown = (e) => { if (e.key === 'Enter') i.blur(); }; });
    v.querySelectorAll('[data-use]').forEach(b => b.onclick = () => { const i = v.querySelector(`[data-lim="${b.dataset.use}"]`); i.value = pounds(+b.dataset.v); save(i); });
    const uu = $('#useUsual'); if (uu) uu.onclick = () => { v.querySelectorAll('[data-use]').forEach(b => { const i = v.querySelector(`[data-lim="${b.dataset.use}"]`); if (!i.value) { i.value = pounds(+b.dataset.v); save(i); } }); toast('Filled in from the last three months'); };
    $('#newCat').onclick = () => editCat();
    v.querySelectorAll('[data-editcat]').forEach(b => b.onclick = () => editCat(catOf(+b.dataset.editcat)));
  }
  if (route === 'accounts') {
    $('#addAcc').onclick = () => editAcc();
    v.querySelectorAll('[data-acc]').forEach(b => b.onclick = () => editAcc(accOf(+b.dataset.acc)));
    v.querySelectorAll('[data-manual]').forEach(b => b.onclick = () => openSheet('Update ' + b.dataset.name, `<form id="mf" style="display:flex;flex-direction:column;gap:14px"><label class="field">What it’s worth today (£)<input id="mv" inputmode="decimal" value="${esc(pounds(+b.dataset.v))}" autofocus></label><div class="sfoot"><button class="primary" type="submit">${icon('check')}Save</button></div></form>`, (s) => {
      $('#mf', s).onsubmit = async (e) => { e.preventDefault(); try { await api('investments/balance', { method: 'POST', body: { id: b.dataset.manual, balance: (toPence($('#mv').value) || 0) / 100 } }); closeSheet(); toast('Updated'); refresh(); } catch (err) { toast(err.message); } };
    }));
  }
  if (route === 'import') {
    const d = $('#drop');
    $('#choose').onclick = () => $('#pickFile').click();
    d.ondragover = (e) => { e.preventDefault(); d.classList.add('over'); };
    d.ondragleave = () => d.classList.remove('over');
    v.querySelectorAll('[data-look]').forEach(b => b.onclick = () => previewFile(null, b.dataset.look, { inbox: true }));
    v.querySelectorAll('[data-skipfile]').forEach(b => b.onclick = async () => { await api('inbox?name=' + encodeURIComponent(b.dataset.skipfile), { method: 'DELETE' }); toast('Put aside'); refresh(); });
    if (query.get('look')) previewFile(null, query.get('look'), { inbox: true });
    else if (PV) paintPreview();
  }
  if (route === 'settings') {
    $('#logout').onclick = async () => { await api('logout', { method: 'POST' }).catch(() => {}); showLogin(); };
    const ag = $('#actualGo'); if (ag) ag.onclick = async () => {
      ag.disabled = true; ag.textContent = 'Bringing it across…';
      try { const r = await api('actual/server', { method: 'POST' }); toast(`Brought across ${plural(r.transactions, 'payment')} from ${plural(r.accounts, 'account')}`); await boot(true); location.hash = '#/'; }
      catch (err) { toast(err.message); ag.disabled = false; }
    };
    const af = $('#actualFile'); if (af) af.onclick = () => $('#pickActual').click();
  }
}

function editCat(c){
  const kinds = { spend: 'Spending', income: 'Money in', transfer: 'Moving money (not counted)' };
  const groups = [...new Set(CATS.map(x => x.grp))];
  let ic = c ? c.icon : 'dots';
  openSheet(c ? c.name : 'New category', `<form id="cf" style="display:flex;flex-direction:column;gap:14px">
    <div class="row2"><label class="field">Name<input id="cName" value="${esc(c ? c.name : '')}" required autofocus></label>
      <label class="field">Group<input id="cGrp" list="grps" value="${esc(c ? c.grp : 'Everyday')}"><datalist id="grps">${groups.map(g => `<option value="${esc(g)}">`).join('')}</datalist></label></div>
    ${c ? '' : `<label class="field">Kind<select id="cKind">${Object.entries(kinds).map(([k, n]) => `<option value="${k}">${n}</option>`).join('')}</select></label>`}
    <div class="field">Picture<div class="chips" id="cIc">${ICON_CHOICES.map(n => `<button type="button" class="chip" data-ic="${n}" aria-pressed="${n === ic}" aria-label="${n}">${icon(n)}</button>`).join('')}</div></div>
    ${c ? `<label style="display:flex;gap:10px;align-items:center"><input type="checkbox" id="cHide" ${c.hidden ? 'checked' : ''}> Hide it when picking (keeps its payments)</label>` : ''}
    <div class="sfoot">${c ? `<button type="button" class="ghost rm" id="cDel">${icon('trash')}Remove</button>` : ''}<span class="grow"></span><button type="button" class="ghost" id="cCancel">Cancel</button><button class="primary" type="submit">${icon('check')}Save</button></div></form>`, (s) => {
    $('#cIc', s).onclick = (e) => { const b = e.target.closest('[data-ic]'); if (!b) return; ic = b.dataset.ic; $$('#cIc .chip', s).forEach(x => x.setAttribute('aria-pressed', x === b)); };
    $('#cCancel', s).onclick = closeSheet;
    const del = $('#cDel', s); if (del) del.onclick = async () => {
      const others = CATS.filter(x => x.id !== c.id && x.kind === c.kind);
      openSheet('Remove ' + c.name, `<p>Its payments move to:</p><select id="mvTo"><option value="">Not sorted</option>${others.map(x => `<option value="${x.id}">${esc(x.name)}</option>`).join('')}</select>
        <div class="sfoot"><button class="ghost rm sure" type="button" id="cGone">${icon('trash')}Remove it</button></div>`, (s2) => {
        $('#cGone', s2).onclick = async () => { const r = await api(`categories/${c.id}?to=${$('#mvTo').value}`, { method: 'DELETE' }); await loadCats(); closeSheet(); toast(`Removed${r.moved ? `, ${plural(r.moved, 'payment')} moved` : ''}`); refresh(); };
      });
    };
    $('#cf', s).onsubmit = async (e) => {
      e.preventDefault();
      const body = { name: $('#cName').value.trim(), grp: $('#cGrp').value.trim() || 'Everyday', icon: ic };
      try {
        if (c) await api('categories/' + c.id, { method: 'PATCH', body: { ...body, hidden: $('#cHide').checked } });
        else await api('categories', { method: 'POST', body: { ...body, kind: $('#cKind').value } });
        await loadCats(); closeSheet(); toast('Saved'); refresh();
      } catch (err) { toast(err.message); }
    };
  });
}

function editAcc(a){
  const KIND = { current: 'Current account', savings: 'Savings', credit: 'Credit card', cash: 'Cash' };
  openSheet(a ? a.name : 'Add an account', `<form id="af" style="display:flex;flex-direction:column;gap:14px">
    <div class="row2"><label class="field">Name<input id="aName" value="${esc(a ? a.name : '')}" required autofocus placeholder="e.g. Monzo"></label>
      <label class="field">Kind<select id="aKind">${Object.entries(KIND).map(([k, n]) => `<option value="${k}" ${a && a.kind === k ? 'selected' : ''}>${n}</option>`).join('')}</select></label></div>
    <label class="field">${a ? 'What the bank says the balance is today (£)' : 'Balance today (£)'}<input id="aBal" inputmode="decimal" value="${a ? esc((a.balance / 100).toFixed(2)) : ''}" placeholder="0.00"></label>
    <label style="display:flex;gap:10px;align-items:center"><input type="checkbox" id="aPriv" ${a && !a.shared ? 'checked' : ''}> Only me (others signed in to Chrysos won’t see it)</label>
    ${a ? `<label style="display:flex;gap:10px;align-items:center"><input type="checkbox" id="aClosed" ${a.closed ? 'checked' : ''}> Closed (keeps its payments, hides it)</label>` : ''}
    <div class="sfoot">${a ? `<button type="button" class="ghost rm" id="aDel">${icon('trash')}Remove</button>` : ''}<span class="grow"></span><button type="button" class="ghost" id="aCancel">Cancel</button><button class="primary" type="submit">${icon('check')}Save</button></div></form>`, (s) => {
    $('#aCancel', s).onclick = closeSheet;
    const del = $('#aDel', s); if (del) del.onclick = async () => {
      try { await api('accounts/' + a.id, { method: 'DELETE' }); }
      catch (err) {
        if (err.status !== 409) { toast(err.message); return; }
        if (!del.classList.contains('sure')) { del.classList.add('sure'); del.innerHTML = `${icon('trash')}Remove it and its ${plural(err.data.n, 'payment')}`; toast(err.message); return; }
        await api(`accounts/${a.id}?sure=1`, { method: 'DELETE' });
      }
      await loadAccts(); closeSheet(); toast('Account removed'); refresh();
    };
    $('#af', s).onsubmit = async (e) => {
      e.preventDefault();
      const bal = toPence($('#aBal').value);
      const body = { name: $('#aName').value.trim(), kind: $('#aKind').value, private: $('#aPriv').checked };
      try {
        if (a) { if (bal !== null && bal !== a.balance) body.balance = bal; body.closed = $('#aClosed').checked; await api('accounts/' + a.id, { method: 'PATCH', body }); }
        else await api('accounts', { method: 'POST', body: { ...body, balance: bal || 0 } });
        await loadAccts(); closeSheet(); toast(a && body.balance !== undefined ? 'Saved, with a correction for the difference' : 'Saved'); refresh();
      } catch (err) { toast(err.message); }
    };
  });
}

/* ================= signing in ================= */
function showLogin(){ $('#app').classList.add('hidden'); $('#login').classList.remove('hidden'); setTimeout(() => $('#lu').focus(), 50); }
$('#loginForm').onsubmit = async (e) => {
  e.preventDefault(); $('#lerr').textContent = ''; $('#lbtn').disabled = true;
  try { await api('login', { method: 'POST', body: { username: $('#lu').value.trim(), password: $('#lp').value } }); $('#lp').value = ''; await boot(); }
  catch (err) { $('#lerr').textContent = err.message; }
  $('#lbtn').disabled = false;
};
async function boot(again){
  try { me = await api('me'); } catch { return; }
  await Promise.all([loadCats(), loadAccts()]);
  $('#login').classList.add('hidden'); $('#app').classList.remove('hidden');
  $('#meName').textContent = me.user; $('#meAv').textContent = (me.user || '?')[0];
  const ath = $('#lnAthena'); ath.classList.toggle('hidden', !me.athena); ath.href = appUrl('athena');
  const her = $('#lnHermes'); her.classList.remove('hidden'); her.href = appUrl('hermes');
  $('#lnOlympus').href = appUrl('olympus');
  paintIcons();
  if (!again) render(); else render();
}
$('#view').addEventListener('click', (e) => { billAction(e); });
paintIcons();
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
boot().then(() => { if (!me) showLogin(); });
})();
