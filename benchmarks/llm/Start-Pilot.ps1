param([switch]$GroqOnly,[switch]$NvidiaOnly,[switch]$QwenOnly)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = '1'
if (($GroqOnly -and $NvidiaOnly) -or ($GroqOnly -and $QwenOnly) -or ($NvidiaOnly -and $QwenOnly)) { throw 'Choose at most one selection switch.' }
$useGroq = -not $NvidiaOnly
$useNvidia = -not ($GroqOnly -or $QwenOnly)
$models = 'models-pilot.json'
if ($GroqOnly) { $models = 'models-pilot-groq.json' }
if ($NvidiaOnly) { $models = 'models-pilot-nvidia.json' }
if ($QwenOnly) { $models = 'models-pilot-qwen.json' }
function Read-ProviderKey($name) {
    $secure = Read-Host "Paste $name (hidden)" -AsSecureString
    try { [Environment]::SetEnvironmentVariable($name,[System.Net.NetworkCredential]::new('', $secure).Password.Trim(),'Process') }
    finally { $secure.Dispose() }
}
try {
    python -c "import groq, openai; print('SDKs ready')"
    if ($LASTEXITCODE -ne 0) { throw 'Install SDKs with python -m pip install groq openai' }
    if ($useGroq) {
        if ((Read-Host 'Confirm Groq Free tier (type YES)') -cne 'YES') { throw 'No inference started.' }
        $env:VOLTIX_GROQ_FREE_CONFIRMED = 'yes'
        Read-ProviderKey 'GROQ_API_KEY'
    }
    if ($useNvidia) {
        if ((Read-Host 'Confirm NVIDIA free developer endpoint, no paid billing (type YES)') -cne 'YES') { throw 'No inference started.' }
        $env:VOLTIX_NVIDIA_FREE_CONFIRMED = 'yes'
        Read-ProviderKey 'NVIDIA_API_KEY'
    }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $out = "results/pilot-$stamp.jsonl"
    python benchmark.py --execute --models $models --out $out
    if ($LASTEXITCODE -ne 0) { throw 'Runner stopped; inspect terminal.' }
    python score.py $out | Tee-Object -FilePath "results/pilot-summary-$stamp.txt"
    Write-Host "Share $out and results/pilot-summary-$stamp.txt (synthetic data only)."
} finally {
    foreach ($name in @('GROQ_API_KEY','NVIDIA_API_KEY','VOLTIX_GROQ_FREE_CONFIRMED','VOLTIX_NVIDIA_FREE_CONFIRMED')) { [Environment]::SetEnvironmentVariable($name,$null,'Process') }
}
