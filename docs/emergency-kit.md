# Mythstead emergency kit

Fill this in **by hand, in pen**, and keep it somewhere safe, away from the computer. Never type these into a chat, an email or a note on the PC, and don't keep them as a photo on your phone.

**No printer? You don't need one.** Copy the left-hand column into a notebook or onto any sheet of paper and write your answers next to it. That's all the kit is. The installer also shows the exact list for your setup at the end, and Olympus shows it in **Getting started › Emergency kit**.

| What | Written in by hand |
| --- | --- |
| Your Mythstead account: username and password (music, films, budget, Olympus and the extras) | |
| Chrysos Investments security token, if you chose investments (shown once while installing; the only way to log in) | |
| Cerberus master password (make it different from everything else) | |
| Backup password (shown once at the end of setting up backups) | |
| Koofr email and account password (if you use Koofr) | |
| This PC's login password | |
| Anything else you set up by hand (Aegis's Tailscale key isn't needed: make a new one if you lose it) | |

## If something goes wrong

**Lost a file or folder, but the PC still works:** in Olympus, open **Settings › Backups › Restore files**, pick the night and the file, and it's put back in a `Restored` folder in your home folder. Nothing else is touched.

**The PC is dead or stolen.** On a new Linux Mint or Ubuntu PC:

1. Install Mythstead again from your download (`bash install.sh`).
2. Install the backup tools: `sudo apt install restic rclone`
3. Connect Koofr (make a new app password in Koofr first): `rclone config create koofr koofr provider=koofr user=YOUR-EMAIL password=APP-PASSWORD --obscure`
4. List your backups (asks for the backup password): `restic -r rclone:koofr:mythstead-backup snapshots`
5. Restore the latest one: `restic -r rclone:koofr:mythstead-backup restore latest --target ~/restore`
6. Copy your data back from `~/restore`: music and films from the media folder, and each app's data from `var/lib/mythstead-backup/snap/…`. Each app's folder is named after where it lives (for example `opt/cerberus/data`).
