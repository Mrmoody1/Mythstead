# SPDX-License-Identifier: GPL-3.0-or-later
"""Echo's voice: Kokoro speech, on this PC only.

This small program is its own work, under the GNU GPL v3 or later, because it uses phonemizer and espeak-ng
(both GPL-3.0) to turn words into sounds. The rest of Mythstead only talks to it over http on this PC.

  Kokoro-82M (the voice model and its voices): Apache-2.0, by hexgrad
  kokoro-onnx (runs it): MIT, by thewh1teagle
  phonemizer, espeak-ng: GPL-3.0

  GET  /info        → {"voices": [...]}            the voices it has
  POST /synthesize  {"text", "voice", "speed"} → WAV (24 kHz, 16-bit, with headroom so it never clips)
"""
import argparse
import io
import json
import re
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
from kokoro_onnx import Kokoro

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True)
ap.add_argument("--voices", required=True)
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=8092)
args = ap.parse_args()

KOKORO = Kokoro(args.model, args.voices)
VOICES = sorted(KOKORO.get_voices())
LOCK = threading.Lock()                       # one reply at a time: each one already uses every core


def wav_bytes(audio, rate):
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak > 0:
        audio = audio / peak * 0.5                # half the limit: room to spare, so loud never means crackly
    fade = min(len(audio) // 4, int(rate * 0.012))
    if fade:
        ramp = np.linspace(0, 1, fade)
        audio[:fade] *= ramp
        audio[-fade:] *= ramp[::-1]
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return out.getvalue()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/info":
            return self.send(200, json.dumps({"engine": "kokoro", "voices": VOICES}).encode())
        self.send(404, b"{}")

    def do_POST(self):
        if self.path != "/synthesize":
            return self.send(404, b"{}")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            msg = json.loads(self.rfile.read(n) if 0 < n < 20000 else b"{}")
            text = re.sub(r"\s+", " ", str(msg.get("text", ""))).strip()[:600]
            voice = str(msg.get("voice", "bm_daniel"))
            speed = min(1.4, max(0.7, float(msg.get("speed", 0.95))))
        except (ValueError, TypeError):
            return self.send(400, b'{"error": "bad request"}')
        if not text:
            return self.send(400, b'{"error": "nothing to say"}')
        if voice not in VOICES:
            voice = "bm_daniel" if "bm_daniel" in VOICES else VOICES[0]
        lang = "en-gb" if voice.startswith("b") else "en-us"
        try:
            with LOCK:
                audio, rate = KOKORO.create(text, voice=voice, speed=speed, lang=lang)
        except Exception as e:
            return self.send(500, json.dumps({"error": str(e)[:200]}).encode())
        self.send(200, wav_bytes(np.asarray(audio, dtype=np.float32), rate), "audio/wav")


ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
