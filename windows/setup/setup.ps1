# Mythstead Setup for Windows 11
# Double-click "Mythstead Setup" to run this. It:
#   1. checks the PC, and (once, with one Windows permission prompt) switches on WSL and Mythstead's health checks
#   2. makes a hidden Linux system called "Mythstead" (WSL) that runs the apps
#   3. opens the setup page in your browser for the questions, and adds an Olympus icon to the Start menu
# Nothing is typed in a terminal. A log is kept in %LOCALAPPDATA%\Mythstead\setup.log
param([switch]$Resume, [switch]$AdminStep, [string]$ResultFile = '')
$ErrorActionPreference = 'Stop'
$env:WSL_UTF8 = '1'                                          # so wsl.exe's answers can be read
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path      # ...\setup
$Root = Split-Path -Parent $Here                             # the unzipped download
$Local = Join-Path $env:LOCALAPPDATA 'Mythstead'
$Prog = Join-Path $env:ProgramData 'Mythstead'
$Distro = 'Mythstead'
$Log = Join-Path $Local 'setup.log'
New-Item -ItemType Directory -Force -Path $Local | Out-Null
function Log([string]$m) { Add-Content -Path $Log -Value ("{0:u}  {1}" -f (Get-Date), ($m -replace "`0", '')) }
# The full WSL (from Microsoft) lives in Program Files. Windows' own wsl.exe is only a stub that waits for a key press,
# so it is never asked whether WSL is there.
function Test-Wsl { Test-Path (Join-Path $env:ProgramFiles 'WSL\wsl.exe') }
# Windows 11 opens PowerShell in a visible Terminal window even when asked to hide it; conhost --headless really hides it
$Hidden = 'conhost.exe'
function HiddenArgs([string]$script, [string]$more = '') { "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$script`" $more".Trim() }

# ======================================================================= the admin step (one UAC prompt)
# Switches on WSL if needed, and installs the background health checks that run as SYSTEM.
if ($AdminStep) {
    $res = @{ restart = $false; error = $null }
    try {
        Log 'Admin: started'
        $vmp = (Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform).State
        Log "Admin: WSL installed=$(Test-Wsl), VirtualMachinePlatform=$vmp"
        if (-not (Test-Wsl) -or $vmp -ne 'Enabled') {
            Log 'Admin: installing WSL'
            & wsl.exe --install --no-distribution 2>&1 | ForEach-Object { if ("$_".Trim("`0 ")) { Log "  $_" } }
            $vmp = (Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform).State
            if ($vmp -ne 'Enabled' -and $vmp -ne 'EnablePending') {
                Log 'Admin: switching on VirtualMachinePlatform'
                Enable-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform -All -NoRestart | Out-Null
                $vmp = (Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform).State
            }
            Log "Admin: WSL installed=$(Test-Wsl), VirtualMachinePlatform=$vmp"
            if ($vmp -ne 'Enabled') { $res.restart = $true }
            if (-not (Test-Wsl)) { throw 'WSL did not install. Check the internet connection and run Mythstead Setup again.' }
        }
        Log 'Admin: installing the PC health checks'
        # Health checks: the script is kept where only administrators can change it, because it runs as SYSTEM
        $bin = Join-Path $Prog 'bin'
        New-Item -ItemType Directory -Force -Path $bin, (Join-Path $Prog 'health') | Out-Null
        Copy-Item -Force (Join-Path $Here 'health.ps1') $bin
        & icacls.exe $bin /inheritance:r /grant:r 'SYSTEM:(OI)(CI)F' 'Administrators:(OI)(CI)F' 'Users:(OI)(CI)RX' | Out-Null
        $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
        $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
            -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable
        $loop = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$bin\health.ps1`" -Mode loop"
        Register-ScheduledTask -TaskName 'Mythstead Health' -Action $loop -Trigger (New-ScheduledTaskTrigger -AtStartup) `
            -Principal $principal -Settings $settings -Description 'Mythstead: reads this PC''s health for Olympus (only reads, never changes anything)' -Force | Out-Null
        $talos = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$bin\health.ps1`" -Mode talos"
        $tset = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
        Register-ScheduledTask -TaskName 'Mythstead Security Check' -Action $talos -Principal $principal -Settings $tset `
            -Description 'Mythstead: security check-up for Olympus (only reads, never changes anything)' -Force | Out-Null
        Stop-ScheduledTask -TaskName 'Mythstead Health' -ErrorAction SilentlyContinue
        Start-ScheduledTask -TaskName 'Mythstead Health'
        Start-ScheduledTask -TaskName 'Mythstead Security Check'
        Log 'Admin: done'
    } catch { $res.error = $_.Exception.Message; Log "Admin step failed: $_" }
    if (-not $ResultFile) { $ResultFile = Join-Path $Local 'admin-result.json' }
    $res | ConvertTo-Json | Set-Content -Path $ResultFile -Encoding UTF8
    exit 0
}

# ======================================================================= a small window that says what's happening
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$Ink = [System.Drawing.Color]::FromArgb(232, 228, 220); $Bg = [System.Drawing.Color]::FromArgb(31, 30, 28); $Accent = [System.Drawing.Color]::FromArgb(224, 128, 95)
$form = New-Object System.Windows.Forms.Form
$form.Text = 'Mythstead Setup'; $form.Size = New-Object System.Drawing.Size(560, 300); $form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'; $form.MaximizeBox = $false; $form.BackColor = $Bg; $form.ForeColor = $Ink
$ico = Join-Path $Here 'mythstead.ico'; if (Test-Path $ico) { $form.Icon = New-Object System.Drawing.Icon $ico }
$title = New-Object System.Windows.Forms.Label
$title.Text = 'Mythstead'; $title.Font = New-Object System.Drawing.Font('Segoe UI', 18, [System.Drawing.FontStyle]::Bold)
$title.ForeColor = $Accent; $title.AutoSize = $true; $title.Location = New-Object System.Drawing.Point(24, 18)
$status = New-Object System.Windows.Forms.Label
$status.Font = New-Object System.Drawing.Font('Segoe UI', 11); $status.Location = New-Object System.Drawing.Point(26, 70)
$status.Size = New-Object System.Drawing.Size(500, 70); $status.Text = 'Getting ready…'
$bar = New-Object System.Windows.Forms.ProgressBar
$bar.Style = 'Marquee'; $bar.MarqueeAnimationSpeed = 30; $bar.Location = New-Object System.Drawing.Point(26, 150); $bar.Size = New-Object System.Drawing.Size(490, 10)
$hint = New-Object System.Windows.Forms.Label
$hint.Font = New-Object System.Drawing.Font('Segoe UI', 9); $hint.ForeColor = [System.Drawing.Color]::FromArgb(154, 149, 140)
$hint.Location = New-Object System.Drawing.Point(26, 172); $hint.Size = New-Object System.Drawing.Size(500, 40)
$btn = New-Object System.Windows.Forms.Button
$btn.Text = 'Close'; $btn.Location = New-Object System.Drawing.Point(416, 215); $btn.Size = New-Object System.Drawing.Size(100, 32); $btn.Visible = $false
$btn.FlatStyle = 'Flat'; $btn.BackColor = $Accent; $btn.ForeColor = $Bg
$script:BtnMode = 'close'; $script:SetupUrl = ''
$btn.Add_Click({ if ($script:BtnMode -eq 'reopen') { Start-Process $script:SetupUrl } else { $form.Close() } })
$form.Controls.AddRange(@($title, $status, $bar, $hint, $btn))
# closing the window while setup is still working asks first (closing it part-way through an update leaves it half done)
$script:Finished = $false
$form.Add_FormClosing({
    param($sender, $e)
    if ($script:Finished -or $btn.Visible) { return }
    $go = [System.Windows.Forms.MessageBox]::Show($form, "Mythstead Setup is still working.`n`nStop it now? It's best to let it finish.", 'Mythstead Setup', 'YesNo', 'Warning') -eq 'Yes'
    if ($go) { Log 'Closed by the person while still working' } else { $e.Cancel = $true }
})
$form.Show(); [System.Windows.Forms.Application]::DoEvents()
# anything unexpected: log it and say so in the window, rather than the window vanishing with no word
trap {
    $err = "$($_.Exception.Message) ($($_.InvocationInfo.ScriptLineNumber))"
    Log "CRASHED: $err"
    try { Stop-Setup 'Setup stopped unexpectedly.' "Run Mythstead Setup again. If it stops here again, send the details file to support. ($err)" } catch {}
    exit 1
}

function Say([string]$text, [string]$small = '') { $status.Text = $text; $hint.Text = $small; Log $text; [System.Windows.Forms.Application]::DoEvents() }
function Pump([int]$ms = 200) { $end = (Get-Date).AddMilliseconds($ms); while ((Get-Date) -lt $end) { [System.Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 50 } }
function Ask([string]$q, [string]$caption = 'Mythstead Setup') { [System.Windows.Forms.MessageBox]::Show($form, $q, $caption, 'YesNo', 'Question') -eq 'Yes' }
# a third-party antivirus (anything but Defender) can block Setup's scripts or WSL's network: name it when Setup stops
function Other-Antivirus {
    try {
        @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction Stop |
            Where-Object { $_.displayName -notmatch 'Defender' } | ForEach-Object { $_.displayName } | Select-Object -Unique)
    } catch { @() }
}
function Stop-Setup([string]$why, [string]$more = '') {
    $av = @(Other-Antivirus)
    if ($av.Count) { $more += "`nUsing $($av -join ', ')? Mythstead is tested with Windows Defender: pause $($av[0]) for an hour, then run Mythstead Setup again." }
    Log "STOPPED: $why $more"
    $bar.Style = 'Blocks'; $bar.Value = 0
    if ($hint.Height -lt 100) { $form.Height += 70; $hint.Height = 110; $btn.Top += 70 }   # room for the longer messages
    Say $why ($more + "`nDetails: $Log")
    $btn.Visible = $true
    while ($form.Visible) { Pump 200 }
    exit 1
}
# wsl.exe's own messages come out as UTF-16, Linux programs' as UTF-8: read each the right way (so "✗" and "›" survive)
function Read-Output([string]$f) {
    if (-not (Test-Path $f)) { return '' }
    $b = [IO.File]::ReadAllBytes($f)
    if ($b.Length -ge 2 -and ($b[1] -eq 0 -or ($b[0] -eq 0xFF -and $b[1] -eq 0xFE))) { return [Text.Encoding]::Unicode.GetString($b).TrimStart([char]0xFEFF) }
    return [Text.Encoding]::UTF8.GetString($b).TrimStart([char]0xFEFF)
}
# Run a program without freezing the window; returns its exit code and output
function Run([string]$exe, [string]$argline, [int]$timeoutMin = 60) {
    $out = Join-Path $env:TEMP ("ms-" + [guid]::NewGuid().ToString('N') + '.txt')
    Set-Content -Path "$out.in" -Value '' -NoNewline                 # empty input, so nothing can sit waiting for a key press
    Log "  starting: $exe $argline"
    $p = Start-Process -FilePath $exe -ArgumentList $argline -NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError "$out.err" -RedirectStandardInput "$out.in"
    $null = $p.Handle                                        # so the exit code can be read afterwards
    $limit = (Get-Date).AddMinutes($timeoutMin)
    while (-not $p.HasExited) { Pump 200; if ((Get-Date) -gt $limit) { try { $p.Kill() } catch {}; break } }
    $text = (Read-Output $out) + (Read-Output "$out.err")
    Remove-Item -Force $out, "$out.err", "$out.in" -ErrorAction SilentlyContinue
    Log "  $exe $argline -> $($p.ExitCode)"; if ($text) { Log ("    " + ($text.Trim() -replace "`0", '' -replace "`r?`n", "`n    ")) }
    return @{ code = $p.ExitCode; text = ($text -replace "`0", '') }
}
# WSL was switched on but Windows hasn't restarted since: restart, then carry on by itself
function Restart-Needed {
    Log 'Windows needs a restart to finish switching on WSL'
    if ($Resume) { Stop-Setup 'Windows still says it needs a restart for WSL.' 'Restart the PC once more, then run Mythstead Setup from the Start menu.' }
    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce' -Name 'MythsteadSetup' `
        -Value ("$Hidden " + (HiddenArgs (Join-Path $Here 'setup.ps1') '-Resume'))
    $bar.Style = 'Blocks'
    if (Ask "WSL is switched on. Windows needs to restart once to finish.`n`nSetup carries on by itself after the restart.`n`nRestart now?") {
        Restart-Computer -Force; exit 0
    }
    Stop-Setup 'Restart the PC when you''re ready.' 'Setup carries on by itself after the restart.'
}
function Says-Reboot($r) { $r.text -match 'rebooted|restart the|reboot is required|ERROR_SUCCESS_REBOOT' }
function WslPath([string]$p) { '/mnt/' + $p.Substring(0, 1).ToLower() + ($p.Substring(2) -replace '\\', '/') }
function Distro-Exists { $r = Run 'wsl.exe' '--list --quiet' 2; return ($r.text -split "`r?`n" | ForEach-Object { $_.Trim() }) -contains $Distro }

Log "==== Mythstead Setup started (resume=$Resume) from $Root"
$avAtStart = @(Other-Antivirus); if ($avAtStart.Count) { Log "Other antivirus: $($avAtStart -join ', ')" }

# ======================================================================= 1. checks
Say 'Checking this PC…'
$build = [Environment]::OSVersion.Version.Build
if ($build -lt 19045) { Stop-Setup 'Mythstead needs Windows 11, or Windows 10 version 22H2.' 'Update Windows first: Settings › Update & Security › Windows Update.' }
if ($build -lt 22000 -and -not $Resume) {
    # Windows 10 22H2 has everything Mythstead uses, but Microsoft no longer fixes its security holes
    if (-not (Ask ("This PC has Windows 10. Mythstead works on it, but Windows 10 no longer gets security updates from Microsoft, " +
            "and Mythstead is tested mainly on Windows 11.`n`nCarry on with Windows 10?"))) { $script:Finished = $true; $form.Close(); exit 0 }
}
if (-not [Environment]::Is64BitOperatingSystem) { Stop-Setup 'Mythstead needs 64-bit Windows.' }
$cs = Get-CimInstance Win32_ComputerSystem
$ramGB = [math]::Round($cs.TotalPhysicalMemory / 1GB)
if ($ramGB -lt 4) { Stop-Setup "This PC has $ramGB GB of memory; Mythstead needs at least 4 GB." }
$virt = $cs.HypervisorPresent -or ((Get-CimInstance Win32_Processor | Select-Object -First 1).VirtualizationFirmwareEnabled)
if (-not $virt) {
    Stop-Setup 'Virtualisation is switched off in this PC''s BIOS.' ("Mythstead needs it. Restart the PC, open the BIOS (usually by pressing F2, F10, Del or Esc as it starts), " +
        "and turn on 'Intel Virtualization Technology' / 'VT-x' or 'SVM Mode' / 'AMD-V'. Then run Mythstead Setup again.")
}
$sysFree = [math]::Round((Get-PSDrive ($env:SystemDrive.Substring(0, 1))).Free / 1GB)
if ($sysFree -lt 20) { Stop-Setup "Only $sysFree GB free on $($env:SystemDrive). Mythstead needs at least 20 GB there." 'Free some space (Settings › System › Storage), then run Mythstead Setup again.' }

# keep a copy of the setup files, so it can carry on after a restart and be run again from the Start menu
$copy = Join-Path $Local 'setup'
if ($Here -ne $copy) {
    Remove-Item -Recurse -Force -Path (Join-Path $Local 'mythstead') -ErrorAction SilentlyContinue      # a fresh copy each time
    New-Item -ItemType Directory -Force -Path $copy, (Join-Path $Local 'mythstead') | Out-Null
    Copy-Item -Force -Path (Join-Path $Here '*') -Destination $copy
    Copy-Item -Force -Recurse -Path (Join-Path $Root 'mythstead\*') -Destination (Join-Path $Local 'mythstead')
}
$Here = $copy; $Product = Join-Path $Local 'mythstead'

# ======================================================================= 2. WSL and the health checks (one permission prompt)
$wslOk = Test-Wsl
Log "WSL installed: $wslOk"
$healthOk = (Test-Path (Join-Path $Prog 'bin\health.ps1')) -and
    ((Get-FileHash (Join-Path $Prog 'bin\health.ps1')).Hash -eq (Get-FileHash (Join-Path $Here 'health.ps1')).Hash)
if (-not $wslOk -or -not $healthOk) {
    Say 'Windows will ask for permission…' 'Click Yes. Mythstead needs it once, to switch on WSL (Windows'' built-in Linux) and to install its PC health checks.'
    Remove-Item -Force (Join-Path $Local 'admin-result.json') -ErrorAction SilentlyContinue
    try {
        $p = Start-Process -FilePath $Hidden -Verb RunAs -PassThru `
            -ArgumentList (HiddenArgs (Join-Path $Here 'setup.ps1') "-AdminStep -ResultFile `"$(Join-Path $Local 'admin-result.json')`"")
    } catch { Stop-Setup 'Setup needs your permission to carry on.' 'Run Mythstead Setup again and click Yes when Windows asks.' }
    Say 'Switching on WSL…' 'This can take a few minutes the first time.'
    while (-not $p.HasExited) { Pump 300 }
    $ar = Get-Content (Join-Path $Local 'admin-result.json') -Raw -ErrorAction SilentlyContinue | ConvertFrom-Json
    if (-not $ar) { Stop-Setup 'The permission step didn''t finish.' 'Run Mythstead Setup again.' }
    if ($ar.error) { Stop-Setup 'Couldn''t switch on WSL.' $ar.error }
    if ($ar.restart) { Restart-Needed }
}
Run 'wsl.exe' '--update' 10 | Out-Null

# WSL gives Linux only half the PC's memory unless told otherwise, which is tight for films, photos and the Drive.
# If there's no .wslconfig yet, Mythstead writes one (marked as its own, so the uninstaller can take it away again).
$WslCfg = Join-Path $env:USERPROFILE '.wslconfig'
$CfgMark = '# Made by Mythstead Setup. Safe to edit; the uninstaller removes it only if this line is still here.'
function Write-WslConfig([string]$extra = '') {
    if ((Test-Path $WslCfg) -and -not ((Get-Content $WslCfg -TotalCount 1) -eq $CfgMark)) { return $false }
    $memGB = [math]::Max(4, [math]::Min($ramGB - 3, [math]::Floor($ramGB * 0.75)))
    $lines = @($CfgMark, '[wsl2]', "memory=${memGB}GB")
    if ((Test-Path $WslCfg) -and (Select-String -Path $WslCfg -Pattern '^networkingMode=mirrored' -Quiet)) { $extra = 'networkingMode=mirrored' }
    if ($extra) { $lines += $extra }
    Set-Content -Path $WslCfg -Value ($lines -join "`r`n") -Encoding ASCII
    Log "Wrote .wslconfig: memory=${memGB}GB $extra"
    return $true
}
if (-not (Test-Path $WslCfg) -and $ramGB -ge 8) { if (Write-WslConfig) { Run 'wsl.exe' '--shutdown' 2 | Out-Null } }

# ======================================================================= 3. the Mythstead system (Ubuntu 24.04 in WSL)
# Leftovers from an install that stopped half-way block a new one ("already exists"), while Windows' list doesn't show them.
# A half-made registration (state not 1 = installed) is removed; a leftover disk file is kept, renamed, never deleted.
function Clear-Leftovers([string]$loc) {
    # stuck mid-operation (e.g. "Exporting" after an uninstall's copy was interrupted): stopping WSL ends it
    $v = (Run 'wsl.exe' '--list --verbose' 2).text
    if ($v -match "(?m)^\*?\s*$Distro\s+(Exporting|Installing|Uninstalling|Converting)") {
        Log "$Distro is stuck ($($Matches[1])): stopping WSL"
        Run 'wsl.exe' '--shutdown' 2 | Out-Null
        if (Distro-Exists) { return }
    }
    $lx = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
    Get-ChildItem $lx -ErrorAction SilentlyContinue | ForEach-Object { Get-ItemProperty $_.PSPath } |
        Where-Object { $_.DistributionName -eq $Distro } | ForEach-Object {
            Log "Leftover registration for $Distro (state $($_.State), $($_.BasePath))"
            if ($_.State -ne 1) { Run 'wsl.exe' "--unregister $Distro" 5 | Out-Null }
            if (Get-ItemProperty "$lx\$($_.PSChildName)" -ErrorAction SilentlyContinue) {
                Stop-Setup 'Windows has a Mythstead system that it won''t show or start.' `
                    "In PowerShell run:  wsl --unregister $Distro   then run Mythstead Setup again. (This removes that broken copy.)"
            }
        }
    $vhd = Join-Path $loc 'ext4.vhdx'
    if (Test-Path $vhd) {
        $keep = Join-Path $loc ("ext4.vhdx.old-{0:yyyyMMdd-HHmm}" -f (Get-Date))
        Rename-Item -Path $vhd -NewName (Split-Path $keep -Leaf)
        Log "Leftover disk from an earlier install kept as $keep"
    }
}
if (-not (Distro-Exists)) { Clear-Leftovers (Join-Path $Local 'wsl') }
if (-not (Distro-Exists)) {
    Say 'Downloading Mythstead''s system (Ubuntu)…' 'About 400 MB. Usually 2–10 minutes, depending on your internet.'
    $loc = Join-Path $Local 'wsl'
    New-Item -ItemType Directory -Force -Path $loc | Out-Null
    $r = Run 'wsl.exe' "--install Ubuntu-24.04 --name $Distro --location `"$loc`" --no-launch --web-download" 40
    if (-not (Distro-Exists) -and (Says-Reboot $r)) { Restart-Needed }
    if (-not (Distro-Exists) -and $r.text -match 'ALREADY_EXISTS|already exists') {
        Stop-Setup 'Windows says a Mythstead system already exists, but won''t show it.' `
            "Is Mythstead installed for another Windows account on this PC? Each account needs its own. Otherwise, in PowerShell run:  wsl --unregister $Distro   then run Mythstead Setup again."
    }
    $lastErr = ($r.text -split "`n" | Where-Object { $_ -match 'Error code|error' } | Select-Object -First 1)
    if (-not (Distro-Exists) -and $r.text -match 'name|location' -and $r.text -match 'Invalid|unrecognized|Unknown') {
        # older WSL without --name: install the usual Ubuntu, copy it under Mythstead's own name, remove the original
        $had = (Run 'wsl.exe' '--list --quiet' 2).text -match 'Ubuntu-24\.04'
        if ($had) { Stop-Setup 'Please update WSL, then run Mythstead Setup again.' 'Open the Microsoft Store › Library › Get updates, or run: wsl --update' }
        $r = Run 'wsl.exe' '--install -d Ubuntu-24.04 --no-launch --web-download' 40
        if (Says-Reboot $r) { Restart-Needed }
        $tar = Join-Path $Local 'ubuntu-base.tar'
        Run 'wsl.exe' "--export Ubuntu-24.04 `"$tar`"" 20 | Out-Null
        Run 'wsl.exe' '--unregister Ubuntu-24.04' 5 | Out-Null
        Run 'wsl.exe' "--import $Distro `"$loc`" `"$tar`" --version 2" 20 | Out-Null
        Remove-Item -Force $tar -ErrorAction SilentlyContinue
    }
    if (-not (Distro-Exists)) {
        Stop-Setup 'Couldn''t install Mythstead''s system.' ("Check the internet connection, then run Mythstead Setup again." + $(if ($lastErr) { " Windows said: $($lastErr.Trim())" } else { '' }))
    }
}

Say 'Preparing Mythstead''s system…' 'A minute or two.'
$r = Run 'wsl.exe' "-d $Distro -u root -- bash `"$(WslPath (Join-Path $Here 'bootstrap.sh'))`" `"$(WslPath $Product)`"" 20
if ($r.text -notmatch 'BOOTSTRAP_OK') { Stop-Setup 'Couldn''t prepare Mythstead''s system.' 'Run Mythstead Setup again. If it stops here again, send the details to support.' }
Run 'wsl.exe' "--terminate $Distro" 2 | Out-Null          # start again, now with systemd
$ready = $false
for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
    $r = Run 'wsl.exe' "-d $Distro -u root -- systemctl is-system-running" 1
    $ready = $r.text -match 'running|degraded'
    if (-not $ready) { Pump 2000 }
}
if (-not $ready) { Stop-Setup 'Mythstead''s system didn''t start.' 'Restart the PC, then run Mythstead Setup again.' }

# ======================================================================= 4. keep it running while you're signed in
# a tiny hidden script in your Startup folder keeps Mythstead's system running whenever you're signed in
$vbs = Join-Path ([Environment]::GetFolderPath('Startup')) 'Mythstead.vbs'
Copy-Item -Force (Join-Path $Here 'keepalive.vbs') $vbs
Start-Process -FilePath 'wscript.exe' -ArgumentList "`"$vbs`"" -WindowStyle Hidden

# ======================================================================= already installed? then this is just an update
# new files in, apps restarted: no questions, no reinstall, settings and data kept
$updated = $false
$inst = Run 'wsl.exe' "-d $Distro -u mythstead -- test -f /home/mythstead/.mythstead/settings.env" 1
if ($inst.code -eq 0) {
    Say 'Updating Mythstead…' 'Your settings, music, films and passwords stay as they are. A minute or two.'
    $r = Run 'wsl.exe' "-d $Distro -u mythstead -- bash /home/mythstead/mythstead-src/update.sh" 90
    if ($r.code -ne 0) {
        # the updater says why in a "✗ …" line (and an indented line after it): show that, not a general message
        $lines = @($r.text -split "`r?`n")
        $i = [array]::FindIndex([string[]]$lines, [Predicate[string]]{ param($l) $l -match '✗' })
        if ($i -ge 0) {
            $why = ($lines[$i] -replace '^\s*✗\s*', '').Trim()
            $how = (@($lines[($i + 1)..([math]::Min($i + 2, $lines.Count - 1))] | Where-Object { $_ -match '^\s{3,}\S' -and $_ -notmatch 'Details:' }) -join ' ').Trim()
            Stop-Setup "The update stopped: $why" $(if ($how) { $how } else { 'Run Mythstead Setup again. If it stops here again, send the details file to support.' })
        }
        Stop-Setup 'The update didn''t finish.' 'Run Mythstead Setup again. If it stops here again, send the details file to support.'
    }
    $updated = $true
}

if (-not $updated) {
# ======================================================================= 5. the questions, in the browser
Say 'Opening the setup page in your browser…'
# WSL shows its own welcome window the first time; it isn't needed for Mythstead
Get-Process -Name 'wslsettings' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
$drives = @(Get-Volume | Where-Object { $_.DriveType -eq 'Fixed' -and $_.DriveLetter -and $_.FileSystem -in 'NTFS', 'ReFS' -and $_.Size -gt 20GB } |
    Sort-Object DriveLetter | ForEach-Object { @{ letter = [string]$_.DriveLetter; label = [string]$_.FileSystemLabel; freeGB = [int]($_.SizeRemaining / 1GB); sizeGB = [int]($_.Size / 1GB) } })
$token = -join ((48..57) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
$envFile = Join-Path $Local 'setup-env.json'
$srvLog = Join-Path $Local 'setup-server.log'
function Start-SetupServer {
    # a setup page left over from an earlier try would hold the port with an old code
    Run 'wsl.exe' "-d $Distro -u root -- pkill -f tools/setup-server.py" 1 | Out-Null
    @{ MS_PLATFORM = 'windows'; MS_HOST_RAM_GB = "$ramGB"; MS_WIN_DRIVES = ('[' + (($drives | ForEach-Object { $_ | ConvertTo-Json -Compress }) -join ',') + ']'); SETUP_TOKEN = $token } |
        ConvertTo-Json -Compress | Set-Content -Path $envFile -Encoding UTF8
    Start-Process -FilePath 'wsl.exe' -NoNewWindow -PassThru -RedirectStandardOutput $srvLog -RedirectStandardError "$srvLog.err" `
        -ArgumentList "-d $Distro -u mythstead -- env MS_ENV_FILE=`"$(WslPath $envFile)`" python3 /home/mythstead/mythstead-src/tools/setup-server.py"
}
function Wait-Page([int]$tries) {
    for ($i = 0; $i -lt $tries; $i++) {
        foreach ($h in '127.0.0.1', 'localhost') {
            try { Invoke-WebRequest -UseBasicParsing -Uri "http://${h}:8079/logo.svg" -TimeoutSec 2 | Out-Null; return $h } catch {}
        }
        if ($server.HasExited) { return $null }
        Pump 1000
    }
    return $null
}
$server = Start-SetupServer
$pageHost = Wait-Page 45
if (-not $pageHost) {
    # is it running inside Mythstead's system, but Windows can't reach it?
    $inside = Run 'wsl.exe' "-d $Distro -u root -- curl -s -o /dev/null -w %{http_code} http://127.0.0.1:8079/logo.svg" 1
    Log "Setup page from inside: $($inside.text)  server exited: $($server.HasExited)"
    Log ("Setup page output: " + (Get-Content $srvLog, "$srvLog.err" -Raw -ErrorAction SilentlyContinue))
    Run 'wsl.exe' '--version' 1 | Out-Null
    $mine = -not (Test-Path $WslCfg) -or ((Get-Content $WslCfg -TotalCount 1) -eq $CfgMark)
    if ($inside.text -match '200' -and $mine -and $build -ge 22621) {
        # Windows can't reach it through the usual NAT relay: share Windows' own network instead (WSL's "mirrored" mode)
        Say 'Fixing the connection to Mythstead''s system…' 'Less than a minute.'
        Write-WslConfig 'networkingMode=mirrored' | Out-Null
        Run 'wsl.exe' '--shutdown' 2 | Out-Null
        Start-Process -FilePath 'wscript.exe' -ArgumentList "`"$vbs`"" -WindowStyle Hidden
        Pump 3000
        $server = Start-SetupServer
        $pageHost = Wait-Page 60
    }
}
if (-not $pageHost) { Stop-Setup 'The setup page didn''t start.' 'Run Mythstead Setup again. If it stops here again, send the details file to support.' }
Log "Setup page is up on $pageHost"
$url = "http://${pageHost}:8079/#t=$token"
Start-Process $url
}

