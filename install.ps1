# LifeOS installer (Windows PowerShell 5+ / PowerShell 7):
#   irm https://raw.githubusercontent.com/Forrest-Jones/lifeos/main/install.ps1 | iex
# Idempotent: re-run any time. Never overwrites a file without a backup in ~\.lifeos\backups\.
$ErrorActionPreference = 'Stop'
$Repo = if ($env:LIFEOS_REPO) { $env:LIFEOS_REPO } else { 'https://github.com/Forrest-Jones/lifeos' }
$Home_ = if ($env:HOME) { $env:HOME } else { $env:USERPROFILE }
$Dest = if ($env:LIFEOS_SRC_DIR) { $env:LIFEOS_SRC_DIR } else { Join-Path $Home_ '.local\share\lifeos' }
$Bin = if ($env:LIFEOS_BIN_DIR) { $env:LIFEOS_BIN_DIR } else { Join-Path $Home_ '.local\bin' }
function Say($m) { Write-Host ">> $m" -ForegroundColor Cyan }

$Py = $null
foreach ($c in @('python', 'python3', 'py')) {
  $cmd = Get-Command $c -ErrorAction SilentlyContinue
  if ($cmd -and $cmd.Source -notlike '*WindowsApps*') { $Py = $cmd.Source; break }
}
if (-not $Py) { throw 'Python 3.8+ is required: winget install Python.Python.3.12  (or https://www.python.org/downloads/)' }

$Here = if ($PSScriptRoot) { $PSScriptRoot } else { $null }
if ($Here -and (Test-Path (Join-Path $Here 'lifeos.py')) -and -not $env:LIFEOS_FORCE_CLONE) {
  Say "Installing from local checkout $Here"
  New-Item -ItemType Directory -Force -Path $Dest | Out-Null
  Copy-Item -Recurse -Force (Join-Path $Here 'lifeos.py'), (Join-Path $Here 'vault'), (Join-Path $Here 'templates') $Dest
} elseif (Get-Command git -ErrorAction SilentlyContinue) {
  if (Test-Path (Join-Path $Dest '.git')) { Say "Updating $Dest"; git -C $Dest pull --ff-only -q }
  else { Say "Downloading LifeOS to $Dest"; if (Test-Path $Dest) { Remove-Item -Recurse -Force $Dest }; git clone -q --depth 1 $Repo $Dest }
} else {
  Say "Downloading LifeOS (zip) to $Dest"
  $zip = Join-Path $env:TEMP 'lifeos.zip'; $tmp = Join-Path $env:TEMP 'lifeos-unzip'
  Invoke-WebRequest "$Repo/archive/refs/heads/main.zip" -OutFile $zip -UseBasicParsing
  if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
  Expand-Archive $zip $tmp
  New-Item -ItemType Directory -Force -Path $Dest | Out-Null
  Copy-Item -Recurse -Force (Join-Path (Get-ChildItem $tmp)[0].FullName '*') $Dest
}

New-Item -ItemType Directory -Force -Path $Bin | Out-Null
Set-Content -Encoding ASCII -Path (Join-Path $Bin 'lifeos.cmd') -Value "@echo off`r`n`"$Py`" `"$Dest\lifeos.py`" %*"

& $Py (Join-Path $Dest 'lifeos.py') install @args
if ($LASTEXITCODE -ne 0) { throw "lifeos install failed ($LASTEXITCODE)" }

$UserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (-not $env:LIFEOS_NO_PATH -and ($UserPath -split ';') -notcontains $Bin) {
  [Environment]::SetEnvironmentVariable('Path', ($(if ($UserPath) { "$UserPath;" } else { '' }) + $Bin), 'User')
  Say "Added $Bin to your PATH. Open a new terminal to use 'lifeos'."
}
Say 'Done. Edit ~\.lifeos\vault\*.md, then run: lifeos sync'
