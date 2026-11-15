# What's new

## 1.0.1
- **Talos:** no longer flags Jellyfin's "find my films" signal (udp 7359) or the PC getting its address from the router (udp 68) as unknown programs.
- **Talos:** the "turn the firewall on" command now keeps SSH and Hestia's smart home devices working from your home network, so turning it on can't lock you out.
- **Moving to another PC:** the photo app's own store is no longer copied (your phone re-uploads your photos to the new PC), and a few files that can't be written no longer stop the move before your data loads.
- **Moving to another PC:** running `mythstead move from` on the old PC by mistake now stops with a clear message instead of moving the PC into itself.
- **Moving to another PC:** waits for your Drive to be ready before it looks for your files, and explains how to keep Odysseus on the old PC and show it in Olympus.
- **Backups:** Settings › Backups no longer says "Couldn't read the backup places" before your first backup.
- **Backups:** clearer messages when Koofr turns a sign-in down, including when it has paused sign-ins after too many tries.
- **README:** a one-line install for PCs with no desktop.
- **Music naming:** several songs that came with no artist get one box to name them all ("4 songs need an artist"), with an optional album, instead of one at a time. Song names taken from file names are tidied ("big love" → "Big Love").
- **Music naming, optional:** new **Online song naming** in Settings › Music (off until you turn it on). Songs with no details are looked up on MusicBrainz by their names, together, so twelve songs from one album are filed as that album, with track numbers. A song is only filed when at least two from the inbox agree on the artist; a lone song waits, with the likely artist filled in. Only the song names are sent.
- **Moving to another PC:** the films app's sign-in key and Lyra's settings now come across too, so Phantasos works straight after a move.
- **Your PCs in Olympus:** with Mythstead on a server (a mini PC, say), Olympus can show your other PCs too: CPU, temperature, memory, graphics, storage, and on or "off since 23:10". Add one in **Settings › PCs** (or `mythstead add-pc`): pick it from your Tailscale devices and paste the one line it gives you on that PC. Your main PC shows first, above the server; change the order or rename them there. The server's card is now called by its own name instead of "The PC".