# ======================================================================= 6. Start menu, desktop and the uninstaller
$icoDest = Join-Path $Local 'mythstead.ico'; Copy-Item -Force (Join-Path $Here 'mythstead.ico') $icoDest
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Mythstead'
New-Item -ItemType Directory -Force -Path $menu | Out-Null
$urlFile = "[InternetShortcut]`r`nURL=http://localhost:8097/`r`nIconFile=$icoDest`r`nIconIndex=0`r`n"
Set-Content -Path (Join-Path $menu 'Olympus.url') -Value $urlFile -Encoding ASCII
Set-Content -Path (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Olympus.url') -Value $urlFile -Encoding ASCII
$sh = New-Object -ComObject WScript.Shell
$lnk = $sh.CreateShortcut((Join-Path $menu 'Mythstead Setup.lnk'))
$lnk.TargetPath = $Hidden; $lnk.Arguments = (HiddenArgs (Join-Path $Here 'setup.ps1'))
$lnk.IconLocation = $icoDest; $lnk.Description = 'Update or repair Mythstead'; $lnk.Save()
$un = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Mythstead'
New-Item -Path $un -Force | Out-Null
$ver = (Select-String -Path (Join-Path $Product 'mythstead.conf') -Pattern '^MYTHSTEAD_VERSION="([^"]+)"').Matches[0].Groups[1].Value
Set-ItemProperty -Path $un -Name DisplayName -Value 'Mythstead'
Set-ItemProperty -Path $un -Name DisplayVersion -Value $ver
Set-ItemProperty -Path $un -Name Publisher -Value 'Mythstead'          # the product's name in Installed apps, not a person's
Set-ItemProperty -Path $un -Name DisplayIcon -Value $icoDest
Set-ItemProperty -Path $un -Name UninstallString -Value ("$Hidden " + (HiddenArgs (Join-Path $Here 'uninstall.ps1')))
Set-ItemProperty -Path $un -Name NoModify -Value 1 -Type DWord
Set-ItemProperty -Path $un -Name NoRepair -Value 1 -Type DWord

# ======================================================================= 7. stay awake, so your phone can always reach it
$bar.Style = 'Blocks'
if (-not (Test-Path (Join-Path $Local 'asked-sleep'))) {
    New-Item -ItemType File -Force -Path (Join-Path $Local 'asked-sleep') | Out-Null
    if (Ask ("Keep this PC from going to sleep while it's plugged in?`n`nYour phone can only reach Mythstead while this PC is awake. " +
            "The screen still turns off as usual. (Recommended for a PC that's always plugged in.)")) {
        $was = (& powercfg.exe /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE | Select-String 'Current AC Power Setting Index: 0x([0-9a-f]+)').Matches |
            Select-Object -First 1 | ForEach-Object { [Convert]::ToInt32($_.Groups[1].Value, 16) }
        if ($null -ne $was) { Set-Content -Path (Join-Path $Local 'sleep-was.txt') -Value ([int]($was / 60)) }
        & powercfg.exe /change standby-timeout-ac 0 | Out-Null
        Log 'Sleep on mains power: off'
    }
}

if ($updated) {
    Say 'Mythstead is up to date.' 'Opening Olympus. Press Ctrl+Shift+R there if it still looks the same.'
    Start-Process 'http://localhost:8097/'
    Pump 5000
    $script:Finished = $true; $form.Close()
    return
}
Say 'The setup page is open in your browser.' "Finish there. If you closed it by mistake, click Open it again.`nThis window closes by itself when setup is done."
$btn.Text = 'Open it again'; $btn.Visible = $true
$script:BtnMode = 'reopen'; $script:SetupUrl = $url
$bar.Style = 'Marquee'
while (-not $server.HasExited -and $form.Visible) { Pump 500 }
Log 'Setup page finished'
$script:Finished = $true; $form.Close()
