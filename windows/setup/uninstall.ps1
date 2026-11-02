# Removes Mythstead from this Windows PC (run from Settings › Apps › Installed apps › Mythstead › Uninstall).
# Your media folder (for example D:\Mythstead) and backups are never touched.
param([switch]$AdminStep)
$ErrorActionPreference = 'SilentlyContinue'
$env:WSL_UTF8 = '1'
$Local = Join-Path $env:LOCALAPPDATA 'Mythstead'
$Prog = Join-Path $env:ProgramData 'Mythstead'
Add-Type -AssemblyName System.Windows.Forms

if ($AdminStep) {
    Unregister-ScheduledTask -TaskName 'Mythstead Health' -Confirm:$false
    Unregister-ScheduledTask -TaskName 'Mythstead Security Check' -Confirm:$false
    Remove-Item -Recurse -Force $Prog
    exit 0
}

$msg = "Remove Mythstead from this PC?`n`n" +
    "Removed: the apps, Olympus, and their own data (passwords vault, budgets, settings).`n" +
    "Kept: your media folder (music, films, photos, documents) and your backups.`n`n" +
    "Click Yes to remove it. You'll be asked whether to keep a copy of the apps' data first."
if ([System.Windows.Forms.MessageBox]::Show($msg, 'Uninstall Mythstead', 'YesNo', 'Warning') -ne 'Yes') { exit 0 }

$keep = [System.Windows.Forms.MessageBox]::Show(
    "Keep a copy of the apps' data (passwords vault, budgets, settings) before removing?`n`nIt's saved as one file in your Documents folder, so you could bring it back later. Recommended.",
    'Uninstall Mythstead', 'YesNo', 'Question') -eq 'Yes'

# hand phones their normal internet back (Aegis) and remove this PC from your Tailscale devices
& wsl.exe -d Mythstead -u root -- sh -c "[ -x /usr/local/bin/aegis-switch ] && /usr/local/bin/aegis-switch off; tailscale logout" 2>$null | Out-Null
if ($keep) {
    $file = Join-Path ([Environment]::GetFolderPath('MyDocuments')) ("Mythstead data {0:yyyy-MM-dd}.tar" -f (Get-Date))
    & wsl.exe --export Mythstead "$file" | Out-Null
}
& wsl.exe --unregister Mythstead | Out-Null
Remove-Item -Force (Join-Path ([Environment]::GetFolderPath('Startup')) 'Mythstead.vbs')
Remove-Item -Recurse -Force (Join-Path ([Environment]::GetFolderPath('Programs')) 'Mythstead')
Remove-Item -Force (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Olympus.url')
Remove-Item -Recurse -Force 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Mythstead'
# the SYSTEM health checks need administrator permission to remove
try {
    Start-Process conhost.exe -Verb RunAs -Wait -ArgumentList "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$($MyInvocation.MyCommand.Path)`" -AdminStep"
} catch {}
$done = "Mythstead is removed. Your media folder and backups are still there."
if ($keep) { $done += "`n`nA copy of the apps' data is in your Documents folder." }
[System.Windows.Forms.MessageBox]::Show($done, 'Uninstall Mythstead', 'OK', 'Information') | Out-Null
# this script's own folder last
Start-Process conhost.exe -ArgumentList "--headless cmd.exe /c timeout /t 3 >nul & rmdir /s /q `"$Local`""
