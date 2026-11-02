Set sh = CreateObject("WScript.Shell")
' Keeps Mythstead running in the background while you're signed in to Windows.
sh.Run "conhost.exe --headless wsl.exe -d Mythstead --exec /bin/sleep infinity", 0, False
