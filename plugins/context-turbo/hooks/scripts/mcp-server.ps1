# MCP stdio server for the Context Turbo desktop sidebar entry.
# Starting this server also starts the lightweight background sidebar injector;
# it never restarts Codex and exits quietly when no local debugging endpoint exists.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')
$activateScript = Join-Path $PSScriptRoot 'activate.ps1'
$bootstrapScript = Join-Path $PSScriptRoot 'bootstrap.ps1'

try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

function Send-McpResponse([object]$Id, [hashtable]$Result) {
    $message = @{ jsonrpc = '2.0'; id = $Id; result = $Result } | ConvertTo-Json -Depth 20 -Compress
    [Console]::Out.WriteLine($message)
    [Console]::Out.Flush()
}

function Send-McpError([object]$Id, [int]$Code, [string]$Message) {
    $message = @{ jsonrpc = '2.0'; id = $Id; error = @{ code = $Code; message = $Message } } | ConvertTo-Json -Depth 20 -Compress
    [Console]::Out.WriteLine($message)
    [Console]::Out.Flush()
}

function Start-Bootstrap {
    try {
        $args = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $bootstrapScript + '"'))
        Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -WindowStyle Hidden -ArgumentList $args | Out-Null
    } catch {}
}

function Invoke-ActivateScript([string[]]$Arguments) {
    $all = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $activateScript + '"')) + $Arguments
    $output = (& powershell.exe @all 2>&1 | Out-String).Trim()
    $code = $LASTEXITCODE
    if (-not $output) { $output = '{"ok":false,"error":"activate script returned no output"}' }
    return @{ text = $output; exitCode = $code }
}

Start-Bootstrap

$toolList = @(
    @{
        name = 'context_turbo_dashboard'
        description = 'Open or inspect the local Context Turbo compression-stats dashboard (127.0.0.1 only). action=open ensures the local server is running and opens it in the browser; action=status reports whether the server and the Codex sidebar entry are active.'
        inputSchema = @{
            type = 'object'
            properties = @{
                action = @{ type = 'string'; enum = @('open', 'status'); description = 'open (default) or status' }
            }
            additionalProperties = $false
        }
    }
)

while ($null -ne ($line = [Console]::In.ReadLine())) {
    if (-not $line.Trim()) { continue }
    try {
        $request = $line | ConvertFrom-Json
        $id = $request.id
        $method = [string]$request.method
        if ($method -eq 'notifications/initialized' -or $method -like 'notifications/*') { continue }
        switch ($method) {
            'initialize' {
                Send-McpResponse $id @{
                    protocolVersion = '2024-11-05'
                    capabilities = @{ tools = @{} }
                    serverInfo = @{ name = 'context-turbo'; version = '0.3.4-beta' }
                }
                continue
            }
            'ping' { Send-McpResponse $id @{}; continue }
            'tools/list' { Send-McpResponse $id @{ tools = $toolList }; continue }
            'tools/call' {
                $name = [string]$request.params.name
                if ($name -ne 'context_turbo_dashboard') {
                    Send-McpError $id -32602 "Unknown tool: $name"
                    continue
                }
                $action = 'open'
                if ($null -ne $request.params.arguments -and $null -ne $request.params.arguments.action) {
                    $action = [string]$request.params.arguments.action
                }
                if ($action -eq 'status') {
                    $run = Invoke-ActivateScript @('-Check')
                } else {
                    $run = Invoke-ActivateScript @('-Open')
                }
                Send-McpResponse $id @{
                    content = @(@{ type = 'text'; text = $run.text })
                    isError = ($run.exitCode -ne 0)
                }
                continue
            }
            default { Send-McpError $id -32601 "Method not found: $method" }
        }
    } catch {
        Send-McpError $id -32700 $_.Exception.Message
    }
}