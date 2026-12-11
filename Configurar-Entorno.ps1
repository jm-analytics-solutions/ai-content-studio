[CmdletBinding()]
param([switch]$PersistUser)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '.')).Path
$desired = @{
    AI_CONTENT_STUDIO_ROOT = $root
    AV_FRAMEWORK_ROOT = $root
    HYPERFRAMES_CACHE_DIR = (Join-Path $HOME '.cache\hyperframes')
}
$python = @((Join-Path $root 'tools\.venv\Scripts\python.exe'), (Join-Path $root 'tools\.venv\bin\python')) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if ($python) { $desired.HYPERFRAMES_PYTHON = $python }
$whisper = @((Join-Path $root 'bin\whisper\Release\whisper-cli.exe'), (Join-Path $root 'bin\whisper\whisper-cli')) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if ($whisper) { $desired.HYPERFRAMES_WHISPER_PATH = $whisper }
$hyperframes = @((Join-Path $root 'node_modules\hyperframes\bin\hyperframes.mjs'), (Join-Path $root '.runtime\hyperframes\node_modules\hyperframes\bin\hyperframes.mjs')) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if ($hyperframes) { $desired.HYPERFRAMES_CLI_ENTRY = $hyperframes }

foreach ($name in $desired.Keys) {
    if ($PersistUser) {
        $old = [Environment]::GetEnvironmentVariable($name, 'User')
        if ($old -and $old -ne $desired[$name]) {
            throw "La variable de usuario $name ya tiene otro valor; se conserva. Revisa antes de cambiarla."
        }
        [Environment]::SetEnvironmentVariable($name, $desired[$name], 'User')
    }
    Set-Item -Path "Env:$name" -Value $desired[$name]
}
if ($PersistUser) { Write-Output 'Portable variables saved at user level (no credentials).' }
else { Write-Output 'Only the current process was configured; use -PersistUser to request explicit persistence.' }
$desired.Keys | Sort-Object | ForEach-Object { Write-Output "  $_ = $($desired[$_])" }
