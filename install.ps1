# Run from the reviewed candidate bundle. Never change script policy.
[CmdletBinding()]
param(
    [ValidateNotNullOrEmpty()][string]$Wheel,
    [ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256,
    [switch]$Release,
    [switch]$Main,
    [ValidateNotNullOrEmpty()][string]$Branch,
    [switch]$Yes,
    [switch]$CodeOnly,
    [ValidateNotNullOrEmpty()][string]$Config,
    [switch]$Replace,
    [switch]$Preview,
    [switch]$SessionOnly
)
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false
if ($PSBoundParameters.ContainsKey("Config") -and [string]::IsNullOrWhiteSpace($Config)) {
    throw "Supply the selected profile path."
}
if ($PSBoundParameters.ContainsKey("Branch") -and [string]::IsNullOrWhiteSpace($Branch)) {
    throw "Supply the selected branch name."
}
if ($env:PIPX_DEFAULT_BACKEND -and $env:PIPX_DEFAULT_BACKEND.Trim() -cne "pip") {
    throw "Unsupported pipx backend. Use a pip-backed environment. Nothing replaced."
}
$handoff = "Ask IT for approved Python 3.9+ with pip, pipx, user PATH access and permission to run this reviewed script."
$python = Get-Command python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $python) { throw $handoff }
$exe = $python.Source
& $exe -c "import sys; sys.exit(sys.version_info < (3, 9))"
if ($LASTEXITCODE) { throw $handoff }
if ($Wheel -and (Get-FileHash -LiteralPath $Wheel -Algorithm SHA256).Hash -ne $Sha256) { throw "Wheel checksum mismatch. Nothing installed." }
foreach ($name in "pm","pm-tools") {
    $found = Get-Command $name -ErrorAction SilentlyContinue
    if ($found -and $found.CommandType -ne "Application") { throw "Check Get-Command $name -All. A different command is active." }
}
# The GitHub route validates the target and profile before offering prerequisites.
if ($Wheel) {
    if ($PSBoundParameters.ContainsKey("Config")) { throw "Use -Config with a GitHub replacement." }
    & $exe -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('pipx') is None)"
}
if ($Wheel -and $LASTEXITCODE) {
    if ($Preview -or $Yes -or [Console]::IsInputRedirected) { throw $handoff }
    if ((Read-Host "Install pipx for this account? Press [Y] for yes or [Enter] for no.") -notin @("y", "yes")) { return }
    Write-Host "Installing pipx for your account using pip. Dependencies come from your configured package index."
    & $exe -m pip install --quiet --user pipx
    if ($LASTEXITCODE) { throw $handoff }
}
# Only this wrapper may change PATH. Python must leave it alone in both modes.
$extra = @("--session-only")
if ($Wheel) { $extra += @($Wheel, "--sha256", $Sha256) }
if ($Main) { $extra += "--main" }
if ($Release) { $extra += "--release" }
if ($PSBoundParameters.ContainsKey("Branch")) { $extra += "--branch=$Branch" }
if ($Yes) { $extra += "--yes" }
if ($CodeOnly) { $extra += "--code-only" }
if ($PSBoundParameters.ContainsKey("Config")) { $extra += "--config=$Config" }
if ($Replace) { $extra += "--replace" }
if ($Preview) { $extra += "--dry-run" }
& $exe (Join-Path $PSScriptRoot "pm_install.py") @extra
if ($LASTEXITCODE) { throw "Check pipx list and Get-Command pm,pm-tools -All. $handoff" }
if ($Preview) { return }
$bin = & $exe -m pipx environment --value PIPX_BIN_DIR
if ($LASTEXITCODE -or -not $bin) { throw $handoff }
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
