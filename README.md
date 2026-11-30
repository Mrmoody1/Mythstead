# Mythstead: your own Olympus at home

Your own music, films, passwords and money tracker, running on one PC at home and reachable from your phone anywhere. No subscriptions, and your data stays with you.

| App | What it is |
| --- | --- |
| **Olympus** | The home screen: everything at a glance, phone alerts, backups |
| **Apollo** | Your music home: every song you own, with offline downloads, lyrics and playlists |
| **Phantasos** | Your movie home: films and shows, with offline downloads, casting to the TV and watch-together |
| **Cerberus** | Password manager that works with the Bitwarden apps on your phone and browser |
| **Chrysos** | Your budget: monthly limits, bank statements (CSV/OFX/QIF) sorted for you, bills from Athena's letters ticked off when paid, quick add on your phone; plus investments with automatic Trading 212 sync |
| **Kronos** | Backups: nightly and encrypted, to any mix of USB drives, hard drives and clouds (Koofr is a good free one), managed in Olympus |

Built into Olympus, nothing extra to install:

| Tool | What it does |
| --- | --- |
| **Argus** | PC health: drive wear and failing-drive warnings, temperatures |
| **Performance** | What's slowing the PC, 30 days of history, power modes, a benchmark and a safe clean-up |
| **Iris** | Your home network: a map, every device named, what's slowing the internet, and optional speed tests |
| **Talos** | A security check every 6 hours: firewall, open ports, failed logins. It only looks; it never changes anything |

## What you need

- **Windows:** Windows 11 (64-bit; Windows 10 22H2 should work, see below), 8 GB of memory or more (4 GB runs, but slowly), 20 GB free on C:, virtualisation on (it is on most PCs from the last few years).
  Tested with Windows Defender. Other antivirus programs (Avast, AVG, Norton, McAfee and the like) may block setup: if it stops, pause the antivirus, run Mythstead Setup again, and turn it back on afterwards.
