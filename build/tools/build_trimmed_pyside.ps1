#requires -Version 7.0
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Shiboken','PySide')][string]$Phase,
    [Parameter(Mandatory)][string]$SourceRoot,
    [Parameter(Mandatory)][string]$GeneratorRecord,
    [Parameter(Mandatory)][string]$PythonRoot,
    [Parameter(Mandatory)][string]$NumpySitePackages,
    [Parameter(Mandatory)][string]$WorkRoot,
    [Parameter(Mandatory)][string]$AuditRoot,
    [string]$SdkRecord='',
    [string]$WebEngineRecord='',
    [string]$ShibokenRecord='',
    [string]$WhitelistPath='',
    [ValidateRange(1,2)][int]$Jobs=1
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$repo=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$nativeRoot='E:\Umi-OCR-build\dependency-trim-20261114-r1'
function Plain([string]$path) {
    $full=[IO.Path]::GetFullPath($path)
    for ($node=$full; $node; $node=Split-Path -Parent $node) {
        if ((Test-Path -LiteralPath $node) -and ((Get-Item -Force -LiteralPath $node).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Refuse reparse point: $node" }
    }
    return $full
}
function Hash([string]$path) { (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() }
if (-not $WhitelistPath) { $WhitelistPath=Join-Path $repo 'build/qt-runtime-whitelist.json' }
foreach ($name in @('SourceRoot','GeneratorRecord','PythonRoot','NumpySitePackages','WorkRoot','AuditRoot','WhitelistPath')) { Set-Variable -Name $name -Value (Plain (Get-Variable -Name $name -ValueOnly)) }
if (-not $WorkRoot.StartsWith($nativeRoot+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Build must stay in the authorized native root' }
if (-not $AuditRoot.StartsWith((Join-Path $repo 'build/audit')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Audit must stay in the project audit root' }
foreach ($path in @($WorkRoot,$AuditRoot)) { if (Test-Path -LiteralPath $path) { throw "Refuse to overwrite an existing attempt: $path" } }
$commit=(& git -C $SourceRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $commit -ne '24627cd36e1593adf22eb1f2950e4248e7bcc1ec') { throw 'PySide 6.11.2 source pin mismatch' }
$dirty=@(& git -C $SourceRoot status --porcelain --untracked-files=no)
if ($LASTEXITCODE -ne 0 -or $dirty.Count) { throw 'PySide tracked source is modified' }
$gen=Get-Content -Raw -LiteralPath $GeneratorRecord | ConvertFrom-Json
if ($gen.status -ne 'GENERATOR_COMPILED_VERSION_VERIFIED' -or $gen.sourceCommit -ne $commit -or $gen.sourceChanged) { throw 'A matching compiled Shiboken generator is required' }
if ((Hash (Plain $gen.generator.path)) -ne $gen.generator.sha256) { throw 'Shiboken generator changed' }
$policy=Get-Content -Raw -LiteralPath $WhitelistPath | ConvertFrom-Json
$modules=@($policy.pythonExtensions | ForEach-Object { if ($_ -notmatch '^Qt([A-Za-z0-9]+)\.pyd$') { throw 'Invalid binding whitelist member' }; $Matches[1] })
if ($policy.qtVersion -ne '6.11.2' -or $modules.Count -ne 12) { throw 'Qt version or binding whitelist changed; re-review required' }
$qtRecordPath=''; $qtRecord=$null; $shiboken=$null
if ($Phase -eq 'Shiboken') {
    if (-not $SdkRecord -or $WebEngineRecord -or $ShibokenRecord) { throw 'Shiboken phase requires only SdkRecord' }
    $qtRecordPath=Plain $SdkRecord
    $qtRecord=Get-Content -Raw -LiteralPath $qtRecordPath | ConvertFrom-Json
    if ($qtRecord.status -ne 'SDK_COMPILED_NOT_RUNTIME_ACCEPTED' -or $qtRecord.qtVersion -ne '6.11.2') { throw 'Matching compiled Qt SDK required' }
} else {
    if (-not $WebEngineRecord -or -not $ShibokenRecord -or $SdkRecord) { throw 'PySide phase requires WebEngineRecord and ShibokenRecord' }
    $qtRecordPath=Plain $WebEngineRecord
    $qtRecord=Get-Content -Raw -LiteralPath $qtRecordPath | ConvertFrom-Json
    if ($qtRecord.status -notin @('COMPILED_FROM_INTERRUPTED_CACHE_NOT_APP_ACCEPTED','COMPILED_NOT_APP_ACCEPTED')) { throw 'WebEngine has no completed native build receipt' }
    $ShibokenRecord=Plain $ShibokenRecord
    $shiboken=Get-Content -Raw -LiteralPath $ShibokenRecord | ConvertFrom-Json
    if ($shiboken.status -ne 'BINDINGS_COMPILED_NOT_RUNTIME_ACCEPTED' -or $shiboken.component -ne 'Shiboken' -or $shiboken.sourceCommit -ne $commit -or $shiboken.derivedVersion -ne '6.11.2+umi.qttrim.1') { throw 'Matching derived Shiboken runtime required' }
    $sbkManifest=Get-Content -Raw -LiteralPath $shiboken.installedPayloadManifest | ConvertFrom-Json -AsHashtable
    if ((Hash (Plain $shiboken.installedPayloadManifest)) -ne $shiboken.installedPayloadManifestSha256) { throw 'Shiboken install manifest changed' }
    foreach ($entry in $sbkManifest.GetEnumerator()) { if ((Hash (Plain (Join-Path $shiboken.installRoot $entry.Key))) -ne $entry.Value.sha256) { throw "Shiboken installed input changed: $($entry.Key)" } }
}
$qt=Plain $qtRecord.installRoot
if ((Hash (Plain (Join-Path $qt 'bin/Qt6Core.dll'))) -ne $gen.qtCoreSha256) { throw 'Generator and binding QtCore differ' }
if ($Phase -eq 'PySide') {
    foreach ($relative in @('bin/Qt6WebEngineCore.dll','bin/Qt6WebEngineQuick.dll','bin/QtWebEngineProcess.exe')) {
        if (-not $qtRecord.outputs.$relative -or (Hash (Plain (Join-Path $qt $relative))) -ne $qtRecord.outputs.$relative.sha256) { throw "WebEngine output changed: $relative" }
    }
}
$python=Plain (Join-Path $PythonRoot 'python.exe')
$version=(& $python -I -B -S -c 'import sys;print(sys.version)' | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $version -ne $gen.pythonVersion) { throw 'Python SDK baseline changed' }
$compiler=Plain $gen.compiler
if ((Hash $compiler) -ne $gen.compilerSha256) { throw 'Compiler differs from generator/Qt SDK' }
$numpyMetadata=Plain (Join-Path $NumpySitePackages 'numpy-2.3.5.dist-info/METADATA')
$numpyRecord=Plain (Join-Path $NumpySitePackages 'numpy-2.3.5.dist-info/RECORD')
if ((Get-Content -Raw -LiteralPath $numpyMetadata) -notmatch '(?m)^Version: 2\.3\.5\r?$') { throw 'Keep existing NumPy 2.3.5 ABI/header baseline' }
$numpyRows=@(Import-Csv -LiteralPath $numpyRecord -Header path,digest,size | Where-Object { $_.path.StartsWith('numpy/_core/include/') })
if ($numpyRows.Count -lt 20 -or $numpyRows.Count -gt 2000) { throw 'Unexpected NumPy header input count' }
if ((Get-PSDrive E).Free -lt 40GB) { throw 'At least 40GiB free required' }
$build=Join-Path $WorkRoot 'cmake'; $install=Join-Path $WorkRoot 'install'; $temp=Join-Path $WorkRoot 'tmp'; $numpyInclude=Join-Path $WorkRoot 'inputs/numpy-include'
New-Item -ItemType Directory -Path $WorkRoot,$AuditRoot,$temp,$numpyInclude,(Join-Path $AuditRoot 'clang-config') | Out-Null
Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $AuditRoot 'build-script.ps1')
$adapter=Plain (Join-Path (Split-Path -Parent $GeneratorRecord) 'clang-config/ClangConfig.cmake')
if ((Hash $adapter) -ne $gen.adapterSha256) { throw 'Generator Clang adapter snapshot changed' }
Copy-Item -LiteralPath $adapter -Destination (Join-Path $AuditRoot 'clang-config/ClangConfig.cmake')
$record=[ordered]@{status='PRECHECK_RUNNING';component=$Phase;derivedVersion='6.11.2+umi.qttrim.1';qtVersion='6.11.2';startedUtc=[DateTime]::UtcNow.ToString('o');sourceRoot=$SourceRoot;sourceCommit=$commit;sourceChanged=$false;workRoot=$WorkRoot;installRoot=$install;qtSdkRoot=$qt;qtBuildRecord=$qtRecordPath;qtBuildRecordSha256=Hash $qtRecordPath;generatorRecord=$GeneratorRecord;generatorRecordSha256=Hash $GeneratorRecord;shibokenRecord=$ShibokenRecord;python=$python;pythonVersion=$version;compiler=$compiler;compilerSha256=Hash $compiler;whitelist=$WhitelistPath;whitelistSha256=Hash $WhitelistPath;modules=$modules;producerSha256=Hash $PSCommandPath;jobs=$Jobs;runtimeAcceptance='NOT_RUN';scope='Fresh binding build; existing same-version Qt and Shiboken generator are explicit inputs. Does not claim a clean Qt rebuild, package acceptance or public-release approval.'}
$old=@{}
foreach ($name in @('TEMP','TMP','PATH','PYTHONHOME','PYTHONPATH','PYTHONDONTWRITEBYTECODE','LLVM_INSTALL_DIR','VSLANG')) { $old[$name]=[Environment]::GetEnvironmentVariable($name) }
try {
    $headers=[ordered]@{}
    foreach ($row in $numpyRows) {
        $rel=$row.path.Substring('numpy/_core/include/'.Length)
        if ($rel -match '(^|/)\.\.(/|$)|\\|:' -or $row.digest -notmatch '^sha256=[A-Za-z0-9_-]+$') { throw 'Unsafe NumPy RECORD header member' }
        $source=Plain (Join-Path $NumpySitePackages $row.path)
        $encoded=$row.digest.Substring(7).Replace('-','+').Replace('_','/'); $encoded+='='*((4-$encoded.Length%4)%4)
        $expected=[Convert]::ToHexString([Convert]::FromBase64String($encoded)).ToLowerInvariant()
        if ((Hash $source) -ne $expected -or (Get-Item -LiteralPath $source).Length -ne [int64]$row.size -or [int64]$row.size -gt 4MB) { throw 'NumPy header no longer matches its RECORD' }
        $target=Join-Path $numpyInclude $rel
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
        [IO.File]::Copy($source,$target,$false)
        if ((Hash $target) -ne $expected) { throw 'NumPy header copy changed' }
        $headers[$rel]=@{source=$source;sha256=$expected;bytes=[int64]$row.size}
    }
    $headers | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $AuditRoot 'numpy-headers.json') -Encoding utf8NoBOM
    $record.numpyHeaders=@{version='2.3.5';sourceSite=$NumpySitePackages;isolatedInclude=$numpyInclude;files=$headers.Count;recordSha256=Hash $numpyRecord;metadataSha256=Hash $numpyMetadata;manifestSha256=Hash (Join-Path $AuditRoot 'numpy-headers.json')}
    $qtInputs=[ordered]@{}
    $items=@(Get-ChildItem -LiteralPath $qt -Recurse -Force)
    if (@($items | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count) { throw 'Qt SDK contains reparse points' }
    foreach ($file in @($items | Where-Object { -not $_.PSIsContainer })) { $qtInputs[[IO.Path]::GetRelativePath($qt,$file.FullName).Replace('\','/')]=@{sha256=Hash $file.FullName;bytes=$file.Length} }
    if ($qtInputs.Count -lt 1000 -or $qtInputs.Count -gt 100000) { throw 'Unexpected Qt SDK inventory count' }
    $qtInputs | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $AuditRoot 'qt-sdk-inputs.json') -Encoding utf8NoBOM
    $record.qtSdkInputManifest=Join-Path $AuditRoot 'qt-sdk-inputs.json'; $record.qtSdkInputManifestSha256=Hash $record.qtSdkInputManifest
    $vs='D:\Microsoft Visual Studio\2026'
    Import-Module (Join-Path $vs 'Common7/Tools/Microsoft.VisualStudio.DevShell.dll')
    Enter-VsDevShell -VsInstallPath $vs -Arch x64 -HostArch x64 -SkipAutomaticLocation
    if ((Get-Command cl.exe).Source -ne $compiler) { throw 'DevShell selected a different compiler' }
    $env:TEMP=$temp; $env:TMP=$temp; $env:PYTHONHOME=$PythonRoot; $env:PYTHONPATH=''; $env:PYTHONDONTWRITEBYTECODE='1'; $env:VSLANG='1033'; $env:LLVM_INSTALL_DIR=$gen.llvmRoot
    $env:PATH=(Join-Path $qt 'bin')+';'+(Join-Path $gen.llvmRoot 'bin')+';'+(Join-Path $gen.installRoot 'bin')+';'+$env:PATH
    if ($shiboken) { $env:PATH=(Join-Path $shiboken.installRoot 'bin')+';'+$env:PATH }
    $cmake=$gen.configureArgv[0]; $ninja=$gen.options.CMAKE_MAKE_PROGRAM
    if ((& $ninja --version).Trim() -ne '1.13.2' -or -not ((& $cmake --version | Out-String).StartsWith('cmake version 4.4.4'))) { throw 'CMake/Ninja baseline changed' }
    foreach ($kind in @('dll','lib','header')) { if ((Hash (Plain $gen.libclang.$kind.path)) -ne $gen.libclang.$kind.sha256) { throw 'libclang input changed' } }
    $prefix=@($qt,$gen.installRoot); if ($shiboken) { $prefix+=$shiboken.installRoot }
    $options=[ordered]@{
        CMAKE_BUILD_TYPE='Release'; CMAKE_INSTALL_PREFIX=$install; CMAKE_PREFIX_PATH=($prefix -join ';')
        CMAKE_MAKE_PROGRAM=$ninja; CMAKE_C_COMPILER=$compiler; CMAKE_CXX_COMPILER=$compiler; CMAKE_MSVC_RUNTIME_LIBRARY='MultiThreadedDLL'
        Python_ROOT_DIR=$PythonRoot; Python_EXECUTABLE=$python; USE_PYTHON_VERSION='3.13'; QFP_FIND_NEW_PYTHON_PACKAGE='ON'; QFP_PYTHON_SITE_PACKAGES=(Join-Path $install 'site-packages')
        FORCE_LIMITED_API='ON'; NUMPY_INCLUDE_DIR=$numpyInclude; BUILD_TESTS='OFF'; BUILD_DOCS='OFF'; STANDALONE='ON'; DISABLE_PYI='ON'
        PACKAGE_SETUP_PY_PACKAGE_VERSION='6.11.2+umi.qttrim.1'; Shiboken6Tools_DIR=(Join-Path $gen.installRoot 'lib/cmake/Shiboken6Tools')
        Clang_DIR=(Join-Path $AuditRoot 'clang-config'); UMI_LIBCLANG_ROOT=$gen.llvmRoot; UMI_LIBCLANG_VERSION='23.1.4'
        UMI_LIBCLANG_DLL_SHA256=$gen.libclang.dll.sha256; UMI_LIBCLANG_LIB_SHA256=$gen.libclang.lib.sha256; UMI_LIBCLANG_HEADER_SHA256=$gen.libclang.header.sha256
    }
    $sourcePart='sources/shiboken6'
    if ($Phase -eq 'PySide') { $sourcePart='sources/pyside6'; $options.MODULES=$modules -join ';'; $options.PYSIDE_QT_CONF_PREFIX='"."'; $options.Shiboken6_DIR=Join-Path $shiboken.installRoot 'lib/cmake/Shiboken6' }
    $argv=@('-S',(Join-Path $SourceRoot $sourcePart),'-B',$build,'-G','Ninja')
    foreach ($key in $options.Keys) { $argv+="-D${key}=$(([string]$options[$key]).Replace('\','/'))" }
    $record.configureArgv=@($cmake)+$argv; $record.options=$options; $record.status='CONFIGURING'
    $record | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $AuditRoot 'inputs.json') -Encoding utf8NoBOM
    & $cmake @argv 2>&1 | Tee-Object -FilePath (Join-Path $AuditRoot 'configure.log')
    if ($LASTEXITCODE -ne 0) { throw "$Phase configure failed" }
    Copy-Item -LiteralPath (Join-Path $build 'CMakeCache.txt') -Destination (Join-Path $AuditRoot 'CMakeCache.txt')
    & $cmake --build $build --parallel $Jobs 2>&1 | Tee-Object -FilePath (Join-Path $AuditRoot 'compile.log')
    if ($LASTEXITCODE -ne 0) { throw "$Phase compile failed" }
    & $cmake --install $build 2>&1 | Tee-Object -FilePath (Join-Path $AuditRoot 'install.log')
    if ($LASTEXITCODE -ne 0) { throw "$Phase install failed" }
    $package=if ($Phase -eq 'Shiboken') { 'shiboken6' } else { 'PySide6' }
    $pyds=@(Get-ChildItem -LiteralPath (Join-Path $install "site-packages/$package") -File -Filter '*.pyd' | Select-Object -ExpandProperty Name | Sort-Object)
    $expected=if ($Phase -eq 'Shiboken') { @('Shiboken.pyd') } else { @($policy.pythonExtensions | Sort-Object) }
    if (($pyds -join ';') -ne ($expected -join ';')) { throw "Installed binding set differs from requested set: $($pyds -join ',')" }
    $payload=[ordered]@{}
    foreach ($file in @(Get-ChildItem -LiteralPath $install -Recurse -File)) { $payload[[IO.Path]::GetRelativePath($install,$file.FullName).Replace('\','/')]=@{sha256=Hash $file.FullName;bytes=$file.Length} }
    $manifest=Join-Path $AuditRoot 'installed-payload.json'
    $payload | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $manifest -Encoding utf8NoBOM
    $record.installedPayloadManifest=$manifest; $record.installedPayloadManifestSha256=Hash $manifest; $record.pythonExtensions=$pyds; $record.installedFileCount=$payload.Count
    foreach ($entry in $qtInputs.GetEnumerator()) { if ((Hash (Join-Path $qt $entry.Key)) -ne $entry.Value.sha256) { throw 'Qt SDK input changed while bindings were built' } }
    if ((Hash $WhitelistPath) -ne $record.whitelistSha256) { throw 'Binding whitelist changed while building' }
    $dirty=@(& git -C $SourceRoot status --porcelain --untracked-files=no)
    if ($LASTEXITCODE -ne 0 -or $dirty.Count) { $record.sourceChanged=$true; throw 'PySide tracked source changed while building' }
    $record.status='BINDINGS_COMPILED_NOT_RUNTIME_ACCEPTED'
} catch { $record.status='FAILED'; $record.error=$_.Exception.Message; throw }
finally {
    $record.finishedUtc=[DateTime]::UtcNow.ToString('o')
    $record | ConvertTo-Json -Depth 14 | Set-Content -LiteralPath (Join-Path $AuditRoot 'result.json') -Encoding utf8NoBOM
    foreach ($name in $old.Keys) { [Environment]::SetEnvironmentVariable($name,$old[$name],'Process') }
}
