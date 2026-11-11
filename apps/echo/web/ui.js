/* Echo: voice control, shared by Olympus, Apollo and Phantasos.
   Press the microphone (or say "Hey Olympus" if that's switched on), say what you want, and Echo does it.
   The sound goes only to your own Mythstead PC, which works out the words; nothing is sent anywhere else.
   Name a screen in Settings › Voice ("Living room") and you can send things to it: "put on Dune in the living room". */
(() => {
  if (window.EchoUI) return;
  const KEY = 'echo.settings';
  const DEF = { mode: 'button', speak: true, mic: '', text: true, room: '', voice: 'kokoro-bm_daniel', finish: false };
  const load = () => { try { return { ...DEF, ...JSON.parse(localStorage.getItem(KEY) || '{}') }; } catch { return { ...DEF }; } };
  let S = load();
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch {} };
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const plain = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9' ]+/g, ' ').replace(/\s+/g, ' ').trim();
  const NAME = { apollo: 'Apollo', phantasos: 'Phantasos', olympus: 'Olympus' };
  const MEDIA = new Set(['apollo', 'phantasos']);
  const page = Math.random().toString(36).slice(2, 12);       // this open page, so it never sends to itself

  const EXAMPLES = ['Play my morning playlist', 'Play some Daft Punk', 'Put on Dune', 'Play my liked songs in the kitchen', 'Play this in the living room', 'Pause', 'Next song', 'Turn it up', 'What’s playing?', 'Open passwords'];

  const CSS = `
.echo-mic{flex:none;display:grid;place-items:center;width:34px;height:34px;margin-left:auto;margin-right:-6px;border:0;border-radius:10px;background:transparent;color:var(--muted,#9a958c);cursor:pointer;position:relative}
.echo-mic:hover{color:var(--accent,#e0805f);background:var(--hover,#36332f)}
.echo-mic svg{width:19px;height:19px}
.echo-mic.on{color:var(--accent,#e0805f)}
.echo-mic.extra{margin:0;width:40px;height:40px;color:#fff}
.echo-mic.wake::after{content:'';position:absolute;top:6px;right:6px;width:7px;height:7px;border-radius:50%;background:var(--accent,#e0805f);box-shadow:0 0 0 2px var(--raised,#262522)}
/* the bar: a small panel at the top of the page, centred over the page's content. It's part of the page, so it
   scrolls away with everything else. A small orb, what Echo is doing next to it (if that's on), and a thin line each side that moves with your voice */
.echo-stage{position:absolute;top:var(--echo-y,12px);left:var(--echo-x,50%);width:max-content;min-width:min(var(--echo-w,560px),calc(100vw - 24px));max-width:min(920px,calc(100vw - 24px));z-index:200;min-height:44px;
  transform:translate(-50%,-140%);opacity:0;transition:transform .24s cubic-bezier(.2,.8,.2,1),opacity .2s;
  display:flex;align-items:center;justify-content:center;padding:7px 40px 7px 14px;box-sizing:border-box;border-radius:14px;
  background:color-mix(in srgb,var(--panel,#2a2826) 92%,transparent);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
  border:1px solid color-mix(in srgb,var(--accent,#e0805f) 30%,var(--line,#3a3836));box-shadow:0 10px 30px rgba(0,0,0,.4);
  color:var(--text,#e8e4dc);font:inherit;pointer-events:none;overflow:hidden}
.echo-stage.show{transform:translate(-50%,0);opacity:1;pointer-events:auto}
.echo-stage canvas{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.echo-row{position:relative;display:flex;align-items:center;gap:12px;min-width:0;max-width:100%}
.echo-dot{flex:none;width:30px;height:30px}
.echo-cap{display:flex;flex-wrap:wrap;align-items:baseline;column-gap:8px;row-gap:2px;min-width:0;line-height:1.35}
.echo-stage.notext .echo-cap{display:none}
.echo-cap b{font-size:14px;font-weight:500;letter-spacing:.01em;overflow-wrap:anywhere}
.echo-cap small{font-size:12px;color:var(--muted,#9a958c);overflow-wrap:anywhere}
.echo-cap small q{color:var(--soft,#b8b2a8);quotes:'“' '”'}
.echo-go{flex:none;align-self:center;padding:4px 11px;border-radius:8px;border:0;background:var(--accent,#e0805f);color:var(--accent-ink,#1f1e1c);font:inherit;font-size:12px;font-weight:600;cursor:pointer}
.echo-x{position:absolute;top:50%;right:6px;transform:translateY(-50%);width:28px;height:28px;border:0;border-radius:8px;background:transparent;color:var(--muted,#9a958c);font-size:18px;line-height:1;cursor:pointer}
.echo-x:hover{background:var(--hover,#36332f);color:var(--text,#e8e4dc)}
.echo-set{display:flex;flex-direction:column;gap:12px;margin-bottom:18px}
.echo-set .modes{display:flex;flex-wrap:wrap;gap:8px}
.echo-set .modes label{display:flex;align-items:center;gap:8px;padding:9px 12px;border-radius:10px;border:1px solid var(--line,#3a3836);cursor:pointer;font-size:13px}
.echo-set .modes label:has(input:checked){border-color:var(--accent,#e0805f);color:var(--text,#e8e4dc)}
.echo-set input[type=radio],.echo-set input[type=checkbox]{accent-color:var(--accent,#e0805f)}
.echo-set .row{display:flex;flex-wrap:wrap;align-items:center;gap:10px;font-size:13px}
.echo-set select,.echo-set input[type=text]{font:inherit;font-size:13px;padding:7px 10px;border-radius:9px;border:1px solid var(--line,#3a3836);background:var(--bg,#1f1e1c);color:var(--text,#e8e4dc);max-width:100%;min-width:0}
.echo-set input[type=text]:focus{outline:none;border-color:var(--accent,#e0805f)}
.echo-set h4{margin:10px 0 0;font-size:13px;font-weight:600;color:var(--text,#e8e4dc)}
.echo-set .ex{display:flex;flex-wrap:wrap;gap:6px}
.echo-set .ex span{padding:4px 10px;border-radius:999px;background:var(--raised,#262522);border:1px solid var(--line,#3a3836);font-size:12px;color:var(--soft,#b8b2a8)}
.echo-set .ex span.live{border-color:color-mix(in srgb,var(--ok,#7fb98a) 60%,transparent)}
.echo-set small{color:var(--muted,#9a958c);line-height:1.5}
.echo-set .btn{font:inherit;font-size:13px;padding:7px 12px;border-radius:9px;border:1px solid var(--line,#3a3836);background:transparent;color:var(--text,#e8e4dc);cursor:pointer}
.echo-set .btn:hover{border-color:var(--accent,#e0805f)}
.echo-set .btn.main{background:var(--accent,#e0805f);border-color:var(--accent,#e0805f);color:var(--accent-ink,#1f1e1c);font-weight:600}
.echo-set .meter{flex:1;min-width:120px;height:6px;border-radius:3px;background:var(--line,#3a3836);overflow:hidden}
.echo-set .meter i{display:block;height:100%;width:0;background:var(--accent,#e0805f);transition:width .08s}
.echo-set .phr{display:flex;flex-direction:column;gap:6px}
.echo-set .phr div{display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:10px;background:var(--raised,#262522);border:1px solid var(--line,#3a3836);font-size:13px}
.echo-set .phr div span{flex:1;min-width:0;overflow-wrap:anywhere}
.echo-set .phr div em{font-style:normal;color:var(--muted,#9a958c)}
.echo-set .phr button{flex:none;width:28px;height:28px;border:0;border-radius:8px;background:transparent;color:var(--muted,#9a958c);cursor:pointer;font-size:16px}
.echo-set .phr button:hover{background:var(--hover,#36332f);color:var(--text,#e8e4dc)}
.echo-set .add{display:flex;flex-wrap:wrap;gap:8px}
.echo-set .vlib{display:flex;flex-direction:column;gap:8px;padding:12px;border-radius:12px;border:1px solid var(--line,#3a3836);background:var(--raised,#262522)}
.echo-set .vlib[hidden]{display:none}
.echo-set .vlist{display:flex;flex-direction:column;gap:4px;max-height:300px;overflow:auto}
.echo-set .vlist div{display:flex;align-items:center;gap:10px;justify-content:space-between;padding:6px 8px;border-radius:8px;font-size:13px}
.echo-set .vlist div:hover{background:var(--hover,#36332f)}
.echo-set .vlist em{font-style:normal;color:var(--muted,#9a958c);font-size:12px}
.echo-set .vlist .got{color:var(--ok,#7fb98a);font-size:12px}
.echo-set input[type=file]{font:inherit;font-size:12px;color:var(--muted,#9a958c);max-width:100%}
.echo-set .add input{flex:1 1 200px;width:auto}
.echo-set .add input[data-echo-do]{flex-grow:1.6}
.echo-set .add button{flex:none}
.echo-set .msg{font-size:12px;min-height:1em}
.echo-set .msg.bad{color:var(--bad,#e06a5f)} .echo-set .msg.good{color:var(--ok,#7fb98a)}

@media (prefers-reduced-motion:reduce){.echo-stage{transition:none}}
`;
  const MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';

  let cfg = null, sheet = null, btn = null, hideT = 0;
  const allBtns = () => document.querySelectorAll('.echo-mic');
  const heads = () => ({ ...(cfg && cfg.headers ? cfg.headers() : {}), 'X-Echo-App': (cfg && cfg.app) || '' });

  /* ---------- the bar and its orb ---------- */
  const O = { lvl: 0, target: 0, t: 0, raf: 0, state: 'listen', flash: 0, rgb: [224, 128, 95], pts: null };
  function ensureSheet(){
    if (sheet) return sheet;
    const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    sheet = document.createElement('div'); sheet.className = 'echo-stage'; sheet.setAttribute('role', 'status'); sheet.setAttribute('aria-live', 'polite');
    sheet.innerHTML = `<canvas aria-hidden="true"></canvas><div class="echo-row"><span class="echo-dot"></span><div class="echo-cap"></div></div><button class="echo-x" type="button" aria-label="Close">×</button>`;
    sheet.querySelector('.echo-x').onclick = () => { cancel(); hide(); };
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && sheet.classList.contains('show')) { cancel(); hide(); } });
    document.body.appendChild(sheet);
    return sheet;
  }
  function rgbOf(col){
    const c = document.createElement('canvas').getContext('2d'); c.fillStyle = '#e0805f'; c.fillStyle = col || '#e0805f';
    const h = c.fillStyle; if (h[0] === '#') return [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
    const m = h.match(/\d+/g); return m ? m.slice(0, 3).map(Number) : [224, 128, 95];
  }
  // a sphere of a few hundred points, spread evenly, each with its own wobble
  function points(){
    const n = 220, out = [], g = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < n; i++) {
      const y = 1 - (i / (n - 1)) * 2, r = Math.sqrt(1 - y * y), a = g * i;
      out.push({ x: Math.cos(a) * r, y, z: Math.sin(a) * r, k: 0.82 + Math.random() * 0.3, w: Math.random() * 6.3, s: 0.5 + Math.random() * 1.3 });
    }
    return out;
  }
  // The orb: a glowing sphere of light points in the accent colour, with HUD rings around it and a line out to
  // each side that moves with your voice. Calm while waiting, alive while you talk, spinning while it thinks.
  function drawOrb(){
    const cv = sheet.querySelector('canvas'), dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = cv.clientWidth, h = cv.clientHeight;
    if (!w) { O.raf = sheet.classList.contains('show') ? requestAnimationFrame(drawOrb) : 0; return; }
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
    const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
    if (!O.pts) O.pts = points();
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const err = O.state === 'err', think = O.state === 'think';
    const [r0, g0, b0] = err ? [150, 145, 138] : O.rgb;
    const col = (a, lift = 0) => `rgba(${Math.round(r0 + (255 - r0) * lift)},${Math.round(g0 + (240 - g0) * lift)},${Math.round(b0 + (220 - b0) * lift)},${a})`;
    O.lvl += (O.target - O.lvl) * 0.22; O.flash *= 0.94;
    const v = Math.min(1, O.lvl * 9), speed = calm ? 0.2 : 1;
    O.t += (think ? 0.05 : 0.012 + v * 0.03) * speed;
    const box = sheet.getBoundingClientRect(), dot = sheet.querySelector('.echo-dot').getBoundingClientRect(), row = sheet.querySelector('.echo-row').getBoundingClientRect();
    const cx = dot.left - box.left + dot.width / 2, cy = dot.top - box.top + dot.height / 2, R = 7.5 * (1 + v * 0.25 + O.flash * 0.15);
    const leftEnd = cx - 22, rightStart = Math.max(cx + 22, row.right - box.left + 14);
    g.globalCompositeOperation = 'lighter';

    // the lines out to each side
    for (const side of [-1, 1]) {
      const x0 = side < 0 ? leftEnd : rightStart, x1 = side < 0 ? 14 : w - 40, len = Math.abs(x1 - x0);
      if (len < 20) continue;
      const grad = g.createLinearGradient(x0, 0, x1, 0); grad.addColorStop(0, col(err ? 0.35 : 0.8, 0.15)); grad.addColorStop(1, col(0));
      const amp = O.state === 'listen' ? 1 + v * (h * 0.3) : think ? 1.5 : 0;
      g.strokeStyle = grad; g.lineWidth = 1.2; g.beginPath();
      for (let d = 0; d <= len; d += 3) {
        const fade = Math.sin(Math.PI * Math.min(1, d / len)) ** 0.8;
        const y = cy + Math.sin(d / 14 - O.t * 6) * amp * fade * (0.55 + 0.45 * Math.sin(d / 47 + O.t * 4));
        d ? g.lineTo(x0 + side * d, y) : g.moveTo(x0 + side * d, y);
      }
      g.stroke();
      g.lineWidth = 1; g.beginPath();                                          // ticks along the line, like a HUD
      for (let d = 12; d < len; d += 22) { const tl = d % 88 === 12 ? 4 : 2; g.moveTo(x0 + side * d, cy + 8); g.lineTo(x0 + side * d, cy + 8 + tl); }
      g.stroke();
    }

    // the glow
    let gr = g.createRadialGradient(cx, cy, 0, cx, cy, R * 2.05);
    gr.addColorStop(0, col(0.42 + v * 0.3 + O.flash * 0.3, 0.2)); gr.addColorStop(0.45, col(0.12 + v * 0.1)); gr.addColorStop(1, col(0));
    g.fillStyle = gr; g.beginPath(); g.arc(cx, cy, R * 2.05, 0, 7); g.fill();

    // the rings, turning different ways
    const rings = [[R * 1.32, 1, 5, 0.6, 1], [R * 1.6, -0.7, 3, 0.4, 0.8], [R * 1.85, 0.45, 9, 0.3, 1.2]];
    for (const [rr, dir, seg, a, lw] of rings) {
      g.strokeStyle = col(a * (err ? 0.6 : 1), 0.1); g.lineWidth = lw;
      const turn = O.t * dir * (think ? 3 : 1.2);
      for (let i = 0; i < seg; i++) { const s0 = turn + (i / seg) * Math.PI * 2; g.beginPath(); g.arc(cx, cy, rr, s0, s0 + (Math.PI * 2 / seg) * 0.62); g.stroke(); }
    }
    g.strokeStyle = col(0.22); g.lineWidth = 1; g.beginPath();                 // fine ticks on the outer ring
    for (let i = 0; i < 36; i++) { const an = i / 36 * Math.PI * 2 - O.t * 0.4, r1 = R * 2.05, r2 = r1 + (i % 6 ? 1.2 : 2.5); g.moveTo(cx + Math.cos(an) * r1, cy + Math.sin(an) * r1); g.lineTo(cx + Math.cos(an) * r2, cy + Math.sin(an) * r2); }
    g.stroke();

    // the sphere of light points
    const ay = O.t * 1.3, ax = 0.42 + Math.sin(O.t * 0.7) * 0.18, cy_ = Math.cos(ay), sy = Math.sin(ay), cxx = Math.cos(ax), sxx = Math.sin(ax);
    for (const p of O.pts) {
      const jit = 1 + (Math.sin(O.t * 7 + p.w) * 0.5 + 0.5) * v * 0.35 * p.k;
      let x = p.x * cy_ - p.z * sy, z = p.x * sy + p.z * cy_, y = p.y;
      const y2 = y * cxx - z * sxx; z = y * sxx + z * cxx; y = y2;
      const rr = R * p.k * jit, depth = (z + 1) / 2;
      g.fillStyle = col(0.18 + depth * 0.8, depth * 0.6);
      const sz = p.s * (0.35 + depth * 0.55);
      g.fillRect(cx + x * rr - sz / 2, cy + y * rr - sz / 2, sz, sz);
    }
    // threads of light inside, like the core of a reactor
    g.lineWidth = 0.7;
    for (let i = 0; i < 3; i++) {
      g.strokeStyle = col(0.35 + v * 0.3, 0.4); g.beginPath();
      g.ellipse(cx, cy, R * (0.62 - i * 0.08), R * (0.2 + i * 0.05), O.t * (i % 2 ? -1.6 : 1.1) + i, O.t * 2 + i, O.t * 2 + i + 4.2); g.stroke();
    }
    // the hot centre
    gr = g.createRadialGradient(cx, cy, 0, cx, cy, R * 0.55);
    gr.addColorStop(0, col(0.95, 0.85)); gr.addColorStop(0.35, col(0.55 + v * 0.3, 0.45)); gr.addColorStop(1, col(0));
    g.fillStyle = gr; g.beginPath(); g.arc(cx, cy, R * 0.55, 0, 7); g.fill();
    g.globalCompositeOperation = 'source-over';
    O.raf = sheet.classList.contains('show') ? requestAnimationFrame(drawOrb) : 0;
  }
  // state: listen | think | ok | err. title: what Echo is doing. heard: what it heard you say.
  // Put it in the page itself (whichever part scrolls), at the top of what's on screen now, centred over the page's
  // own content (not the side bar). Then it scrolls away with the rest of the page.
  function scroller(el){
    for (let n = el && el.parentElement; n && n !== document.body; n = n.parentElement) {
      const o = getComputedStyle(n).overflowY;
      if (o === 'auto' || o === 'scroll') return n;
    }
    return null;
  }
  function place(){
    const el = cfg && cfg.mount && (cfg.mount.closest('header, .top, .searchbox') || cfg.mount);
    const sc = scroller(el);
    const host = sc || document.body;
    if (sheet.parentElement !== host) {
      if (sc && getComputedStyle(sc).position === 'static') sc.style.position = 'relative';
      host.appendChild(sheet);
    }
    const hr = sc ? sc.getBoundingClientRect() : { left: 0, top: 0 };
    const top = sc ? sc.scrollTop : (window.scrollY || document.documentElement.scrollTop);
    sheet.style.setProperty('--echo-y', Math.round(top + 12) + 'px');
    const box = el && el.getBoundingClientRect();
    if (box && box.width > 300) {
      sheet.style.setProperty('--echo-x', Math.round(box.left - hr.left + (sc ? sc.scrollLeft : window.scrollX) + box.width / 2) + 'px');
      sheet.style.setProperty('--echo-w', Math.round(Math.min(620, box.width - 32)) + 'px');
    } else { sheet.style.removeProperty('--echo-x'); sheet.style.removeProperty('--echo-w'); }
  }
  addEventListener('resize', () => { if (sheet && sheet.classList.contains('show')) place(); });
  function show(state, title, sub = '', heard = '', action = null){
    ensureSheet(); clearTimeout(hideT);
    if (!sheet.classList.contains('show')) place();
    sheet.className = 'echo-stage show ' + state + (S.text ? '' : ' notext');
    O.rgb = rgbOf(getComputedStyle(sheet).getPropertyValue('--accent').trim());
    if (state === 'ok' && O.state !== 'ok') O.flash = 1;
    O.state = state; if (state !== 'listen') O.target = 0;
    sheet.querySelector('.echo-cap').innerHTML = `<b>${esc(title)}</b>${heard || sub ? `<small>${heard ? `<q>${esc(heard)}</q>` : ''}${heard && sub ? ' · ' : ''}${esc(sub)}</small>` : ''}${action ? `<button type="button" class="echo-go">${esc(action.label)}</button>` : ''}`;
    if (action) { const go = sheet.querySelector('.echo-go'); go.onclick = () => { action.fn(); hide(); }; if (!S.text) sheet.querySelector('.echo-row').appendChild(go); }
    allBtns().forEach(b => b.classList.toggle('on', state === 'listen' || state === 'think'));
    if (!O.raf) O.raf = requestAnimationFrame(drawOrb);
  }
  function hide(after = 0){ clearTimeout(hideT); hideT = setTimeout(() => { if (sheet) { sheet.classList.remove('show'); sheet.querySelectorAll('.echo-row > .echo-go').forEach(b => b.remove()); } allBtns().forEach(b => b.classList.remove('on')); }, after); }
  const level = (v) => { O.target = v; };

  function chime(up = true){
    try {
      const ac = new (window.AudioContext || window.webkitAudioContext)(), o = ac.createOscillator(), g = ac.createGain();
      o.frequency.setValueAtTime(up ? 660 : 880, ac.currentTime); o.frequency.linearRampToValueAtTime(up ? 880 : 660, ac.currentTime + 0.12);
      g.gain.setValueAtTime(0.0001, ac.currentTime); g.gain.exponentialRampToValueAtTime(0.12, ac.currentTime + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, ac.currentTime + 0.22);
      o.connect(g).connect(ac.destination); o.start(); o.stop(ac.currentTime + 0.25); setTimeout(() => ac.close(), 400);
    } catch {}
  }
  // Echo's own voice (Piper, on your PC), with the music or film turned down while it talks.
  // If that isn't running, the browser's own voice (a British one when there is one).
  let voiceAudio = null, ducked = false;
  function duck(on){ if (on === ducked) return; ducked = on; try { cfg && cfg.duck && cfg.duck(on); } catch {} }
  function browserVoice(text){
    if (!window.speechSynthesis) return;
    try {
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text), vs = speechSynthesis.getVoices();
      u.voice = vs.find(v => /en-GB/i.test(v.lang) && /female|libby|sonia|hazel|serena|kate|susan/i.test(v.name)) || vs.find(v => /en-GB/i.test(v.lang)) || null;
      u.rate = 0.95; u.pitch = 1;
      u.onend = u.onerror = () => duck(false); duck(true);
      speechSynthesis.speak(u);
    } catch { duck(false); }
  }
  // "Assistant finish": a polished, slightly digital sound, like an AI in a film. All in the browser, so it costs
  // nothing in speed: the low rumble trimmed, a little more presence and air, evened out, and a faint, short echo.
  let vctx = null;
  function finish(a){
    try {
      vctx = vctx || new (window.AudioContext || window.webkitAudioContext)();
      if (vctx.state === 'suspended') vctx.resume();
      const src = vctx.createMediaElementSource(a);
      const f = (type, freq, gain, q) => { const n = vctx.createBiquadFilter(); n.type = type; n.frequency.value = freq; if (gain != null) n.gain.value = gain; if (q) n.Q.value = q; return n; };
      const hp = f('highpass', 140), body = f('peaking', 260, -2, 0.9), presence = f('peaking', 3200, 4, 0.8), air = f('highshelf', 8000, 3);
      const comp = vctx.createDynamicsCompressor(); comp.threshold.value = -22; comp.ratio.value = 3; comp.attack.value = 0.004; comp.release.value = 0.15;
      const delay = vctx.createDelay(0.5); delay.delayTime.value = 0.038;
      const fb = vctx.createGain(); fb.gain.value = 0.22;
      const wet = vctx.createGain(); wet.gain.value = 0.16;
      const tone = f('bandpass', 2400, null, 0.7);              // the echo is thin and bright, like a speaker in a room
      src.connect(hp).connect(body).connect(presence).connect(air).connect(comp);
      const out = vctx.createGain(); out.gain.value = 0.85; out.connect(vctx.destination);
      comp.connect(out);
      comp.connect(delay); delay.connect(tone).connect(fb).connect(delay); tone.connect(wet).connect(out);
    } catch {}
  }
  async function speak(text, force){
    if ((!S.speak && !force) || !text) return;
    if (voiceAudio) { try { voiceAudio.pause(); } catch {} voiceAudio = null; }
    const parts = String(text).length > 90 ? String(text).match(/[^.!?]+[.!?]+["”’]?\s*|[^.!?]+$/g).map(x => x.trim()).filter(Boolean) : [text];
    if (S.voice !== 'browser' && parts.length > 1) {
      const my = Symbol(); speak.turn = my;
      const fetchOne = (t) => fetch('/api/echo/speak', { method: 'POST', headers: { ...heads(), 'Content-Type': 'application/json' }, body: JSON.stringify({ text: t, voice: S.voice || 'kokoro-bm_daniel' }) }).then(r => r.ok ? r.blob() : null).catch(() => null);
      let next = fetchOne(parts[0]);
      duck(true);
      for (let i = 0; i < parts.length && speak.turn === my; i++) {
        const blob = await next;
        next = i + 1 < parts.length ? fetchOne(parts[i + 1]) : null;
        if (!blob) { duck(false); return browserVoice(parts.slice(i).join(' ')); }
        const url = URL.createObjectURL(blob), a = new Audio(url);
        voiceAudio = a; a.volume = 1; if (S.finish) finish(a);
        await new Promise(res => { a.onended = a.onerror = a.onpause = res; a.play().catch(res); });
        URL.revokeObjectURL(url);
      }
      if (speak.turn === my) { voiceAudio = null; duck(false); }
      return;
    }
    speak.turn = null;
    if (S.voice !== 'browser') {
      try {
        const r = await fetch('/api/echo/speak', { method: 'POST', headers: { ...heads(), 'Content-Type': 'application/json' }, body: JSON.stringify({ text, voice: S.voice || 'kokoro-bm_daniel' }) });
        if (r.ok) {
          const url = URL.createObjectURL(await r.blob()), a = new Audio(url);
          voiceAudio = a; a.volume = 1;                  // the PC leaves headroom, so this is full but never clips
          if (S.finish) finish(a);
          a.onended = a.onerror = () => { if (voiceAudio === a) voiceAudio = null; duck(false); URL.revokeObjectURL(url); };
          duck(true);
          await a.play();
          return;
        }
      } catch { duck(false); }
    }
    browserVoice(text);
  }

  /* ---------- the microphone: 16 kHz, 16-bit, mono, which is what Echo listens to ---------- */
  const WORKLET = `class EchoCap extends AudioWorkletProcessor{process(i){const c=i[0]&&i[0][0];if(c)this.port.postMessage(c.slice(0));return true}}registerProcessor('echo-cap',EchoCap)`;
  let mic = null;          // { stream, ctx, onFrame }
  async function openMic(){
    if (mic) return mic;
    if (!window.isSecureContext || !navigator.mediaDevices) throw new Error('secure');
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { deviceId: S.mic ? { exact: S.mic } : undefined, echoCancellation: true, noiseSuppression: false, autoGainControl: true, channelCount: 1 } });
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = ctx.createMediaStreamSource(stream);
    // the sound goes to Echo exactly as the microphone recorded it (no squashing down to 16 kHz here): the
    // recogniser converts it properly itself, which hears far better than averaging samples together
    const m = { stream, ctx, onFrame: null, rate: Math.round(ctx.sampleRate) };
    const feed = (f32) => {
      const out = new Int16Array(f32.length);
      for (let i = 0; i < f32.length; i++) { const v = Math.max(-1, Math.min(1, f32[i])); out[i] = v < 0 ? v * 0x8000 : v * 0x7fff; }
      if (m.onFrame) m.onFrame(out);
    };
    try {
      await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: 'application/javascript' })));
      const node = new AudioWorkletNode(ctx, 'echo-cap'); node.port.onmessage = (e) => feed(e.data);
      src.connect(node); m.node = node;
    } catch {
      const sp = ctx.createScriptProcessor(2048, 1, 1); sp.onaudioprocess = (e) => feed(e.inputBuffer.getChannelData(0));
      src.connect(sp); sp.connect(ctx.destination); m.node = sp;
    }
    mic = m;
    return m;
  }
  function closeMic(){ if (!mic) return; try { mic.stream.getTracks().forEach(t => t.stop()); mic.ctx.close(); } catch {} mic = null; }
  const rms = (a) => { let s = 0; for (let i = 0; i < a.length; i++) s += (a[i] / 32768) ** 2; return Math.sqrt(s / (a.length || 1)); };
  const join = (parts) => { const n = parts.reduce((t, p) => t + p.length, 0), o = new Int16Array(n); let k = 0; for (const p of parts) { o.set(p, k); k += p.length; } return o; };

  /* ---------- one command: listen until you stop talking, then send it ---------- */
  let busy = false, stopNow = null;
  function cancel(){ if (stopNow) stopNow('cancel'); }
  async function listen(preroll = []){
    if (busy) { if (stopNow) stopNow('done'); return; }
    if (S.mode === 'off') { show('err', 'Voice is switched off', 'Switch it on in Settings › Voice.'); hide(4000); return; }
    busy = true; pauseWake();
    show('listen', 'Listening…');
    let m;
    try { m = await openMic(); }
    catch (e) {
      busy = false;
      show('err', e.message === 'secure' ? 'Voice needs a secure address' : 'Can’t use the microphone',
        e.message === 'secure' ? 'Open this page on its https:// address (with Tailscale) or on this PC.' : 'Allow the microphone for this page in your browser, then try again.');
      hide(7000); resumeWake(); return;
    }
    if (!preroll.length) chime(true);
    const parts = preroll.slice(); let heard = false, quiet = 0, noise = 0.01, total = 0;
    const why = await new Promise((resolve) => {
      stopNow = resolve;
      const limit = setTimeout(() => resolve(heard ? 'done' : 'nothing'), heard ? 9000 : 7000);
      m.onFrame = (f) => {
        parts.push(f); total += f.length;
        const v = rms(f); level(v);
        if (!heard) noise = noise * 0.95 + v * 0.05;
        const loud = v > Math.max(0.018, noise * 2.6);
        if (loud) { heard = true; quiet = 0; } else if (heard) quiet += f.length;
        if (heard && quiet > m.rate * 0.9) { clearTimeout(limit); resolve('done'); }
        if (total > m.rate * 10) { clearTimeout(limit); resolve('done'); }
        if (!heard && total > m.rate * 6) { clearTimeout(limit); resolve('nothing'); }
      };
    });
    m.onFrame = null; stopNow = null; level(0);
    if (S.mode !== 'wake') closeMic();
    if (why === 'cancel') { busy = false; resumeWake(); return; }
    if (why === 'nothing') { busy = false; show('err', 'I didn’t hear anything', 'Check the microphone in Settings › Voice.'); hide(4000); resumeWake(); return; }
    show('think', 'Working it out…');
    let intent;
    try {
      const r = await fetch('/api/echo/recognize?rate=' + m.rate, { method: 'POST', headers: { ...heads(), 'Content-Type': 'application/octet-stream' }, body: join(parts).buffer });
      intent = await r.json();
      if (!r.ok) throw new Error(intent.error || 'Echo isn’t answering');
    } catch (e) {
      busy = false; show('err', 'Echo isn’t answering', e.message === 'Failed to fetch' ? 'Check the Mythstead PC is on.' : e.message); hide(5000); resumeWake(); return;
    }
    await act(intent);
    busy = false; resumeWake();
  }


  /* ---------- doing it: here, in another app on this device, or on another screen ---------- */
  const roomOf = (r) => /^(the|room)\b/i.test(r) || /'s\b/.test(r) ? 'in ' + r : 'in the ' + r.toLowerCase();
  function wantOf(it){
    if (it.action === 'play') return it.kind === 'film' || it.kind === 'show' || it.kind === 'episode' ? 'phantasos' : 'apollo';
    if (['pause', 'resume', 'next', 'prev', 'volume'].includes(it.action)) return MEDIA.has(cfg.app) ? cfg.app : 'any';
    if (it.action === 'open' && MEDIA.has(it.app)) return it.app;
    return null;
  }
  async function busSend(cmd, want, room){
    try {
      const r = await fetch('/api/echo/bus/send', { method: 'POST', headers: { ...heads(), 'Content-Type': 'application/json' }, body: JSON.stringify({ cmd, want, room: room || '', from: page }) });
      return r.ok ? await r.json() : { delivered: false };
    } catch { return { delivered: false }; }
  }
  async function route(it, viaBus){
    if (it.action === 'this') {
      // "play this in the living room": what's on here, moved there
      if (!it.room) return { ok: false, say: 'Say which screen, like “play this in the living room”.' };
      const cur = cfg.current && cfg.current();
      if (!cur) return { ok: false, say: 'Nothing is playing here to move.' };
      const moved = { ...cur, room: it.room, say: (cur.say_there || 'Playing it.') };
      const res = await route(moved, viaBus);
      if (res.ok !== false && res.sent) { try { await cfg.run({ action: 'pause', quiet: true }); } catch {} }
      return { ...res, say: it.say };
    }
    const want = wantOf(it);
    const mine = it.room && S.room && plain(it.room) === plain(S.room);
    if (it.room && !mine) {
      if (!want) return { ok: false, say: 'I can only do that on this screen.' };
      const cmd = { ...it, say: it.say_there || it.say }; delete cmd.room; delete cmd.heard;
      const d = await busSend(cmd, want, it.room);
      if (d.delivered) return { ok: true, sent: true, sub: d.app === 'olympus' ? `Opening ${NAME[want] || 'it'} there…` : '' };
      return { ok: false, say: `Nothing's open ${roomOf(it.room)} right now.`, sub: `Open Olympus on that screen and name it “${it.room}” in Settings › Voice.` };
    }
    if (it.action === 'open' || !want || want === cfg.app) return cfg.run(it);
    // the other app, open on this device
    const cmd = { ...it, say: it.say_there || it.say }; delete cmd.room; delete cmd.heard;
    const d = await busSend(cmd, want, mine ? it.room : '');
    if (d.delivered) return { ok: true, sent: true, sub: want === 'any' ? '' : `In ${NAME[want]}.` };
    if (want === 'any') return cfg.run(it);
    if (cfg.openApp) return cfg.openApp(want, cmd, viaBus);
    return { ok: false, say: want === 'phantasos' ? 'Open Phantasos to watch that.' : 'Open Apollo to play music.' };
  }
  async function act(intent, opts = {}){
    const heard = opts.viaBus ? '' : intent.heard;
    if (intent.action === 'none') {
      show('err', intent.say || 'Sorry, I didn’t catch that.', '', heard);
      speak(intent.say); hide(6000); return;
    }
    let res;
    try { res = (await route(intent, opts.viaBus)) || {}; } catch (e) { res = { ok: false, say: e.message || 'That didn’t work.' }; }
    const say = res.say || intent.say || 'Done.';
    if (res.quiet) return;
    if (res.tap) { show('ok', say, res.sub || '', heard, res.tap); hide(15000); return; }
    show(res.ok === false ? 'err' : 'ok', say, res.sub || (opts.viaBus ? 'Asked from another screen' : ''), heard);
    if (!opts.viaBus) speak(say);
    hide(res.ok === false ? 6000 : 3500);
  }

  /* ---------- waiting for commands sent to this page (from Olympus, or from another screen) ---------- */
  let busCtl = null, busOn = false;
  async function busLoop(){
    if (busOn || !cfg.app) return; busOn = true;
    while (busOn) {
      busCtl = new AbortController();
      try {
        const q = new URLSearchParams({ app: cfg.app, page });
        const r = await fetch('/api/echo/bus/wait?' + q, { headers: heads(), signal: busCtl.signal });
        if (!r.ok) { await new Promise(x => setTimeout(x, r.status === 401 ? 30000 : 15000)); continue; }
        const j = await r.json();
        if (j.cmd) {
          const { _ack, ...cmd } = j.cmd;
          if (_ack) fetch('/api/echo/bus/ack?id=' + encodeURIComponent(_ack), { method: 'POST', headers: heads() }).catch(() => {});
          act(cmd, { viaBus: true });
        }
      } catch (e) { if (e.name !== 'AbortError') await new Promise(x => setTimeout(x, 10000)); }
    }
  }
  function busRestart(){ busOn = false; if (busCtl) busCtl.abort(); setTimeout(busLoop, 50); }

  /* ---------- "Hey Olympus": listen for just that phrase while this page is open ---------- */
  let wakeOn = false, wakeStarting = false, wakePaused = false, session = Math.random().toString(36).slice(2, 12), ring = [];
  async function startWake(){
    if (wakeOn || wakeStarting || S.mode !== 'wake' || document.visibilityState !== 'visible') return;
    wakeStarting = true;                                    // only one listener per page, even if asked twice at once
    let m; try { m = await openMic(); } catch { wakeStarting = false; return; }
    wakeStarting = false;
    if (wakeOn || S.mode !== 'wake') return;
    wakeOn = true; allBtns().forEach(b => { b.classList.add('wake'); b.title = 'Listening for “Hey Olympus”. Or press to talk.'; });
    let pending = [], sending = false;
    m.onFrame = (f) => {
      ring.push(f); let n = ring.reduce((t, p) => t + p.length, 0);
      while (n > m.rate * 1.6) { n -= ring[0].length; ring.shift(); }        // the last 1.6 s, for what comes right after the wake word
      if (wakePaused) return;
      pending.push(f);
      if (!sending && pending.reduce((t, p) => t + p.length, 0) >= m.rate * 0.3) send();
    };
    async function send(){
      sending = true; const chunk = join(pending); pending = [];
      try {
        const r = await fetch('/api/echo/wake?session=' + session + '&rate=' + m.rate, { method: 'POST', headers: { ...heads(), 'Content-Type': 'application/octet-stream' }, body: chunk.buffer });
        const j = await r.json();
        if (j.wake && !busy) {
          // keep the last second: what you said straight after "Hey Olympus" may already be in it
          chime(true); const pre = []; let n = 0;
          for (let k = ring.length - 1; k >= 0 && n < m.rate * 1.0; k--) { pre.unshift(ring[k]); n += ring[k].length; }
          ring = []; listen(pre);
        }
      } catch {}
      sending = false;
    }
  }
  function stopWake(){ wakeOn = false; if (mic) mic.onFrame = null; allBtns().forEach(b => { b.classList.remove('wake'); b.title = 'Talk to Echo'; }); if (!busy) closeMic(); }
  function pauseWake(){ wakePaused = true; }
  function resumeWake(){ wakePaused = false; if (S.mode === 'wake') { if (!wakeOn) startWake(); else if (mic && !mic.onFrame) { wakeOn = false; startWake(); } } }
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') resumeWake(); else if (wakeOn) stopWake(); });

  /* ---------- Settings › Voice ---------- */
  function settingsHtml(){
    return `<div class="echo-set">
      <div class="modes" role="radiogroup" aria-label="Voice control">
        <label><input type="radio" name="echoMode" value="off" ${S.mode === 'off' ? 'checked' : ''}>Off</label>
        <label><input type="radio" name="echoMode" value="button" ${S.mode === 'button' ? 'checked' : ''}>Microphone button</label>
        <label><input type="radio" name="echoMode" value="wake" ${S.mode === 'wake' ? 'checked' : ''}>Button and “Hey Olympus”</label>
      </div>
      <small>“Hey Olympus” listens while this page is open and on screen, on this device only. What you say goes to your Mythstead PC and nowhere else.</small>
      <div class="row"><label><input type="checkbox" data-echo-text ${S.text ? 'checked' : ''}> Show what Echo is doing as text</label></div>
      <div class="row"><label><input type="checkbox" data-echo-speak ${S.speak ? 'checked' : ''}> Say the answer out loud</label></div>
      <div class="row">Voice <select data-echo-voice><option value="${esc(S.voice)}">Loading…</option></select>
        <button type="button" class="btn" data-echo-hear>Hear it</button>
        <button type="button" class="btn" data-echo-more aria-expanded="false">More voices</button>
        <button type="button" class="btn" data-echo-own aria-expanded="false">Add your own voice</button></div>
      <div class="row"><label><input type="checkbox" data-echo-finish ${S.finish ? 'checked' : ''}> Assistant finish: a polished, slightly digital sound, like an AI in a film</label></div>
      <span class="msg" data-echo-voice-msg></span>
      <div class="vlib" data-echo-lib hidden>
        <div class="row"><select data-echo-lang aria-label="Language"></select><input type="text" data-echo-find placeholder="Find a voice…" aria-label="Find a voice"></div>
        <small>Piper’s free voice library. Each voice has its own licence: fine for your home, but check one before using it in anything you sell.</small>
        <div class="vlist" data-echo-vlist><small>Loading the library…</small></div>
      </div>
      <div class="vlib" data-echo-ownbox hidden>
        <small>A voice made for Piper is two files: <b>name.onnx</b> and <b>name.onnx.json</b>. You can make one from your own recordings with Piper’s free training tools, or use one someone has made for you.</small>
        <div class="row"><input type="text" data-echo-ownname maxlength="40" placeholder="Name it (e.g. Dad)" aria-label="Voice name">
          <input type="file" data-echo-ownfiles multiple accept=".onnx,.json" aria-label="The two voice files">
          <button type="button" class="btn main" data-echo-ownadd>Add</button></div>
      </div>
      <div class="row">Microphone <select data-echo-mic><option value="">Default microphone</option></select>
        <button type="button" class="btn" data-echo-test>Test</button><span class="meter"><i></i></span></div>

      <h4>This screen’s name</h4>
      <small>Give each screen a name, like “Living room” or “Room 1”, then send things to it from anywhere: “put on Dune in the living room”. The name is for this whole device, and it works while Olympus, Apollo or Phantasos is open on it.</small>
      <div class="row"><input type="text" data-echo-room maxlength="40" placeholder="e.g. Living room" value="${esc(S.room)}" aria-label="This screen’s name">
        <button type="button" class="btn" data-echo-room-save>Save</button><span class="msg" data-echo-room-msg></span></div>
      <div class="ex" data-echo-rooms></div>

      <h4>Your own words</h4>
      <small>Add a word or phrase and what it should do. They work on every screen.</small>
      <div class="phr" data-echo-phrases><small>Loading…</small></div>
      <div class="add"><input type="text" data-echo-say maxlength="80" placeholder="When I say… (e.g. bedtime)" aria-label="When I say">
        <input type="text" data-echo-do maxlength="120" placeholder="Echo does… (e.g. play my sleep playlist in the bedroom)" aria-label="Echo does">
        <button type="button" class="btn main" data-echo-add>Add</button></div>
      <span class="msg" data-echo-phr-msg></span>

      <div><small>Things to say:</small><div class="ex">${EXAMPLES.map(e => `<span>${esc(e)}</span>`).join('')}</div></div>
    </div>`;
  }
  async function bindSettings(root){
    root.querySelectorAll('[name=echoMode]').forEach(r => r.onchange = () => {
      S.mode = r.value; save(); applyMode();
      if (S.mode === 'wake') openMic().then(resumeWake).catch(() => {});
    });
    root.querySelector('[data-echo-speak]').onchange = (e) => { S.speak = e.target.checked; save(); };
    root.querySelector('[data-echo-text]').onchange = (e) => { S.text = e.target.checked; save(); };
    // ---- the voice: the ones on the PC, Piper's library, or your own ----
    const vSel = root.querySelector('[data-echo-voice]'), vMsg = root.querySelector('[data-echo-voice-msg]');
    const say = (m, bad) => { vMsg.className = 'msg' + (bad ? ' bad' : ' good'); vMsg.textContent = m; };
    let mine = [];
    const paintVoices = (list) => {
      mine = list || mine;
      // the old default (Cori) moves to the new one (Daniel), once; a voice you picked yourself stays
      const daniel = mine.find(v => v.id === 'kokoro-bm_daniel');
      if (daniel && !S.voicePicked && (S.voice === 'cori' || /^en_GB-cori-/.test(S.voice))) { S.voice = daniel.id; save(); }
      const short = { cori: mine.find(v => /^en_GB-cori-/.test(v.id)), northern: mine.find(v => /northern_english_male/.test(v.id)) };
      if (short[S.voice]) { S.voice = short[S.voice].id; save(); }
      if (S.voice !== 'browser' && !/^kokoro-/.test(S.voice) && mine.length && !mine.some(v => v.id === S.voice)) { S.voice = (daniel || mine[0]).id; save(); }
      if (/^kokoro-/.test(S.voice) && !daniel) say('Daniel and the other Kokoro voices aren’t running on the PC right now, so Cori speaks for now. Run the update again, or see Troubleshooting.', true);
      vSel.innerHTML = mine.map(v => `<option value="${esc(v.id)}" ${S.voice === v.id ? 'selected' : ''}>${esc(v.name)}</option>`).join('') +
        `<option value="browser" ${S.voice === 'browser' ? 'selected' : ''}>Your browser’s voice</option>`;
      if (!mine.length) say('Echo’s own voice isn’t set up on the PC yet, so your browser’s voice is used. Run the update again.', true);
      paintLib();
    };
    const loadVoices = () => fetch('/api/echo/voices', { headers: heads() }).then(r => r.ok ? r.json() : null).then(v => v && paintVoices(v.installed || [])).catch(() => paintVoices([]));
    vSel.onchange = () => { S.voice = vSel.value; S.voicePicked = true; save(); speak('Hello. This is how I sound.', true); };
    root.querySelector('[data-echo-hear]').onclick = () => speak('Playing your Morning playlist.', true);
    root.querySelector('[data-echo-finish]').onchange = (e) => { S.finish = e.target.checked; save(); speak('Good evening. Everything is running smoothly.', true); };
    loadVoices();

    const lib = root.querySelector('[data-echo-lib]'), vlist = root.querySelector('[data-echo-vlist]'), lang = root.querySelector('[data-echo-lang]'), find = root.querySelector('[data-echo-find]');
    let library = null;
    const toggle = (btn, box, open) => { box.hidden = !open; btn.setAttribute('aria-expanded', String(open)); };
    root.querySelector('[data-echo-more]').onclick = async (e) => {
      toggle(e.currentTarget, lib, lib.hidden);
      if (lib.hidden || library) return;
      try {
        const r = await fetch('/api/echo/voices/library', { headers: heads() }); const j = await r.json();
        if (!r.ok) throw new Error(j.error);
        library = j.voices || [];
        const langs = [...new Map(library.map(v => [v.language, v.language_name || v.language])).entries()].sort((a, b) => a[1].localeCompare(b[1]));
        const want = (navigator.language || 'en-GB').replace('-', '_');
        lang.innerHTML = langs.map(([c, n]) => `<option value="${esc(c)}" ${c === want || (!langs.some(l => l[0] === want) && c === 'en_GB') ? 'selected' : ''}>${esc(n)}</option>`).join('');
        paintLib();
      } catch (err) { vlist.innerHTML = `<small>${esc(err.message || 'Couldn’t reach the voice library.')}</small>`; }
    };
    function paintLib(){
      if (!library) return;
      const q = (find.value || '').toLowerCase(), have = new Set(mine.map(v => v.id));
      const show = library.filter(v => v.language === lang.value && (!q || v.name.toLowerCase().includes(q)));
      vlist.innerHTML = show.map(v => `<div><span><b>${esc(v.name)}</b> <em>${esc(v.quality)}${v.speakers > 1 ? ' · ' + v.speakers + ' speakers' : ''}${v.mb ? ' · ' + v.mb + ' MB' : ''}</em></span>
          ${have.has(v.id) ? `<span class="got">Added</span>` : `<button type="button" class="btn" data-add-voice="${esc(v.id)}">Add</button>`}</div>`).join('') || '<small>No voices for that.</small>';
      vlist.querySelectorAll('[data-add-voice]').forEach(b => b.onclick = async () => {
        b.disabled = true; b.textContent = 'Downloading…';
        try {
          const r = await fetch('/api/echo/voices/add', { method: 'POST', headers: { ...heads(), 'Content-Type': 'application/json' }, body: JSON.stringify({ id: b.dataset.addVoice }) });
          const j = await r.json(); if (!r.ok) throw new Error(j.error);
          S.voice = b.dataset.addVoice; save(); paintVoices(j.installed); say('Added. Echo uses it now.');
          speak('Hello. This is how I sound.', true);
        } catch (err) { b.disabled = false; b.textContent = 'Add'; say(err.message || 'Couldn’t add that voice.', true); }
      });
    }
    lang.onchange = paintLib; find.oninput = paintLib;

    const own = root.querySelector('[data-echo-ownbox]');
    root.querySelector('[data-echo-own]').onclick = (e) => toggle(e.currentTarget, own, own.hidden);
    root.querySelector('[data-echo-ownadd]').onclick = async (e) => {
      const btn = e.currentTarget, name = root.querySelector('[data-echo-ownname]').value.trim();
      const files = [...root.querySelector('[data-echo-ownfiles]').files];
      const model = files.find(f => /\.onnx$/i.test(f.name)), conf = files.find(f => /\.onnx\.json$|\.json$/i.test(f.name));
      if (!name) return say('Give the voice a name first.', true);
      if (!model || !conf) return say('Choose both files: the .onnx and the .onnx.json.', true);
      btn.disabled = true;
      try {
        for (const [kind, f] of [['json', conf], ['onnx', model]]) {
          say(kind === 'json' ? 'Checking the voice…' : `Copying the voice to the PC (${Math.round(f.size / 1e6)} MB)…`);
          const r = await fetch(`/api/echo/voices/upload?file=${kind}&name=${encodeURIComponent(name)}`, { method: 'POST', headers: { ...heads(), 'Content-Type': 'application/octet-stream' }, body: f });
          const j = await r.json(); if (!r.ok) throw new Error(j.error);
          if (kind === 'onnx') { S.voice = j.id; save(); paintVoices(j.installed); }
        }
        say(`Added “${name}”. Echo uses it now.`); speak('Hello. This is how I sound.', true);
      } catch (err) { say(err.message || 'Couldn’t add that voice.', true); }
      btn.disabled = false;
    };
    const sel = root.querySelector('[data-echo-mic]');
    const fill = async () => {
      try {
        const devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'audioinput' && d.deviceId && d.deviceId !== 'default');
        sel.innerHTML = '<option value="">Default microphone</option>' + devs.map((d, i) => `<option value="${esc(d.deviceId)}" ${S.mic === d.deviceId ? 'selected' : ''}>${esc(d.label || 'Microphone ' + (i + 1))}</option>`).join('');
      } catch {}
    };
    fill();
    sel.onchange = () => { S.mic = sel.value; save(); const w = wakeOn; stopWake(); closeMic(); if (w) resumeWake(); };
    const bar = root.querySelector('.meter i');
    root.querySelector('[data-echo-test]').onclick = async (e) => {
      const b = e.target; b.disabled = true; b.textContent = 'Speak…';
      try {
        const m = await openMic(); fill();
        const prev = m.onFrame;
        m.onFrame = (f) => { bar.style.width = Math.min(100, rms(f) * 600) + '%'; if (prev) prev(f); };
        await new Promise(r => setTimeout(r, 4000));
        m.onFrame = prev; bar.style.width = '0'; if (!wakeOn) closeMic();
      } catch { b.textContent = 'No microphone'; setTimeout(() => { b.textContent = 'Test'; b.disabled = false; }, 2500); return; }
      b.textContent = 'Test'; b.disabled = false;
    };

    // this screen's name, and the others Echo knows
    const roomIn = root.querySelector('[data-echo-room]'), roomMsg = root.querySelector('[data-echo-room-msg]'), roomList = root.querySelector('[data-echo-rooms]');
    const paintRooms = async () => {
      try {
        const j = await (await fetch('/api/echo/rooms', { headers: heads() })).json();
        const rs = (j.rooms || []).filter(r => plain(r.name) !== plain(S.room));
        roomList.innerHTML = rs.length ? '<small style="width:100%">Your other screens:</small>' + rs.map(r => `<span class="${r.open.length ? 'live' : ''}" title="${r.open.length ? 'Open now: ' + esc(r.open.map(a => NAME[a]).join(', ')) : 'Not open right now'}">${esc(r.name)}${r.open.length ? ' · ' + esc(r.open.map(a => NAME[a]).join(', ')) : ''}</span>`).join('') : '';
      } catch { roomList.innerHTML = ''; }
    };
    const saveRoom = async () => {
      const v = roomIn.value.replace(/\s+/g, ' ').trim().slice(0, 40);
      roomMsg.className = 'msg'; roomMsg.textContent = 'Saving…';
      try {
        const r = await fetch('/api/echo/screen', { method: 'POST', headers: { ...heads(), 'Content-Type': 'application/json' }, body: JSON.stringify({ name: v }) });
        const j = await r.json(); if (!r.ok) throw new Error(j.error || 'Couldn’t save that.');
        S.room = j.name; save(); roomIn.value = j.name;
        roomMsg.className = 'msg good'; roomMsg.textContent = j.name ? `This screen is “${j.name}” (for Olympus, Apollo and Phantasos on it).` : 'This screen has no name now.';
      } catch (e) { roomMsg.className = 'msg bad'; roomMsg.textContent = e.message === 'Failed to fetch' ? 'Echo isn’t answering. Check the Mythstead PC is on.' : e.message; }
      setTimeout(paintRooms, 400);
    };
    root.querySelector('[data-echo-room-save]').onclick = saveRoom;
    roomIn.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); saveRoom(); } };
    fetch('/api/echo/screen', { headers: heads() }).then(r => r.ok ? r.json() : null).then(j => { if (j && document.activeElement !== roomIn) { S.room = j.name || ''; roomIn.value = S.room; paintRooms(); } }).catch(() => {});
    paintRooms();

    // your own words
    const list = root.querySelector('[data-echo-phrases]'), pmsg = root.querySelector('[data-echo-phr-msg]');
    const sayIn = root.querySelector('[data-echo-say]'), doIn = root.querySelector('[data-echo-do]');
    let phr = [];
    const paint = () => {
      list.innerHTML = phr.length ? phr.map((p, i) => `<div><span>“${esc(p.say)}” <em>→</em> ${esc(p.do)}</span><button type="button" data-del="${i}" aria-label="Remove “${esc(p.say)}”" title="Remove">×</button></div>`).join('')
        : '<small>None yet. Try “bedtime” → “play my sleep playlist”.</small>';
      list.querySelectorAll('[data-del]').forEach(b => b.onclick = () => put(phr.filter((_, i) => i !== +b.dataset.del), 'Removed.'));
    };
    const put = async (next, ok) => {
      pmsg.className = 'msg'; pmsg.textContent = 'Saving…';
      try {
        const r = await fetch('/api/echo/phrases', { method: 'POST', headers: { ...heads(), 'Content-Type': 'application/json' }, body: JSON.stringify({ phrases: next }) });
        const j = await r.json();
        if (!r.ok) throw new Error(j.error || 'Couldn’t save that.');
        phr = j.phrases; paint(); pmsg.className = 'msg good'; pmsg.textContent = ok; return true;
      } catch (e) { pmsg.className = 'msg bad'; pmsg.textContent = e.message === 'Failed to fetch' ? 'Echo isn’t answering. Check the Mythstead PC is on.' : e.message; return false; }
    };
    const add = async () => {
      const say = sayIn.value.trim(), dO = doIn.value.trim();
      if (!say || !dO) { pmsg.className = 'msg bad'; pmsg.textContent = 'Fill in both: what you’ll say, and what Echo should do.'; return; }
      if (phr.some(p => plain(p.say) === plain(say))) { pmsg.className = 'msg bad'; pmsg.textContent = `You already have “${say}”.`; return; }
      if (await put([...phr, { say, do: dO }], `Added. Say “${say}”.`)) { sayIn.value = ''; doIn.value = ''; sayIn.focus(); }
    };
    root.querySelector('[data-echo-add]').onclick = add;
    doIn.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); add(); } };
    try {
      const r = await fetch('/api/echo/phrases', { headers: heads() });
      if (!r.ok) throw 0;
      phr = (await r.json()).phrases || []; paint();
    } catch { list.innerHTML = '<small>Echo isn’t answering, so your own words can’t be shown just now.</small>'; }
  }
  function applyMode(){
    document.querySelectorAll('.echo-mic').forEach(b => { b.hidden = S.mode === 'off'; });
    if (S.mode === 'wake') resumeWake(); else stopWake();
  }

  /* ---------- set up on a page ----------
     options: app ('olympus' | 'apollo' | 'phantasos'), headers() (the sign-in to pass on), mount (where the
     microphone goes: the right of the search box), run(intent) → { ok, say, sub, tap }, current() → what's
     playing here as an intent (for "play this in the living room"), openApp(app, intent, fromAnotherScreen). */
  function micButton(){
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'echo-mic'; b.innerHTML = MIC; b.title = 'Talk to Echo'; b.setAttribute('aria-label', 'Talk to Echo');
    b.onclick = (e) => { e.preventDefault(); e.stopPropagation(); listen(); };
    b.hidden = S.mode === 'off';
    return b;
  }
  // another microphone somewhere else on the page (Phantasos's player, where the search bar is out of sight)
  function addButton(where){ const b = micButton(); b.classList.add('extra'); where.appendChild(b); return b; }
  function init(options){
    cfg = options; S = load();
    // the old default voice (Cori) becomes the new one (Daniel); a voice you chose yourself stays
    // once, when Kokoro arrives: whichever Piper voice was in use moves to Daniel (pick another any time after)
    if (!S.kokoro) { S.kokoro = 1; if (!/^kokoro-/.test(S.voice || '') && S.voice !== 'browser') S.voice = 'kokoro-bm_daniel'; save(); }
    btn = micButton();
    ensureSheet();
    if (options.mount) options.mount.appendChild(btn);
    applyMode();
    // Alt+V talks, from anywhere on the page
    document.addEventListener('keydown', (e) => { if (e.altKey && (e.key === 'v' || e.key === 'V') && S.mode !== 'off') { e.preventDefault(); listen(); } });
    fetch('/api/echo/screen', { headers: heads() }).then(r => r.ok ? r.json() : null).then(j => { if (j) { S.room = j.name || ''; save(); } }).catch(() => {});
    busLoop();
    // sent here as a link (#echo=…), when Olympus opened this app to do something
    const h = location.hash.match(/[#&]echo=([^&]+)/);
    if (h) {
      try {
        const it = JSON.parse(decodeURIComponent(h[1]));
        history.replaceState(null, '', location.pathname + location.search + (location.hash.replace(/[#&]?echo=[^&]+/, '').replace(/^#?$/, '') || '#/'));
        setTimeout(() => act(it, { viaBus: true }), 300);
      } catch {}
    }
    return api;
  }
  const api = { init, addButton, listen, say: (t) => speak(t, true), act, settingsHtml, bindSettings, get mode(){ return S.mode; }, get room(){ return S.room; }, show, hide, speak };
  window.EchoUI = api;
})();