- **Linux:** a 64-bit PC running **Linux Mint** or **Ubuntu** (desktop or server), with at least 10 GB free.
- **Tested on:** Windows 11, Ubuntu Server 24.04 and Linux Mint 22. **Should work, not tested yet:** Windows 10 22H2, Ubuntu 22.04, Linux Mint 21, Debian 12, and Raspberry Pi 4/5 with Raspberry Pi OS (64-bit). If you try one of these, run `mythstead selftest` and tell us how it went. (Fedora, Arch and other families aren't supported.)
- A free **Tailscale** account. The installer sets it up; it's how your phone reaches the PC securely.
- Your own music and films.

**How much PC?** Any 64-bit PC from the last ten years or so will do; it doesn't need to be powerful. Memory is what matters most:

| Setup | Memory | Example |
|---|---|---|
| Music, films, passwords and budget | **4 GB** works, 8 GB is comfortable | An old laptop or a mini PC |
| Plus voice control, investments, Athena, Clio, Aegis | **8 GB** | A typical office mini PC (Intel N100 and the like) |
| Everything, including photos (Mnemosyne) and your Drive (Hermes) | **16 GB** | A desktop, or a mini PC with 16 GB |

Roughly what each part uses while it's running: Olympus and its checks 0.4 GB · Apollo 0.2 · Phantasos 0.6 (more while it converts a film for a phone) · Cerberus 0.1 · Chrysos budget 0.1 · Chrysos investments 0.7 · Echo voice control 1 · Mnemosyne 2.5 · Hermes 0.9 · Hestia 0.5 · Clio 0.25 · Athena 0.15 · Aegis 0.1. Add about 1.5 GB for Linux itself, or 3.5 GB on Windows. The installer adds up what you choose and tells you if it's too much for the PC.

**On Windows, add about 4 GB to each row**, because Windows itself needs its share: 8 GB for the main four apps, 12 GB with the extras, 16 GB or more for everything. With 4 GB, Windows and Mythstead run together, but slowly; Mythstead's setup warns you and suggests leaving the heavy apps (photos, Drive, voice control, investments) out.

**Disk:** about 10 GB for the apps themselves (20 GB on Windows), plus room for your music, films and photos. A second drive (or a USB drive) for the nightly backup is strongly recommended.

**Films on phones:** a PC with an Intel processor from 2017 onwards (Quick Sync) converts films for phones far more easily. Playing on a TV or a computer usually needs no converting at all.

**Left running all day:** a mini PC uses about as much electricity as a light bulb (6-15 W idle). Echo voice control and Chrysos investments are optional for this reason: leave them out on a small PC and add them later (`mythstead add echo`, `mythstead add investments`).

## What leaves your PC

Your music, films, photos, passwords, money and documents stay on your PC. Only these go online:

- **Tailscale**, so your phone can reach the PC. It connects your devices directly; Tailscale's own service only helps them find each other.
- **App downloads**, from each app's official source, when you install or update.
- **A daily version check**: Olympus fetches one small file to see if a new Mythstead is out. Nothing about you or your PC is sent.
- **Only if you turn them on** (all off at first): song lyrics, album covers and song naming (Olympus › Settings › Music), speed tests (Iris), and backups to a cloud you choose.

## Install on Windows 11

1. Unzip `mythstead-windows-x.y.z.zip` (right-click › Extract All) and double-click **Mythstead Setup**.
2. If Windows shows "Windows protected your PC", click **More info › Run anyway** (Mythstead is from a small independent seller without a paid signing certificate).
3. Click **Yes** when Windows asks for permission. The first time it may restart once, then carries on by itself.
4. The setup page opens in your browser: choose apps, a folder and a password. About 20–30 minutes.

Mythstead runs in Windows' built-in Linux (WSL), hidden, whenever you're signed in. Open **Olympus** from the Start menu. Remove it from **Settings › Apps › Installed apps**.

## Install on Linux

1. Unzip the download, open a terminal in the `mythstead-x.y.z` folder it makes, and run:
   ```bash
   bash install.sh
   ```
   On a PC with no desktop (a server you reach over SSH), do it all in one go:
   ```bash
   unzip mythstead-x.y.z.zip && cd mythstead-x.y.z && bash install.sh
   ```
2. Answer a few questions: which apps you want, where your media lives, and where backups go.
3. When it's done, it shows your addresses and a QR code for your phone. They're saved in `~/mythstead/WELCOME.txt`.

It takes 10–20 minutes, mostly downloading. You can run it again any time; your settings and data are kept.

## On a home server (a mini PC that's always on)

The best home for Mythstead is a small PC that's on all the time, with your main PC connected to it. **docs/home-server.md**
walks through all of it: installing Ubuntu Server on it, putting Mythstead on it with one command from your main PC
(`bash tools/server.sh send you@its-address`), moving your library across (`mythstead move`), showing your main PC and
Odysseus in Olympus, and the settings that keep it running. Olympus keeps the same list in **Settings › PCs**.

## After installing

Run `mythstead help` to see everything. The ones you'll use most:

```bash
mythstead status          # what's running, with addresses
mythstead cerberus-lock   # after creating your password account
mythstead trading212      # connect Trading 212 to your investments
mythstead backup          # back up now
mythstead update FILE     # install a new version from its zip
```

**Fill in your emergency kit** (`docs/emergency-kit.md`): print it, copy it into a notebook, or keep it in a password manager on another device. Some of these passwords can't be reset.

## Adding your music and films

Everything lives in your media folder (`/srv/media` unless you chose another).

**Films and shows:** drop them in `/srv/media/inbox`, named however they came. Every 5 minutes Mythstead works out what each one is, renames it and files it, and your phone gets an alert:

```
The.Matrix.1999.1080p.BluRay.mkv   →  movies/The Matrix (1999)/The Matrix (1999).mkv
breaking.bad.s02e05.720p.mkv       →  shows/Breaking Bad/Season 02/Breaking Bad S02E05.mkv
```

Subtitles with the same name go with them. Nothing is ever deleted or overwritten. Anything it can't work out stays in the inbox; rename it like `Film Name (2014).mkv` or `Show Name S01E02.mkv` and it's picked up next time. To do it straight away, or preview first: `mythstead tidy` or `mythstead tidy --dry-run`.

**Make new films appear by themselves (once):** run `mythstead tidy --connect`. It shows you how to make a Jellyfin API key and saves it on this PC only. After that the inbox tells Jellyfin straight away, so new things appear in a minute or two. Without it, click **Scan for new media** in Olympus; the phone alert reminds you.

**Music:** drop songs or whole albums in the same `/srv/media/inbox`. Every 5 minutes they're filed as `music/Artist/Album/01 Song.mp3` from the songs' own details. Songs with no details (from a download site, say) are worked out by Lyra on this PC, from the songs they came with, their file names ("Artist - Song.mp3") and your own library; anything it can't be sure of waits for **Say what it is** in Olympus, with its best guess filled in. Fixed a song's details? `mythstead music --fix "path/to/song.mp3"` files it again. Several songs with no artist? Name them all in one go with the **File all** box. Online song naming (looks songs with no details up on MusicBrainz by name, and files whole albums with their track numbers), online lyrics and album covers are optional and off until you turn them on in **Olympus › Settings › Music** (or `mythstead music --online identify on`). You can still copy albums straight into `/srv/media/music` too.

**From Olympus or your phone:** drag files onto the **Drop films, music or books here** box in Olympus, or use **Share → Olympus** on an Android phone. They go to the inbox and are filed straight away.

New things appear within a few minutes. To check straight away, click **Scan for new media** in Olympus.

## Voice control (Echo)

Press the **microphone** on the right of the search bar in Olympus, Apollo or Phantasos (or Alt+V) and say what you want:

- "Play my morning playlist", "play some Daft Punk", "play the album Abbey Road", "shuffle my music", "play my liked songs"
- "Put on Dune", "watch Severance", "put a film on", "next episode"
- "Pause", "next song", "go back", "turn it up", "what's playing?"
- "Open passwords", "scan for new media"

Music plays in Apollo and films in Phantasos; said in Olympus, it opens the right app if it isn't open.

**Screens.** In **Settings › Voice**, give a device a name, like "Living room" or "Room 1". Then send things to it from anywhere: "put on Dune in the living room", "play my morning playlist in the kitchen", "pause in room 1". To move what's playing, say "play this in the living room". The named screen needs Olympus, Apollo or Phantasos open; if only Olympus is open (on a TV, say), it switches to the right app and starts it.

**Your own words.** Also in **Settings › Voice**: add a word or phrase and what it does, like "bedtime" → "play my sleep playlist in the bedroom". They work on every screen.

Echo answers out loud in its own voice: **Daniel**, a calm, natural British voice, with other British and American voices to choose from in Settings › Voice. They run on your PC with the open-source Kokoro speech model (the first install or update downloads it once, about 120 MB), and long replies start speaking after the first sentence rather than at the end. If Kokoro isn't available, Echo uses the Piper voice Cori instead, and the music or film goes quieter while Echo talks. **More voices** in Settings › Voice adds any voice from Piper's free library (dozens of languages and accents) in one click, and **Add your own voice** takes a custom Piper voice (its .onnx and .onnx.json files), for example one trained on your own recordings. Library voices each have their own licence: check one before using it in anything you sell.

You can also switch on **"Hey Olympus"** to talk without pressing anything, choose the microphone, hide the text in the bar, and have the answer spoken back. "Hey Olympus" listens only while one of the apps is open and on screen.

Echo works on your PC only, with the open-source Vosk recogniser: what you say goes to your Mythstead PC and nowhere else. It knows the names in your own music and films, so it's quick even on a small PC. On a phone, open the apps on their Tailscale (https) address; browsers only allow the microphone on secure pages.

## Add more apps

Add any of these whenever you like. Each shows up in Olympus, works on your phone through Tailscale and is included in the backups:

| Command | Adds | Built on |
| --- | --- | --- |
| `mythstead add mnemosyne` | Photos: your phone's photos back up to your PC | Immich |
| `mythstead add clio` | Clio: audiobooks, e-books and podcasts in the same style as Apollo and Phantasos, with chapters, speed, a sleep timer, an e-book reader and podcast subscriptions. Your place is kept in step with the Audiobookshelf phone app. Books dropped onto Clio or into the inbox are filed for you | Audiobookshelf |
| `mythstead add aegis` | Blocks ads, trackers and scam sites on every device using Tailscale, with recommended settings switched on for you (encrypted lookups, daily-updated lists, a week of history). Olympus → Aegis → *Your devices & setup* shows which devices use it and how to switch it on: one Tailscale setting on an always-on server, or `mythstead aegis-switch` on a PC that gets turned off. (YouTube's own ads can't be blocked this way.) | AdGuard Home |
| `mythstead add athena` | Athena: letters, bills and scans. It reads every word (even on a photo), works out who each one is from, what it is, its date, and for bills how much and when; search any word, see what's coming up to pay, and scan with your phone. Mythstead's own app (it moves your documents across from Paperless if you had the older version) | OCRmyPDF, Tesseract |
| `mythstead add hermes` | Hermes: your own Drive, with phone and computer sync. Athena's letters and bills show up in it (Letters & bills), and files can be sent to Athena from it. `mythstead cleanup` removes what's no longer needed (the old Paperless, Nextcloud's sample files) | Hermes (ours) on top of Nextcloud |
| `mythstead add hestia` | Smart home; then `mythstead hestia-connect` puts your lights and plugs on Olympus | Home Assistant |

## Updates

**The apps:** new versions download by themselves each night. When some are ready, the Settings gear in Olympus gets a dot: open **Settings › Apps** and tap **Update all**. (Or `mythstead update-apps`.)

**Mythstead itself:** bug-fix updates for your version (1.0.1, 1.0.2…) are in the Shop post you bought from, and members also get each new version (1.1, 1.2…) on Patreon. Download the zip, then run `mythstead update ~/Downloads/mythstead-x.y.z.zip`. It only swaps in the new version and restarts the apps (no questions, nothing reinstalled, settings and data kept), and takes a minute or two. If anything's not right afterwards, `mythstead rollback` puts the previous version back. On Windows, unzip the new version and double-click **Mythstead Setup**: it sees Mythstead is already there and just updates it.

## Help

1. **`docs/troubleshooting.md`** covers the common problems: phones not loading sites, Tailscale, the firewall, films not filed, forgotten passwords.
2. **`mythstead selftest`** checks everything in about a minute and says what to do about anything wrong (on Windows: `wsl -d Mythstead -- mythstead selftest` in PowerShell).
3. **`mythstead status`** shows what's running, and **`mythstead logs <app>`** shows why something stopped.
4. **Still stuck?** Email {{SUPPORT_EMAIL}} or message us on {{SUPPORT_URL}}, with the report the self-test saves (`~/.mythstead/selftest-latest.txt`).

To remove Mythstead: `mythstead uninstall`. Your media, backups and app data are kept (add `--everything` to delete the app data too).

## Licence and credits

Mythstead is licensed for personal use; see [LICENSE.txt](LICENSE.txt). It sets up excellent open-source projects from their official sources, and they're listed in [CREDITS.md](CREDITS.md). Not affiliated with any of them.
