param(
    [switch]$StoreOnly,
    [ValidateSet('openrouter','nvidia','groq')][string]$Provider='openrouter',
    [string]$Model='',
    [ValidateRange(0.0,1.0)][double]$Temperature=0.3,
    [ValidateSet('none','low','medium','high','default')][string]$ReasoningEffort='low',
    [switch]$Trace,
    [switch]$DebugTrace,
    # Hide the store-team lines (provider status, AI credit) and show only what a customer sees.
    [switch]$CustomerView,
    # Skip the public link for ChatGPT and Claude (website and its assistant only).
    [switch]$NoTunnel,
    [int]$McpPort=8765
)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8='1'
$python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path $python)) {
    if (!(Get-Command py -ErrorAction SilentlyContinue)) { throw 'Install Python 3.12 or newer from python.org, then reopen PowerShell.' }
    py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { py -3 -m venv .venv }
    if (!(Test-Path $python)) { throw 'Could not create the Python environment. Install Python 3.12 from python.org.' }
}
# One command runs everything: the website with its assistant, and the MCP server for
# ChatGPT and Claude through a free Cloudflare tunnel (link printed and copied).
# Check every run, so a half-finished earlier install is repaired automatically.
# (Windows PowerShell 5.1 turns native stderr into an error under 'Stop', so relax it for the probe.)
$ErrorActionPreference='Continue'
& $python -c "import sys; assert sys.version_info >= (3, 12); import fastapi, uvicorn, mcp, httpx, pydantic" *> $null
$packagesReady=($LASTEXITCODE -eq 0)
if (!$packagesReady) {
    Write-Host 'Installing Python packages (first run only)...' -ForegroundColor Cyan
    & $python -m pip install --upgrade pip | Out-Null
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Package installation failed. Check your internet connection and that the .venv uses Python 3.12 or newer (delete the .venv folder to rebuild it).' }
    & $python -c "import fastapi, uvicorn, mcp, httpx, pydantic"
    if ($LASTEXITCODE -ne 0) { throw 'Packages are still missing after installation. Delete the .venv folder and run again.' }
}
$ErrorActionPreference='Stop'
$keyName=@{openrouter='OPENROUTER_API_KEY';nvidia='NVIDIA_API_KEY';groq='GROQ_API_KEY'}[$Provider]
$names=@($keyName,'VOLTIX_MCP_ALLOWED_HOSTS','VOLTIX_MCP_PORT','VOLTIX_MCP_PUBLIC_URL','PYTHONPATH','VOLTIX_PROVIDER','VOLTIX_MODEL','VOLTIX_TEMPERATURE','VOLTIX_REASONING_EFFORT','VOLTIX_ENABLE_INFERENCE','VOLTIX_SEED_DEMO','VOLTIX_AGENT_TRACE','VOLTIX_AGENT_DEBUG_TRACE','VOLTIX_OPERATOR_NOTICES')
$original=@{}
foreach($name in $names){$original[$name]=[Environment]::GetEnvironmentVariable($name,'Process')}
$ptr=[IntPtr]::Zero
$tunnel=$null; $mcp=$null; $log=$null
try {
    $env:VOLTIX_SEED_DEMO='1'
    $env:VOLTIX_ENABLE_INFERENCE='0'
    $env:VOLTIX_OPERATOR_NOTICES=$(if ($CustomerView) { '0' } else { '1' })
    if ($Trace -or $DebugTrace) { $env:VOLTIX_AGENT_TRACE='1' }
    if ($DebugTrace) { $env:VOLTIX_AGENT_DEBUG_TRACE='1' }
    if ($StoreOnly) {
        Write-Host 'Store-only mode. Assistant intentionally disabled.' -ForegroundColor Yellow
    } else {
        $key=[Environment]::GetEnvironmentVariable($keyName,'Process')
        if ([string]::IsNullOrWhiteSpace($key)) {
            Write-Host "Paste your $Provider API key and press Enter. Right-click pastes; Ctrl+V may type nothing in a hidden prompt." -ForegroundColor Cyan
            for ($try=1; $try -le 3 -and [string]::IsNullOrWhiteSpace($key); $try++) {
                $secret=Read-Host "$Provider API key (input hidden; not written to disk)" -AsSecureString
                $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
                try { $key=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr).Trim() } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
                if ([string]::IsNullOrWhiteSpace($key)) { Write-Host 'Nothing was received. Try again: right-click to paste, then press Enter.' -ForegroundColor Yellow }
            }
            if (![string]::IsNullOrWhiteSpace($key)) {
                [Environment]::SetEnvironmentVariable($keyName,$key,'Process')
                Write-Host "Key received ($($key.Length) characters)." -ForegroundColor Green
            }
            $key=$null
        }
        if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($keyName,'Process'))) { throw 'No API key provided. Use -StoreOnly for offline mode.' }
        $env:VOLTIX_PROVIDER=$Provider
        if ($Model) { $env:VOLTIX_MODEL=$Model } else { Remove-Item Env:VOLTIX_MODEL -ErrorAction SilentlyContinue }
        $effectiveTemperature=if($PSBoundParameters.ContainsKey('Temperature')){$Temperature}else{0.3}
        $env:VOLTIX_TEMPERATURE=$effectiveTemperature.ToString([Globalization.CultureInfo]::InvariantCulture)
        $env:VOLTIX_REASONING_EFFORT=$ReasoningEffort
        $env:VOLTIX_ENABLE_INFERENCE='1'
        $displayModel=if($Model){$Model}elseif($Provider -eq 'openrouter'){'deepseek/deepseek-v4.1-flash-1214'}else{'provider default'}
        Write-Host "Assistant enabled: $Provider / $displayModel (connectivity checked on request)." -ForegroundColor Green
    }
    if ($Trace -or $DebugTrace) { Write-Host 'Per-turn activity: runtime\agent-activity.jsonl (calls, tokens, cost).' }
    if ($DebugTrace) { Write-Host 'Debug trace adds redacted messages and replies to the same file. Demo accounts only.' -ForegroundColor Yellow }
    if (!$NoTunnel) {
        $cloudflared=Get-Command cloudflared -ErrorAction SilentlyContinue
        if (!$cloudflared) {
            # Cloudflare's free tunnel client gives the MCP server the public HTTPS address that ChatGPT and Claude need.
            $answer=Read-Host 'ChatGPT and Claude need cloudflared (Cloudflare''s free tunnel tool). Install it now with winget? [Y/n]'
            if (!$answer -or $answer -match '^[Yy]') {
                winget install --id Cloudflare.cloudflared --accept-source-agreements --accept-package-agreements
                $env:Path=[Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')
                $cloudflared=Get-Command cloudflared -ErrorAction SilentlyContinue
                if (!$cloudflared) {
                    $candidate=@("${env:ProgramFiles(x86)}\cloudflared\cloudflared.exe","$env:ProgramFiles\cloudflared\cloudflared.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
                    if ($candidate) { $cloudflared=Get-Command $candidate }
                }
            }
            if (!$cloudflared) { Write-Host 'No tunnel this time: the website works, ChatGPT and Claude need cloudflared (winget install --id Cloudflare.cloudflared).' -ForegroundColor Yellow }
        }
        if ($cloudflared) {
            $log=Join-Path ([IO.Path]::GetTempPath()) ("voltix-" + [guid]::NewGuid().ToString('N'))
            Write-Host 'Opening the link for ChatGPT and Claude...' -ForegroundColor Cyan
            $start=@{FilePath=$cloudflared.Source; ArgumentList=@('tunnel','--no-autoupdate','--url',"http://127.0.0.1:$McpPort"); RedirectStandardError="$log.tunnel"; RedirectStandardOutput="$log.tunnel.out"; PassThru=$true}
            if ($PSVersionTable.PSEdition -eq 'Desktop' -or $IsWindows) { $start.WindowStyle='Hidden' }
            $hostName=$null; $tunnelError=$null
            # Quick tunnels are named like word-word-word.trycloudflare.com; api.trycloudflare.com in an
            # error line is Cloudflare's own service, not a link. Cloudflare sometimes refuses a request
            # (for example too many tunnels in a short time), so try up to three times.
            for ($try=1; $try -le 3 -and !$hostName; $try++) {
                if ($try -gt 1) { Write-Host "Cloudflare did not give a link, trying again ($try of 3)..." -ForegroundColor Yellow; Start-Sleep -Seconds (5*$try) }
                Remove-Item "$log.tunnel","$log.tunnel.out" -ErrorAction SilentlyContinue
                $tunnel=Start-Process @start
                for ($i=0; $i -lt 45 -and !$hostName -and !$tunnel.HasExited; $i++) {
                    Start-Sleep -Seconds 1
                    $text=(Get-Content "$log.tunnel","$log.tunnel.out" -Raw -ErrorAction SilentlyContinue) -join "`n"
                    $match=[regex]::Match($text,'https://([a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com)')
                    if ($match.Success) { $hostName=$match.Groups[1].Value }
                }
                if (!$hostName) {
                    $tunnelError=(($text -split "`n") | Where-Object { $_ -match 'ERR|error|failed' } | Select-Object -Last 3) -join "`n"
                    if (!$tunnel.HasExited) { Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue }
                }
            }
            if ($hostName) {
                # The MCP server never needs the AI key, so it does not inherit it.
                $savedKey=[Environment]::GetEnvironmentVariable($keyName,'Process')
                [Environment]::SetEnvironmentVariable($keyName,$null,'Process')
                $env:VOLTIX_MCP_ALLOWED_HOSTS=$hostName; $env:VOLTIX_MCP_PORT="$McpPort"; $env:VOLTIX_MCP_PUBLIC_URL="https://$hostName"; $env:PYTHONPATH=$PSScriptRoot
                $mcpStart=@{FilePath=$python; ArgumentList=@('-m','voltix.mcp_server','--http'); WorkingDirectory=$PSScriptRoot; RedirectStandardError="$log.mcp"; RedirectStandardOutput="$log.mcp.out"; PassThru=$true}
                if ($PSVersionTable.PSEdition -eq 'Desktop' -or $IsWindows) { $mcpStart.WindowStyle='Hidden' }
                $mcp=Start-Process @mcpStart
                [Environment]::SetEnvironmentVariable($keyName,$savedKey,'Process'); $savedKey=$null
                # Wait until the MCP server answers locally, and until the public link reaches it.
                $local=$false
                for ($i=0; $i -lt 40 -and !$local -and !$mcp.HasExited; $i++) {
                    Start-Sleep -Milliseconds 500
                    try { $probe=New-Object Net.Sockets.TcpClient; $probe.Connect('127.0.0.1',$McpPort); $local=$true; $probe.Close() } catch {}
                }
                if (!$local) {
                    Write-Host 'The MCP server for ChatGPT and Claude did not start:' -ForegroundColor Yellow
                    $why=(Get-Content "$log.mcp","$log.mcp.out" -Tail 12 -ErrorAction SilentlyContinue) -join "`n"
                    if ($why) { Write-Host $why -ForegroundColor DarkYellow }
                } else {
                    Write-Host 'Waiting for the public link to go live...' -ForegroundColor Cyan
                    $live=$false
                    for ($i=0; $i -lt 15 -and !$live; $i++) {
                        try { $r=Invoke-WebRequest -Uri "https://$hostName/health" -UseBasicParsing -TimeoutSec 3; $live=($r.StatusCode -eq 200) } catch { Start-Sleep -Seconds 2 }
                    }
                    if (!$live) { Write-Host 'The link is not reachable yet. If an app reports HTTP 530, wait a minute and try again.' -ForegroundColor Yellow }
                }
                $url="https://$hostName/mcp"
                try { Set-Clipboard -Value $url } catch {}
                Write-Host ''
                Write-Host '  ChatGPT and Claude link (copied):' -ForegroundColor Green
                Write-Host "  $url" -ForegroundColor Green
                Write-Host '  ChatGPT (web): chatgpt.com/plugins > + > Add custom MCP server, paste the link, No authentication, Create as a plugin.'
                Write-Host '  Claude (web or desktop app): claude.ai/customize/connectors > + Add > Add custom connector, paste the link, No sign-in.'
                Write-Host '  Demo customer: 0500000001, access code 246810.'
                # A quick tunnel gets a new address every run, and the apps keep the old one.
                $lastFile=Join-Path $PSScriptRoot 'runtime\last-mcp-link.txt'
                $last=(Get-Content $lastFile -ErrorAction SilentlyContinue | Select-Object -First 1)
                if ($last -and $last -ne $url) {
                    Write-Host ''
                    Write-Host '  NEW LINK: the link from the last run no longer works.' -ForegroundColor Yellow
                    Write-Host '  In ChatGPT and Claude, remove Voltix and add it again with the link above.' -ForegroundColor Yellow
                    Write-Host '  (An old link shows errors such as HTTP 530, Error 1033 or "couldn''t complete MCP setup".)' -ForegroundColor DarkYellow
                }
                try { New-Item -ItemType Directory -Force (Split-Path $lastFile) | Out-Null; Set-Content -Path $lastFile -Value $url } catch {}
            } else {
                Write-Host 'Cloudflare did not give a link for ChatGPT and Claude. The website still works. Wait a few minutes and run the script again.' -ForegroundColor Yellow
                if ($tunnelError) { Write-Host $tunnelError -ForegroundColor DarkYellow }
            }
        }
    }
    Write-Host ''
    Write-Host '  Website: http://127.0.0.1:8000   (Ctrl+C stops everything)' -ForegroundColor Cyan
    Write-Host ''
    & $python -m uvicorn voltix.api:app --host 127.0.0.1 --port 8000
    if ($LASTEXITCODE -ne 0) { throw "Voltix server exited with code $LASTEXITCODE." }
} finally {
    foreach ($child in @($mcp,$tunnel)) { if ($child -and !$child.HasExited) { Stop-Process -Id $child.Id -Force -ErrorAction SilentlyContinue } }
    if ($log) { Remove-Item "$log.*" -ErrorAction SilentlyContinue }
    if ($ptr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
    foreach($name in $names){[Environment]::SetEnvironmentVariable($name,$original[$name],'Process')}
}
