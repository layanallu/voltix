param([switch]$Groq)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = '1'
if (Get-Command python -ErrorAction SilentlyContinue) {
    $python = 'python'; $prefix = @()
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $python = 'py'; $prefix = @('-3')
} else { throw 'Python 3.11+ not found. Install it from python.org.' }
& $python @prefix -c "import sys; assert sys.version_info >= (3,11), 'Python 3.11+ required'"
if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ required.' }
if ($Groq) {
    & $python @prefix -c "import groq, httpx; print('Groq SDK ready')"
    if ($LASTEXITCODE -ne 0) { throw 'Run python -m pip install groq==1.7.0 first.' }
    $ok = Read-Host 'Confirm Groq Billing shows Free tier, not Developer (type YES)'
    if ($ok -cne 'YES') { throw 'No inference started.' }
    $name = 'GROQ_API_KEY'; $models = 'models-groq.json'; $env:VOLTIX_GROQ_FREE_CONFIRMED='yes'; $gateway='groq'
} else {
    $name = 'OPENROUTER_API_KEY'; $models = 'models.json'; $gateway='openrouter'
}
$secure = Read-Host "Paste $name (hidden)" -AsSecureString
try {
    [Environment]::SetEnvironmentVariable($name, [System.Net.NetworkCredential]::new('', $secure).Password.Trim(), 'Process')
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $out = "results/$gateway-smoke-$stamp.jsonl"
    & $python @prefix benchmark.py --execute --models $models --out $out
    if ($LASTEXITCODE -ne 0) { throw 'Runner exited with an error; inspect terminal output.' }
    & $python @prefix score.py $out | Tee-Object -FilePath "results/$gateway-summary-$stamp.txt"
    Write-Host "Share the JSONL and summary from results/ (synthetic data only)."
    Write-Host $out
} finally {
    [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    Remove-Item Env:VOLTIX_GROQ_FREE_CONFIRMED -ErrorAction SilentlyContinue
    $secure.Dispose()
}
