# Run install.bat or uninstall.bat instead of this file. -NoRegister: install without registering in browsers.
param([switch]$Uninstall, [switch]$NoRegister)
$ErrorActionPreference = 'Stop'

$Name = 'com.livetabsubs.helper'
$ExtId = 'pobbfoepmgockedfichiolfemmdnffhp'  # from the key in extension/wxt.config.ts
$Dir = $PSScriptRoot
$FirefoxId = 'livetabsubs@livetabsubs.local'  # gecko.id in extension/wxt.config.ts
$Manifest = Join-Path $Dir "$Name.json"
$FirefoxManifest = Join-Path $Dir "$Name.firefox.json"
$Keys = @(
    'HKCU:\Software\Google\Chrome\NativeMessagingHosts',
    'HKCU:\Software\Microsoft\Edge\NativeMessagingHosts',
    'HKCU:\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts'
)
$PythonSha512 = '45C3B4E52E0768C5589AFA235C864AD62C0848442DF34146B3BED2E9B67CCA62977C0B87B9644E7AD2BCD355D4412249F3B2912350265B498B3A8CAF2FF30421'
$FirefoxKey = 'HKCU:\Software\Mozilla\NativeMessagingHosts'

if ($Uninstall) {
    foreach ($k in $Keys + $FirefoxKey) {
        if (Test-Path "$k\$Name") { Remove-Item "$k\$Name" -Confirm:$false }
    }
    foreach ($m in $Manifest, $FirefoxManifest) { if (Test-Path $m) { Remove-Item $m -Confirm:$false } }
    Write-Output 'Helper unregistered. Delete this folder to remove the models and Python too, and remove the extension in your browser.'
    return
}

