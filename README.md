# Mytheon: your own Olympus at home

Your own music, films, passwords and money tracker, running on one PC at home and reachable from your phone anywhere. No subscriptions, and your data stays with you.

| App | What it is |
| --- | --- |
| **Olympus** | The home screen: everything at a glance, phone alerts, backups |
| **Apollo** | Music, like Spotify, for the music you own, with offline downloads and lyrics |
| **Phantasos** | Films and shows, like Netflix, with offline downloads, casting to the TV and watch-together |
| **Cerberus** | Password manager that works with the Bitwarden apps on your phone and browser |
| **Chrysos** | Budget and investments, with automatic Trading 212 sync |
| **Backups** | Nightly, encrypted, to a second drive and/or free Koofr cloud |

## What you need

- A PC running **Linux Mint 21+** or **Ubuntu 22.04+** (64-bit), with at least 10 GB free.
- A free **Tailscale** account. The installer sets it up; it's how your phone reaches the PC securely.
- Your own music and films.

## Install

1. Unzip the download, open a terminal in that folder, and run:
   ```bash
   bash install.sh
   ```
2. Answer a few questions: which apps you want, where your media lives, and where backups go.
3. When it's done, it shows your addresses and a QR code for your phone. They're saved in `~/mytheon/WELCOME.txt`.

It takes 10–20 minutes, mostly downloading. You can run it again any time; your settings and data are kept.

## After installing

Run `mytheon help` to see everything. The ones you'll use most:

```bash
mytheon status          # what's running, with addresses
mytheon cerberus-lock   # after creating your password account
mytheon trading212      # connect Trading 212 to your investments
mytheon backup          # back up now
mytheon update FILE     # install a new version from its zip
```

**Print `docs/emergency-kit.md` and fill it in by hand.** Some of these passwords can't be reset.

## Updates

Download the new zip from Gumroad or Patreon, then run `mytheon update ~/Downloads/mytheon-x.y.z.zip`.

## Licence and credits

Mytheon is licensed for personal use; see [LICENSE.txt](LICENSE.txt). It sets up excellent open-source projects from their official sources, and they're listed in [CREDITS.md](CREDITS.md). Not affiliated with any of them.
