param([int]$Port = 0, [switch]$Open, [switch]$Check)

. (Join-Path $PSScriptRoot 'common.ps1')

function Get-WidgetState($Client) {
    $probe = Invoke-Cdp $Client 'Runtime.evaluate' @{
        expression = "JSON.stringify(window.__CONTEXT_TURBO_NAV__ && window.__CONTEXT_TURBO_NAV__.state ? window.__CONTEXT_TURBO_NAV__.state() : null)"
        returnByValue = $true
    }
    if ($null -eq $probe.result.value -or $probe.result.value -eq 'null') { return $null }
    try { return $probe.result.value | ConvertFrom-Json } catch { return $null }
}

function Get-EntryClickAt($Client) {
    $probe = Invoke-Cdp $Client 'Runtime.evaluate' @{
        expression = "window.__CONTEXT_TURBO_NAV__ && window.__CONTEXT_TURBO_NAV__.clickAt ? window.__CONTEXT_TURBO_NAV__.clickAt() : 0"
        returnByValue = $true
    }
    if ($null -eq $probe.result.value) { return 0 }
    try { return [double]$probe.result.value } catch { return 0 }
}

function Send-EntryUpdate($Pages, $Clients, [hashtable]$State) {
    $json = $State | ConvertTo-Json -Depth 6 -Compress
    $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json))
    $expr = "window.__CONTEXT_TURBO_NAV__ && window.__CONTEXT_TURBO_NAV__.update(JSON.parse(new TextDecoder().decode(Uint8Array.from(atob('$b64'), function(c){return c.charCodeAt(0)}))))"
    foreach ($page in $Pages) {
        $client = $Clients[$page.id]
        if ($client) {
            try { $null = Invoke-Cdp $client 'Runtime.evaluate' @{ expression = $expr; returnByValue = $true } } catch {}
        }
    }
}

function Ensure-Widget($Client, [string]$Source) {
    $needsApply = $false
    if ($Client.Source -cne $Source) {
        if ($Client.ScriptId) {
            try { $null = Invoke-Cdp $Client 'Page.removeScriptToEvaluateOnNewDocument' @{ identifier = $Client.ScriptId } } catch {}
        }
        $registration = Invoke-Cdp $Client 'Page.addScriptToEvaluateOnNewDocument' @{ source = $Source }
        $Client.ScriptId = $registration.identifier
        $Client.Source = $Source
        $needsApply = $true
    }
    if (-not $needsApply) {
        $probe = Invoke-Cdp $Client 'Runtime.evaluate' @{ expression = "window.__CONTEXT_TURBO_NAV__?.version === '0.3.4-beta'"; returnByValue = $true }
        $needsApply = $probe.result.value -ne $true
    }
    if ($needsApply) {
        try { $null = Invoke-Cdp $Client 'Runtime.evaluate' @{ expression = "window.__CONTEXT_TURBO_NAV__?.uninstall?.(); true"; returnByValue = $true } } catch {}
        $applied = Invoke-Cdp $Client 'Runtime.evaluate' @{ expression = $Source; returnByValue = $true }
        if ($applied.exceptionDetails) { throw 'sidebar entry script injection failed.' }
    }
}

if ($Check) {
    if (-not $Port) { $Port = Find-CodexPort }
    $health = Test-DashboardHealth
    $visible = $false
    $widget = $null
    if ($Port) {
        foreach ($page in @(Get-CodexPages $Port)) {
            $client = $null
            try {
                $client = Open-Cdp $page.webSocketDebuggerUrl
                $state = Get-WidgetState $client
                if ($state -and $state.visible) { $visible = $true; $widget = $state }
            } catch {} finally { if ($client) { Close-Cdp $client } }
        }
    }
    @{
        version = '0.3.4-beta'
        port = $Port
        dashboardRunning = [bool]$health
        dashboardUrl = (Get-DashboardBaseUrl) + '/'
        entryVisible = $visible
        injectorRunning = (Test-InjectorRunning)
        entry = $widget
    } | ConvertTo-Json -Depth 8 -Compress
    exit 0
}

if ($Open) {
    $run = Open-Dashboard
    @{
        ok = [bool]$run.ok
        running = [bool]$run.running
        url = [string]$run.url
        error = [string]$run.error
    } | ConvertTo-Json -Depth 4 -Compress
    exit 0
}

