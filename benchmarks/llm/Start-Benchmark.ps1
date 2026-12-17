param(
    [ValidateSet('core','actions','ui')][string]$Suite='core',
    [ValidateSet('en','ar','both')][string]$Language='both',
    [int]$Seed=73,
    [ValidateSet('','order_state','policy','claim','warranty','unauthorized','ui')][string]$Case='',
    [ValidateSet('','openai/gpt-oss-120b','openai/gpt-oss-20b','qwen/qwen3.8-27b','qwen/qwen4-35b-a3b')][string]$ModelId=''
)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8='1'
function Read-ProviderKey($name) {
    $secure=Read-Host "Paste $name (hidden)" -AsSecureString
    try { [Environment]::SetEnvironmentVariable($name,[System.Net.NetworkCredential]::new('', $secure).Password.Trim(),'Process') }
    finally { $secure.Dispose() }
}
try {
    python -c "import groq, openai; print('SDKs ready')"
    if ($LASTEXITCODE -ne 0) { throw 'Install SDKs with python -m pip install groq openai' }
    if ($ModelId -ne 'qwen/qwen4-35b-a3b') {
        if ((Read-Host 'Confirm Groq Free tier (type YES)') -cne 'YES') { throw 'No inference started.' }
        $env:VOLTIX_GROQ_FREE_CONFIRMED='yes'; Read-ProviderKey 'GROQ_API_KEY'
    }
    if (($ModelId -eq '') -or ($ModelId -eq 'qwen/qwen4-35b-a3b')) {
        if ((Read-Host 'Confirm NVIDIA free developer endpoint, no paid billing (type YES)') -cne 'YES') { throw 'No inference started.' }
        $env:VOLTIX_NVIDIA_FREE_CONFIRMED='yes'; Read-ProviderKey 'NVIDIA_API_KEY'
    }
    $stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $out="results/benchmark-$Suite-$stamp.jsonl"
    $runArgs=@('expanded.py','--execute','--suite',$Suite,'--language',$Language,'--seed',"$Seed",'--out',$out)
    if ($ModelId -ne '') { $runArgs+=@('--model-id',$ModelId) }
    if ($Case -ne '') { $runArgs+=@('--case',$Case) }
    python @runArgs
    if ($LASTEXITCODE -ne 0) { throw 'Runner stopped; inspect terminal.' }
    python score.py $out | Tee-Object -FilePath "results/benchmark-$Suite-summary-$stamp.txt"
    Write-Host "Share $out and results/benchmark-$Suite-summary-$stamp.txt (synthetic data only)."
} finally {
    foreach ($name in @('GROQ_API_KEY','NVIDIA_API_KEY','VOLTIX_GROQ_FREE_CONFIRMED','VOLTIX_NVIDIA_FREE_CONFIRMED')) { [Environment]::SetEnvironmentVariable($name,$null,'Process') }
}
