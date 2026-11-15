# Credits

Mythstead is the layer on top: the home screen (Olympus), the music and film apps (Apollo and Phantasos), the money sync, the password setup, the backups and the installer that ties them together.

The heavy lifting is done by these excellent free and open-source projects. **They aren't part of Mythstead and aren't sold with it.** The installer downloads each one from its official source on your computer, and each is used under its own licence. Mythstead is not affiliated with, or endorsed by, any of them.

| Project | What it does in Mythstead | Licence | Official source |
| --- | --- | --- | --- |
| [Navidrome](https://www.navidrome.org) | The music server behind Apollo | GPL-3.0 | github.com/navidrome/navidrome |
| [Jellyfin](https://jellyfin.org) | The film server behind Phantasos | GPL-2.0 | repo.jellyfin.org |
| [Vaultwarden](https://github.com/dani-garcia/vaultwarden) | The password server behind Cerberus (works with the Bitwarden apps) | AGPL-3.0 | Docker Hub: vaultwarden/server |
| [Ghostfolio](https://ghostfol.io) | Investments, in Chrysos | AGPL-3.0 | Docker Hub: ghostfolio/ghostfolio |
| [PostgreSQL](https://www.postgresql.org) | Database used by Ghostfolio | PostgreSQL Licence | Docker Hub official image |
| [ntfy](https://ntfy.sh) | Phone alerts | Apache-2.0 / GPL-2.0 | Docker Hub: binwiederhier/ntfy |
| [restic](https://restic.net) | Encrypted backups | BSD-2-Clause | github.com/restic/restic |
| [rclone](https://rclone.org) | Sends backups to the cloud you choose | MIT | downloads.rclone.org |
| [Tailscale](https://tailscale.com) | Reaching your PC from your phone | BSD-3-Clause (client) | tailscale.com |
| [Docker](https://www.docker.com) | Runs the password, money and optional apps | Apache-2.0 | your system's packages |
| [Immich](https://immich.app) | Photos, behind Mnemosyne (optional) | AGPL-3.0 | ghcr.io/immich-app |
| [Audiobookshelf](https://www.audiobookshelf.org) | Audiobooks, e-books and podcasts, behind Clio (optional) | GPL-3.0 | ghcr.io/advplyr/audiobookshelf |
| [AdGuard Home](https://adguard.com/adguard-home/overview.html) | Ad and tracker blocking, behind Aegis (optional) | GPL-3.0 | github.com/AdguardTeam/AdGuardHome |
| [OCRmyPDF](https://ocrmypdf.readthedocs.io) | Reads the words on scanned pages, for Athena (run as a separate program) | MPL-2.0 | Ubuntu/Debian package |
| [Tesseract](https://github.com/tesseract-ocr/tesseract) | The text recognition OCRmyPDF uses | Apache-2.0 | Ubuntu/Debian package |
| [Poppler](https://poppler.freedesktop.org) (pdftotext, pdftoppm) | A PDF's words and page pictures, for Athena (run as separate programs) | GPL-2.0/3.0 | Ubuntu/Debian package |
| [img2pdf](https://gitlab.mister-muffin.de/josch/img2pdf) | Photos of pages into one PDF, for Athena (run as a separate program) | LGPL-3.0 | Ubuntu/Debian package |
| [Paperless-ngx](https://docs.paperless-ngx.com) | Only to move documents across from the older Athena, if you had it | GPL-3.0 | ghcr.io/paperless-ngx |
| [Nextcloud](https://nextcloud.com) | Syncing and share links under Hermes (optional; Hermes talks to it as a separate program) | AGPL-3.0 | Docker Hub: nextcloud |
| [Home Assistant](https://www.home-assistant.io) | Smart home, behind Hestia (optional) | Apache-2.0 | ghcr.io/home-assistant |
| [Valkey](https://valkey.io) | Cache used by Hermes and by Ghostfolio in Chrysos | BSD-3-Clause | Docker Hub official image |
| [Vosk](https://alphacephei.com/vosk/) and its small English model | Hears voice commands for Echo (voice control), on your PC only | Apache-2.0 | PyPI: vosk, alphacephei.com/vosk/models |
| [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (model and voices, by hexgrad) | Echo's main voice (Daniel by default, plus other British and American voices), on your PC only | Apache-2.0 | GitHub: thewh1teagle/kokoro-onnx releases (model-files-v1.0) |
| [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) | Runs Kokoro | MIT | PyPI: kokoro-onnx |
| [phonemizer](https://github.com/bootphon/phonemizer), [espeak-ng](https://github.com/espeak-ng/espeak-ng) | Turn words into sounds for Kokoro. Used only by Echo's voice program (apps/echo/voice/kokoro_server.py, GPL-3.0-or-later), a separate program that Mythstead talks to over http | GPL-3.0 | PyPI (installed with kokoro-onnx) |
| [Piper](https://github.com/OHF-Voice/piper1-gpl) | Echo's other voices (More voices, your own voice), on your PC only. Runs as its own program (not part of Mythstead's code) | GPL-3.0 | PyPI: piper-tts |
| Piper voice "Cori" (en_GB-cori) | Echo's fallback voice. Trained on public-domain LibriVox recordings | MIT (voice model) | huggingface.co/rhasspy/piper-voices |
| Piper voice "Northern English Male" (en_GB-northern_english_male) | Echo's other voice. Trained on Google's "Open-source multi-speaker corpora of the English accents in the British Isles" | CC BY-SA 4.0 | huggingface.co/rhasspy/piper-voices |
| [Chromaprint](https://acoustid.org/chromaprint) (fpcalc) | Lets Lyra tell, on your PC, when a song with no details sounds the same as one you have. Nothing is sent anywhere | LGPL-2.1+ | your system's packages |
| [FFmpeg](https://ffmpeg.org) (ffmpeg, ffprobe) | Reads and writes songs' details for Lyra, converts pictures for Athena, video for Phantasos (run as separate programs) | LGPL-2.1+ / GPL (Ubuntu's build) | your system's packages |
| System tools: curl, rsync, qrencode, smartmontools, arp-scan, iputils, iw, Avahi, NetHogs, power-profiles-daemon, Python 3 | The installer's basics, Argus drive health, Iris's network scan, Performance | Open-source (GPL, LGPL, MIT-style, PSF) | your system's packages |
| [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) | QR codes in Olympus's settings (included) | MIT | see docs/THIRD_PARTY_NOTICES.md |
| [hls.js](https://github.com/video-dev/hls.js) | Video playback inside Phantasos (included) | Apache-2.0 | see docs/THIRD_PARTY_NOTICES.md |
| [epub.js](https://github.com/futurepress/epub.js) | The e-book reader inside Clio (included) | BSD-2-Clause | see docs/THIRD_PARTY_NOTICES.md |
| [JSZip](https://github.com/Stuk/jszip) | Opens e-pub files for Clio's reader (included) | MIT (dual MIT / GPL-3.0; used under MIT) | see docs/THIRD_PARTY_NOTICES.md |
| [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) | The typeface every Mythstead app uses (included, so no page asks an outside server for it) | SIL Open Font License 1.1 | see docs/THIRD_PARTY_NOTICES.md |

**Recommended, not included:**

- **[Odysseus](https://odysseus-dev.github.io/odysseus)**, an AI workspace by PewDiePie and contributors ([source](https://github.com/odysseus-dev/odysseus), AGPL-3.0-or-later). If you install it yourself, Olympus shows it and links to it. Mythstead never installs, changes or sells it.

**Optional online extras, off unless you turn them on** (Olympus › Settings › Music, or `mythstead music --online`). Lyra, the music tidier, never needs them. When on, only a song's artist, name, album and length are sent:

- **[LRCLIB](https://lrclib.net)**, a free lyrics library: lyrics for songs that have none saved.
- **[MusicBrainz](https://musicbrainz.org)** and the **[Cover Art Archive](https://coverartarchive.org)**: covers for albums that have none, and (if you turn it on) naming songs that come with no details. LRCLIB, MusicBrainz and the Cover Art Archive have their own terms, and Mythstead isn't affiliated with any of them.

**Trademarks:** Bitwarden, Jellyfin, Trading 212, Moneybox and other names belong to their owners. They're mentioned only to say what Mythstead works with.

*Before launch: check each licence on its official page; they can change.*
