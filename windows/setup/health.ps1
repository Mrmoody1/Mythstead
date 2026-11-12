# Mythstead health for Windows
# Mythstead's apps run inside WSL, which can't see the real PC. This script runs in the background as SYSTEM
# (a scheduled task made by the setup) and writes what Olympus shows for this PC, as small JSON files in
#   %ProgramData%\Mythstead\health
# It only reads: it never changes anything on the PC.
#
#   health.ps1 -Mode loop     every 5 s: CPU, memory, network speed · every 5 min: home network · every 30 min: drives
#   health.ps1 -Mode talos    the security check-up (every 6 hours, started by the loop)
param([ValidateSet('loop', 'talos', 'drives', 'network', 'perf')][string]$Mode = 'loop')
$ErrorActionPreference = 'SilentlyContinue'
$Out = Join-Path $env:ProgramData 'Mythstead\health'
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$Utf8 = New-Object System.Text.UTF8Encoding $false

function Save([string]$name, $obj) {
    $json = $obj | ConvertTo-Json -Depth 8 -Compress
    $tmp = Join-Path $Out "$name.tmp"
    [System.IO.File]::WriteAllText($tmp, $json, $Utf8)
    Move-Item -Force -Path $tmp -Destination (Join-Path $Out $name)
}
function UnixNow { [double]([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()) / 1000 }

# ---------------------------------------------------------------- drives (Argus)
function Get-Drives {
    $list = @()
    foreach ($d in Get-PhysicalDisk) {
        $r = $d | Get-StorageReliabilityCounter
        $problems = @()
        $health = switch ([string]$d.HealthStatus) { 'Healthy' { 'good' } 'Warning' { 'warning' } 'Unhealthy' { 'failing' } default { 'unknown' } }
        if ($r.Wear -ge 80) { $problems += "it is $($r.Wear)% worn out"; if ($health -eq 'good') { $health = 'warning' } }
        if ($r.ReadErrorsUncorrected -gt 0) { $problems += "$($r.ReadErrorsUncorrected) read errors it couldn't fix"; if ($health -eq 'good') { $health = 'warning' } }
        if ($health -eq 'failing') { $problems += "its own health check says it is failing" }
        $list += [ordered]@{
            device = "Disk $($d.DeviceId)"; model = [string]$d.FriendlyName; size = [int64]$d.Size
            temp = $(if ($r.Temperature) { [int]$r.Temperature } else { $null })
            hours = $(if ($r.PowerOnHours) { [int]$r.PowerOnHours } else { $null })
            worn = $(if ($null -ne $r.Wear) { [int]$r.Wear } else { $null })
            health = $health; problems = $problems; media = [string]$d.MediaType
        }
    }
    Save 'drives.json' ([ordered]@{ checked = (UnixNow); drives = $list; source = 'windows' })
}

# ---------------------------------------------------------------- CPU, memory, network speed, apps (Performance)
$script:prevNet = $null; $script:apps = @(); $script:appsAt = 0
$Friendly = @{
    'chrome' = 'Chrome'; 'msedge' = 'Edge'; 'firefox' = 'Firefox'; 'explorer' = 'File Explorer'; 'steam' = 'Steam'
    'steamwebhelper' = 'Steam'; 'discord' = 'Discord'; 'spotify' = 'Spotify'; 'code' = 'VS Code'; 'vmmem' = 'Mythstead (WSL)'
    'vmmemwsl' = 'Mythstead (WSL)'; 'wslservice' = 'Mythstead (WSL)'; 'msmpeng' = 'Windows Security scan'; 'searchindexer' = 'Windows search'
    'dwm' = 'Windows desktop'; 'svchost' = 'Windows services'; 'system' = 'Windows'; 'teams' = 'Teams'; 'ms-teams' = 'Teams'
    'onedrive' = 'OneDrive'; 'cs2' = 'Counter-Strike 2'; 'obs64' = 'OBS'; 'tailscaled' = 'Tailscale'
}
function Get-Perf {
    $cpu = Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor
    $total = ($cpu | Where-Object Name -eq '_Total').PercentProcessorTime
    $cores = @($cpu | Where-Object { $_.Name -match '^\d+$' } | Sort-Object { [int]$_.Name } | ForEach-Object { [double]$_.PercentProcessorTime })
    $os = Get-CimInstance Win32_OperatingSystem
    $memTotal = [int64]$os.TotalVisibleMemorySize * 1024; $memFree = [int64]$os.FreePhysicalMemory * 1024
    $temp = $null
    $tz = Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature
    if ($tz) { $t = ($tz | Measure-Object CurrentTemperature -Maximum).Maximum / 10 - 273.15; if ($t -gt 5 -and $t -lt 120) { $temp = [math]::Round($t) } }
    # network speed: bytes per second across connected adapters since last time
    $now = UnixNow
    $stats = Get-NetAdapterStatistics | Where-Object { (Get-NetAdapter -Name $_.Name).Status -eq 'Up' }
    $rx = ($stats | Measure-Object ReceivedBytes -Sum).Sum; $tx = ($stats | Measure-Object SentBytes -Sum).Sum
    $rate = $null
    if ($script:prevNet) {
        $dt = [math]::Max(0.5, $now - $script:prevNet.at)
        $rate = [ordered]@{ down = [math]::Max(0, ($rx - $script:prevNet.rx) / $dt); up = [math]::Max(0, ($tx - $script:prevNet.tx) / $dt) }
    }
    $script:prevNet = @{ at = $now; rx = $rx; tx = $tx }
    # what's using the PC, every 15 seconds (it's the slowest part)
    if ($now - $script:appsAt -gt 15) {
        $n = [math]::Max(1, $cores.Count)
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
        $script:apps = @($groups.Values | Where-Object { $_.cpu -ge 0.2 -or $_.mem -ge 50MB } | Sort-Object { $_.cpu }, { $_.mem } -Descending | Select-Object -First 12 |
            ForEach-Object { $_.cpu = [math]::Round($_.cpu, 1); $_ })
        $script:appsAt = $now
    }
    Save 'perf.json' ([ordered]@{
        at = $now; cpu = [double]$total; cores = $cores; cpus = $cores.Count; cpuTemp = $temp
        mem = [ordered]@{ total = $memTotal; used = $memTotal - $memFree }
        uptime = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalSeconds)
        net = $rate; apps = $script:apps
    })
}

