param([switch]$Live,[switch]$LiveOnly,[switch]$Browser,[switch]$Docker,[ValidateSet('openrouter','nvidia','groq')][string]$Provider='openrouter',[string]$Model='',[double]$Budget=0.20)
# Offline checks by default (no inference cost). -Live adds a capped live evaluation; -Browser runs the UI check.
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
# Check Docker first, so a missing install is reported before the long offline run.
if ($Docker) {
    if (!(Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Host 'Docker is not installed. Install Docker Desktop from https://www.docker.com/products/docker-desktop/, start it, reopen PowerShell and run this again.' -ForegroundColor Yellow
        exit 1
    }
    $ErrorActionPreference='Continue'
    docker info *> $null
    $dockerReady=($LASTEXITCODE -eq 0)
    $ErrorActionPreference='Stop'
    if (!$dockerReady) {
        Write-Host 'Docker is installed but not running. Open Docker Desktop, wait until it says it is running, then run this again.' -ForegroundColor Yellow
        exit 1
    }
}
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
if (!$LiveOnly) {
    & $python -m unittest discover -s tests -t . -p 'test_*.py'
    if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed' }
    if (Get-Command node -ErrorAction SilentlyContinue) {
        node tests/test_logic.cjs | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Frontend logic tests failed' }
        Write-Host 'Frontend logic tests passed'
    } else { Write-Host 'Node.js not found: frontend logic tests skipped.' -ForegroundColor Yellow }
}
if ($Browser) {
    & $python -m pip install playwright | Out-Null
    & $python tests/browser_agent.py
    if ($LASTEXITCODE -ne 0) { throw 'Browser check failed' }
}
if ($Live -or $LiveOnly) {
    $keyName=@{openrouter='OPENROUTER_API_KEY';nvidia='NVIDIA_API_KEY';groq='GROQ_API_KEY'}[$Provider]
    $names=@($keyName,'VOLTIX_PROVIDER','VOLTIX_MODEL')
    $original=@{}
    foreach($name in $names){$original[$name]=[Environment]::GetEnvironmentVariable($name,'Process')}
    $key=[Environment]::GetEnvironmentVariable($keyName,'Process')
    if ([string]::IsNullOrWhiteSpace($key)) {
        Write-Host "Paste your $Provider API key and press Enter. Right-click pastes; Ctrl+V may type nothing in a hidden prompt." -ForegroundColor Cyan
        for ($try=1; $try -le 3 -and [string]::IsNullOrWhiteSpace($key); $try++) {
            $secret=Read-Host "$Provider API key (input hidden; not written to disk)" -AsSecureString
            $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
            try { $key=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr).Trim() } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
            if ([string]::IsNullOrWhiteSpace($key)) { Write-Host 'Nothing was received. Try again: right-click to paste, then press Enter.' -ForegroundColor Yellow }
        }
        if ([string]::IsNullOrWhiteSpace($key)) { throw 'No API key received, so nothing was run or spent.' }
        Write-Host "Key received ($($key.Length) characters)." -ForegroundColor Green
    }
    try {
        [Environment]::SetEnvironmentVariable($keyName,$key,'Process')
        $env:VOLTIX_PROVIDER=$Provider
        $evalArgs=@('-m','tests.live_eval','--budget',$Budget.ToString([Globalization.CultureInfo]::InvariantCulture))
        if ($Model) { $evalArgs+=@('--model',$Model) }
        & $python @evalArgs
        if ($LASTEXITCODE -ne 0) { throw 'Live evaluation failed' }
    } finally {
        $key=$null
        foreach($name in $names){[Environment]::SetEnvironmentVariable($name,$original[$name],'Process')}
    }
}
if ($Docker) {
    docker build -t voltix .
    if ($LASTEXITCODE -ne 0) { throw 'Docker build failed' }
    docker run --rm -d --name voltix-check -p 127.0.0.1:8766:8000 voltix
    if ($LASTEXITCODE -ne 0) { throw 'Docker run failed' }
    try {
        $health=$null
        for ($i=0;$i -lt 30;$i++) { try { $health=Invoke-RestMethod http://127.0.0.1:8766/health; break } catch { Start-Sleep -Seconds 1 } }
        if ($health.status -ne 'ok') { throw 'Docker health check failed' }
        Write-Host 'Docker build, run and health check passed'
    } finally { docker stop voltix-check | Out-Null }
}
