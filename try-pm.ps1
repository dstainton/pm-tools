# Start in a NEW powershell.exe -NoProfile -NoExit process. All changes are process-local.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256)
$ErrorActionPreference = "Stop"
$python = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$trial = Join-Path ([IO.Path]::GetTempPath()) ("pm-review-" + [guid]::NewGuid().ToString("N"))
$wheel = Join-Path $PSScriptRoot "pm_tools-0.19.0rc1-py3-none-any.whl"
if ((Get-FileHash -LiteralPath $wheel -Algorithm SHA256).Hash -ne $Sha256) { throw "Check the candidate digest." }
Write-Host "Creating a temporary profile and installing pipx and the reviewed wheel under $trial"
New-Item -ItemType Directory -Path $trial | Out-Null
Set-Location -LiteralPath $trial
$env:HOME = $trial
$env:USERPROFILE = $trial
$env:PM_CONFIG = $null
$env:PYTHONPATH = $null
$env:PYTHONHOME = $null
$env:PIPX_HOME = Join-Path $trial "pipx"
$env:PIPX_BIN_DIR = Join-Path $trial "bin"
$env:PIPX_MAN_DIR = Join-Path $trial "man"
$env:PIPX_SHARED_LIBS = Join-Path $trial "shared"
$env:PIP_CACHE_DIR = Join-Path $trial "pip-cache"
$env:LOCALAPPDATA = Join-Path $trial "local"
$env:APPDATA = Join-Path $trial "roaming"
& $python -m venv tools
if ($LASTEXITCODE) { throw "Ask IT for a supported Python with venv and pip." }
$tools = Join-Path $trial "tools\Scripts"
$env:Path = "$env:PIPX_BIN_DIR;$tools;$env:SystemRoot\System32;$env:SystemRoot"
$env:PIPX_DEFAULT_PYTHON = $python
& python -m pip install pipx
if ($LASTEXITCODE) { throw "Check access to the approved package index." }
& (Join-Path $PSScriptRoot "install.ps1") -Wheel $wheel -Sha256 $Sha256 -SessionOnly
Write-Host "Temporary profile $trial. Use synthetic information only. Close this window to leave."
& pm
