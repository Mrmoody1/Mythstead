# Mytheon emergency kit

Print this page and fill it in **by hand, in pen**. Keep it somewhere safe, away from the computer. Never type these into a chat, an email or a note on the PC.

| What | Written in by hand |
| --- | --- |
| Backup password (shown once at the end of setting up backups) | |
| Koofr email and account password (if you use Koofr) | |
| Cerberus master password | |
| Chrysos Budget server password | |
| Chrysos Investments security token (the only way to log in) | |
| Navidrome (music) admin username and password | |
| Jellyfin (films) admin username and password | |
| This PC's login password | |

## If something goes wrong

**Lost a folder, but the PC still works:**

```
mytheon backup restore hdd /srv/media/music
```

Use `koofr` instead of `hdd` if the drive is the problem. The files land in `/tmp/restore`, ready to copy back.

**The PC is dead or stolen.** On a new Linux Mint or Ubuntu PC:

1. Install Mytheon again from your download (`bash install.sh`).
2. Install the backup tools: `sudo apt install restic rclone`
3. Connect Koofr (make a new app password in Koofr first): `rclone config create koofr koofr provider=koofr user=YOUR-EMAIL password=APP-PASSWORD --obscure`
4. List your backups (asks for the backup password): `restic -r rclone:koofr:mytheon-backup snapshots`
5. Restore the latest one: `restic -r rclone:koofr:mytheon-backup restore latest --target ~/restore`
6. Copy your data back from `~/restore`: music and films from the media folder, and each app's data from `var/lib/mytheon-backup/snap/…`. Each app's folder is named after where it lives (for example `opt/cerberus/data`).
