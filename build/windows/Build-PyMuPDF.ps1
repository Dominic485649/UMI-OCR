# 用已锁的 Python SDK、PyMuPDF sdist 和 MuPDF checkout 构建本体的派生 wheel。
# 下载及封存是独立前置阶段；此入口不安装到系统、不联网取代构建输入。
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $WorkRoot,
    [Parameter(Mandatory)][string] $AuditRoot,
    [Parameter(Mandatory)][string] $CapacityCertificate,
    [Parameter(Mandatory)][string] $VisualStudioRoot,
    [Parameter(Mandatory)][ValidatePattern('^14\.5\d\.\d+$')][string] $MSVCVersion,
    [Parameter(Mandatory)][ValidatePattern('^10\.0\.\d+\.0$')][string] $WindowsSDKVersion
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$python = Join-Path $WorkRoot 'sdk\python.exe'
$driver = Join-Path $PSScriptRoot '..\tools\pymupdf_windows_build.py'
& $python -I -B -X utf8 -u $driver --work $WorkRoot --audit $AuditRoot --capacity $CapacityCertificate --vs-root $VisualStudioRoot --msvc $MSVCVersion --windows-sdk $WindowsSDKVersion
if ($LASTEXITCODE -ne 0) { throw "PyMuPDF 本地构建失败（$LASTEXITCODE）；原始日志保留在本轮审计目录。" }
