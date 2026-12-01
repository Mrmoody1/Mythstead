# Mythstead: your own Olympus at home

Your own music, films, passwords and money, on one PC at home and on your phone anywhere.
No subscriptions, and your data stays with you.

**In this guide:** 1 What you get · 2 What you need · 3 Install · 4 After installing · 5 Adding music and films ·
6 Voice control · 7 More apps · 8 Updates · 9 Help · 10 What leaves your PC

<!-- windows -->
> **On Windows**, Mythstead runs inside Windows' own Linux, so the commands in this guide are typed in **PowerShell**
> with `wsl -d Mythstead --` in front. For example: `wsl -d Mythstead -- mythstead status`
<!-- /windows -->

## 1. What you get

**The main apps.** Setup asks about each one.

| App           | What it is                                                                                   |
|---------------|----------------------------------------------------------------------------------------------|
| **Olympus**   | The home screen: everything at a glance, phone alerts and backups                            |
| **Apollo**    | Music: every song you own, with offline downloads, lyrics and playlists                      |
| **Phantasos** | Films and shows, with offline downloads, casting to the TV and watch-together                |
| **Cerberus**  | Passwords, with the Bitwarden apps on your phone and browser                                 |
| **Chrysos**   | Your budget (bank statements sorted for you, bills ticked off) and investments (Trading 212) |
| **Echo**      | Voice control for music and films: "play some Oasis"                                         |
| **Kronos**    | Nightly, encrypted backups to USB drives, hard drives and clouds                             |

**The extras.** Pick them during setup, or add them any time later.

| App           | What it is                                                          |
|---------------|---------------------------------------------------------------------|
| **Mnemosyne** | Photos: your phone's photos backed up to your PC                    |
| **Clio**      | Audiobooks, e-books and podcasts, with a reader and a sleep timer   |
| **Aegis**     | Blocks ads, trackers and scam sites on your phone, wherever you are |
| **Athena**    | Letters, bills and scans, searchable by any word                    |
| **Hermes**    | Your own Drive, synced to your phone and computers                  |
| **Hestia**    | Smart home: lights, plugs and heating in one place                  |

**Built into Olympus**, nothing to install: **Argus** (drive health and temperatures), **Performance** (what's
slowing the PC, power modes, a safe clean-up), **Iris** (your home network and internet speed) and **Talos**
(a security check every 6 hours that only looks, never changes anything).

## 2. What you need

<!-- linux -->
- **A 64-bit PC with Linux Mint or Ubuntu** (desktop or server).
  Tested on Linux Mint 22 and Ubuntu Server 24.04. Should work, not tested yet: Ubuntu 22.04, Linux Mint 21,
  Debian 12, and a Raspberry Pi 4 or 5 with Raspberry Pi OS (64-bit). If you try one of these, run
  `mythstead selftest` and tell us how it went. Fedora, Arch and other families aren't supported.
- **Disk:** about 10 GB for the apps, plus room for your music, films and photos.
<!-- /linux -->
<!-- windows -->
- **Windows 11** (64-bit). Windows 10 22H2 should work, but isn't tested yet.
- **Virtualisation switched on.** It is on most PCs from the last few years, and setup tells you if not.
- **Disk:** 20 GB free on C:, plus room for your music, films and photos.
- **Antivirus:** tested with Windows Defender. Others (Avast, AVG, Norton, McAfee and the like) may block setup.
  If setup stops, pause the antivirus, run Mythstead Setup again, and turn it back on afterwards.
<!-- /windows -->
- **A free Tailscale account.** It's how your phone reaches the PC securely; setup walks you through it.
- **Somewhere for backups:** a second drive or a USB drive (strongly recommended), and/or a cloud.
- **Your own music and films.**

**How much memory?** Any 64-bit PC from the last ten years or so will do. Memory matters most:

