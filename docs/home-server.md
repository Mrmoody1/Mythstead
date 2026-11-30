# Mythstead on a home server

A small PC that's on all the time (a mini PC like a Beelink, an old laptop, or any spare PC) is the best home for
Mythstead: your music, films, passwords and backups are there whenever you want them, and your main PC can be off.

This guide covers everything in one place:

1. [Getting the server ready](#1-getting-the-server-ready) (installing Ubuntu on it)
2. [Putting Mythstead on it](#2-putting-mythstead-on-it) (one command from your main PC)
3. [Moving your library from your main PC](#3-moving-your-library-from-your-main-pc) (if Mythstead is on your main PC now)
4. [Connecting your main PC](#4-connecting-your-main-pc) (its card in Olympus, and Odysseus)
5. [Leaving it running](#5-leaving-it-running) (the settings only you can change)

Olympus has the same steps, and ticks them off as you go: **Settings › PCs**.

> **Which PC am I typing on?** Some steps are on the server, some on your main PC. Every Mythstead command says
> which PC it's running on, in yellow: `▶ On this PC: the SERVER (beelink)`. Your terminal's prompt shows it too:
> `alex@beelink:~$` is the server, `alex@my-desktop:~$` is your main PC. When a step says "on the server" and you're
> at your main PC, log in to the server first: `ssh you@its-address`.

---

## 1. Getting the server ready

You need: the server, a USB stick (8 GB or more; everything on it is wiped), your main PC, and a network cable if you
can (a cable is faster and steadier than Wi-Fi for streaming films).

### Make the USB stick (on your main PC)

1. Download **Ubuntu Server 24.04 LTS** from ubuntu.com/download/server. Use 24.04, the version Mythstead is
   tested on, not the newest one (newer versions can fail to start from a USB stick).
2. Check the download finished. It should be about 3 GB; if it's tiny or 0 bytes, download it again.
3. Write it to the stick with a disk-writing tool: on Linux Mint, right-click the file › **Make Bootable USB Stick**
   (USB Image Writer); on Windows, balenaEtcher or Rufus. Click **Verify** if the tool offers it.
   Keep the download on your main PC, not on the stick you're writing to.

### Start the server from the stick

1. Plug the stick into a **back** USB port of the server, and plug in a screen and keyboard.
2. Switch it on and tap the boot-menu key straight away: **F7** on Beelink, **F12**, **F11** or **Esc** on most others.
3. Pick the line starting **UEFI:** with the stick's name. Not *Windows Boot Manager* (that starts the Windows it
   came with).

If the stick isn't in the list: try another USB port, write the stick again with Verify, or try another stick.
If you land at a `Shell>` prompt, type `reset` and press Enter, then tap the boot-menu key again.

### Install Ubuntu Server: what to pick on each screen

| Screen | Pick |
| --- | --- |
| Language, keyboard | Yours (English UK, say) |
| Network | It finds your network by itself; carry on |
| Proxy | Leave it empty |
| Archive mirror | Leave it; carry on when it says the test passed |
| Storage | **Use an entire disk**, the server's own drive. This wipes it (and any Windows on it) |
| Storage summary | Check `ubuntu-lv` uses the whole drive. If it's only about 100 GB, select it › Edit › set the size to the maximum |
| Profile | Your name; the server's name (e.g. `beelink`); your username; a password you'll remember |
| Ubuntu Pro | Skip for now |
| SSH | **Tick Install OpenSSH server** (so you can work on it from your main PC) |
| Featured snaps | **Tick nothing.** Not Nextcloud: Mythstead brings its own Drive |

When it says **Reboot Now**, take the stick out and press Enter. Log in with your username and password.
Its home address is shown on the welcome screen (`IPv4 address … 192.168.x.x`). Write it down.

---

## 2. Putting Mythstead on it

On **your main PC**, unzip the Mythstead download, open a terminal in its folder and run (with the server's
username and address):

```bash
bash tools/server.sh send alex@192.168.1.20
```

(If Mythstead is already installed on your main PC, `mythstead server send alex@192.168.1.20` does the same.)

That one command:

- copies the download to the server and unzips it there,
- gets the server ready to run all day: updates, never going to sleep, automatic security updates, SSH,
- starts the Mythstead installer on the server. Its questions appear in your terminal as usual.

**Media folder:** give the server the same one your main PC uses (it's suggested for you; usually `/srv/media`).
Moving your library across needs them to match.

You can unplug the server's screen and keyboard now. From here on you reach it from your main PC:
`ssh alex@192.168.1.20`, or `ssh alex@beelink.<your-tailnet>.ts.net` from anywhere.

---

## 3. Moving your library from your main PC

Skip this if the server is your first Mythstead.

1. **On your main PC** (the old one):

   ```bash
   mythstead move pack
   ```

   It saves the apps' data, stops the apps there, makes sure the server can copy from it, and prints the exact
   next line, with your main PC's address in it.

2. **On the server** (the new one), the line it printed, for example:

   ```bash
   mythstead move from alex@192.168.1.30
   ```

   Your music, films, passwords, budget, Drive, books, smart home and Olympus layout come across. A big library can
   take hours; if it stops, run the same line again and it carries on. It won't run on the old PC by mistake.

3. **Finish moving.** Olympus on the server lists what's left, and ticks things off as they're done
   (**Settings › PCs › Finish moving**):

   - **Phone apps:** Settings › Phone lists each app's old address and new one. In Bitwarden, Jellyfin and the
     others, change the server address. Phone alerts (ntfy) have a new topic: subscribe again.
   - **Photos:** sign in to the new address in the Immich app; it uploads your photos again.
   - **Drive:** sign in to the new Hermes address in the Nextcloud app (share links need making again).
   - **Ad blocking:** `mythstead aegis-switch`. **Trading 212:** `mythstead trading212`.
   - **Backups:** add a backup place on the server (Settings › Backups) and let it finish one backup.
   - **On the old PC:** `mythstead move finish`. Its apps stay off for good and its old addresses are switched
     off (Odysseus's stays, if it runs there). Nothing is deleted.

   In a week or so, when all's well, free the space on the old PC with `mythstead uninstall`.
   Changed your mind before then? `mythstead move undo` on the old PC starts its apps again.

---

## 4. Connecting your main PC

### Its card in Olympus

Olympus can show your main PC above the server: CPU, temperature, memory, graphics, storage, and whether it's on.

**Settings › PCs › + Add a PC**, pick your main PC from your Tailscale devices, and paste the one line it gives you
in a terminal **on your main PC**. (Or on the server: `mythstead add-pc my-desktop`.) It only reports; nothing else
on your main PC changes, and only Olympus can read it.

**A Windows main PC** works too. Install Tailscale for Windows there first (tailscale.com, signed in with the same
account as the server). Olympus then gives a PowerShell line instead: right-click Start, choose **Terminal (Admin)**,
paste it and press Enter. It shows up in **Installed apps** as *Mythstead PC report*, and uninstalling it there takes
it off again. Performance works the same way: Windows' power plans (Power saver, Balanced, High performance) and
clearing Windows' temporary files and old update downloads (never your own files).

### Odysseus (or another AI workspace) on your main PC

Keep Odysseus on the PC with the graphics card: AI models run far faster there. To show it in Olympus on the server:

1. **On your main PC**, share it on Tailscale once (7011 is Odysseus's usual port):

   ```bash
   sudo tailscale serve --bg --https=10000 7011
   ```

2. **On the server:**

   ```bash
   mythstead add-workspace my-desktop
   ```

The tile works whenever your main PC is on, on your phone too. (Settings › PCs › *My AI workspace is on another PC*
gives you the same lines.)

Moving Odysseus *onto* the server instead? Only worth it if you use online AI models: without a graphics card,
models running on the server itself are much slower. Leave out Odysseus's own phone-alerts app (ntfy), which would
clash with Mythstead's on port 8091.

---

## 5. Leaving it running

Check any time, on the server: `mythstead server check`. Olympus shows the same list in **Settings › PCs**.

- **Switch back on after a power cut.** Only the BIOS can do this. With a screen and keyboard plugged in, restart
  and tap **Del** (or F2). Beelink and most mini PCs: **Chipset › PCH-IO Configuration › State After G3 = S0 State**.
  Others: *Restore on AC Power Loss* / *AC Power Recovery* / *After Power Failure* = **Power On**. Save with F4 or F10.
- **Stop Tailscale signing the server out.** Every ~6 months Tailscale signs devices out unless told not to, and
  every address would stop working. At login.tailscale.com/admin/machines, click the **…** next to the server and
  choose **Disable key expiry**. Olympus warns you two weeks before, if it's still on.
- **Keep its home address.** Using the Tailscale name (`beelink.<tailnet>.ts.net`) works whatever the home address
  is. If you want a fixed home address too, set a *DHCP reservation* for the server in your router. With a Wi-Fi
  extender (a TP-Link RE220, say) between them the router sees the extender instead, and a reservation can catch the
  wrong device: plug the server's cable straight into the router first.
- **Backups.** Add a backup place in Settings › Backups: a USB drive plugged into the server, or a free cloud.
  For Koofr, use an *app password* (Koofr › Preferences › Password › App passwords) and confirm your email first;
  a few wrong tries make Koofr pause sign-ins for about an hour.
- **Firewall.** Talos (in Olympus) checks it and gives the exact command for this PC, which keeps SSH and your smart
  home devices working from home.
- **Updates.** Ubuntu installs security updates by itself. Mythstead updates: `mythstead update the-update.zip`.
