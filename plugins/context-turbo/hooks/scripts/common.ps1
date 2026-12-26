$ErrorActionPreference = 'Stop'
$script:PluginRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))

function Get-EnvFirst([string[]]$Names) {
    foreach ($name in $Names) {
        $value = [Environment]::GetEnvironmentVariable($name)
        if ($value -and $value.Trim()) { return $value.Trim() }
    }
    return ''
}

function Get-UiSource {
    $asset = Join-Path $script:PluginRoot 'assets\sidebar-entry.js'
    return [IO.File]::ReadAllText($asset)
}

function Get-DashboardPort {
    $raw = Get-EnvFirst @('CONTEXT_TURBO_DASHBOARD_PORT', 'CONTEXT_BUDGET_DASHBOARD_PORT')
    if ($raw) {
        $n = 0
        if ([int]::TryParse($raw, [ref]$n) -and $n -ge 1 -and $n -le 65535) { return $n }
    }
    return 8765
}

function Get-DashboardBaseUrl([int]$PortNumber = 0) {
    if (-not $PortNumber) { $PortNumber = Get-DashboardPort }
    return ('http://127.0.0.1:{0}' -f $PortNumber)
}

function Test-DashboardHealth([int]$PortNumber = 0, [int]$TimeoutMs = 900) {
    $base = Get-DashboardBaseUrl $PortNumber
    try {
        $health = Invoke-RestMethod -Uri ($base + '/api/health') -TimeoutSec ([Math]::Max(1, [int]($TimeoutMs / 1000))) -ErrorAction Stop
        if ($health -and $health.app -eq 'context-turbo-dashboard') { return $health }
    } catch {}
    return $null
}

function Find-PythonExe {
    $explicit = Get-EnvFirst @('CONTEXT_TURBO_PYTHON', 'CONTEXT_BUDGET_PYTHON')
    if ($explicit -and (Test-Path -LiteralPath $explicit)) { return $explicit }
    foreach ($name in @('python.exe', 'python3.exe', 'python', 'python3')) {
        $cmd = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($cmd -and $cmd.Source -and (Test-Path -LiteralPath $cmd.Source)) { return $cmd.Source }
    }
    return $null
}

function Invoke-DashboardScript([string[]]$Arguments, [int]$TimeoutMs = 20000) {
    $exe = Find-PythonExe
    if (-not $exe) { return @{ ok = $false; output = ''; error = 'Python not found; cannot start the local dashboard.' } }
    $script = Join-Path $script:PluginRoot 'scripts\dashboard.py'
    if (-not (Test-Path -LiteralPath $script)) { return @{ ok = $false; output = ''; error = 'scripts/dashboard.py is missing.' } }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $exe
    $psi.Arguments = '"' + ($script -replace '"', '\"') + '" ' + ($Arguments -join ' ')
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $psi
    try {
        $null = $p.Start()
        $stdout = $p.StandardOutput.ReadToEnd()
        $stderr = $p.StandardError.ReadToEnd()
        if (-not $p.WaitForExit($TimeoutMs)) {
            try { $p.Kill() } catch {}
            return @{ ok = $false; output = $stdout; error = 'dashboard.py timed out.' }
        }
        $out = ($stdout | Out-String).Trim()
        $err = ($stderr | Out-String).Trim()
        return @{ ok = ($p.ExitCode -eq 0); output = $out; error = $(if ($p.ExitCode -eq 0) { '' } else { if ($err) { $err } else { 'dashboard.py exited with code ' + $p.ExitCode } }) }
    } catch {
        return @{ ok = $false; output = ''; error = $_.Exception.Message }
    } finally {
        if ($p) { $p.Dispose() }
    }
}

function Open-Dashboard {
    $health = Test-DashboardHealth
    if ($health) {
        $url = (Get-DashboardBaseUrl) + '/'
        try { Start-Process $url } catch { return @{ ok = $false; running = $true; url = $url; error = 'Failed to open the browser: ' + $_.Exception.Message } }
        return @{ ok = $true; running = $true; url = $url; error = '' }
    }
    $run = Invoke-DashboardScript @('--open')
    if ($run.ok) {
        $url = (Get-DashboardBaseUrl) + '/'
        $m = [regex]::Match([string]$run.output, 'http://127\.0\.0\.1:\d+/?')
        if ($m.Success) { $url = $m.Value; if (-not $url.EndsWith('/')) { $url += '/' } }
        return @{ ok = $true; running = $true; url = $url; error = '' }
    }
    return @{ ok = $false; running = $false; url = (Get-DashboardBaseUrl) + '/'; error = $(if ($run.error) { $run.error } else { 'Failed to start the local dashboard.' }) }
}

