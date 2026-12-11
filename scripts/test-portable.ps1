[CmdletBinding()]
param([string]$Destination = (Join-Path $env:TEMP ('ai-content-studio-portable-' + [guid]::NewGuid().ToString('N'))))
$ErrorActionPreference = 'Stop'
$source = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$target = [System.IO.Path]::GetFullPath($Destination)
if (Test-Path -LiteralPath $target) { throw "Destination already exists; refusing to overwrite it: $target" }
New-Item -ItemType Directory -Force -Path $target | Out-Null
foreach ($relative in @('config.json', 'profiles', 'tools\acs.py', 'tools\acs_media.py', 'tools\acs_preferences.py', 'tools\av.py', 'scripts\install.ps1', 'requirements.txt')) {
    $from = Join-Path $source $relative
    $to = Join-Path $target $relative
    if (Test-Path -LiteralPath $from -PathType Container) {
        New-Item -ItemType Directory -Force -Path $to | Out-Null
        Copy-Item -Path (Join-Path $from '*') -Destination $to -Recurse
    } else {
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $to) | Out-Null
        Copy-Item -LiteralPath $from -Destination $to
    }
}
$python = (Get-Command python -ErrorAction Stop).Source
$names = @('AI_CONTENT_STUDIO_ROOT', 'AV_FRAMEWORK_ROOT', 'HYPERFRAMES_PYTHON', 'HYPERFRAMES_WHISPER_PATH', 'HYPERFRAMES_CACHE_DIR', 'HYPERFRAMES_CLI_ENTRY', 'FFMPEG', 'FFPROBE')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process'); Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
try {
    & $python (Join-Path $target 'tools\acs.py') --root $target --json doctor
    if ($LASTEXITCODE -ne 0) { throw 'Portable CLI diagnostic failed.' }
    & $python (Join-Path $target 'tools\acs.py') --root $target profile show
    if ($LASTEXITCODE -ne 0) { throw 'Portable profile read failed.' }
    & $python (Join-Path $target 'tools\av.py') --help | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Existing audiovisual CLI did not start in the portable copy.' }
    $pwsh = Get-Command pwsh -ErrorAction SilentlyContinue
    if ($pwsh) {
        & $pwsh.Source -NoProfile -File (Join-Path $target 'scripts\install.ps1') -CheckOnly
        if ($LASTEXITCODE -ne 0) { throw 'Portable installer check-only run failed.' }
    }
    Write-Output "Portable smoke test passed in a distinct directory: $target"
    Write-Output 'No dependencies were installed; the temporary copy excludes private brands, campaigns, credentials, model binaries and machine-specific runtime overrides.'
} finally {
    foreach ($name in $names) {
        if ($null -eq $previous[$name]) { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
        else { Set-Item -Path "Env:$name" -Value $previous[$name] }
    }
}
