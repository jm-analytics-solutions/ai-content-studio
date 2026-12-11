[CmdletBinding()]
param([ValidatePattern('^v\d+\.\d+\.\d+(-[a-z][a-z0-9.-]*)?$')][string]$Ref, [switch]$Apply)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not (Get-Command git.exe -ErrorAction SilentlyContinue) -or -not (Test-Path -LiteralPath '.git')) {
    if ($Apply) { throw 'Not a Git checkout. Extract a trusted release to a new folder instead.' }
    Write-Output 'ZIP installation: unpack a trusted newer release in a new directory, then run Instalar.cmd. Keep or migrate private data separately.'
    return
}
function Git-Checked([string[]]$Arguments) {
    $result = & git.exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Git operation failed: $($Arguments[0])" }
    return $result
}
$version = (Get-Content -Raw 'config.json' | ConvertFrom-Json).version
Write-Output "Installed version: $version"
$tags = Git-Checked @('tag','--list','v*','--sort=-version:refname')
if (-not $Apply) {
    if ($tags) { Write-Output 'Local release tags:'; Write-Output $tags }
    Write-Output 'No network by default. After obtaining and reviewing a trusted tag, run Actualizar.cmd -Ref vX.Y.Z -Apply.'
    return
}
if (-not $Ref) { throw 'Choose an explicit trusted release tag with -Ref.' }
if (Git-Checked @('status','--porcelain','--untracked-files=normal')) { throw 'Tracked or untracked changes exist. Review the working tree before updating.' }
$null = Git-Checked @('rev-parse','--verify',"refs/tags/${Ref}^{commit}")
Git-Checked @('merge-base','--is-ancestor','HEAD',"refs/tags/$Ref") | Out-Null
Git-Checked @('merge','--ff-only',"refs/tags/$Ref")
& (Join-Path $PSScriptRoot 'install.ps1') -UseSavedModules