function Get-CodexProcesses {
    return @(Get-Process -Name ChatGPT,Codex -ErrorAction SilentlyContinue | Where-Object {
        try { $_.Path -match '\\OpenAI\.Codex_[^\\]+\\app\\(?:ChatGPT|Codex)\.exe$' } catch { $false }
    })
}

function Find-CodexPort {
    $ids = @(Get-CodexProcesses | ForEach-Object { $_.Id })
    if (-not $ids.Count) { return 0 }
    foreach ($line in (& "$env:SystemRoot\System32\netstat.exe" -ano -p tcp)) {
        if ($line -match '^\s*TCP\s+127\.0\.0\.1:(\d+)\s+\S+\s+LISTENING\s+(\d+)\s*$') {
            $portNumber = [int]$Matches[1]; $processNumber = [int]$Matches[2]
            if ($processNumber -in $ids) {
                try {
                    $v = Invoke-RestMethod -Uri "http://127.0.0.1:$portNumber/json/version" -TimeoutSec 2
                    if ($v.webSocketDebuggerUrl) { return $portNumber }
                } catch {}
            }
        }
    }
    return 0
}

function Get-CodexPages([int]$Port) {
    try {
        return @(Invoke-RestMethod -Uri "http://127.0.0.1:$Port/json/list" -TimeoutSec 2 | ForEach-Object { $_ } | Where-Object {
            $_.type -eq 'page' -and $_.url -like 'app://*' -and $_.webSocketDebuggerUrl
        })
    } catch { return @() }
}

function Open-Cdp([string]$Url) {
    $uri = [uri]$Url
    if ($uri.Scheme -ne 'ws' -or $uri.Host -notin @('127.0.0.1','localhost','[::1]')) { throw 'Refusing non-loopback CDP endpoint.' }
    $ws = New-Object Net.WebSockets.ClientWebSocket
    $cancel = New-Object Threading.CancellationTokenSource
    try {
        $cancel.CancelAfter(5000)
        $null = $ws.ConnectAsync($uri, $cancel.Token).GetAwaiter().GetResult()
        return @{ Socket = $ws; Seq = 0; ScriptId = $null; Source = $null }
    } catch { $ws.Dispose(); throw } finally { $cancel.Dispose() }
}

function Invoke-Cdp($Client, [string]$Method, [hashtable]$Params = @{}) {
    $Client.Seq++; $messageId = $Client.Seq
    $json = @{ id = $messageId; method = $Method; params = $Params } | ConvertTo-Json -Depth 20 -Compress
    $bytes = [Text.Encoding]::UTF8.GetBytes($json)
    $cancel = New-Object Threading.CancellationTokenSource
    $cancel.CancelAfter(7000)
    try {
        $null = $Client.Socket.SendAsync([ArraySegment[byte]]::new($bytes), [Net.WebSockets.WebSocketMessageType]::Text, $true, $cancel.Token).GetAwaiter().GetResult()
        $buffer = New-Object byte[] 65536
        while ($true) {
            $stream = New-Object IO.MemoryStream
            try {
                do {
                    $result = $Client.Socket.ReceiveAsync([ArraySegment[byte]]::new($buffer), $cancel.Token).GetAwaiter().GetResult()
                    if ($result.MessageType -eq [Net.WebSockets.WebSocketMessageType]::Close) { throw 'CDP closed.' }
                    $stream.Write($buffer, 0, $result.Count)
                    if ($stream.Length -gt 8388608) { throw 'CDP response too large.' }
                } until ($result.EndOfMessage)
                $response = [Text.Encoding]::UTF8.GetString($stream.ToArray()) | ConvertFrom-Json
            } finally { $stream.Dispose() }
            if ($response.id -eq $messageId) {
                if ($response.error) { throw "CDP command failed: $Method" }
                return $response.result
            }
        }
    } finally { $cancel.Dispose() }
}

function Close-Cdp($Client) {
    if ($Client -and $Client.Socket) { $Client.Socket.Abort(); $Client.Socket.Dispose() }
}

function Test-InjectorRunning {
    $mutex = $null
    try {
        $mutex = [Threading.Mutex]::OpenExisting('Local\CodexContextTurbo_1_0')
        return $true
    } catch {
        return $false
    } finally {
        if ($mutex) { try { $mutex.Dispose() } catch {} }
    }
}