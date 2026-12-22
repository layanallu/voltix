# Connects Voltix to Claude Desktop in one step: sets up Python if needed, adds the
# Voltix MCP server to Claude Desktop's config (keeping everything else, with a backup),
# and reopens Claude. Undo with:  .\Connect-Claude.ps1 -Remove
param([switch]$Remove)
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

# Only the desktop app, not Claude Code (which is also claude.exe).
$running=Get-Process -Name 'claude' -ErrorAction SilentlyContinue | Where-Object { $_.Path -match 'AnthropicClaude|AnthropicPBC' }
if ($running) {
    $answer=Read-Host 'Claude Desktop is open and must be closed to change its settings. Close it now? [Y/n]'
    if ($answer -and $answer -notmatch '^[Yy]') { Write-Host 'Nothing changed. Quit Claude, then run this again.'; exit 1 }
    $running | Stop-Process -Force
    Start-Sleep -Seconds 2
}

$arguments=@('-m','voltix.connect_claude')
if ($Remove) { $arguments+='--remove' }
& $python @arguments
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Reopen Claude Desktop (Microsoft Store or standard install). If that fails, the user opens it.
try {
    $package=Get-AppxPackage -Name 'AnthropicPBC.Claude*' -ErrorAction SilentlyContinue | Select-Object -First 1
    $exe=Join-Path $env:LOCALAPPDATA 'AnthropicClaude\claude.exe'
    if ($package) {
        $appId=(Get-AppxPackageManifest $package).Package.Applications.Application.Id | Select-Object -First 1
        Start-Process "shell:AppsFolder\$($package.PackageFamilyName)!$appId"
    } elseif (Test-Path $exe) {
        Start-Process $exe
    } else {
        Write-Host 'Open Claude Desktop now.' -ForegroundColor Yellow
    }
} catch {
    Write-Host 'Open Claude Desktop now.' -ForegroundColor Yellow
}
