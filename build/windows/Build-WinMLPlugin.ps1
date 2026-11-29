[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$StagingRoot,
    [Parameter(Mandatory)][string]$PythonExe,
    [Parameter(Mandatory)][string]$NativeBuildRoot,
    [Parameter(Mandatory)][string]$WindowsMLNuGet,
    [Parameter(Mandatory)][string]$PyclipperWheel,
    [Parameter(Mandatory)][string]$VerifiedModelRoot,
    [Parameter(Mandatory)][long]$RepositoryAllocatedBytes,
    [Parameter(Mandatory)][switch]$LocalCandidate
)
$ErrorActionPreference = 'Stop'
if (-not $LocalCandidate) { throw 'Windows ML 目前仅允许本地候选。' }
if ($RepositoryAllocatedBytes -le 0 -or $RepositoryAllocatedBytes + 256MB -ge 300GB -or
    [IO.DriveInfo]::new('D').AvailableFreeSpace - 256MB -lt 10GB) {
    throw 'Windows ML 候选不满足双仓或 D 盘容量保留线。'
}
$tool = Join-Path $PSScriptRoot '../tools/winml_candidate.py'
& $PythonExe -I -B -S -X utf8 $tool --output $StagingRoot --native $NativeBuildRoot --sdk $WindowsMLNuGet `
    --wheel $PyclipperWheel --models $VerifiedModelRoot
if ($LASTEXITCODE -ne 0) { throw 'Windows ML 本地候选封存失败。' }
