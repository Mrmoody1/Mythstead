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
    # saving the copy takes a while (several GB): a small window says so, so it doesn't look stuck
    $file = Join-Path ([Environment]::GetFolderPath('MyDocuments')) ("Mythstead data {0:yyyy-MM-dd}.tar" -f (Get-Date))
    Add-Type -AssemblyName System.Drawing
    $f = New-Object System.Windows.Forms.Form
    $f.Text = 'Uninstall Mythstead'; $f.Size = New-Object System.Drawing.Size(460, 150); $f.StartPosition = 'CenterScreen'
    $f.FormBorderStyle = 'FixedDialog'; $f.ControlBox = $false
    $l = New-Object System.Windows.Forms.Label; $l.Location = New-Object System.Drawing.Point(20, 20); $l.Size = New-Object System.Drawing.Size(410, 40)
    $l.Text = "Saving a copy of the apps' data to your Documents folder…`nThis can take 5 to 20 minutes. Please leave the PC on."
    $pb = New-Object System.Windows.Forms.ProgressBar; $pb.Style = 'Marquee'; $pb.Location = New-Object System.Drawing.Point(20, 70); $pb.Size = New-Object System.Drawing.Size(410, 12)
    $f.Controls.AddRange(@($l, $pb)); $f.Show()
    & wsl.exe --terminate Mythstead | Out-Null
    $p = Start-Process -FilePath 'wsl.exe' -ArgumentList "--export Mythstead `"$file`"" -NoNewWindow -PassThru
    $limit = (Get-Date).AddMinutes(60)
    while (-not $p.HasExited) {
        if ((Get-Date) -gt $limit) { try { $p.Kill() } catch {}; & wsl.exe --shutdown | Out-Null; break }   # never leave it stuck "Exporting"
        [System.Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 300
        if (Test-Path $file) { $l.Text = "Saving a copy of the apps' data to your Documents folder…`n{0:N1} GB so far. Please leave the PC on." -f ((Get-Item $file).Length / 1GB) }
    }
    $f.Close()
    $saved = $p.HasExited -and $p.ExitCode -eq 0 -and (Test-Path $file) -and (Get-Item $file).Length -gt 100MB
    if (-not $saved) {
        # never delete the apps' data when the copy the person asked for didn't save
        $go = [System.Windows.Forms.MessageBox]::Show("The copy of the apps' data couldn't be saved.`n`nUninstall anyway? Choose No to keep Mythstead as it is.",
            'Uninstall Mythstead', 'YesNo', 'Warning') -eq 'Yes'
        if (-not $go) { exit 1 }
        Remove-Item -Force $file -ErrorAction SilentlyContinue
    }
}
& wsl.exe --unregister Mythstead | Out-Null
Remove-Item -Force (Join-Path ([Environment]::GetFolderPath('Startup')) 'Mythstead.vbs')
Remove-Item -Recurse -Force (Join-Path ([Environment]::GetFolderPath('Programs')) 'Mythstead')
Remove-Item -Force (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Olympus.url')
Remove-Item -Recurse -Force 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Mythstead'
# the memory and network settings for WSL, if Mythstead made them and nobody has changed them since
$cfg = Join-Path $env:USERPROFILE '.wslconfig'
if ((Test-Path $cfg) -and ((Get-Content $cfg -TotalCount 1) -like '# Made by Mythstead Setup*')) { Remove-Item -Force $cfg }
# the sleep setting, as it was before Mythstead
$sw = Join-Path $Local 'sleep-was.txt'
if (Test-Path $sw) { $m = [int](Get-Content $sw -TotalCount 1); & powercfg.exe /change standby-timeout-ac $m | Out-Null }
# the SYSTEM health checks need administrator permission to remove
try {
    Start-Process conhost.exe -Verb RunAs -Wait -ArgumentList "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$($MyInvocation.MyCommand.Path)`" -AdminStep"
} catch {}
$done = "Mythstead is removed. Your media folder and backups are still there."
if ($keep) { $done += "`n`nA copy of the apps' data is in your Documents folder." }
$done += "`n`nOne last tidy-up: this PC is still listed in your Tailscale account. Remove it at login.tailscale.com › Machines (⋯ › Remove), so a reinstall gets the same phone addresses again instead of a new name like $($env:COMPUTERNAME.ToLower())-2."

[System.Windows.Forms.MessageBox]::Show($done, 'Uninstall Mythstead', 'OK', 'Information') | Out-Null
# this script's own folder last
Start-Process conhost.exe -ArgumentList "--headless cmd.exe /c timeout /t 3 >nul & rmdir /s /q `"$Local`""
