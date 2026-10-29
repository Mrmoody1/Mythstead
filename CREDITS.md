# Credits

Mytheon is the layer on top: the home screen (Olympus), the music and film apps (Apollo and Phantasos), the money sync, the password setup, the backups and the installer that ties them together.

The heavy lifting is done by these excellent free and open-source projects. **They aren't part of Mytheon and aren't sold with it.** The installer downloads each one from its official source on your computer, and each is used under its own licence. Mytheon is not affiliated with, or endorsed by, any of them.

| Project | What it does in Mytheon | Licence | Official source |
| --- | --- | --- | --- |
| [Navidrome](https://www.navidrome.org) | The music server behind Apollo | GPL-3.0 | github.com/navidrome/navidrome |
| [Jellyfin](https://jellyfin.org) | The film server behind Phantasos | GPL-2.0 | repo.jellyfin.org |
| [Vaultwarden](https://github.com/dani-garcia/vaultwarden) | The password server behind Cerberus (works with the Bitwarden apps) | AGPL-3.0 | Docker Hub: vaultwarden/server |
| [Ghostfolio](https://ghostfol.io) | Investments, in Chrysos | AGPL-3.0 | Docker Hub: ghostfolio/ghostfolio |
| [Actual Budget](https://actualbudget.org) | Budgeting, in Chrysos | MIT | Docker Hub: actualbudget/actual-server |
| [PostgreSQL](https://www.postgresql.org) and [Redis](https://redis.io) | Databases used by Ghostfolio | PostgreSQL / see project | Docker Hub official images |
| [ntfy](https://ntfy.sh) | Phone alerts | Apache-2.0 / GPL-2.0 | Docker Hub: binwiederhier/ntfy |
| [restic](https://restic.net) | Encrypted backups | BSD-2-Clause | github.com/restic/restic |
| [rclone](https://rclone.org) | Sends backups to Koofr | MIT | downloads.rclone.org |
| [Tailscale](https://tailscale.com) | Reaching your PC from your phone | BSD-3-Clause (client) | tailscale.com |
| [Docker](https://www.docker.com) | Runs the password and money apps | Apache-2.0 | your system's packages |
| [hls.js](https://github.com/video-dev/hls.js) | Video playback inside Phantasos (included) | Apache-2.0 | see docs/THIRD_PARTY_NOTICES.md |

**Recommended, not included:** **Odysseus**, an AI workspace. If it's installed on your PC, Olympus shows it and links to it. Mytheon never installs or sells it.

**Trademarks:** Bitwarden, Jellyfin, Trading 212, Moneybox and other names belong to their owners. They're mentioned only to say what Mytheon works with.

*Before launch: check each licence on its official page; they can change.*
