# Run from the reviewed candidate bundle. Never change script policy.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Wheel,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256,
    [switch]$Replace,
    [switch]$Preview,
    [switch]$SessionOnly
)
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false
if ($env:PIPX_DEFAULT_BACKEND -and $env:PIPX_DEFAULT_BACKEND.Trim() -cne "pip") {
    throw "Unsupported pipx backend. Use a pip-backed environment. Nothing replaced."
}
$handoff = "Ask IT for approved Python 3.9+ with pip, pipx, user PATH access and permission to run this reviewed script."
$python = Get-Command python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $python) { throw $handoff }
$exe = $python.Source
& $exe -c "import sys; sys.exit(sys.version_info < (3, 9))"
if ($LASTEXITCODE) { throw $handoff }
if ((Get-FileHash -LiteralPath $Wheel -Algorithm SHA256).Hash -ne $Sha256) { throw "Wheel checksum mismatch. Nothing installed." }
foreach ($name in "pm","pm-tools") {
    $found = Get-Command $name -ErrorAction SilentlyContinue
    if ($found -and $found.CommandType -ne "Application") { throw "Check Get-Command $name -All. A different command is active." }
}
& $exe -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('pipx') is None)"
if ($LASTEXITCODE) {
    if ($Preview) { throw $handoff }
    Write-Host "Installing pipx for your account using pip. Dependencies come from your configured package index."
    & $exe -m pip install --user pipx
    if ($LASTEXITCODE) { throw $handoff }
}
$bin = & $exe -m pipx environment --value PIPX_BIN_DIR
if ($LASTEXITCODE -or -not $bin) { throw $handoff }
$extra = @()
if ($Replace) { $extra += "--replace" }
if ($Preview) { $extra += "--dry-run" }
& $exe (Join-Path $PSScriptRoot "pm_install.py") $Wheel --sha256 $Sha256 @extra
if ($LASTEXITCODE) { throw "Check pipx list and Get-Command pm,pm-tools -All. $handoff" }
if ($Preview) { return }
if ($env:Path.Split(';') -notcontains $bin) {
    if (-not $SessionOnly) {
        Write-Host "Adding the pipx application folder to your user PATH."
        & $exe -m pipx ensurepath
        if ($LASTEXITCODE) { throw $handoff }
    }
    $env:Path = "$env:Path;$bin"
}
foreach ($name in "pm","pm-tools") {
    if ((Get-Command $name).Source -ne (Join-Path $bin "$name.exe")) { throw "Check Get-Command $name -All." }
}
Write-Host "Open pm"