# ---------------------------------------------------------------- home network (Iris)
function Ping-Stats([string]$target, [int]$count = 10) {
    if (-not $target) { return $null }
    $p = New-Object System.Net.NetworkInformation.Ping
    $times = @(); $lost = 0
    for ($i = 0; $i -lt $count; $i++) {
        $r = $p.Send($target, 1000)
        if ($r.Status -eq 'Success') { $times += [double]$r.RoundtripTime } else { $lost++ }
        Start-Sleep -Milliseconds 200
    }
    if ($times.Count -eq 0) { return [ordered]@{ ms = $null; loss = 100.0; jitter = $null } }
    $avg = ($times | Measure-Object -Average).Average
    $sd = [math]::Sqrt((($times | ForEach-Object { ($_ - $avg) * ($_ - $avg) }) | Measure-Object -Average).Average)
    [ordered]@{ ms = [math]::Round($avg, 1); loss = [math]::Round(100.0 * $lost / $count, 1); jitter = [math]::Round($sd, 1) }
}
function Is-Private([string]$ip) { $ip -match '^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.|127\.)' }
function Get-Network {
    $route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object { $_.RouteMetric + $_.InterfaceMetric } | Select-Object -First 1
    if (-not $route) { return }
    $gw = $route.NextHop; $idx = $route.InterfaceIndex
    $ipa = Get-NetIPAddress -InterfaceIndex $idx -AddressFamily IPv4 | Select-Object -First 1
    $me = $ipa.IPAddress; $prefix = [int]$ipa.PrefixLength
    $ad = Get-NetAdapter -InterfaceIndex $idx
    $wifi = [bool]($ad.PhysicalMediaType -match '802\.11' -or $ad.NdisPhysicalMedium -eq 9)
    $link = [ordered]@{ dev = [string]$ad.Name; wifi = $wifi; speed = [int]([int64]$ad.ReceiveLinkSpeed / 1000000) }
    # the first hop past the router is the internet provider (remembered for 6 hours)
    $hopFile = Join-Path $Out 'provider-hop.txt'
    $hop = $null
    if ((Test-Path $hopFile) -and ((Get-Date) - (Get-Item $hopFile).LastWriteTime).TotalHours -lt 6) { $hop = (Get-Content $hopFile -Raw).Trim() }
    if (-not $hop) {
        $p = New-Object System.Net.NetworkInformation.Ping
        for ($ttl = 2; $ttl -le 6 -and -not $hop; $ttl++) {
            $r = $p.Send('1.1.1.1', 1500, (New-Object byte[] 32), (New-Object System.Net.NetworkInformation.PingOptions($ttl, $true)))
            if ($r.Address -and -not (Is-Private $r.Address.ToString())) { $hop = $r.Address.ToString() }
        }
        if ($hop) { [System.IO.File]::WriteAllText($hopFile, $hop) }
    }
    $a = Ping-Stats '1.1.1.1'; $b = Ping-Stats '8.8.8.8'
    $internet = if ($a.loss -le $b.loss) { $a } else { $b }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    Resolve-DnsName -Name ("mythstead-{0}.example.com" -f (Get-Random)) -DnsOnly -NoHostsFile -QuickTimeout | Out-Null
    $dns = [int]$sw.ElapsedMilliseconds
    # wake up every device on the local /24 so Windows learns about them, then read Windows' list
    if ($me -match '^(\d+\.\d+\.\d+)\.\d+$') {
        $net = $Matches[1]
        [System.Threading.Tasks.Task[]]$tasks = foreach ($i in 1..254) { (New-Object System.Net.NetworkInformation.Ping).SendPingAsync("$net.$i", 400) }
        try { [System.Threading.Tasks.Task]::WaitAll($tasks, 4000) | Out-Null } catch {}
    }
    $neigh = @(Get-NetNeighbor -AddressFamily IPv4 -InterfaceIndex $idx |
        Where-Object { $_.State -in 'Reachable', 'Stale', 'Delay', 'Probe', 'Permanent' -and $_.LinkLayerAddress -and $_.LinkLayerAddress -notmatch '^(00-){5}00$|^(FF-){5}FF$' -and $_.IPAddress -notmatch '\.255$' } |
        ForEach-Object { [ordered]@{ ip = $_.IPAddress; mac = $_.LinkLayerAddress.ToLower().Replace('-', ':') } })
    # this PC itself
    $neigh += [ordered]@{ ip = $me; mac = ([string]$ad.MacAddress).ToLower().Replace('-', ':'); name = $env:COMPUTERNAME }
    Save 'network.json' ([ordered]@{
        at = (UnixNow); gateway = $gw; me = $me; prefix = $prefix; link = $link
        router = (Ping-Stats $gw); providerHop = $hop; provider = $(if ($hop) { Ping-Stats $hop } else { $null })
        internet = $internet; dns = $dns; neighbours = $neigh
    })
}

