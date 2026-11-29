[CmdletBinding()]
param(
    [string]$Destination = "",
    [string]$PythonExe = "",
    [string]$WinMLArchiveSet = '',
    [string]$WinMLArchiveRoot = '',
    [long]$RepositoryAllocatedBytes = 0
)
$ErrorActionPreference = "Stop"
$RepoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot "../.."))
if (-not $Destination -or -not $PythonExe -or -not $WinMLArchiveSet) {
    throw '3.2.0 重装只接受封存的归档集合、新目标和明确的宿主 Python。'
}
$archiveRootArgs = @()
if ($WinMLArchiveRoot) { $archiveRootArgs = @('--archive-root', $WinMLArchiveRoot) }
& $PythonExe -I -B -S -X utf8 (Join-Path $RepoRoot 'build/tools/assemble_winml_archives.py') `
    --archive-set $WinMLArchiveSet --destination $Destination --allocated $RepositoryAllocatedBytes @archiveRootArgs
if ($LASTEXITCODE -ne 0) { throw 'Windows ML 归档组合重装未通过。' }
