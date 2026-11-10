/* Echo: voice control, shared by Olympus and Apollo.
   Press the microphone (or say "Hey Olympus" if that's switched on), say what you want, and Echo does it.
   The sound goes only to your own Mythstead PC, which works out the words; nothing is sent anywhere else. */
(() => {
  if (window.EchoUI) return;
  const KEY = 'echo.settings';
  const load = () => { try { return { mode: 'button', speak: true, mic: '', ...JSON.parse(localStorage.getItem(KEY) || '{}') }; } catch { return { mode: 'button', speak: true, mic: '' }; } };
  let S = load();
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch {} };
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const EXAMPLES = ['Play my morning playlist', 'Play some Daft Punk', 'Shuffle my music', 'Play my liked songs', 'Pause', 'Next song', 'Turn it up', 'What’s playing?', 'Open passwords'];

  const CSS = `
.echo-mic{flex:none;display:grid;place-items:center;width:34px;height:34px;margin-right:-6px;border:0;border-radius:10px;background:transparent;color:var(--muted,#9a958c);cursor:pointer;position:relative}
.echo-mic:hover{color:var(--accent,#e0805f);background:var(--hover,#36332f)}
.echo-mic svg{width:19px;height:19px}
.echo-mic.on{color:var(--accent,#e0805f)}
.echo-mic.wake::after{content:'';position:absolute;top:6px;right:6px;width:7px;height:7px;border-radius:50%;background:var(--accent,#e0805f);box-shadow:0 0 0 2px var(--raised,#262522)}
/* the stage: slides down over the top of the page. Your words (or the answer) on top, then a line with the orb in the middle */
.echo-stage{position:fixed;left:0;right:0;top:0;z-index:200;transform:translateY(-105%);transition:transform .28s cubic-bezier(.2,.8,.2,1);
  padding:26px 20px 20px;background:var(--bg,#1f1e1c);box-shadow:0 18px 40px rgba(0,0,0,.45);border-bottom:1px solid var(--line,#3a3836);
  color:var(--text,#e8e4dc);font:inherit;text-align:center;pointer-events:none}
.echo-stage.show{transform:none;pointer-events:auto}
.echo-cap{max-width:900px;margin:0 auto;min-height:62px;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;gap:6px}
.echo-cap b{font-size:clamp(19px,2.6vw,28px);font-weight:500;letter-spacing:.01em;line-height:1.25;overflow-wrap:anywhere}
.echo-cap small{font-size:13px;color:var(--muted,#9a958c);overflow-wrap:anywhere}
.echo-cap small q{color:var(--soft,#b8b2a8);quotes:'“' '”'}
.echo-line{position:relative;height:72px;margin-top:8px}
.echo-line canvas{position:absolute;inset:0;width:100%;height:100%}
.echo-orb{position:absolute;left:50%;top:50%;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;display:grid;place-items:center;
  background:radial-gradient(circle at 35% 30%,color-mix(in srgb,var(--accent,#e0805f) 80%,#fff),var(--accent,#e0805f) 55%,color-mix(in srgb,var(--accent,#e0805f) 70%,#000));
  box-shadow:0 0 calc(18px + var(--glow,0px)) color-mix(in srgb,var(--accent,#e0805f) 55%,transparent);transform:scale(var(--lvl,1));transition:transform .09s linear,background .3s,box-shadow .3s}
.echo-orb svg{width:20px;height:20px;color:var(--accent-ink,#1f1e1c)}
.echo-orb i{position:absolute;inset:-7px;border-radius:50%;border:2px solid transparent}
.echo-stage.think .echo-orb i{border-top-color:var(--accent,#e0805f);animation:echo-spin .8s linear infinite}
.echo-stage.ok .echo-orb{background:var(--ok,#7fb98a);box-shadow:0 0 22px color-mix(in srgb,var(--ok,#7fb98a) 50%,transparent)}
.echo-stage.err .echo-orb{background:var(--line,#3a3836);box-shadow:none} .echo-stage.err .echo-orb svg{color:var(--soft,#b8b2a8)}
@keyframes echo-spin{to{transform:rotate(360deg)}}
.echo-go{margin-top:4px;padding:8px 16px;border-radius:10px;border:0;background:var(--accent,#e0805f);color:var(--accent-ink,#1f1e1c);font:inherit;font-weight:600;cursor:pointer}
.echo-x{position:absolute;top:14px;right:16px;width:32px;height:32px;border:0;border-radius:9px;background:transparent;color:var(--muted,#9a958c);font-size:20px;cursor:pointer}
.echo-x:hover{background:var(--hover,#36332f);color:var(--text,#e8e4dc)}
.echo-set{display:flex;flex-direction:column;gap:12px;margin-bottom:18px}
.echo-set .modes{display:flex;flex-wrap:wrap;gap:8px}
.echo-set .modes label{display:flex;align-items:center;gap:8px;padding:9px 12px;border-radius:10px;border:1px solid var(--line,#3a3836);cursor:pointer;font-size:13px}
.echo-set .modes label:has(input:checked){border-color:var(--accent,#e0805f);color:var(--text,#e8e4dc)}
.echo-set .modes input{accent-color:var(--accent,#e0805f)}
.echo-set .row{display:flex;flex-wrap:wrap;align-items:center;gap:10px;font-size:13px}
.echo-set select{font:inherit;font-size:13px;padding:7px 10px;border-radius:9px;border:1px solid var(--line,#3a3836);background:var(--bg,#1f1e1c);color:var(--text,#e8e4dc);max-width:100%}
.echo-set .ex{display:flex;flex-wrap:wrap;gap:6px}
.echo-set .ex span{padding:4px 10px;border-radius:999px;background:var(--raised,#262522);border:1px solid var(--line,#3a3836);font-size:12px;color:var(--soft,#b8b2a8)}
.echo-set small{color:var(--muted,#9a958c);line-height:1.5}
.echo-set button[data-echo-test]{font:inherit;font-size:13px;padding:7px 12px;border-radius:9px;border:1px solid var(--line,#3a3836);background:transparent;color:var(--text,#e8e4dc);cursor:pointer}
.echo-set button[data-echo-test]:hover{border-color:var(--accent,#e0805f)}
.echo-set .meter{flex:1;min-width:120px;height:6px;border-radius:3px;background:var(--line,#3a3836);overflow:hidden}
.echo-set .meter i{display:block;height:100%;width:0;background:var(--accent,#e0805f);transition:width .08s}
@media (prefers-reduced-motion:reduce){.echo-stage,.echo-orb{transition:none}}
`;
  const MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
  const TICK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  const HUH = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/></svg>';

  let cfg = null, sheet = null, btn = null, hideT = 0;

  /* ---------- the stage that shows what Echo is doing ---------- */
  let wave = { lvl: 0, target: 0, phase: 0, raf: 0, state: 'listen' };
  function ensureSheet(){
    if (sheet) return sheet;
    const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    sheet = document.createElement('div'); sheet.className = 'echo-stage'; sheet.setAttribute('role', 'status'); sheet.setAttribute('aria-live', 'polite');
    sheet.innerHTML = `<div class="echo-cap"></div><div class="echo-line"><canvas></canvas><div class="echo-orb"><i></i>${MIC}</div></div><button class="echo-x" type="button" aria-label="Close">×</button>`;
    sheet.querySelector('.echo-x').onclick = () => { cancel(); hide(); };
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && sheet.classList.contains('show')) { cancel(); hide(); } });
    document.body.appendChild(sheet);
    return sheet;
  }
  // the line either side of the orb: a calm wave that moves with your voice while listening
  function drawWave(){
    const cv = sheet.querySelector('canvas'), dpr = window.devicePixelRatio || 1;
    const w = cv.clientWidth, h = cv.clientHeight;
    if (cv.width !== w * dpr) { cv.width = w * dpr; cv.height = h * dpr; }
    const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
    const css = getComputedStyle(sheet);
    const col = wave.state === 'ok' ? (css.getPropertyValue('--ok').trim() || '#7fb98a') : wave.state === 'err' ? (css.getPropertyValue('--line').trim() || '#3a3836') : (css.getPropertyValue('--accent').trim() || '#e0805f');
    wave.lvl += (wave.target - wave.lvl) * 0.25; wave.phase += wave.state === 'think' ? 0.22 : 0.12;
    const mid = h / 2, gap = 40, amp = wave.state === 'listen' ? 4 + Math.min(1, wave.lvl * 9) * (h / 2 - 6) : wave.state === 'think' ? 5 : 0;
    for (const side of [-1, 1]) {
      const x0 = w / 2 + side * gap, x1 = side < 0 ? Math.max(16, w / 2 - 520) : Math.min(w - 16, w / 2 + 520);
      const grad = g.createLinearGradient(x0, 0, x1, 0); grad.addColorStop(0, col); grad.addColorStop(1, 'transparent');
      g.strokeStyle = grad; g.lineWidth = 2.4; g.lineCap = 'round'; g.beginPath();
      const len = Math.abs(x1 - x0);
      for (let d = 0; d <= len; d += 3) {
        const fade = Math.sin(Math.PI * Math.min(1, d / len)) ** 0.8;           // calm at both ends
        const y = mid + Math.sin(d / 22 - wave.phase) * amp * fade * (0.6 + 0.4 * Math.sin(d / 57 + wave.phase * 0.7));
        const x = x0 + side * d; d ? g.lineTo(x, y) : g.moveTo(x, y);
      }
      g.stroke();
    }
    wave.raf = sheet.classList.contains('show') ? requestAnimationFrame(drawWave) : 0;
  }
  function show(state, title, sub = '', heard = '', action = null){
    ensureSheet(); clearTimeout(hideT);
    sheet.className = 'echo-stage show ' + state; wave.state = state; if (state !== 'listen') wave.target = 0;
    sheet.querySelector('.echo-orb').innerHTML = `<i></i>${state === 'ok' ? TICK : state === 'err' ? HUH : MIC}`;
    sheet.querySelector('.echo-cap').innerHTML = `<b>${esc(title)}</b>${heard || sub ? `<small>${heard ? `<q>${esc(heard)}</q>` : ''}${heard && sub ? ' · ' : ''}${esc(sub)}</small>` : ''}${action ? `<button type="button" class="echo-go">${esc(action.label)}</button>` : ''}`;
    if (action) sheet.querySelector('.echo-go').onclick = () => { action.fn(); hide(); };
    if (btn) btn.classList.toggle('on', state === 'listen' || state === 'think');
    if (!wave.raf) wave.raf = requestAnimationFrame(drawWave);
  }
  function hide(after = 0){ clearTimeout(hideT); hideT = setTimeout(() => { if (sheet) sheet.classList.remove('show'); if (btn) btn.classList.remove('on'); }, after); }
  const level = (v) => {
    wave.target = v;
    if (sheet) { const o = sheet.querySelector('.echo-orb'); o.style.setProperty('--lvl', (1 + Math.min(0.35, v * 5)).toFixed(3)); o.style.setProperty('--glow', Math.min(30, v * 400).toFixed(0) + 'px'); }
  };

  function chime(up = true){
    try {
      const ac = new (window.AudioContext || window.webkitAudioContext)(), o = ac.createOscillator(), g = ac.createGain();
      o.frequency.setValueAtTime(up ? 660 : 880, ac.currentTime); o.frequency.linearRampToValueAtTime(up ? 880 : 660, ac.currentTime + 0.12);
      g.gain.setValueAtTime(0.0001, ac.currentTime); g.gain.exponentialRampToValueAtTime(0.12, ac.currentTime + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, ac.currentTime + 0.22);
      o.connect(g).connect(ac.destination); o.start(); o.stop(ac.currentTime + 0.25); setTimeout(() => ac.close(), 400);
    } catch {}
  }
  function speak(text){
    if (!S.speak || !text || !window.speechSynthesis) return;
    try { speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(text); u.rate = 1.05; speechSynthesis.speak(u); } catch {}
  }

  /* ---------- the microphone: 16 kHz, 16-bit, mono, which is what Echo listens to ---------- */
  const WORKLET = `class EchoCap extends AudioWorkletProcessor{process(i){const c=i[0]&&i[0][0];if(c)this.port.postMessage(c.slice(0));return true}}registerProcessor('echo-cap',EchoCap)`;
  let mic = null;          // { stream, ctx, onFrame }
  async function openMic(){
    if (mic) return mic;
    if (!window.isSecureContext || !navigator.mediaDevices) throw new Error('secure');
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { deviceId: S.mic ? { exact: S.mic } : undefined, echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = ctx.createMediaStreamSource(stream);
    const m = { stream, ctx, onFrame: null, carry: 0, acc: 0, n: 0 };
    const ratio = ctx.sampleRate / 16000;
    const feed = (f32) => {                               // average down to 16 kHz, then to 16-bit
      const out = new Int16Array(Math.ceil(f32.length / ratio) + 1); let k = 0;
      for (let i = 0; i < f32.length; i++) {
        m.acc += f32[i]; m.n++; m.carry += 1;
        if (m.carry >= ratio) { m.carry -= ratio; const v = Math.max(-1, Math.min(1, m.acc / m.n)); out[k++] = v < 0 ? v * 0x8000 : v * 0x7fff; m.acc = 0; m.n = 0; }
      }
      if (m.onFrame && k) m.onFrame(out.subarray(0, k));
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
    show('listen', 'Listening…', 'Try “' + EXAMPLES[Math.floor(Math.random() * 4)] + '”');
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
        if (heard && quiet > 16000 * 0.9) { clearTimeout(limit); resolve('done'); }
        if (total > 16000 * 10) { clearTimeout(limit); resolve('done'); }
        if (!heard && total > 16000 * 6) { clearTimeout(limit); resolve('nothing'); }
      };
    });
    m.onFrame = null; stopNow = null; level(0);
    if (S.mode !== 'wake') closeMic();
    if (why === 'cancel') { busy = false; resumeWake(); return; }
    if (why === 'nothing') { busy = false; show('err', 'I didn’t hear anything', 'Check the microphone in Settings › Voice.'); hide(4000); resumeWake(); return; }
    show('think', 'Working it out…');
    let intent;
    try {
      const r = await fetch('/api/echo/recognize', { method: 'POST', headers: { ...cfg.headers(), 'Content-Type': 'application/octet-stream' }, body: join(parts).buffer });
      intent = await r.json();
      if (!r.ok) throw new Error(intent.error || 'Echo isn’t answering');
    } catch (e) {
      busy = false; show('err', 'Echo isn’t answering', e.message === 'Failed to fetch' ? 'Check the Mythstead PC is on.' : e.message); hide(5000); resumeWake(); return;
    }
    await act(intent);
    busy = false; resumeWake();
  }

  async function act(intent){
    if (intent.action === 'none') {
      show('err', intent.say || 'Sorry, I didn’t catch that.', 'Try “' + EXAMPLES[Math.floor(Math.random() * EXAMPLES.length)] + '”', intent.heard);
      speak(intent.say); hide(6000); return;
    }
    let res;
    try { res = (await cfg.run(intent)) || {}; } catch (e) { res = { ok: false, say: e.message || 'That didn’t work.' }; }
    const say = res.say || intent.say || 'Done.';
    if (res.tap) { show('ok', say, res.sub || '', intent.heard, res.tap); hide(12000); return; }
    show(res.ok === false ? 'err' : 'ok', say, res.sub || '', intent.heard);
    speak(say); hide(res.ok === false ? 6000 : 3500);
  }

  /* ---------- "Hey Olympus": listen for just that phrase while this page is open ---------- */
  let wakeOn = false, wakePaused = false, session = Math.random().toString(36).slice(2, 12), ring = [];
  async function startWake(){
    if (wakeOn || S.mode !== 'wake' || document.visibilityState !== 'visible') return;
    let m; try { m = await openMic(); } catch { return; }
    wakeOn = true; if (btn) { btn.classList.add('wake'); btn.title = 'Listening for “Hey Olympus”. Or press to talk.'; }
    let pending = [], sending = false;
    m.onFrame = (f) => {
      ring.push(f); let n = ring.reduce((t, p) => t + p.length, 0);
      while (n > 16000 * 1.6) { n -= ring[0].length; ring.shift(); }        // the last 1.6 s, for what comes right after the wake word
      if (wakePaused) return;
      pending.push(f);
      if (!sending && pending.reduce((t, p) => t + p.length, 0) >= 16000 * 0.3) send();
    };
    async function send(){
      sending = true; const chunk = join(pending); pending = [];
      try {
        const r = await fetch('/api/echo/wake?session=' + session, { method: 'POST', headers: { ...cfg.headers(), 'Content-Type': 'application/octet-stream' }, body: chunk.buffer });
        const j = await r.json();
        if (j.wake && !busy) {
          // keep the last second: what you said straight after "Hey Olympus" may already be in it
          chime(true); const pre = []; let n = 0;
          for (let k = ring.length - 1; k >= 0 && n < 16000 * 1.0; k--) { pre.unshift(ring[k]); n += ring[k].length; }
          ring = []; listen(pre);
        }
      } catch {}
      sending = false;
    }
  }
  function stopWake(){ wakeOn = false; if (mic) mic.onFrame = null; if (btn) { btn.classList.remove('wake'); btn.title = 'Talk to Echo'; } if (!busy) closeMic(); }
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
      <div class="row"><label><input type="checkbox" data-echo-speak ${S.speak ? 'checked' : ''}> Say the answer out loud</label></div>
      <div class="row">Microphone <select data-echo-mic><option value="">Default microphone</option></select>
        <button type="button" data-echo-test>Test</button><span class="meter"><i></i></span></div>
      <div><small>Things to say:</small><div class="ex">${EXAMPLES.map(e => `<span>${esc(e)}</span>`).join('')}</div></div>
    </div>`;
  }
  async function bindSettings(root){
    root.querySelectorAll('[name=echoMode]').forEach(r => r.onchange = () => {
      S.mode = r.value; save(); applyMode();
      if (S.mode === 'wake') openMic().then(resumeWake).catch(() => {});
    });
    root.querySelector('[data-echo-speak]').onchange = (e) => { S.speak = e.target.checked; save(); };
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
  }
  function applyMode(){
    if (btn) btn.hidden = S.mode === 'off';
    if (S.mode === 'wake') resumeWake(); else stopWake();
  }

  /* ---------- set up on a page ---------- */
  function init(options){
    cfg = options; S = load();
    btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'echo-mic'; btn.innerHTML = MIC; btn.title = 'Talk to Echo'; btn.setAttribute('aria-label', 'Talk to Echo');
    btn.onclick = (e) => { e.preventDefault(); e.stopPropagation(); listen(); };
    ensureSheet();
    if (options.mount) options.mount.appendChild(btn);
    applyMode();
    // Alt+V talks, from anywhere on the page
    document.addEventListener('keydown', (e) => { if (e.altKey && (e.key === 'v' || e.key === 'V') && S.mode !== 'off') { e.preventDefault(); listen(); } });
    return api;
  }
  const api = { init, listen, act, settingsHtml, bindSettings, get mode(){ return S.mode; }, show, hide, speak };
  window.EchoUI = api;
})();