function Stop-Install($Text) {
    if (Test-Path -LiteralPath $Tmp) { Remove-Item -LiteralPath $Tmp -Recurse -Force -Confirm:$false -ErrorAction SilentlyContinue }
    Write-Host "`nInstallation stopped: $Text" -ForegroundColor Red
    exit 1
}
function Write-Step($Number, $Text) { Write-Host "`n[$Number/4] $Text" -ForegroundColor Cyan }
$Tmp = Join-Path $Dir 'tmp'
Write-Step 1 'Checking your PC...'
if ($Dir -match '[\[\]]') { Stop-Install 'The folder path contains [ or ]. Rename the folder and run this again.' }
# The deepest installed file adds 158 characters, and Windows allows 260.
if ($Dir.Length -gt 95) { Stop-Install 'The folder path is too long. Move the LiveTabSubs folder somewhere shorter and run this again.' }
$Sys = [Environment]::SystemDirectory
if (-not [Environment]::Is64BitProcess -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { Stop-Install '64-bit (x64) Windows is required.' }
if (-not (Test-Path "$Sys\nvml.dll")) { Stop-Install 'No NVIDIA driver found. An NVIDIA GPU (GTX 16 / RTX or newer) is required. If you have one, install the driver from https://www.nvidia.com/drivers' }
if (-not (Test-Path "$Sys\msvcp140_1.dll") -or -not (Test-Path "$Sys\vcruntime140_1.dll")) { Stop-Install 'The Microsoft Visual C++ runtime is required. Install https://aka.ms/vs/17/release/vc_redist.x64.exe and run this again.' }

$env:PYTHONNOUSERSITE = '1'
$env:PYTHONPATH = $null
$env:PYTHONHOME = $null
$env:PIP_REQUIRE_VIRTUALENV = $null
$env:ORT_DISABLE_TELEMETRY = '1'
if (Test-Path -LiteralPath $Tmp) { Remove-Item -LiteralPath $Tmp -Recurse -Force -Confirm:$false }
New-Item -ItemType Directory $Tmp | Out-Null
# Needs up to 4GB: the default would fill C: even when installing on another drive.
$env:TEMP = $env:TMP = $Tmp

Write-Step 2 'Preparing Python (kept inside this folder)...'
$Py = Join-Path $Dir '.venv\Scripts\python.exe'  # older installs used .venv
if (-not (Test-Path $Py)) {
    $PyDir = Join-Path $Dir 'python'
    $Py = Join-Path $PyDir 'tools\python.exe'
    if (-not (Test-Path $Py)) {
        $Free = (New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($Dir))).AvailableFreeSpace
        if ($Free -lt 16GB) { Stop-Install ('Not enough disk space. About 16GB is needed including models, but only {0:N0}GB is free.' -f ($Free / 1GB)) }
        Write-Host '  Downloading Python 3.14.0 (about 15MB)...'
        $Zip = Join-Path $Dir 'python-download.zip'
        $New = Join-Path $Dir 'python-new'
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        try { (New-Object Net.WebClient).DownloadFile('https://api.nuget.org/v3-flatcontainer/python/3.14.0/python.3.14.0.nupkg', $Zip) }
        catch { Stop-Install 'Could not download Python. Check your internet connection and run this again.' }
        if ((Get-FileHash $Zip -Algorithm SHA512).Hash -ne $PythonSha512) { Remove-Item $Zip -Confirm:$false; Stop-Install 'The downloaded Python file is not valid. Please run this again.' }
        foreach ($d in $New, $PyDir) { if (Test-Path $d) { Remove-Item $d -Recurse -Force -Confirm:$false } }
        Expand-Archive $Zip $New
        Remove-Item $Zip -Confirm:$false
        Rename-Item $New 'python'  # only a complete copy gets the final name
    }
    & $Py -m ensurepip | Out-Null
    if ($LASTEXITCODE -ne 0) { Stop-Install 'Could not set up pip. Delete the helper\python folder and run this again.' }
}
Write-Step 3 'Installing components...'
$Requirements = Join-Path $Dir 'requirements.txt'
$Total = @(Select-String -LiteralPath $Requirements -Pattern '==').Count
$Seen = 0
$Line = ''
# --no-deps: requirements.txt is already the full list.
& $Py -m pip install --disable-pip-version-check --no-warn-script-location --progress-bar raw --no-cache-dir --require-hashes --only-binary :all: --no-deps -r $Requirements | ForEach-Object {
    switch -Regex ($_) {
        '^(Collecting|Requirement already satisfied:) ([^=\s]+)' { $Seen++; $Item = $Matches[2] }
        '^\s+Downloading .*\((.+)\)$' {
            if ($Line) { Write-Host '' }
            $Line = "  ($Seen/$Total) Downloading $Item, $($Matches[1])"
            Write-Host -NoNewline $Line
        }
        '^Progress (\d+) of (\d+)' { Write-Host -NoNewline ("`r$Line  {0,3:N0}%" -f (100 * $Matches[1] / $Matches[2])) }
        '^Installing collected packages' { Write-Host "`n  Downloads finished. Unpacking them now (about 7GB the first time). This can take a few minutes with no progress shown, so please keep this window open..." }
    }
}
if ($LASTEXITCODE -ne 0) { Stop-Install 'Could not install the components. Check your internet connection and disk space, then run this again.' }
Remove-Item -LiteralPath $Tmp -Recurse -Force -Confirm:$false -ErrorAction SilentlyContinue
if (-not $Line) { Write-Host '  All components are already installed.' }
Write-Step 4 'Checking your GPU...'
& $Py -c 'import torch, onnxruntime'
if ($LASTEXITCODE -ne 0) { Stop-Install 'The components do not load. Close your browser, delete the helper\python folder and run this again.' }
& $Py -c 'import torch; torch.zeros(1).cuda() + 1; print(torch.cuda.get_device_name(0))'
if ($LASTEXITCODE -ne 0) { Stop-Install 'The GPU cannot be used. Update your NVIDIA driver. GTX 10 series and older GPUs are not supported.' }
if ($NoRegister) { return }

function Register-Helper($Path, $AllowKey, $AllowId, $RegKeys) {
    $json = [ordered]@{
        name        = $Name
        description = 'LiveTabSubs local helper'
        path        = (Join-Path $Dir 'host.bat')
        type        = 'stdio'
        $AllowKey   = @($AllowId)
    } | ConvertTo-Json
    [IO.File]::WriteAllText($Path, $json, (New-Object Text.UTF8Encoding $false))  # browsers reject a BOM
    foreach ($k in $RegKeys) {
        New-Item -Path "$k\$Name" -Force | Out-Null
        Set-ItemProperty -Path "$k\$Name" -Name '(default)' -Value $Path
    }
}
Register-Helper $Manifest 'allowed_origins' "chrome-extension://$ExtId/" $Keys
Register-Helper $FirefoxManifest 'allowed_extensions' $FirefoxId $FirefoxKey
Write-Host "`nDone. If the extension is not in your browser yet, load it now (see README.md). If you move this folder, run this again." -ForegroundColor Green
