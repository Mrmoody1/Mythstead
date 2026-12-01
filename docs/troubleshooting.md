# Troubleshooting

The quick checks first, then the common problems. Each one says what you'll see, why, and the fix.

## Quick checks

```bash
mythstead selftest        # checks everything (apps, accounts, filing, backups, phone addresses) and says what to do
mythstead status          # what's running (● running  ○ stopped), with addresses
mythstead logs olympus    # the last 40 lines from one app: olympus, apollo, phantasos, navidrome, jellyfin…
mythstead report          # one file for support, with the self-test and logs (passwords taken out)
```

On Windows, open **Mythstead** from the Start menu's Terminal list, or run `wsl -d Mythstead` in a terminal, then type `mythstead selftest`.
Need help? Run `mythstead report` and send support the file it makes: REPORTING-A-PROBLEM.md has the steps.

In Olympus, a red dot in the sidebar means that app isn't answering. Argus, Iris and Talos explain their own problems in plain words, with the fix.

---

## Phones can't load any websites while Tailscale is on

**Why:** Aegis (ad blocking) answers your phone's web lookups. If it can't, nothing loads.

1. **Is the PC off, asleep or in Windows?** Then Aegis can't answer. Run `mythstead aegis-switch` once: from then on, Aegis steps aside by itself whenever the PC is off, and comes back when it's on.
2. **Quick fix right now:** in the Tailscale app on your phone, turn off **Use Tailscale DNS**. Websites load again (without ad blocking).
3. **PC is on but it still happens:** the firewall may be blocking it. Run:
   ```bash
   sudo ufw allow in on tailscale0 to any port 53
   ```

## YouTube still shows adverts

Aegis blocks adverts by name, and YouTube serves its adverts from the same addresses as the videos, so no DNS blocker can stop them. Use Firefox with the free **uBlock Origin** add-on on your phone and computer instead. Everything else (adverts in apps and websites, trackers) Aegis still blocks.

## My phone can't open the apps

**First, look at Olympus.** If an app's phone address wasn't ready during setup, Olympus shows a yellow box at the top saying which ones. Press **Fix it** (or **Check again**, if it asks you to switch something on in Tailscale first). From a terminal, `mythstead fix` does the same.

If that doesn't help:

1. Is **Tailscale on** on the phone, signed in to the **same account** as the PC?
2. Is the PC on? Run `tailscale status` on the PC; it should list your phone.
3. The very first time you open each address, it can take up to a minute while Tailscale gets its security certificate. Try again.
4. Still nothing: `sudo tailscale up` on the PC, then check https is on in the Tailscale admin page under **DNS › HTTPS Certificates**.

## A film or song didn't get filed

Anything Mythstead can't work out stays in the inbox, untouched.

1. See what it would do: `mythstead tidy --dry-run` (films) or `mythstead music --dry-run` (music).
2. Rename it plainly and it's picked up within 5 minutes:
   - Films: `Film Name (2014).mkv`
   - Shows: `Show Name S01E02.mkv`
3. Songs with no details: in Olympus, press **Say what it is** next to the song (Lyra fills in its best guess), or name the file `Artist - Song.mp3`.
4. A song filed wrongly: fix its details in Apollo (⋯ › Edit details), or fix them in the file and run `mythstead music --fix "path/to/song.mp3"`.

## New films don't appear in Phantasos

Click **Scan for new media** in Olympus. To make it happen by itself from now on, run `mythstead tidy --connect` once.

## I forgot a password

- **Your Mythstead account** (music, films, budget, extras): it's on your emergency kit.
- **Cerberus master password:** it can't be reset by anyone, by design. It's on your emergency kit. Without it the vault can't be opened; restoring a backup doesn't help either.
- **Olympus keeps asking me to sign in:** it remembers you per device and browser. Sign in again with your Mythstead account.
- Still locked out of an app: email support (below) and we'll walk you through it.

## An app says "not running"

1. Restart it from its own service:
   ```bash
   sudo systemctl restart olympus      # or apollo, phantasos, navidrome, jellyfin
   ```
2. Apps that run in Docker (Cerberus, Chrysos and the extras):
   ```bash
   cd /opt/cerberus && sudo docker compose restart    # use the app's folder: chrysos, clio, mnemosyne…
   ```
3. Still stopped: `mythstead logs <app>` shows why. Send that to support.

## "permission denied" from Docker just after installing

Your user was added to the Docker group during the install, which only counts after you log out and back in. Log out and in (or restart the PC) and run the command again.

## Backups say there's a problem

```bash
mythstead backup check    # checks the backups can be read
mythstead backup          # runs a backup now and shows any error
```

The usual causes: the backup drive was unplugged, or it's full. Kronos (in Olympus) shows the last good backup and where it went.

## Koofr won't connect

- Use an **app password** (Koofr › Preferences › Password › App passwords), not your Koofr account password.
- Confirm your email first: Koofr sends a link when you sign up.
- After a few wrong tries Koofr pauses sign-ins for about an hour. Wait, make a fresh app password, and try once.
- Olympus says backups aren't set up on this PC? Run  `mythstead backup-setup`  in a terminal on the PC; it can add Koofr as it goes.

## A song with no artist won't file

