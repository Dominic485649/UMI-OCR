[CmdletBinding()]
param(
    [string]$StagingRoot = "",
    [switch]$LocalCandidate,
    [string]$WinMLHostSeed = '',
    [string]$WinMLHostSeedSha256 = '',
    [string]$WinMLHostSeedReceipt = '',
    [string]$WinMLHostPython = '',
    [string]$WinMLHostEvidence = '',
    [long]$WinMLAllocatedBytes = 0
)
$ErrorActionPreference = "Stop"
$winmlRepo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$hostVersion = (Get-Content -Raw -LiteralPath (Join-Path $winmlRepo 'UmiOCR-data/about.json') | ConvertFrom-Json).version
if ("$($hostVersion.major).$($hostVersion.minor).$($hostVersion.patch)" -ne '3.2.0') { throw '此构建入口仅支持 3.2.0。' }
if (-not $LocalCandidate -or -not $StagingRoot -or -not $WinMLHostSeed -or -not $WinMLHostSeedSha256 -or -not $WinMLHostPython -or -not $WinMLHostEvidence) {
    throw '3.2.0 仅按显式锁定的 WinML 路线构建本体本地候选；请指定种子、摘要、本体 Python 和全新目录。'
}
$seedReceiptArgs = @()
if ($WinMLHostSeedReceipt) { $seedReceiptArgs = @('--seed-receipt', $WinMLHostSeedReceipt) }
& $WinMLHostPython -I -B -S -X utf8 (Join-Path $winmlRepo 'build/tools/build_winml_host.py') `
    --seed $WinMLHostSeed --sha256 $WinMLHostSeedSha256 --destination $StagingRoot `
    --evidence $WinMLHostEvidence --allocated $WinMLAllocatedBytes @seedReceiptArgs
if ($LASTEXITCODE -ne 0) { throw '3.2.0 纯本体候选构建失败。' }
