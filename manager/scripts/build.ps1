<#
.SYNOPSIS
  Builds OpenStagebox-Manager.exe from the staged resources (scripts\prepare_resources.py).

  .\scripts\build.ps1 -Release                      full release build
  .\scripts\build.ps1 -Release -Python C:\...\python.exe
  .\scripts\build.ps1 -Release -SignThumbprint <certificate thumbprint in the Windows store>

  Needs Python 3.11 or newer (64-bit) on the build machine only. No firmware or DLL is compiled here.
  The staged folder is build\staging\manager\resources at the root of the repository, or OPENSTAGEBOX_RESOURCES.
  Any failed check, test or verification stops the build with a non-zero exit code.
#>
param(
    [switch]$Release,
    [string]$Python = "python",
    [string]$SignThumbprint = "",
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Step([string]$name, [scriptblock]$action) {
    Write-Host "== $name"
    # Windows PowerShell turns any line a program writes on stderr into an error: only exit codes count.
    $ErrorActionPreference = "Continue"
    & $action
    if ($LASTEXITCODE -ne 0) { Write-Host "BUILD FAILED: $name"; exit 1 }
}

if (-not $Release) { Get-Help $PSCommandPath; exit 2 }
foreach ($d in "build", "dist") { if (Test-Path $d) { Remove-Item -Recurse -Force $d } }

if (-not $env:OPENSTAGEBOX_RESOURCES) {
    $env:OPENSTAGEBOX_RESOURCES = Join-Path (Split-Path -Parent $root) "build\staging\manager\resources"
}
$venv = Join-Path $root ".venv-build"
$py = Join-Path $venv "Scripts\python.exe"
$global:LASTEXITCODE = 0
if (-not (Test-Path $py)) { Step "Build environment" { & $Python -m venv $venv } }
Step "Build tools" { & $py -m pip install --disable-pip-version-check --quiet -r scripts\requirements-build.txt }
Step "Embedded artifacts: versions, hashes, redistribution" { & $py scripts\prepare_resources.py --check }
Step "Automated tests" { & $py -m pytest -q }
Step "Single executable" { & $py -m PyInstaller --noconfirm --log-level WARN OpenStagebox.spec }

$exe = Join-Path $root "dist\OpenStagebox-Manager.exe"
if ($SignThumbprint) {
    Step "Authenticode signature" {
        & signtool.exe sign /sha1 $SignThumbprint /fd SHA256 /tr $TimestampUrl /td SHA256 $exe
    }
} else { Write-Host "-- not signed (no -SignThumbprint)" }
Step "Verification of the executable" { & $py scripts\verify_release.py $exe }
Write-Host "BUILD OK: $exe"
