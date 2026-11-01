Set sh = CreateObject("WScript.Shell")
' Keeps Mythstead running in the background while you're signed in to Windows.
sh.Run "wsl.exe -d Mythstead --exec /bin/sleep infinity", 0, False
