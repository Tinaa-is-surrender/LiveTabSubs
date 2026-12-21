# Run update.bat instead of this file. -Api and -NoRegister are for tests.
param([string]$Api = 'https://api.github.com/repos/Tinaa-is-surrender/LiveTabSubs/releases/latest', [switch]$NoRegister)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Helper = $PSScriptRoot
$Root = Split-Path $Helper
$Tmp = Join-Path $Helper 'tmp'
$Backup = Join-Path $Tmp 'old'
$Extension = Join-Path $Root 'chrome-extension\manifest.json'

function Remove-Tmp { if (Test-Path -LiteralPath $Tmp) { Remove-Item -LiteralPath $Tmp -Recurse -Force -Confirm:$false } }
function Stop-Update($Text) {
    Remove-Tmp
    Write-Host "`nUpdate stopped: $Text" -ForegroundColor Red
    exit 1
}
function Read-Version($Path) { [version](Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json).version }

if (-not (Test-Path -LiteralPath $Extension)) { Stop-Update 'This is a source checkout. Use git pull and build it yourself.' }
$Current = Read-Version $Extension
Write-Host "Installed version: $Current"
try { $Release = Invoke-RestMethod $Api -UseBasicParsing }
catch { Stop-Update "Could not check for a new version. $($_.Exception.Message)" }
$Latest = [version]($Release.tag_name -replace '^v')
if ($Latest -le $Current) {
    Write-Host 'You already have the latest version.' -ForegroundColor Green
    exit 0
}

$HostPy = Join-Path $Helper 'host.py'
if (Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($HostPy) }) {
    Stop-Update 'LiveTabSubs is running. Close your browser and run this again.'
}

Write-Host "Downloading version $Latest..."
$Asset = $Release.assets | Where-Object { $_.name -eq "LiveTabSubs-v$Latest.zip" }
if (-not $Asset -or $Asset.digest -notmatch '^sha256:[0-9a-f]{64}$') { Stop-Update 'The release has no usable download.' }
Remove-Tmp
New-Item -ItemType Directory $Backup | Out-Null
$Zip = Join-Path $Tmp 'update.zip'
try { Invoke-WebRequest $Asset.browser_download_url -OutFile $Zip -UseBasicParsing }
catch { Stop-Update "Could not download the new version. $($_.Exception.Message)" }
if ((Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash -ne $Asset.digest.Substring(7)) { Stop-Update 'The downloaded file is not valid. Please run this again.' }
Expand-Archive -LiteralPath $Zip $Tmp
$New = Join-Path $Tmp 'LiveTabSubs'
if ((Read-Version (Join-Path $New 'chrome-extension\manifest.json')) -ne $Latest) { Stop-Update 'The download does not match its version.' }

# helper and vendor also hold downloaded models and Python, so replace what is inside them, not the folders.
$Items = foreach ($d in '.', 'helper', 'helper\vendor') {
    Get-ChildItem -LiteralPath (Join-Path $New $d) -Force | ForEach-Object { Join-Path $d $_.Name } | Where-Object { $_ -notin '.\helper', 'helper\vendor' }
}
$Done = @()
# Not Move-Item: with a locked file inside, it deletes part of the folder before it fails.
try {
    foreach ($i in $Items) {
        $Target = Join-Path $Root $i
        $Old = Join-Path $Backup $i
        New-Item -ItemType Directory (Split-Path $Old), (Split-Path $Target) -Force | Out-Null
        if (Test-Path -LiteralPath $Target) { [IO.Directory]::Move($Target, $Old) }
        $Done += $i
        [IO.Directory]::Move((Join-Path $New $i), $Target)
    }
} catch {
    $Why = $_.Exception.Message
    foreach ($i in $Done) {
        $Target = Join-Path $Root $i
        $Old = Join-Path $Backup $i
        if (Test-Path -LiteralPath $Target) { Remove-Item -LiteralPath $Target -Recurse -Force -Confirm:$false }
        if (Test-Path -LiteralPath $Old) { [IO.Directory]::Move($Old, $Target) }
    }
    Stop-Update "The files could not be replaced, so the old version was put back. Close your browser and run this again. ($Why)"
}
Remove-Tmp

$Options = @{}
if ($NoRegister) { $Options.NoRegister = $true }
& (Join-Path $Helper 'install.ps1') @Options
if ($LASTEXITCODE -ne 0) {
    Write-Host "`nVersion $Latest is in place, but its components are not. Run install.bat to finish." -ForegroundColor Red
    exit 1
}
Write-Host "`nUpdated to version $Latest. Open your browser again. If the extensions page still shows $Current, press reload there." -ForegroundColor Green
