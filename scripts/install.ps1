[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [ValidateSet('media','images','voice','hyperframes','transcription','all')][string[]]$Modules = @('media','images'),
    [switch]$ChooseModules,
    [switch]$UseSavedModules,
    [switch]$InstallPython,
    [switch]$InstallHyperFrames,
    [switch]$NoWinget
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location -LiteralPath $root
$env:AI_CONTENT_STUDIO_ROOT = $root
Remove-Item Env:AV_FRAMEWORK_ROOT,Env:ACS_DETECTED_FFMPEG,Env:ACS_DETECTED_FFPROBE,Env:ACS_DETECTED_HYPERFRAMES_CLI -ErrorAction SilentlyContinue
$env:npm_config_prefix = Join-Path $root '.runtime\npm-global'
$env:npm_config_cache = Join-Path $root '.runtime\npm-cache'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$env:PIP_CONFIG_FILE = 'nul'
$env:PIP_CACHE_DIR = Join-Path $root '.runtime\pip-cache'

function Invoke-Checked([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe failed (exit $LASTEXITCODE). See the preceding output." }
}
function Refresh-Path {
    $machine = [Environment]::GetEnvironmentVariable('Path','Machine')
    $user = [Environment]::GetEnvironmentVariable('Path','User')
    $env:Path = "$env:Path;$machine;$user;${env:ProgramFiles}\nodejs"
}
function Install-System([string]$Id) {
    if ($NoWinget -or -not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
        throw "Missing $Id. Install it from its official source, reopen the terminal and retry."
    }
    Invoke-Checked 'winget.exe' @('install','--exact','--id',$Id,'--source','winget','--accept-package-agreements','--accept-source-agreements','--disable-interactivity')
    Refresh-Path
}
function Find-FFmpeg {
    if ((Get-Command ffmpeg.exe -ErrorAction SilentlyContinue) -and (Get-Command ffprobe.exe -ErrorAction SilentlyContinue)) { return $true }
    $base = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
    foreach ($pkg in @(Get-ChildItem $base -Directory -Filter 'Gyan.FFmpeg_*' -ErrorAction SilentlyContinue)) {
        $bin = Get-ChildItem $pkg.FullName -File -Filter ffmpeg.exe -Recurse -ErrorAction SilentlyContinue | Where-Object { Test-Path -LiteralPath (Join-Path $_.DirectoryName 'ffprobe.exe') } | Select-Object -First 1
        if ($bin) {
            $env:Path = "$($bin.DirectoryName);$env:Path"
            $env:ACS_DETECTED_FFMPEG = $bin.FullName
            $env:ACS_DETECTED_FFPROBE = Join-Path $bin.DirectoryName 'ffprobe.exe'
            return $true
        }
    }
    return $false
}
function Find-Python {
    foreach ($candidate in @('py.exe','python.exe')) {
        $exe = Get-Command $candidate -ErrorAction SilentlyContinue
        if (-not $exe) { continue }
        $select = @()
        if ($candidate -eq 'py.exe') { $select += '-3.13' }
        $path = & $exe.Source @select -c 'import sys; print(sys.executable) if sys.version_info[:2] == (3,13) else sys.exit(1)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $path -and (Test-Path -LiteralPath $path -PathType Leaf)) { return $path }
    }
    $explicit = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
    if (Test-Path -LiteralPath $explicit -PathType Leaf) { return $explicit }
}
function Find-Node {
    $exe = Get-Command node.exe -ErrorAction SilentlyContinue
    if ($exe) {
        & $exe.Source -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>22||a===22&&b>=19?0:1)'
        if ($LASTEXITCODE -eq 0) { return $exe.Source }
    }
}

$venv = Join-Path $root 'tools\.venv'
$py = Join-Path $venv 'Scripts\python.exe'
if ($CheckOnly) {
    if (-not (Test-Path -LiteralPath $py -PathType Leaf)) {
        $py = Find-Python
        if (-not $py) { throw 'Python 3.13 is missing; rerun without -CheckOnly to install.' }
    }
    Invoke-Checked $py @('tools/acs.py','--json','doctor')
    return
}
New-Item -ItemType Directory -Force -Path (Join-Path $root '.local') | Out-Null
$lease = [System.IO.File]::Open((Join-Path $root '.local/install.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
try {
if ($UseSavedModules) {
    if (Test-Path -LiteralPath '.local/preferences.json') {
        $Modules = (Get-Content -Raw '.local/preferences.json' | ConvertFrom-Json).modules
    } elseif (Test-Path -LiteralPath '.local/config.json') {
        $installed = (Get-Content -Raw '.local/config.json' | ConvertFrom-Json).installed_modules
        if ($installed) { $Modules = $installed }
    }
}
if ($ChooseModules) {
    $choice = Read-Host 'Modules / Modulos: Enter = media,images; all = todos; or a comma-separated list (media,images,voice,hyperframes,transcription)'
    if ($choice) { $Modules = $choice.Split(',').Trim() }
}
$modulesWanted = @('media') + $Modules
if ($InstallPython) { $modulesWanted += 'images','voice' }
if ($InstallHyperFrames) { $modulesWanted += 'hyperframes' }
if ($modulesWanted -contains 'all') { $modulesWanted = @('media','images','voice','hyperframes','transcription') }
if ($modulesWanted -contains 'transcription') { $modulesWanted += 'hyperframes' }
$modulesWanted = @($modulesWanted | Sort-Object -Unique)
foreach ($module in $modulesWanted) {
    if ($module -notin @('media','images','voice','hyperframes','transcription')) { throw "Unknown module: $module" }
}

if (-not (Test-Path -LiteralPath $py -PathType Leaf)) {
    $basePython = Find-Python
    if (-not $basePython) { Install-System 'Python.Python.3.13'; $basePython = Find-Python }
    if (-not $basePython) { throw 'Python 3.13 could not be resolved. Reopen the terminal and retry.' }
    Invoke-Checked $basePython @('-m','venv',$venv)
} else { Write-Output 'Reusing project Python environment.' }
Invoke-Checked $py @('-c','import sys; assert sys.version_info[:2] == (3,13)')
if (-not (Find-FFmpeg)) {
    Install-System 'Gyan.FFmpeg'
    if (-not (Find-FFmpeg)) { throw 'WinGet did not expose FFmpeg/FFprobe. Reopen the terminal and retry.' }
}
Invoke-Checked $py @('tools/acs.py','benchmark','--require-cpu','--apply')

if ($modulesWanted -contains 'hyperframes') {
    $node = Find-Node
    if (-not $node) {
        if (Get-Command node.exe -ErrorAction SilentlyContinue) { throw 'Node.js on PATH is too old for HyperFrames. Select a Node >=22.19 on PATH, then retry.' }
        Install-System 'OpenJS.NodeJS.LTS'; $node = Find-Node
    }
    if (-not $node) { throw 'Node.js >=22.19 could not be resolved. Reopen the terminal and retry.' }
    $env:HYPERFRAMES_NO_TELEMETRY = '1'
    $env:HYPERFRAMES_NO_UPDATE_CHECK = '1'
    $env:HYPERFRAMES_SKIP_SKILLS = '1'
    $env:DO_NOT_TRACK = '1'
    $hf = & $py -c 'import os,sys; sys.path.insert(0,''tools''); from acs import config_for, root_path; from acs_media import runtime_path; r=root_path(None); p=config_for(r).get(''paths'',{}); f=runtime_path(r,p,''hyperframes_cli''); print(f or ''''); sys.exit(1 if not f and (p.get(''hyperframes_cli'') or os.getenv(''HYPERFRAMES_CLI_ENTRY'')) else 0)'
    if ($LASTEXITCODE -ne 0) { throw 'Could not resolve the existing HyperFrames runtime.' }
    $pin = (Get-Content -Raw -LiteralPath (Join-Path $root 'models\manifest.json') | ConvertFrom-Json).hyperframes.version
    if ($hf) {
        Write-Output 'Reusing the configured HyperFrames runtime; no npm or browser installation.'
        $env:ACS_DETECTED_HYPERFRAMES_CLI = $hf
    } else {
        $npm = Join-Path (Split-Path -Parent $node) 'npm.cmd'
        if (-not (Test-Path -LiteralPath $npm -PathType Leaf)) { throw 'npm.cmd missing alongside Node.js.' }
        if ($pin -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid HyperFrames version in manifest.' }
        $hfRoot = Join-Path $root '.runtime\hyperframes'
        New-Item -ItemType Directory -Force -Path $hfRoot | Out-Null
        Invoke-Checked $npm @('install','--prefix',$hfRoot,'--registry','https://registry.npmjs.org/','--no-audit','--no-fund','--save-exact',"hyperframes@$pin")
        $hf = Join-Path $hfRoot 'node_modules\hyperframes\bin\hyperframes.mjs'
        $env:HYPERFRAMES_CACHE_DIR = Join-Path $root '.runtime\hyperframes-cache'
        Invoke-Checked $node @($hf,'browser','ensure')
    }
    Invoke-Checked $node @($hf,'--version')
}
Invoke-Checked $py (@('-c','import sys; from scripts.setup_modules import main; main(sys.argv[1:])') + $modulesWanted)
Invoke-Checked $py @('tools/acs.py','--json','doctor')
Write-Output "Ready / Listo: $($modulesWanted -join ', '). Run Iniciar.cmd or Diagnosticar.cmd demo --output demo.mp4"
} finally { $lease.Dispose() }