<!-- linux -->
| What you install                                     | Memory                       | For example                             |
|------------------------------------------------------|------------------------------|-----------------------------------------|
| Music, films, passwords and budget                   | 4 GB works, 8 GB comfortable | An old laptop or a mini PC              |
| Plus voice control, investments, Athena, Clio, Aegis | 8 GB                         | A typical mini PC (Intel N100 and such) |
| Everything, including photos and your Drive          | 16 GB                        | A desktop, or a mini PC with 16 GB      |
<!-- /linux -->
<!-- windows -->
| What you install                                     | Memory        |
|------------------------------------------------------|---------------|
| Music, films, passwords and budget                   | 8 GB          |
| Plus voice control, investments, Athena, Clio, Aegis | 12 GB         |
| Everything, including photos and your Drive          | 16 GB or more |

Windows needs its own share, so these are about 4 GB more than on Linux. With 4 GB, Mythstead runs, but slowly:
setup warns you and suggests leaving the heavy apps (photos, Drive, voice control, investments) out.
<!-- /windows -->

Setup adds up what you choose and tells you if it's too much for the PC. Roughly, while running: Olympus 0.4 GB ·
Apollo 0.2 · Phantasos 0.6 · Cerberus 0.1 · Chrysos budget 0.1 · investments 0.7 · Echo 1 · Mnemosyne 2.5 ·
Hermes 0.9 · Hestia 0.5 · Clio 0.25 · Athena 0.15 · Aegis 0.1.

**Good to know**

- **Films on phones:** a PC with an Intel processor from 2017 onwards converts films for phones far more easily.
  Playing on a TV or a computer usually needs no converting at all.
- **Left on all day:** a mini PC uses about as much electricity as a light bulb (6-15 W). Voice control and
  investments are the heavy ones: leave them out on a small PC and add them later
  (`mythstead add echo`, `mythstead add investments`).

## 3. Install

<!-- linux -->
1. **Unzip** the download (right-click it › Extract Here).
2. **Open a terminal** in the `mythstead-x.y.z` folder it makes (open the folder, right-click an empty space ›
   Open in Terminal).
3. **Run:**
   ```bash
   bash install.sh
   ```
4. **Answer the questions**, and sign in to Tailscale when its link appears.

On a PC with no screen (a server you reach over SSH), it's one line:
```bash
unzip mythstead-x.y.z.zip && cd mythstead-x.y.z && bash install.sh
```

**What setup asks**, so you can have it ready:

- Which apps you want (Y or N for each).
- Where your music and films go (press Enter for `/srv/media`).
- A username and password for your Mythstead account: one sign-in for Olympus, music, films and budget.
- Where backups go: a folder on a second drive. Leave it empty to add a drive or a cloud later in Olympus.
- A few extras ask their own question while they install (Hermes and Aegis passwords, whether this PC is
  always on).

**What happens next.** Setup runs in 4 parts: getting this PC ready, your choices, setting up the apps (the long
part: 15-30 minutes, mostly downloading) and finishing off. At the end it shows your apps' addresses, a QR code
for your phone, your next steps, and an emergency kit list to copy onto paper. It's all saved in
`~/mythstead/WELCOME.txt`, and `mythstead welcome` shows it again.

You can run `bash install.sh` again any time. Your settings and data are kept.
<!-- /linux -->
<!-- windows -->
1. **Unzip** `mythstead-windows-x.y.z.zip` (right-click it › Extract All) and double-click **Mythstead Setup**.
2. If Windows shows "Windows protected your PC", click **More info › Run anyway**. (Mythstead is from a small
   independent seller without a paid signing certificate.)
3. Click **Yes** when Windows asks for permission. The first time, Windows may restart once; setup carries on by
   itself afterwards.
4. **The setup page opens in your browser.** Choose your apps, a folder and a password, and follow it to the end.
   It takes about 20-30 minutes, mostly downloading.

