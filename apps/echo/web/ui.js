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
.echo-sheet{position:fixed;left:50%;bottom:28px;z-index:200;transform:translate(-50%,24px);opacity:0;pointer-events:none;width:min(460px,calc(100vw - 32px));
  display:flex;align-items:center;gap:16px;padding:16px 18px;border-radius:20px;background:var(--panel,#2a2826);border:1px solid var(--line,#3a3836);
  box-shadow:0 18px 50px rgba(0,0,0,.45);color:var(--text,#e8e4dc);font:inherit;transition:opacity .18s,transform .18s}
.echo-sheet.show{opacity:1;transform:translate(-50%,0);pointer-events:auto}
.echo-orb{flex:none;width:52px;height:52px;border-radius:50%;display:grid;place-items:center;position:relative;background:color-mix(in srgb,var(--accent,#e0805f) 18%,transparent)}
.echo-orb i{position:absolute;inset:0;border-radius:50%;border:2px solid var(--accent,#e0805f);transform:scale(var(--lvl,1));opacity:.55;transition:transform .08s linear}
.echo-orb svg{width:22px;height:22px;color:var(--accent,#e0805f)}
.echo-sheet.think .echo-orb i{border-color:transparent;border-top-color:var(--accent,#e0805f);opacity:1;animation:echo-spin .8s linear infinite}
.echo-sheet.ok .echo-orb{background:color-mix(in srgb,var(--ok,#7fb98a) 20%,transparent)} .echo-sheet.ok .echo-orb svg,.echo-sheet.ok .echo-orb i{color:var(--ok,#7fb98a);border-color:var(--ok,#7fb98a)}
.echo-sheet.err .echo-orb i{opacity:0}
@keyframes echo-spin{to{transform:rotate(360deg)}}
.echo-txt{flex:1;min-width:0;display:flex;flex-direction:column;gap:3px}
.echo-txt b{font-size:15px;font-weight:600}
.echo-txt span{font-size:12.5px;color:var(--muted,#9a958c);overflow-wrap:anywhere}
.echo-txt q{font-size:13px;color:var(--soft,#b8b2a8);quotes:'“' '”'}
.echo-go{margin-top:6px;align-self:flex-start;padding:7px 14px;border-radius:10px;border:0;background:var(--accent,#e0805f);color:var(--accent-ink,#1f1e1c);font:inherit;font-weight:600;cursor:pointer}
.echo-x{flex:none;align-self:flex-start;width:28px;height:28px;border:0;border-radius:8px;background:transparent;color:var(--muted,#9a958c);font-size:18px;cursor:pointer}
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
@media (prefers-reduced-motion:reduce){.echo-orb i{transition:none}.echo-sheet{transition:none}}
`;
  const MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
  const TICK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  const HUH = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/></svg>';

  let cfg = null, sheet = null, btn = null, hideT = 0;

  /* ---------- the panel that shows what Echo is doing ---------- */
  function ensureSheet(){
    if (sheet) return sheet;
    const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    sheet = document.createElement('div'); sheet.className = 'echo-sheet'; sheet.setAttribute('role', 'status'); sheet.setAttribute('aria-live', 'polite');
    sheet.innerHTML = `<div class="echo-orb"><i></i>${MIC}</div><div class="echo-txt"></div><button class="echo-x" type="button" aria-label="Close">×</button>`;
    sheet.querySelector('.echo-x').onclick = () => { cancel(); hide(); };
    document.body.appendChild(sheet);
    return sheet;
  }
  function show(state, title, sub = '', heard = '', action = null){
    ensureSheet(); clearTimeout(hideT);
    sheet.className = 'echo-sheet show ' + state;
    sheet.querySelector('.echo-orb').innerHTML = `<i></i>${state === 'ok' ? TICK : state === 'err' ? HUH : MIC}`;
    sheet.querySelector('.echo-txt').innerHTML = `<b>${esc(title)}</b>${heard ? `<q>${esc(heard)}</q>` : ''}${sub ? `<span>${esc(sub)}</span>` : ''}${action ? `<button type="button" class="echo-go">${esc(action.label)}</button>` : ''}`;
    if (action) sheet.querySelector('.echo-go').onclick = () => { action.fn(); hide(); };
    if (btn) btn.classList.toggle('on', state === 'listen' || state === 'think');
  }
  function hide(after = 0){ clearTimeout(hideT); hideT = setTimeout(() => { if (sheet) sheet.classList.remove('show'); if (btn) btn.classList.remove('on'); }, after); }
  const level = (v) => { if (sheet) sheet.querySelector('.echo-orb').style.setProperty('--lvl', (1 + Math.min(0.45, v * 6)).toFixed(3)); };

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
    if (options.bottom) sheet.style.bottom = options.bottom + 'px';     // above a player bar
    applyMode();
    // Alt+V talks, from anywhere on the page
    document.addEventListener('keydown', (e) => { if (e.altKey && (e.key === 'v' || e.key === 'V') && S.mode !== 'off') { e.preventDefault(); listen(); } });
    return api;
  }
  const api = { init, listen, act, settingsHtml, bindSettings, get mode(){ return S.mode; }, show, hide, speak };
  window.EchoUI = api;
})();
