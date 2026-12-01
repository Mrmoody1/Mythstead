# Mythstead emergency kit

Fill this in **by hand, in pen**, and keep it somewhere safe, away from the computer. Never type these into a chat, an email or a note on the PC, and don't keep them as a photo on your phone.

**No printer? You don't need one.** Copy the left-hand column into a notebook or onto any sheet of paper and write your answers next to it. That's all the kit is. The installer also shows the exact list for your setup at the end, and Olympus shows it in **Getting started › Emergency kit**.

| What | Written in by hand |
| --- | --- |
| Your Mythstead account: username and password (music, films, budget, Olympus and the extras) | |
| Chrysos Investments security token, if you chose investments (shown once while installing; the only way to log in) | |
| Cerberus master password (make it different from everything else) | |
| Backup password (shown once at the end of setting up backups) | |
| Your cloud's login, if your backups go to a cloud (for Koofr: email and account password) | |
| This PC's login password | |
| Anything else you set up by hand (Aegis's Tailscale key isn't needed: make a new one if you lose it) | |

## If something goes wrong

**Lost a file or folder, but the PC still works:** in Olympus, open **Settings › Backups › Restore files**, pick the night and the file, and it's put back in a `Restored` folder in your home folder. Nothing else is touched.

**The PC is dead or stolen.** On a new Linux Mint or Ubuntu PC:

1. Install Mythstead again from your download (`bash install.sh`).
2. Install the backup tools: `sudo apt install restic rclone`
3. Find your backups. Each command below asks for the backup password.
   - **On a USB drive or hard drive:** plug it in (open it once in the Files app), then use the `Mythstead Backups` folder on it (older setups: `mythstead-restic`). Its files belong to the PC's system account, so drive commands start with `sudo`. List them:
     `sudo restic -r "/media/$USER/YOUR-DRIVE/Mythstead Backups" snapshots`
   - **In Koofr:** make a new app password in Koofr, then connect it:
     `rclone config create mycloud koofr provider=koofr user=YOUR-EMAIL password=APP-PASSWORD --obscure`
   - **In another cloud (WebDAV):** `rclone config create mycloud webdav url=WEBDAV-ADDRESS vendor=other user=YOUR-USERNAME pass=YOUR-PASSWORD --obscure`
   - Then, for any cloud, list them: `restic -r rclone:mycloud:mythstead-backup snapshots`
4. Restore the latest one into a new folder (use the same address as above):
   - From a drive: `sudo restic -r "/media/$USER/YOUR-DRIVE/Mythstead Backups" restore latest --target ~/restore`, then make the files yours: `sudo chown -R $USER: ~/restore`
   - From a cloud: `restic -r rclone:mycloud:mythstead-backup restore latest --target ~/restore`
   - Just one file or folder? Add `--include` and its full path, for example `--include /srv/media/music/Oasis`
5. Copy your data back from `~/restore`: music and films from the media folder, and each app's data from `var/lib/mythstead-backup/snap/…`. Each app's folder is named after where it lives (for example `opt/cerberus/data`).