$mutex = New-Object Threading.Mutex($false, 'Local\CodexContextTurbo_1_0')
if (-not $mutex.WaitOne(0)) { $mutex.Dispose(); exit 0 }
$clients = @{}
$emptyTicks = 0
$lastSource = ''
$lastRead = [datetime]::MinValue
$lastHealthCheck = [datetime]::MinValue
$lastClick = 0.0
$firstPageApplied = @{}
$state = @{ running = $false; url = (Get-DashboardBaseUrl) + '/'; error = '' }
$stateSent = $false
$disabledPath = Join-Path $script:PluginRoot '.disabled'
try {
    while ($true) {
        if (Test-Path -LiteralPath $disabledPath) { break }
        if (-not $Port) { $Port = Find-CodexPort }
        if (-not $Port) {
            if (-not (Get-CodexProcesses)) { Start-Sleep -Milliseconds 1000; if (-not (Find-CodexPort)) { break } }
            Start-Sleep -Milliseconds 1000
            continue
        }
        if (((Get-Date) - $lastRead).TotalSeconds -ge 20) {
            $lastSource = Get-UiSource
            $lastRead = Get-Date
        }
        $pages = @(Get-CodexPages $Port)
        if ($pages.Count) {
            $emptyTicks = 0
        } else {
            $emptyTicks++
            if ($emptyTicks % 4 -eq 0) {
                $newPort = Find-CodexPort
                if ($newPort) { $Port = $newPort }
            }
            if ($emptyTicks -ge 40) {
                if (-not (Get-CodexProcesses)) { break }
                $emptyTicks = 20
            }
        }
        $activeIds = @($pages | ForEach-Object { $_.id })
        foreach ($id in @($clients.Keys)) {
            if ($id -notin $activeIds) {
                Close-Cdp $clients[$id]
                $clients.Remove($id)
                $firstPageApplied.Remove($id)
            }
        }

        foreach ($page in $pages) {
            try {
                if (-not $clients.ContainsKey($page.id)) {
                    $clients[$page.id] = Open-Cdp $page.webSocketDebuggerUrl
                    $null = Invoke-Cdp $clients[$page.id] 'Page.enable'
                    $firstPageApplied[$page.id] = $false
                }
                Ensure-Widget $clients[$page.id] $lastSource
                if (-not $firstPageApplied[$page.id] -and $stateSent) {
                    Send-EntryUpdate @($page) $clients $state
                    $firstPageApplied[$page.id] = $true
                }
            } catch {
                if ($clients.ContainsKey($page.id)) {
                    Close-Cdp $clients[$page.id]
                    $clients.Remove($page.id)
                    $firstPageApplied.Remove($page.id)
                }
            }
        }

        $clickDue = $false
        $maxClick = $lastClick
        foreach ($page in $pages) {
            $client = $clients[$page.id]
            if (-not $client) { continue }
            try {
                $click = Get-EntryClickAt $client
                if ($click -gt $maxClick + 0.5) { $clickDue = $true; if ($click -gt $maxClick) { $maxClick = $click } }
            } catch {}
        }
        if ($clickDue) {
            $lastClick = $maxClick
            $run = Open-Dashboard
            $state = @{ running = [bool]$run.running; url = [string]$run.url; error = [string]$run.error }
            $stateSent = $true
            $lastHealthCheck = Get-Date
            Send-EntryUpdate $pages $clients $state
        } elseif (((Get-Date) - $lastHealthCheck).TotalSeconds -ge 5) {
            $lastHealthCheck = Get-Date
            $health = Test-DashboardHealth
            $running = [bool]$health
            if ($running -ne [bool]$state.running -or -not $stateSent) {
                $state = @{ running = $running; url = (Get-DashboardBaseUrl) + '/'; error = '' }
                $stateSent = $true
                Send-EntryUpdate $pages $clients $state
            }
        }
        Start-Sleep -Milliseconds 700
    }
} finally {
    $disabled = Test-Path -LiteralPath $disabledPath
    foreach ($client in $clients.Values) {
        if ($disabled) {
            try {
                if ($client.ScriptId) { $null = Invoke-Cdp $client 'Page.removeScriptToEvaluateOnNewDocument' @{ identifier = $client.ScriptId } }
                $null = Invoke-Cdp $client 'Runtime.evaluate' @{ expression = 'window.__CONTEXT_TURBO_NAV__?.uninstall?.()'; returnByValue = $true }
            } catch {}
        }
        Close-Cdp $client
    }
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}