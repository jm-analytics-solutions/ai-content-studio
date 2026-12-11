$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '.')).Path
$env:AI_CONTENT_STUDIO_ROOT = $root
$env:AV_FRAMEWORK_ROOT = $root

$pythonCandidates = @(
    (Join-Path $root 'tools\.venv\Scripts\python.exe'),
    (Join-Path $root 'tools\.venv\bin\python')
)
$python = $pythonCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if ($python) { $env:HYPERFRAMES_PYTHON = $python }

$whisperCandidates = @(
    (Join-Path $root 'bin\whisper\Release\whisper-cli.exe'),
    (Join-Path $root 'bin\whisper\whisper-cli')
)
$whisper = $whisperCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if ($whisper) { $env:HYPERFRAMES_WHISPER_PATH = $whisper }
if (-not $env:HYPERFRAMES_CACHE_DIR) { $env:HYPERFRAMES_CACHE_DIR = Join-Path $HOME '.cache\hyperframes' }

$hyperframesCandidates = @(
    (Join-Path $root 'node_modules\hyperframes\bin\hyperframes.mjs'),
    (Join-Path $root '.runtime\hyperframes\node_modules\hyperframes\bin\hyperframes.mjs')
)
$hyperframes = $hyperframesCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if ($hyperframes) { $env:HYPERFRAMES_CLI_ENTRY = $hyperframes }

Write-Output "AI Content Studio environment active: $root"
Write-Output 'Optional media tools are resolved locally or from PATH; existing provider credentials and user settings were not changed.'
