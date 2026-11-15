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