Mythstead runs in Windows' built-in Linux (WSL), hidden, whenever you're signed in to Windows. Open **Olympus**
from the Start menu or your desktop.
<!-- /windows -->

## 4. After installing

1. **On your phone:** install the **Tailscale** app and sign in with the same account. Then open Olympus's phone
   address (or scan the QR code setup showed you) and add it to your home screen.
2. **Open Olympus and sign in.** Its Getting started card walks you through the rest.
3. **Add a backup place** in Olympus › Settings › Backups, if you didn't choose one during setup. Nothing is backed
   up until you do.
4. **Passwords:** open Cerberus, create your account with its own master password, then run
   `mythstead cerberus-lock` so nobody else can make one.
5. **Fill in your emergency kit** (`docs/emergency-kit.md`) on paper, and keep it away from the PC. Some of these
   passwords can't be reset.

**Handy commands:**

```bash
mythstead status          # what's running, with addresses
mythstead welcome         # your addresses and next steps again
mythstead selftest        # checks everything in about a minute
mythstead backup          # back up now
mythstead add             # add more apps
mythstead trading212      # connect Trading 212 to your investments
mythstead help            # everything else
```

**Running it on a home server.** The best home for Mythstead is a small PC that's on all the time.
`docs/home-server.md` walks through all of it: installing Ubuntu Server, putting Mythstead on it from your main PC,
moving your library across (`mythstead move`), and showing your main PC in Olympus (Settings › PCs).

## 5. Adding music and films

<!-- linux -->
Everything goes in the **inbox** inside your media folder: `/srv/media/inbox`, unless you chose another folder.
<!-- /linux -->
<!-- windows -->
Everything goes in the **inbox** inside your media folder: `C:\Mythstead\inbox`, or the drive you chose.
<!-- /windows -->
You can also drag files onto the **Drop films, music or books here** box in Olympus, or use **Share › Olympus** on
an Android phone. Every 5 minutes Mythstead works out what each file is, names it and files it, and your phone
gets an alert.

**Films and shows**, named however they came:

```
The.Matrix.1999.1080p.BluRay.mkv   →  movies/The Matrix (1999)/The Matrix (1999).mkv
breaking.bad.s02e05.720p.mkv       →  shows/Breaking Bad/Season 02/Breaking Bad S02E05.mkv
```

Subtitles with the same name go with them. Nothing is ever deleted or overwritten. Anything it can't work out
stays in the inbox: rename it like `Film Name (2014).mkv` or `Show Name S01E02.mkv` and it's picked up next time.
To file straight away, or preview first: `mythstead tidy` or `mythstead tidy --dry-run`.

**Music:** songs and whole albums are filed as `music/Artist/Album/01 Song.mp3`, from the songs' own details.
Songs with no details (from a download site, say) are worked out on your PC from their file names and the songs
around them; anything it can't be sure of waits for **Say what it is** in Olympus, with its best guess filled in.
Fixed a song's details yourself? `mythstead music --fix "path/to/song.mp3"` files it again.

Online song naming, lyrics and album covers are optional, and off until you turn them on in
**Olympus › Settings › Music**.

New things appear in Apollo and Phantasos within a few minutes. To check straight away, click **Scan for new
media** in Olympus.

## 6. Voice control (Echo)

Press the **microphone** next to the search bar in Olympus, Apollo or Phantasos (or Alt+V) and say what you want:

- "Play my morning playlist", "play some Daft Punk", "shuffle my music"
- "Put on Dune", "watch Severance", "next episode"
- "Pause", "next song", "turn it up", "what's playing?"
- "Open passwords", "scan for new media"

**Screens:** in Olympus › Settings › Voice, name a device ("Living room"), then send things to it from anywhere:
"put on Dune in the living room", "pause in the kitchen", "play this in the living room".

**Your own words:** also in Settings › Voice, make "bedtime" mean "play my sleep playlist in the bedroom".

