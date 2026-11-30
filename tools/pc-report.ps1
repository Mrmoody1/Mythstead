# pc-report for Windows: lets Olympus show this Windows PC (CPU, temperature, memory, graphics, storage, drives' health,
# on or off) and its Performance page, when Mythstead itself runs on another PC (a mini PC server, say).
#
# It only reports, plus the two things Olympus's Performance page can ask for: the power plan, and clearing Windows'
# temporary files. It answers on this PC's Tailscale address only, and only to requests carrying the key Olympus gave.
# Runs in the background as the scheduled task "Mythstead PC report" (made by pc-report-install.ps1).
param([int]$Port = 7798)
$ErrorActionPreference = 'SilentlyContinue'
$Dir = Join-Path $env:ProgramData 'Mythstead\pc-report'
$KeyFile = Join-Path $Dir 'key'
$Log = Join-Path $Dir 'pc-report.log'
function Log([string]$m) { try { Add-Content -Path $Log -Value ("{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $m) } catch {} }
function UnixNow { [double]([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()) / 1000 }

function Tailscale-Exe {
    foreach ($p in @("$env:ProgramFiles\Tailscale\tailscale.exe", "${env:ProgramFiles(x86)}\Tailscale\tailscale.exe")) { if ($p -and (Test-Path $p)) { return $p } }
    (Get-Command tailscale.exe -ErrorAction SilentlyContinue).Source
}
function Tailscale-IP {
    $ts = Tailscale-Exe
    if ($ts) { $ip = (& $ts ip -4 2>$null | Select-Object -First 1); if ($ip -match '^\d+\.\d+\.\d+\.\d+$') { return $ip.Trim() } }
    # fall back to the Tailscale network adapter's own address
    (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -match '^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.' } | Select-Object -First 1).IPAddress
}

# ---------------------------------------------------------------- what the home-screen card shows (/stats)
$script:drives = $null; $script:drivesAt = 0
function Get-DriveHealth {
    if ($script:drives -and (UnixNow) - $script:drivesAt -lt 1800) { return $script:drives }
    $list = @()
    foreach ($d in Get-PhysicalDisk) {
        if ([string]$d.BusType -eq 'USB') { continue }
        $r = $d | Get-StorageReliabilityCounter
        $problems = @()
        $health = switch ([string]$d.HealthStatus) { 'Healthy' { 'good' } 'Warning' { 'warning' } 'Unhealthy' { 'failing' } default { 'unknown' } }
        if ($r.Wear -ge 80) { $problems += "it is $($r.Wear)% worn out"; if ($health -eq 'good') { $health = 'warning' } }
        if ($r.ReadErrorsUncorrected -gt 0) { $problems += "$($r.ReadErrorsUncorrected) read errors it couldn't fix"; if ($health -eq 'good') { $health = 'warning' } }
        if ($health -eq 'failing') { $problems += 'its own health check says it is failing' }
        $list += [ordered]@{
            device = "Disk $($d.DeviceId)"; model = ([string]$d.FriendlyName).Trim(); size = [int64]$d.Size
            temp = $(if ($r.Temperature) { [int]$r.Temperature } else { $null })
            hours = $(if ($r.PowerOnHours) { [int]$r.PowerOnHours } else { $null })
            worn = $(if ($null -ne $r.Wear) { [int]$r.Wear } else { $null })
            health = $health; problems = $problems
        }
    }
    $script:drives = [ordered]@{ checked = (UnixNow); drives = $list; source = 'windows' }
    $script:drivesAt = UnixNow
    $script:drives
}
function Get-Gpu {
    $smi = @("$env:SystemRoot\System32\nvidia-smi.exe", "$env:ProgramFiles\NVIDIA Corporation\NVSMI\nvidia-smi.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $smi) { return $null }
    $line = & $smi --query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,power.draw --format=csv,noheader,nounits 2>$null | Select-Object -First 1
    if (-not $line) { return $null }
    $f = @($line -split ',' | ForEach-Object { $_.Trim() })
    $num = { param($v) $x = 0.0; if ([double]::TryParse($v, [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$x)) { $x } else { $null } }
    [ordered]@{ name = $f[0]; util = [int](& $num $f[1]); temp = [int](& $num $f[2]); memUsed = [int64](& $num $f[3]) * 1MB; memTotal = [int64](& $num $f[4]) * 1MB; power = (& $num $f[5]) }
}
function Get-CpuTemp {
    $tz = Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature
    if ($tz) { $t = ($tz | Measure-Object CurrentTemperature -Maximum).Maximum / 10 - 273.15; if ($t -gt 5 -and $t -lt 120) { return [int][math]::Round($t) } }
    $null
}
function Get-Stats {
    $cpu = Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor
    $os = Get-CimInstance Win32_OperatingSystem
    $memTotal = [int64]$os.TotalVisibleMemorySize * 1024; $memFree = [int64]$os.FreePhysicalMemory * 1024
    $disks = @(Get-Volume | Where-Object { $_.DriveType -eq 'Fixed' -and $_.DriveLetter -and $_.Size -gt 8GB } | Sort-Object { $_.DriveLetter -ne $env:SystemDrive[0] }, DriveLetter |
        Select-Object -First 4 | ForEach-Object { [ordered]@{ path = "$($_.DriveLetter):"; total = [int64]$_.Size; used = [int64]($_.Size - $_.SizeRemaining); free = [int64]$_.SizeRemaining } })
    [ordered]@{
        ok = $true; host = $env:COMPUTERNAME; os = 'windows'
        cpu = [int](($cpu | Where-Object Name -eq '_Total').PercentProcessorTime); cpus = [int]$env:NUMBER_OF_PROCESSORS; load = @(0, 0, 0)
        cpuTemp = (Get-CpuTemp); mem = [ordered]@{ total = $memTotal; used = $memTotal - $memFree }; gpu = (Get-Gpu)
        disks = $disks; drives = (Get-DriveHealth); uptime = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalSeconds); at = (UnixNow)
    }
}

# ---------------------------------------------------------------- Performance (/perf)
$Friendly = @{
    'chrome' = 'Chrome'; 'msedge' = 'Edge'; 'firefox' = 'Firefox'; 'explorer' = 'File Explorer'; 'steam' = 'Steam'
    'steamwebhelper' = 'Steam'; 'discord' = 'Discord'; 'spotify' = 'Spotify'; 'code' = 'VS Code'; 'vmmem' = 'WSL'; 'vmmemwsl' = 'WSL'
    'msmpeng' = 'Windows Security scan'; 'searchindexer' = 'Windows search'; 'dwm' = 'Windows desktop'; 'svchost' = 'Windows services'
    'system' = 'Windows'; 'teams' = 'Teams'; 'ms-teams' = 'Teams'; 'onedrive' = 'OneDrive'; 'cs2' = 'Counter-Strike 2'; 'obs64' = 'OBS'
    'tailscaled' = 'Tailscale'; 'tailscale-ipn' = 'Tailscale'; 'claude' = 'Claude'; 'ollama' = 'Ollama'; 'ollama app' = 'Ollama'
}
# Windows' own power plans (the classic ones; many PCs only show Balanced until the others are added)
$Plans = [ordered]@{ 'power-saver' = 'a1841308-3541-4fab-bc81-f71556f20b4a'; 'balanced' = '381b4222-f694-41f0-9685-ff5bb260df2e'; 'performance' = '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c' }
function Plan-List { @(& powercfg.exe /list 2>$null | ForEach-Object { if ($_ -match '([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\s+\((.+?)\)') { [pscustomobject]@{ guid = $Matches[1]; name = $Matches[2] } } }) }
function Plan-For([string]$mode) {
    # the plan itself, or a copy of it made earlier (Windows gives copies new ids, so they're found by name)
    $names = @{ 'power-saver' = 'Power saver'; 'balanced' = 'Balanced'; 'performance' = 'High performance' }
    $l = Plan-List
    $hit = $l | Where-Object { $_.guid -eq $Plans[$mode] } | Select-Object -First 1
    if (-not $hit) { $hit = $l | Where-Object { $_.name -eq $names[$mode] } | Select-Object -First 1 }
    $hit
}
function Get-Power {
    $act = (& powercfg.exe /getactivescheme 2>$null) -join ' '
    $g = if ($act -match '([0-9a-f]{8}-[0-9a-f-]{27})\s+\((.+?)\)') { $Matches[1] } else { '' }
    $mode = $null
    foreach ($k in $Plans.Keys) { $p = Plan-For $k; if ($p -and $p.guid -eq $g) { $mode = $k } }
    [ordered]@{ via = 'windows'; mode = $mode; modes = 'power-saver,balanced,performance' }
}
function Set-Power([string]$mode) {
    if (-not $Plans.Contains($mode)) { return @{ error = 'not a power mode' } }
    $p = Plan-For $mode
    if (-not $p) {   # not on this PC's list yet: add Windows' standard one
        $out = (& powercfg.exe /duplicatescheme $Plans[$mode] 2>&1) -join ' '
        if ($out -match '([0-9a-f]{8}-[0-9a-f-]{27})') { $p = [pscustomobject]@{ guid = $Matches[1] } }
    }
    if (-not $p) { return @{ error = 'this PC does not offer that mode' } }
    & powercfg.exe /setactive $p.guid 2>$null | Out-Null
    Get-Power
}
function Get-Perf {
    $n = [math]::Max(1, [int]$env:NUMBER_OF_PROCESSORS)
    # a 1-second sample, like the Linux helper (the formatted counters are already averaged over the last second)
    Start-Sleep -Milliseconds 900
    $cpu = Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor
    $cores = @($cpu | Where-Object { $_.Name -match '^\d+$' } | Sort-Object { [int]$_.Name } | ForEach-Object { [int]$_.PercentProcessorTime })
    $procs = Get-CimInstance Win32_PerfFormattedData_PerfProc_Process | Where-Object { $_.Name -notin '_Total', 'Idle' }
    $groups = @{}
    foreach ($p in $procs) {
        $base = ($p.Name -replace '#\d+$', '').ToLower()
        $name = if ($Friendly.ContainsKey($base)) { $Friendly[$base] } else { $p.Name -replace '#\d+$', '' }
        if (-not $groups.ContainsKey($name)) { $groups[$name] = [ordered]@{ name = $name; cpu = 0.0; mem = [int64]0; gpu = 0; n = 0 } }
        $groups[$name].cpu += [double]$p.PercentProcessorTime / $n
        $groups[$name].mem += [int64]$p.WorkingSetPrivate
        $groups[$name].n += 1
    }
    $apps = @($groups.Values | Where-Object { $_.cpu -ge 0.2 -or $_.mem -ge 50MB } | Sort-Object { $_.cpu }, { $_.mem } -Descending | Select-Object -First 12 |
        ForEach-Object { $_.cpu = [math]::Round($_.cpu, 1); $_ })
    $pi = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation | Where-Object Name -eq '_Total'
    $max = (Get-CimInstance Win32_Processor | Select-Object -First 1).MaxClockSpeed
    $mhz = if ($pi -and $pi.PercentProcessorPerformance -and $max) { [int]($max * $pi.PercentProcessorPerformance / 100) } else { $null }
    [ordered]@{
        apps = $apps; cpus = $n; power = (Get-Power)
        live = [ordered]@{ all = $(if ($cores.Count) { [int](($cores | Measure-Object -Average).Average) } else { $null }); cores = $cores }
        clocks = [ordered]@{ mhz = $mhz; mhzMax = $(if ($max) { [int]$max } else { $null }) }; cpuT = (Get-CpuTemp); gpu = (Get-Gpu)
    }
}

# ---------------------------------------------------------------- clean-up: Windows' own leftovers, never your files
function Clean-Places {
    $p = @(
        @{ label = 'Windows temporary files'; path = "$env:SystemRoot\Temp" },
        @{ label = 'Downloaded Windows updates (already installed)'; path = "$env:SystemRoot\SoftwareDistribution\Download" }
    )
    foreach ($u in Get-ChildItem "$env:SystemDrive\Users" -Directory) {
        $t = Join-Path $u.FullName 'AppData\Local\Temp'
        if (Test-Path $t) { $p += @{ label = 'Apps'' temporary files'; path = $t } }
    }
    $p
}
function Old-Files([string]$path) {   # only files untouched for 2 days: nothing in use right now
    $cut = (Get-Date).AddDays(-2)
    Get-ChildItem -LiteralPath $path -Recurse -Force -File -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -lt $cut }
}
function Clean-Preview {
    $rows = [ordered]@{}
    foreach ($c in Clean-Places) {
        $sum = (Old-Files $c.path | Measure-Object Length -Sum).Sum
        $rows[$c.label] = [int64]($rows[$c.label] + [int64]$sum)
    }
    $do = 0; try { $do = [int64]((Get-DeliveryOptimizationStatus | Measure-Object FileSizeInCache -Sum).Sum) } catch {}
    if ($do) { $rows['Update sharing cache (Delivery Optimization)'] = $do }
    $list = @($rows.Keys | ForEach-Object { , @($_, [int64]$rows[$_]) })
    [ordered]@{ rows = $list; total = [int64](($rows.Values | Measure-Object -Sum).Sum) }
}
function Clean-Up {
    $before = (Get-Volume -DriveLetter $env:SystemDrive[0]).SizeRemaining
    foreach ($c in Clean-Places) { Old-Files $c.path | Remove-Item -Force -ErrorAction SilentlyContinue }
    try { Delete-DeliveryOptimizationCache -Force } catch {}
    $after = (Get-Volume -DriveLetter $env:SystemDrive[0]).SizeRemaining
    [ordered]@{ freed = [int64][math]::Max(0, $after - $before) }
}

# ---------------------------------------------------------------- the tiny web server, on the Tailscale address only
function Send($stream, [int]$code, $obj) {
    $body = [Text.Encoding]::UTF8.GetBytes(($obj | ConvertTo-Json -Depth 8 -Compress))
    $status = @{ 200 = 'OK'; 404 = 'Not Found'; 400 = 'Bad Request' }[$code]
    $head = [Text.Encoding]::ASCII.GetBytes("HTTP/1.1 $code $status`r`nContent-Type: application/json`r`nContent-Length: $($body.Length)`r`nConnection: close`r`n`r`n")
    $stream.Write($head, 0, $head.Length); $stream.Write($body, 0, $body.Length); $stream.Flush()
}
function Same([string]$a, [string]$b) {   # compares every character, so timing doesn't give the key away
    if ($a.Length -ne $b.Length -or -not $b) { return $false }
    $d = 0; for ($i = 0; $i -lt $a.Length; $i++) { $d = $d -bor ([int]$a[$i] -bxor [int]$b[$i]) }; $d -eq 0
}
function Handle($client) {
    $client.ReceiveTimeout = 5000; $client.SendTimeout = 15000
    $s = $client.GetStream()
    $reader = New-Object IO.StreamReader($s, [Text.Encoding]::ASCII, $false, 4096, $true)
    $first = $reader.ReadLine()
    if (-not $first) { return }
    $parts = $first -split ' '; $method = $parts[0]; $path = ($parts[1] -split '\?')[0]
    $hdr = @{}
    while (($l = $reader.ReadLine())) { $i = $l.IndexOf(':'); if ($i -gt 0) { $hdr[$l.Substring(0, $i).Trim().ToLower()] = $l.Substring($i + 1).Trim() } }
    $want = ''; try { $want = (Get-Content -Raw $KeyFile).Trim() } catch {}
    $got = ([string]$hdr['authorization']) -replace '^Bearer\s+', ''
    if (-not (Same $got $want)) { Send $s 404 @{ error = 'not found' }; return }
    $body = @{}
    $len = [int]($hdr['content-length'])
    if ($len -gt 0 -and $len -le 4096) { $buf = New-Object char[] $len; $null = $reader.Read($buf, 0, $len); try { $body = (-join $buf) | ConvertFrom-Json } catch {} }
    switch -Regex ("$method $path") {
        '^GET /stats$' { Send $s 200 (Get-Stats); break }
        '^GET /perf$' { Send $s 200 (Get-Perf); break }
        '^POST /perf/power$' { Send $s 200 (Set-Power ([string]$body.mode)); break }
        '^POST /perf/cleanup-preview$' { Send $s 200 (Clean-Preview); break }
        '^POST /perf/cleanup$' { Send $s 200 (Clean-Up); break }
        default { Send $s 404 @{ error = 'not found' } }
    }
}

Log 'starting'
$ip = $null
for ($i = 0; $i -lt 120 -and -not $ip; $i++) { $ip = Tailscale-IP; if (-not $ip) { Start-Sleep -Seconds 5 } }   # Tailscale may still be starting
if (-not $ip) { Log "Tailscale isn't running on this PC, so there's no private address to answer on"; exit 1 }
$listener = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Parse($ip), $Port)
try { $listener.Start() } catch { Log "couldn't listen on ${ip}:$Port ($($_.Exception.Message))"; exit 1 }
Log "answering Olympus on ${ip}:$Port"
$checked = Get-Date
while ($true) {
    if ($listener.Pending()) {
        $c = $listener.AcceptTcpClient()
        try { Handle $c } catch { Log "request failed: $($_.Exception.Message)" } finally { $c.Close() }
    } else { Start-Sleep -Milliseconds 100 }
    # Tailscale's address changed (a new sign-in): stop, and the scheduled task starts this again on the new one
    if (((Get-Date) - $checked).TotalSeconds -gt 60) {
        $checked = Get-Date
        if ((Tailscale-IP) -ne $ip) { Log 'Tailscale address changed'; $listener.Stop(); exit 2 }
    }
}
