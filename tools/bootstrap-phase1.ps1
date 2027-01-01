$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$pins = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'phase1-runtime.json') -Raw | ConvertFrom-Json
$runtime = Join-Path $root '.work\phase1-runtime'
$null = New-Item -ItemType Directory -Path $runtime -Force
foreach ($directory in @((Split-Path -Parent $runtime), $runtime)) {
    if ((Get-Item -LiteralPath $directory -Force).Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {
        throw "Use a regular project directory for $directory."
    }
}
$scratch = Join-Path $runtime ("bootstrap-" + [guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $scratch
$savedTemp = $env:TEMP
$savedTmp = $env:TMP
$env:TEMP = $scratch
$env:TMP = $scratch

function Assert-Hash($file, $expected) {
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $expected) {
        throw "SHA-256 verification failed for $file."
    }
}

function Save-Verified($pin) {
    $file = Join-Path $scratch ([IO.Path]::GetFileName(([uri]$pin.url).AbsolutePath))
    curl.exe --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --connect-timeout 15 --speed-limit 1024 --speed-time 60 --output $file $pin.url
    if ($LASTEXITCODE -ne 0) { throw "Download failed for $($pin.url)." }
    Assert-Hash $file $pin.sha256
    return $file
}

function Assert-Runtime($folder, $pin) {
    if ((Get-Item -LiteralPath $folder -Force).Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {
        throw "Use a regular runtime directory for $folder."
    }
    foreach ($entry in $pin.files.PSObject.Properties) {
        Assert-Hash (Join-Path $folder $entry.Name) $entry.Value
    }
}

try {
    foreach ($package in @(
        @{ Pin = $pins.python; Folder = "cpython-$($pins.python.version)"; Paths = @() },
        @{ Pin = $pins.postgresql; Folder = "postgresql-$($pins.postgresql.version)"; Paths = @('pgsql/bin', 'pgsql/lib', 'pgsql/share') },
        @{ Pin = $pins.gitleaks; Folder = "gitleaks-$($pins.gitleaks.version)"; Paths = @() },
        @{ Pin = $pins.age; Folder = "age-$($pins.age.version)"; Paths = @('age/age.exe', 'age/age-keygen.exe', 'age/LICENSE') }
    )) {
        $target = Join-Path $runtime $package.Folder
        if (-not (Test-Path -LiteralPath $target)) {
            $archive = Save-Verified $package.Pin
            $stage = Join-Path $scratch $package.Folder
            $null = New-Item -ItemType Directory -Path $stage
            $members = $package.Paths
            tar.exe -xf $archive -C $stage @members
            if ($LASTEXITCODE -ne 0) { throw "Extraction failed for $archive." }
            Assert-Runtime $stage $package.Pin
            Move-Item -LiteralPath $stage -Destination $runtime
        }
        Assert-Runtime $target $package.Pin
    }

    $base = Join-Path $runtime "cpython-$($pins.python.version)"
    $venv = Join-Path $root 'venv'
    if (-not (Test-Path -LiteralPath $venv)) {
        & (Join-Path $base 'python.exe') -I -m venv --without-pip $venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create venv.' }
    }
    if ((Get-Item -LiteralPath $venv -Force).Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {
        throw 'Use a regular venv directory.'
    }
    $venvPython = Join-Path $venv 'Scripts\python.exe'
    $actualBase = & $venvPython -I -c 'import sys; print(sys.base_prefix)'
    if ($LASTEXITCODE -ne 0 -or $actualBase -ne $base) {
        throw 'Existing venv uses a different runtime. Remove the incompatible venv before rebuilding.'
    }
    $installedPip = @'
from importlib.metadata import distributions

print(next((package.version for package in distributions(name="pip")), ""))
'@ | & $venvPython -I -
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the project pip version.' }
    if ($installedPip -ne $pins.pip.version) {
        if ([DateTimeOffset]::UtcNow -lt [DateTimeOffset]$pins.pip.eligible_from) {
            throw 'The pinned pip wheel has not cleared the release cooldown.'
        }
        $wheel = Save-Verified $pins.pip
        $bootstrapPin = Join-Path $scratch 'pip-bootstrap.txt'
        Set-Content -LiteralPath $bootstrapPin -Encoding Ascii -Value "pip==$($pins.pip.version) --hash=sha256:$($pins.pip.sha256)"
        @'
import runpy
import sys

wheel, wheelhouse, pin = sys.argv[1:]
sys.path.insert(0, wheel)
sys.argv[1:] = [
    "--isolated", "--disable-pip-version-check", "install", "--no-cache-dir",
    "--no-index", "--no-deps", "--only-binary=:all:", "--require-hashes",
    "--find-links", wheelhouse, "-r", pin,
]
runpy.run_module("pip", run_name="__main__")
'@ | & $venvPython -I - $wheel $scratch $bootstrapPin
        if ($LASTEXITCODE -ne 0) { throw 'Pinned pip bootstrap failed.' }
    }
    & $venvPython -I -m pip --isolated --disable-pip-version-check install --only-binary=:all: --require-hashes --uploaded-prior-to P7D --index-url https://pypi.org/simple -r (Join-Path $root 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Phase 1 lock installation failed.' }
    & $venvPython -I -m pip --isolated --disable-pip-version-check check
    if ($LASTEXITCODE -ne 0) { throw 'The virtual environment has inconsistent dependencies.' }
}
finally {
    $env:TEMP = $savedTemp
    $env:TMP = $savedTmp
    $resolved = (Resolve-Path -LiteralPath $scratch).Path
    if ($resolved -eq $scratch -and $resolved.StartsWith($runtime + '\', [StringComparison]::OrdinalIgnoreCase)) {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