Echo answers out loud in a natural British voice (Daniel), with other voices to choose from, or add your own, in
Settings › Voice. You can also switch on **"Hey Olympus"** to talk without pressing anything.

Everything Echo hears stays on your PC: it uses the open-source Vosk recogniser and Kokoro voices, and nothing goes
online. On a phone, open the apps on their Tailscale (https) address, because browsers only allow the microphone
on secure pages.

## 7. More apps

Add an extra any time. Each one shows up in Olympus, works on your phone and is included in the backups:

```bash
mythstead add mnemosyne   # photos (built on Immich)
mythstead add clio        # audiobooks, e-books and podcasts (on Audiobookshelf)
mythstead add aegis       # ad and tracker blocking (on AdGuard Home)
mythstead add athena      # letters, bills and scans
mythstead add hermes      # your own Drive (on Nextcloud)
mythstead add hestia      # smart home (on Home Assistant); then: mythstead hestia-connect
```

<!-- windows -->
On Windows you can also tick them by running **Mythstead Setup** again from the Start menu.
<!-- /windows -->

**Aegis** needs switching on for your devices once: Olympus › Aegis › Your devices & setup shows both ways (one
Tailscale setting for an always-on server, or `mythstead aegis-switch` for a PC that gets turned off). YouTube's
own ads can't be blocked this way.

## 8. Updates

**The apps** download their new versions by themselves each night. When some are ready, the Settings gear in
Olympus gets a dot: open **Settings › Apps** and tap **Update all**.

**Mythstead itself:** bug-fix updates for your version (1.0.1, 1.0.2…) are in the Shop post you bought from, and
members also get each new version (1.1, 1.2…) on Patreon.

<!-- linux -->
```bash
mythstead update ~/Downloads/mythstead-x.y.z.zip
```

It swaps in the new version and restarts the apps in a minute or two, with no questions, and your settings and data
are kept. If anything's not right afterwards, `mythstead rollback` puts the previous version back.
<!-- /linux -->
<!-- windows -->
Unzip the new version and double-click **Mythstead Setup**. It sees Mythstead is already there and just updates it,
keeping your settings and data.
<!-- /windows -->

## 9. Help

1. **`docs/troubleshooting.md`** covers the common problems: phones not loading sites, Tailscale, the firewall,
   films not filed, forgotten passwords.
2. **`mythstead selftest`** checks everything in about a minute and says what to do about anything wrong.
3. **`mythstead status`** shows what's running, and **`mythstead logs <app>`** shows why something stopped.
4. **Still stuck?** Run **`mythstead report`**: it makes one file with what support needs (no passwords in it).
   Email it to {{SUPPORT_EMAIL}} or message us on {{SUPPORT_URL}}. **REPORTING-A-PROBLEM.md** walks through it,
   and is also where to send ideas.

<!-- linux -->
**To remove Mythstead:** `mythstead uninstall`. Your media, backups and app data are kept (add `--everything` to
delete the app data too).
<!-- /linux -->
<!-- windows -->
**To remove Mythstead:** Settings › Apps › Installed apps › Mythstead › Uninstall. Your media folder and backups
are kept.
<!-- /windows -->

## 10. What leaves your PC

Your music, films, photos, passwords, money and documents stay on your PC. Only these go online:

- **Tailscale**, so your phone can reach the PC. It connects your devices directly; Tailscale's own service only
  helps them find each other.
- **App downloads**, from each app's official source, when you install or update.
- **A daily version check:** Olympus fetches one small file to see if a new Mythstead is out. Nothing about you or
  your PC is sent.
- **Only if you turn them on** (all off at first): song lyrics, album covers and song naming, speed tests, and
  backups to a cloud you choose.

## Licence and credits

Mythstead is licensed for personal use; see [LICENSE.txt](LICENSE.txt). It sets up excellent open-source projects
from their official sources, listed in [CREDITS.md](CREDITS.md). Not affiliated with any of them.
