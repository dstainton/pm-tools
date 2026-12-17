# First install only. Review this script before running it in PowerShell.
# To install a reviewed checkout, use .\install.ps1 -FromPath
[CmdletBinding()]
param([switch]$FromPath)

$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false

function Install-PmTools {
    foreach ($name in "pm", "pm-tools") {
        $existing = Get-Command $name -ErrorAction SilentlyContinue
        if ($existing) {
            Write-Host "Found $name at $($existing.Source). Nothing installed or removed."
            Write-Host "Check Get-Command $name -All and follow Update an existing installation in INSTALL.md."
            return
        }
    }
    if (-not (Get-Command python -CommandType Application -ErrorAction SilentlyContinue)) {
        throw "Install an approved Python 3.9 or newer with pip, then reopen PowerShell."
    }
    & python -c "import sys; sys.exit(sys.version_info < (3, 9))"
    if ($LASTEXITCODE -ne 0) { throw "Check python --version. Python 3.9 or newer is required." }
    $source = "git+https://github.com/dstainton/pm-tools.git"
    if ($FromPath) {
        $source = $PSScriptRoot
    } elseif (-not (Get-Command git -CommandType Application -ErrorAction SilentlyContinue)) {
        throw "Install approved Git for Windows, reopen PowerShell, and try again."
    }

    # Keep using the same pipx executable or Python module throughout.
    $launcher = "pipx"
    $prefix = @()
    if (-not (Get-Command pipx -CommandType Application -ErrorAction SilentlyContinue)) {
        $launcher = "python"
        $prefix = @("-m", "pipx")
        & python -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('pipx') is None)"
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Installing pipx for your account to keep pm-tools separate from other programs."
            & python -m pip install --user pipx
            if ($LASTEXITCODE -ne 0) { throw "Could not install pipx. Check approved software and network access." }
        }
    }
    $bin = & $launcher @prefix environment --value PIPX_BIN_DIR
    if ($LASTEXITCODE -ne 0 -or -not $bin) { throw "Check pipx environment before installing." }
    $bin = ($bin | Select-Object -Last 1).Trim()
    $pm = Join-Path $bin "pm.exe"
    $homeDir = & $launcher @prefix environment --value PIPX_HOME
    if ($LASTEXITCODE -ne 0 -or -not $homeDir) { throw "Could not locate the pipx installation folder." }
    foreach ($file in $pm, (Join-Path $bin "pm-tools.exe"), (Join-Path $homeDir "venvs\pm-tools")) {
        if (Test-Path -LiteralPath $file) {
            throw "Found $file. Existing installation preserved. Check pipx list and INSTALL.md."
        }
    }

    Write-Host "Installing pm-tools from $source"
    & $launcher @prefix install $source
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $pm -PathType Leaf)) {
        throw "Installation incomplete. Check pipx list and the error above. No forced retry."
    }
    $helpText = & $pm help all | Out-String
    if ($LASTEXITCODE -ne 0 -or $helpText -notmatch "pm doctor" -or $helpText -notmatch "pm setup") {
        throw "Cannot verify $pm. Check pipx list before continuing."
    }
    if ($env:Path.Split(';') -notcontains $bin) {
        & $launcher @prefix ensurepath
        if ($LASTEXITCODE -ne 0) { throw "Installed at $pm. Check PATH with your administrator." }
        $env:Path = "$env:Path;$bin"
    }
    if ((Get-Command pm).Source -ne $pm) { throw "Check Get-Command pm -All before continuing." }
    Write-Host "pm-tools is ready. In your home folder, run pm setup --guided"
}

Install-PmTools
