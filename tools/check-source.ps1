# Look for secrets in the whole history, known advisories in both locks, and risky Python. Run it before each push.
param([string]$Python = (Join-Path (Split-Path -Parent $PSScriptRoot) 'venv\Scripts\python.exe'))
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false  # Each exit code is checked below.
$root = Split-Path -Parent $PSScriptRoot
$version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'phase1-runtime.json') -Raw | ConvertFrom-Json).gitleaks.version
$gitleaks = Join-Path $root ".work\phase1-runtime\gitleaks-$version\gitleaks.exe"

function Assert-Exit($expected, $what) {
    if ($LASTEXITCODE -ne $expected) { throw "$what ended with $LASTEXITCODE instead of $expected." }
    Write-Host "Passed: $what"
}

# The scanner must find a made-up key and accept ordinary text. The key exists only while this runs.
$marks = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.ToCharArray()
$madeUp = 'AKIA' + -join (1..16 | ForEach-Object { $marks | Get-Random })
"aws_key = $madeUp" | & $gitleaks stdin --no-banner --redact --log-level error | Out-Null
Assert-Exit 1 'gitleaks finds a made-up key'
'aws_key = none' | & $gitleaks stdin --no-banner --redact --log-level error | Out-Null
Assert-Exit 0 'gitleaks accepts ordinary text'
& $gitleaks git --no-banner --redact $root
Assert-Exit 0 'no secret in the history'

foreach ($lock in 'requirements-win-x64.lock', 'tools\security-tools.lock') {
    & $Python -I -m pip_audit --strict --disable-pip --require-hashes -r (Join-Path $root $lock)
    Assert-Exit 0 "no known advisory in $lock"
}

& $Python -I -m bandit -q -r (Join-Path $root 'app') (Join-Path $root 'tools')
Assert-Exit 0 'Bandit on the program'
# B608 marks SQL that is put together from text. A migration uses only fixed text from its own file.
& $Python -I -m bandit -q -s B608 -r (Join-Path $root 'migrations')
Assert-Exit 0 'Bandit on the migrations'