# ---------------------------------------------------------------- security check-up (Talos)
function Check([string]$key, [string]$level, [string]$title, [string]$detail, [string]$fix = '') {
    [ordered]@{ key = $key; level = $level; title = $title; detail = $detail; fix = $fix }
}
$Known = @{
    'svchost' = 'A Windows service'; 'System' = 'Windows (file sharing and system)'; 'lsass' = 'Windows sign-in'; 'wininit' = 'Windows'
    'services' = 'Windows services'; 'spoolsv' = 'Printing'; 'wslrelay' = 'Mythstead (WSL)'; 'wslhost' = 'Mythstead (WSL)'
    'Spotify' = 'Spotify (finding speakers)'; 'steam' = 'Steam'; 'tailscaled' = 'Tailscale'; 'jhi_service' = 'Intel management'
    'Discord' = 'Discord'; 'OneDrive' = 'OneDrive'; 'nvcontainer' = 'NVIDIA'; 'NVDisplay.Container' = 'NVIDIA'
}
function Get-Talos {
    $checks = @()
    # firewall
    $prof = @(Get-NetFirewallProfile)
    $off = @($prof | Where-Object { -not $_.Enabled } | ForEach-Object { $_.Name })
    if ($prof.Count -eq 0) { $checks += Check 'firewall' 'info' "Couldn't read the firewall" 'Another security program may be in charge of it.' }
    elseif ($off.Count) { $checks += Check 'firewall' 'bad' "Windows Firewall is off ($($off -join ', '))" 'Anything on the network can try to connect to this PC.' 'Settings › Privacy & security › Windows Security › Firewall & network protection: turn it on' }
    else { $checks += Check 'firewall' 'ok' 'Windows Firewall is on' 'It blocks connections in unless an app is allowed.' }
    # antivirus
    $mp = Get-MpComputerStatus
    if ($mp) {
        if (-not $mp.RealTimeProtectionEnabled) { $checks += Check 'antivirus' 'bad' 'Real-time virus protection is off' "Windows Security isn't scanning files as they arrive." 'Windows Security › Virus & threat protection › Manage settings: turn on Real-time protection' }
        elseif ($mp.AntivirusSignatureAge -gt 3) { $checks += Check 'antivirus' 'warn' "Virus definitions are $($mp.AntivirusSignatureAge) days old" "They normally update daily." 'Windows Security › Virus & threat protection › Protection updates' }
        else { $checks += Check 'antivirus' 'ok' 'Virus protection is on and up to date' 'Windows Security is scanning in real time.' }
    } else {
        $av = Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct | Select-Object -First 1
        if ($av) { $checks += Check 'antivirus' 'ok' "Virus protection: $($av.displayName)" 'Another program is looking after this.' }
        else { $checks += Check 'antivirus' 'warn' "Couldn't confirm virus protection" 'Windows Security normally covers this.' }
    }
    # updates waiting (can take a minute)
    try {
        $s = (New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher()
        $res = $s.Search("IsInstalled=0 and Type='Software' and IsHidden=0")
        $sec = @($res.Updates | Where-Object { $_.MsrcSeverity -or ($_.Categories | Where-Object { $_.Name -match 'Security' }) })
        if ($sec.Count) { $checks += Check 'updates' 'warn' "$($sec.Count) security update$(if ($sec.Count -ne 1) {'s'}) waiting" 'They fix known holes.' 'Settings › Windows Update › Check for updates' }
        elseif ($res.Updates.Count) { $checks += Check 'updates' 'info' "$($res.Updates.Count) update$(if ($res.Updates.Count -ne 1) {'s'}) waiting" 'None are security fixes.' 'Settings › Windows Update' }
        else { $checks += Check 'updates' 'ok' 'Windows is up to date' 'No updates waiting.' }
    } catch { $checks += Check 'updates' 'info' "Couldn't check Windows Update" 'It may be busy; this tries again later.' }
    # failed sign-ins
    $fails = @(Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4625; StartTime = (Get-Date).AddDays(-7) } -MaxEvents 2000)
    if ($fails.Count -ge 30) { $checks += Check 'logins' 'bad' "$($fails.Count) failed sign-ins this week" "That's more than mistyped passwords. Something may be guessing." 'Use a strong password or PIN, and turn off Remote Desktop if you don''t use it' }
    elseif ($fails.Count -ge 5) { $checks += Check 'logins' 'warn' "$($fails.Count) failed sign-ins this week" "Mistyped passwords are normal; lots you didn't make aren't." }
    else { $checks += Check 'logins' 'ok' 'No signs of anyone trying to get in' "$($fails.Count) failed sign-in$(if ($fails.Count -ne 1) {'s'}) this week, which is normal." }
    # remote desktop
    $rdp = (Get-ItemProperty 'HKLM:\System\CurrentControlSet\Control\Terminal Server').fDenyTSConnections
    if ($rdp -eq 0) { $checks += Check 'remote' 'warn' 'Remote Desktop is on' 'Anyone on your network can try to sign in to this PC remotely.' 'Settings › System › Remote Desktop: turn it off if you don''t use it' }
    # UAC
    if ((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System').EnableLUA -eq 0) {
        $checks += Check 'uac' 'bad' 'User Account Control is off' 'Programs can change the PC without asking.' 'Search for "UAC", and set it back to the default' }
    # SMB1
    $smb1 = (Get-SmbServerConfiguration).EnableSMB1Protocol
    if ($smb1) { $checks += Check 'smb1' 'warn' 'Old file sharing (SMBv1) is on' "It's insecure and not needed by modern devices." 'Turn Windows features on or off › untick SMB 1.0/CIFS File Sharing Support' }
    # disk encryption and Secure Boot
    $bl = Get-BitLockerVolume -MountPoint $env:SystemDrive
    if ($bl -and $bl.ProtectionStatus -eq 'On') { $checks += Check 'encryption' 'ok' 'The system drive is encrypted (BitLocker)' "A stolen PC's files can't be read." }
    else { $checks += Check 'encryption' 'info' "The system drive isn't encrypted" "Fine for a PC that stays at home. A stolen PC's files could be read, so your backups and passwords matter more." }
    try { if (Confirm-SecureBootUEFI) { $checks += Check 'secureboot' 'ok' 'Secure Boot is on' 'The PC only starts software it trusts.' } else { $checks += Check 'secureboot' 'info' 'Secure Boot is off' 'Turning it on in the BIOS blocks some start-up malware.' } } catch {}
    # what's listening
    $ports = @()
    $seen = @{}
    foreach ($c in Get-NetTCPConnection -State Listen) {
        $proc = (Get-Process -Id $c.OwningProcess).ProcessName
        $local = [string]$c.LocalAddress
        $reach = if ($local -in '127.0.0.1', '::1') { 'this PC' } else { 'Windows Firewall decides' }
        $k = "$proc|$($c.LocalPort)|$reach"
        if ($seen.ContainsKey($k) -or $c.LocalPort -ge 49152) { continue }      # skip Windows' short-lived high ports
        $seen[$k] = 1
        $ports += [ordered]@{ reach = $reach; program = $proc; proto = 'tcp'; port = [int]$c.LocalPort; what = $(if ($Known.ContainsKey($proc)) { $Known[$proc] } else { '' }) }
    }
    $ports = @($ports | Sort-Object { $_.reach -eq 'this PC' }, port)
    $startup = @(Get-CimInstance Win32_StartupCommand | Select-Object -First 25 | ForEach-Object { [ordered]@{ kind = 'app'; name = [string]$_.Name; cmd = [string]$_.Command } })
    Save 'talos.json' ([ordered]@{ at = (UnixNow); checks = $checks; ports = $ports; startup = $startup; source = 'windows' })
}

# ---------------------------------------------------------------- the background loop
switch ($Mode) {
    'talos' { Get-Talos; break }
    'drives' { Get-Drives; break }
    'network' { Get-Network; break }
    'perf' { Get-Perf; break }
    'loop' {
        $nextNet = Get-Date; $nextDrives = Get-Date; $nextTalos = (Get-Date).AddMinutes(3)
        $trigger = Join-Path $Out 'run-talos'
        while ($true) {
            Get-Perf
            if ((Get-Date) -ge $nextDrives) { Get-Drives; $nextDrives = (Get-Date).AddMinutes(30) }
            if ((Get-Date) -ge $nextNet) { Get-Network; $nextNet = (Get-Date).AddMinutes(5) }
            if ((Get-Date) -ge $nextTalos -or (Test-Path $trigger)) {
                Remove-Item -Force $trigger
                Start-ScheduledTask -TaskName 'Mythstead Security Check'    # runs Get-Talos separately, so this loop keeps going
                $nextTalos = (Get-Date).AddHours(6)
            }
            Start-Sleep -Seconds 5
        }
    }
}