Songs from download sites often have no details inside, and a name like "big-love-2017-remaster" doesn't say who it's by.
Several at once: type the artist (and album) once in the **File all** box above them. Or turn on **Online song naming**
in Settings › Music: Lyra looks them up together on MusicBrainz and files whole albums. What it tried is in
`~/.mythstead/music-recognise.log`. Spare copies of songs you already have can be cleared with one button too.

## After moving to a new PC

- Every Mythstead command says which PC it's running on. "That's this PC" means you ran  `mythstead move from`  on the old
  PC: run it on the new one.
- Olympus lists what's left in **Settings › PCs › Finish moving**, and Settings › Phone shows each app's old and new address.
- Films say "isn't fully set up": press **Sign in to films** on the Phantasos tile.
- The full guide: docs/home-server.md.

## The server's address keeps changing, or two devices clash

Use its Tailscale name (`ssh you@server.<tailnet>.ts.net`, and the addresses Olympus shows); it never changes. A DHCP
reservation in your router fixes the home address too, but not through a Wi-Fi extender (it hides the server from the
router, and the reservation can catch the extender instead): plug the server's cable straight into the router, or
delete the reservation and restart the extender.

## The PC is slow, hot or nearly full

Open **Argus** (drive health and temperatures) and **Performance** (what's using the PC, history, clean-up) in Olympus. Clean-up only clears leftovers it can rebuild, never your files, and asks first.

## Voice control (Echo) doesn't work

- **"Voice needs a secure address":** on a phone, open Olympus, Apollo or Phantasos on its Tailscale address (https://…ts.net). Browsers only allow the microphone on secure pages or on the PC itself.
- **"Can't use the microphone":** allow the microphone for the page (the padlock or tune icon next to the address), then press the microphone again.
- **"I didn't hear anything":** pick the right microphone in **Settings › Voice** and press **Test**; the bar should move when you speak.
- **"Echo isn't answering":** run `mythstead status`. If Echo shows ○, run the setup again; it picks up where it left off.
- **It plays the wrong thing:** say the kind as well: "play the **playlist** Morning", "play the **album** Discovery", "play **songs by** Oasis", "put on the **film** Dune". New playlists, albums and films are known within 10 minutes.
- **It doesn't know my films:** sign in to your films in Phantasos (or in Olympus) once; Echo uses that sign-in to learn the titles.
- **"Nothing's open in the living room":** on that screen, open Olympus, Apollo or Phantasos and check its name in **Settings › Voice**. A screen that's asleep or has its browser closed can't be reached.
- **Echo talks in a different voice from Daniel, or in the browser's voice:** Echo's main voice (Kokoro) isn't running. Check it with `systemctl status echo-kokoro`, and run the update again if it says it isn't found (the first update downloads it, about 120 MB).
- **A short word keeps being misheard:** add it under **Your own words** with a longer phrase, for example "film night" → "put on Dune".

## Windows

- **"Windows protected your PC" when starting Mythstead Setup:** click **More info**, then **Run anyway**. Mythstead isn't signed with a paid certificate yet, so Windows doesn't recognise the publisher.
- **"Virtualisation is switched off":** restart the PC and open its BIOS (usually F2, F10, Del or Esc as it starts). Turn on *Intel Virtualization Technology / VT-x* or *SVM Mode / AMD-V*, save, and run Mythstead Setup again.
- **Olympus won't open after a restart:** sign in to Windows; Mythstead starts a few seconds later. If not, run **Mythstead Setup** from the Start menu: it repairs things without losing anything.
- **My phone can't reach it when I'm out:** the PC must be awake. Setup offers to stop it sleeping while plugged in; you can change this in **Settings › System › Power**.

## I'd like to start again

```bash
mythstead uninstall        # removes Mythstead; keeps your media, backups and app data
bash install.sh            # from the unzipped download: a fresh install picks your data back up
```

---

## Still stuck?

Run `mythstead report` and send support the file it makes (REPORTING-A-PROBLEM.md has the steps). The address is in the README and in **Olympus › Settings › Account › Help and support**. Never send passwords, keys or your emergency kit: support will never ask for them.

## Windows: Docker Desktop

Mythstead runs its own Docker inside its own system, with a private connection, so Docker Desktop can be installed alongside it, with or without its WSL integration for Mythstead.
Mythstead's Docker leaves the usual connection (`/run/docker.sock`) to Docker Desktop. Inside Mythstead's system, `docker ps` shows Mythstead's apps (its docker command uses the `mythstead` context). To use Docker Desktop's from there instead: `docker --context default ps`.
If Olympus or `mythstead selftest` ever says Docker Desktop has taken over Mythstead's Docker, run Mythstead Setup again: it puts Mythstead's own connection back.

## Windows: antivirus

Mythstead is tested with Windows Defender. Another antivirus (Avast, AVG, Norton, McAfee…) can block Setup's scripts, WSL's network or Tailscale.
If Setup stops, or the apps or phone addresses don't work afterwards: pause the antivirus, run Mythstead Setup again, then turn it back on.
If it blocks Mythstead again once it's back on, add an exception in the antivirus for `C:\Users\<you>\AppData\Local\Mythstead` and for `wsl.exe`.
