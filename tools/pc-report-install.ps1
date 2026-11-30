# Lets Olympus show this Windows PC (CPU, temperature, memory, graphics, storage, drives' health, on or off) and its
# Performance page, when Mythstead runs on another PC. Olympus gives the exact line in Settings › PCs; paste it into
# PowerShell opened as administrator (right-click Start › Terminal (Admin)).
#
# It only reports (plus the power plan and clearing Windows' temporary files, when you ask in Olympus). It answers on
# this PC's Tailscale address only, and only to Olympus's key. Remove it any time from Settings › Apps › Installed apps.
param([string]$Key = '', [string]$Base = '', [switch]$Remove)
$ErrorActionPreference = 'Stop'
$Dir = Join-Path $env:ProgramData 'Mythstead\pc-report'
$Task = 'Mythstead PC report'
$Rule = 'Mythstead PC report (Olympus, over Tailscale)'
$Uninst = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\MythsteadPcReport'
function Done([string]$m) { Write-Host "✓ $m" -ForegroundColor Green }
function Fail([string]$m) { throw "✗ $m" }
# Windows PowerShell reads a script file without a BOM as the old Windows code page, which garbles (and can break)
# anything beyond plain English letters: so saved copies get one
function Save-Script([string]$url, [string]$to) {
    $txt = (Invoke-WebRequest -UseBasicParsing -Uri $url).Content
    if ($txt -is [byte[]]) { $txt = [Text.Encoding]::UTF8.GetString($txt) }
    [IO.File]::WriteAllText($to, $txt, (New-Object Text.UTF8Encoding $true))
}

function Main {
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $admin -and $Remove -and $PSCommandPath) {     # from Installed apps: ask Windows for administrator rights
        Start-Process -Verb RunAs -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
            -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Remove"
        return
    }
    if (-not $admin) { Fail 'This needs PowerShell opened as administrator: right-click Start, choose Terminal (Admin), then paste the line again.' }

    function Remove-Helper {
        Unregister-ScheduledTask -TaskName $Task -Confirm:$false -ErrorAction SilentlyContinue
        Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'pc-report\.ps1' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Get-NetFirewallRule -DisplayName $Rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
        Remove-Item -Recurse -Force $Uninst -ErrorAction SilentlyContinue
    }
    if ($Remove) {
        Remove-Helper
        Remove-Item -Recurse -Force $Dir -ErrorAction SilentlyContinue
        Done 'Removed. Olympus shows this PC as off; remove it there in Settings › PCs.'
        return
    }

    if ($Key -notmatch '^[A-Za-z0-9_-]{20,}$' -or $Base -notmatch '^https?://') { Fail 'Copy the whole line from Olympus › Settings › PCs (it has this PC''s key in it).' }
    $ts = @("$env:ProgramFiles\Tailscale\tailscale.exe", "${env:ProgramFiles(x86)}\Tailscale\tailscale.exe") | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if (-not $ts) { Fail 'Tailscale isn''t on this PC. Install it from tailscale.com and sign in with the same account as your server, then paste the line again.' }
    $ip = (& $ts ip -4 2>$null | Select-Object -First 1)
    if ($ip -notmatch '^\d+\.\d+\.\d+\.\d+$') { Fail 'Tailscale is installed but not connected. Open Tailscale from the taskbar and sign in, then paste the line again.' }
    $ip = $ip.Trim()

    Write-Host 'Letting Olympus show this PC…' -ForegroundColor White
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    Remove-Helper                                                              # a fresh start if it was here before
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    # only Windows itself and administrators can open this folder (it holds the key). Set on the folder before anything
    # goes in it, so every file inherits it; /reset makes files from an earlier install inherit it too.
    & icacls.exe $Dir /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' /Q | Out-Null
    & icacls.exe "$Dir\*" /reset /T /C /Q 2>$null | Out-Null
    try { Save-Script "$Base/pc/pc-report.ps1" (Join-Path $Dir 'pc-report.ps1') }
    catch { Fail "Couldn't reach Olympus at $Base. Check Tailscale is on, on both PCs." }
    [IO.File]::WriteAllText((Join-Path $Dir 'key'), $Key)

    # a copy of this installer, so it can be removed later from Installed apps without the server
    $self = Join-Path $Dir 'pc-report-install.ps1'
    try { Save-Script "$Base/pc/install.ps1" $self } catch {}
    New-Item -Force -Path $Uninst | Out-Null
    $ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
    foreach ($kv in @{ DisplayName = 'Mythstead PC report'; Publisher = 'Mythstead'; DisplayVersion = '1.0.0'; NoModify = 1; NoRepair = 1
                       UninstallString = "`"$ps`" -NoProfile -ExecutionPolicy Bypass -File `"$self`" -Remove"
                       Comments = 'Lets Olympus (Mythstead) show this PC. It only reports.' }.GetEnumerator()) {
        New-ItemProperty -Path $Uninst -Name $kv.Key -Value $kv.Value -Force | Out-Null
    }

    # Olympus reaches it over Tailscale only
    New-NetFirewallRule -DisplayName $Rule -Direction Inbound -Protocol TCP -LocalPort 7798 -RemoteAddress '100.64.0.0/10' -Action Allow -Profile Any | Out-Null

    # runs in the background from start-up, as Windows itself (it reads drives' health and the power plan, which need that)
    $action = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$(Join-Path $Dir 'pc-report.ps1')`""
    $atBoot = New-ScheduledTaskTrigger -AtStartup
    $every5 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)   # starts it again if it ever stops
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -MultipleInstances IgnoreNew -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable
    $principal = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -LogonType ServiceAccount -RunLevel Highest
    Register-ScheduledTask -TaskName $Task -Action $action -Trigger @($atBoot, $every5) -Settings $settings -Principal $principal `
        -Description 'Mythstead: lets Olympus show this PC (it only reports).' | Out-Null
    Start-ScheduledTask -TaskName $Task

    for ($i = 0; $i -lt 15; $i++) {
        Start-Sleep -Seconds 2
        try {
            $r = Invoke-RestMethod -UseBasicParsing -Uri "http://${ip}:7798/stats" -Headers @{ Authorization = "Bearer $Key" } -TimeoutSec 10
            if ($r.ok) {
                Done 'Done. Olympus shows this PC within a few seconds.'
                Write-Host '  To take it off this PC later: Settings › Apps › Installed apps › Mythstead PC report › Uninstall.'
                return
            }
        } catch {}
    }
    Fail "It's installed, but not answering yet. Give it a minute; if Olympus still shows this PC as off, send support the file $Dir\pc-report.log"
}
try { Main }
catch {
    $m = $_.Exception.Message
    Write-Host $(if ($m -like '✗*') { $m } else { "✗ Something went wrong: $m" }) -ForegroundColor Red
}
