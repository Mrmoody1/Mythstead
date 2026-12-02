# What's new

## 1.0.1 (not released yet)
- **Chrysos:** "usual by now" for a past month no longer counts the first day of the next month (rent on the 1st made a month look dearer than it was).
- **Olympus:** the Apollo and Phantasos tiles line up exactly, whether or not something is playing.
- **Hermes:** the folder title lines up with the text under it, and free space over 1,000 GB shows in TB.
- **Athena:** no extra gap at the top of the home page when nothing has been read lately.

## 1.0.0 (the first release, 21 Nov 2026)
Everything below is in the first download.
- **Windows is a beta for now.** It installs and passes every check on Windows 11, but has been tried on fewer PCs than Linux. If anything goes wrong, run `mythstead selftest` (see docs/troubleshooting.md) and send the report it saves. Windows needs 8 GB of memory or more; with 4 GB it runs, but slowly. It's tested with Windows Defender: other antivirus programs may block setup (pause them while it runs).
- **Windows main PCs in Olympus:** with Mythstead on a server, a Windows PC can now show on the home screen too (CPU, temperature, memory, graphics, storage, drives' health, on or off) with its own Performance page. Settings › PCs › Add a PC gives a one-line install for PowerShell; it shows in Installed apps as *Mythstead PC report*.
- **Docker Desktop and Mythstead side by side (Windows):** Mythstead's Docker has its own private connection, so installing Docker Desktop (with its WSL integration on) no longer takes over Mythstead's backups, app updates and checks. Existing installs get it with this update.
- **`mythstead selftest`** checks everything in about a minute (apps, accounts, music filing, backups, phone addresses) and says what to do about anything wrong. One runs by itself a minute after setup.
- **After a restart**, apps that are still starting show amber "starting…" in Olympus for the first few minutes, and send no "is down" alerts to your phone.
- **Talos:** no longer flags Jellyfin's "find my films" signal (udp 7359) or the PC getting its address from the router (udp 68) as unknown programs.
- **Talos:** the "turn the firewall on" command now keeps SSH and Hestia's smart home devices working from your home network, so turning it on can't lock you out.
- **Moving to another PC:** the photo app's own store is no longer copied (your phone re-uploads your photos to the new PC), and a few files that can't be written no longer stop the move before your data loads.
- **Moving to another PC:** running `mythstead move from` on the old PC by mistake now stops with a clear message instead of moving the PC into itself.
- **Moving to another PC:** waits for your Drive to be ready before it looks for your files, and explains how to keep Odysseus on the old PC and show it in Olympus.
- **Backups:** Settings › Backups no longer says "Couldn't read the backup places" before your first backup.
- **Backups:** clearer messages when Koofr turns a sign-in down, including when it has paused sign-ins after too many tries.
- **Clearer setup:** it runs in four labelled parts, each app is one tidy block (downloads and other detail go to the install log), and it ends with your addresses, what to do on your phone, numbered next steps and every password for your emergency kit in one list.
- **README:** reorganised into numbered sections, with only the instructions for your download (Linux or Windows), and a one-line install for PCs with no desktop.
- **Music naming:** several songs that came with no artist get one box to name them all ("4 songs need an artist"), with an optional album, instead of one at a time. Song names taken from file names are tidied ("big love" → "Big Love").
- **Music naming, optional:** new **Online song naming** in Settings › Music (off until you turn it on). Songs with no details are looked up on MusicBrainz by their names, together, so twelve songs from one album are filed as that album, with track numbers. A song is only filed when at least two from the inbox agree on the artist; a lone song waits, with the likely artist filled in. Only the song names are sent.
- **Moving to another PC:** the films app's sign-in key and Lyra's settings now come across too, so Phantasos works straight after a move.
- **Your PCs in Olympus:** with Mythstead on a server (a mini PC, say), Olympus can show your other PCs too: CPU, temperature, memory, graphics, storage, and on or "off since 23:10". Add one in **Settings › PCs** (or `mythstead add-pc`): pick it from your Tailscale devices and paste the one line it gives you on that PC. Your main PC shows first, above the server; change the order or rename them there. The server's card is now called by its own name instead of "The PC".
- **Home server, guided:** a new guide, **docs/home-server.md**, covers a mini PC from the USB stick to a running server, and Olympus keeps the same steps in **Settings › PCs**.
  - `bash tools/server.sh send you@server` (or `mythstead server send`) from your main PC copies Mythstead to the server, gets it ready to run all day (updates, never sleeping, automatic security updates, SSH) and starts the installer there.
  - `mythstead server check` (and Settings › PCs) shows whether the server is ready to run all day, with how to fix each thing, including the BIOS power-on setting and Tailscale key expiry.
  - Olympus warns two weeks before Tailscale would sign the server out.
  - Servers with no desktop never go to sleep after installing.
- **Moving to another PC, clearer:** every step says which PC it's on. `move pack` sets up SSH on the old PC itself and prints the exact next line with its address. After the move, Olympus lists what's left (**Finish moving**), ticking off what it can see is done, and Settings › Phone shows each app's old and new address. New `mythstead move finish` on the old PC keeps its apps off for good and switches off its old addresses (Odysseus's stays).
- **Odysseus on another PC:** `mythstead add-workspace my-desktop` takes just that PC's name and finds the workspace on it, or tells you the one line to run there.
- **Online song naming files whole albums properly:** it reads the album's own track list, so every song lands on the studio album with its real name and track number, never on a compilation or a single by mistake.
- **Online song naming, steadier:** it asks MusicBrainz a little more slowly, keeps what each song name found for a week (so songs it asked about before still count with the others), and when MusicBrainz is busy the song says so and is looked up again on Lyra's next run.
- **Spare copies:** when several songs in the inbox are copies of ones you already have, one button clears them all out.
- **Backups:** on a PC where backups aren't set up yet, Settings › Backups now says so and gives the one command (`mythstead backup-setup`), instead of a Koofr form that couldn't work.
- **Help:** troubleshooting covers Koofr sign-ins, songs with no artist, after moving to a new PC, and address clashes with Wi-Fi extenders.
- **Moving to another PC:** if the old PC converted films with a graphics card the new PC hasn't got (an NVIDIA card, say), the move switches that off, so films play on phones straight away instead of "source not found".
- **Your PCs:** your other PC's card now shows its drives and their health too (read every 30 minutes, like the server's).
- **Your PCs:** your other PC's card has **Performance** too: what's using it right now, each core, the graphics card, its power mode (change it from Olympus) and clean-up. Power mode and clean-up run through the same tool as on the server, and the helper is allowed to run nothing else as administrator.
- **Installing on a server:** at the end, the installer lists your PCs on Tailscale and asks which one is your main PC, then gives you the one line to paste on it, so it shows in Olympus straight away. Olympus's Getting started has a "Your main PC" step on servers too (or "I only have this PC").
