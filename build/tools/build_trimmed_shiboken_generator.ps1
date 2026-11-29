#requires -Version 7.0
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$SourceRoot,
    [Parameter(Mandatory)][string]$SdkRecord,
    [Parameter(Mandatory)][string]$SdkPayloadManifest,
    [Parameter(Mandatory)][string]$PythonRoot,
    [Parameter(Mandatory)][string]$LlvmRoot,
    [Parameter(Mandatory)][string]$WorkRoot,
    [Parameter(Mandatory)][string]$AuditRoot,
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
foreach ($name in @('SourceRoot','SdkRecord','SdkPayloadManifest','PythonRoot','LlvmRoot','WorkRoot','AuditRoot')) { Set-Variable -Name $name -Value (Plain (Get-Variable -Name $name -ValueOnly)) }
if (-not $WorkRoot.StartsWith($nativeRoot+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Build must stay in the authorized native root' }
if (-not $AuditRoot.StartsWith((Join-Path $repo 'build/audit')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Audit must stay in the project audit root' }
foreach ($path in @($WorkRoot,$AuditRoot)) { if (Test-Path -LiteralPath $path) { throw "Refuse to overwrite an existing attempt: $path" } }
$commit=(& git -C $SourceRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $commit -ne '24627cd36e1593adf22eb1f2950e4248e7bcc1ec') { throw 'PySide 6.11.2 source pin mismatch' }
$dirty=@(& git -C $SourceRoot status --porcelain --untracked-files=no)
if ($LASTEXITCODE -ne 0 -or $dirty.Count) { throw 'PySide tracked source is modified' }
$sdk=Get-Content -Raw -LiteralPath $SdkRecord | ConvertFrom-Json
if ($sdk.status -ne 'SDK_COMPILED_NOT_RUNTIME_ACCEPTED' -or $sdk.qtVersion -ne '6.11.2') { throw 'A compiled matching Qt SDK is required' }
$qt=Plain $sdk.installRoot
$python=Plain (Join-Path $PythonRoot 'python.exe')
$version=(& $python -I -B -S -c 'import sys;print(sys.version)' | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $version -ne $sdk.pythonVersion) { throw 'Python SDK baseline changed' }
$compiler=$sdk.compiler
if ((Hash $compiler) -ne $sdk.compilerSha256) { throw 'Compiler differs from Qt SDK' }
if ((Get-PSDrive E).Free -lt 40GB) { throw 'At least 40GiB free required' }
$llvmVersion=(& (Join-Path $LlvmRoot 'bin/clang.exe') --version | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $llvmVersion -notmatch '^clang version 23\.1\.4\s') { throw 'Keep the existing LLVM 23.1.4 baseline' }
$clang=@{}
foreach ($pair in @(@('dll','bin/libclang.dll'),@('lib','lib/libclang.lib'),@('header','include/clang-c/Index.h'))) {
    $path=Plain (Join-Path $LlvmRoot $pair[1]); $clang[$pair[0]]=@{path=$path;sha256=Hash $path;bytes=(Get-Item -LiteralPath $path).Length}
}
$adapter=Plain (Join-Path $PSScriptRoot 'cmake/pyside-libclang/ClangConfig.cmake')
$probe=Plain (Join-Path $PSScriptRoot 'probes/pyside_libclang.cpp')
$build=Join-Path $WorkRoot 'cmake'; $install=Join-Path $WorkRoot 'install'; $temp=Join-Path $WorkRoot 'tmp'
New-Item -ItemType Directory -Path $WorkRoot,$AuditRoot,$temp,(Join-Path $AuditRoot 'clang-config') | Out-Null
Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $AuditRoot 'build-script.ps1')
Copy-Item -LiteralPath $adapter -Destination (Join-Path $AuditRoot 'clang-config/ClangConfig.cmake')
Copy-Item -LiteralPath $probe -Destination (Join-Path $AuditRoot 'pyside_libclang.cpp')
$record=[ordered]@{status='PRECHECK_RUNNING';startedUtc=[DateTime]::UtcNow.ToString('o');sourceRoot=$SourceRoot;sourceCommit=$commit;sourceChanged=$false;workRoot=$WorkRoot;installRoot=$install;qtSdkRoot=$qt;qtSdkRecord=$SdkRecord;qtSdkRecordSha256=Hash $SdkRecord;qtSdkPayloadManifest=$SdkPayloadManifest;qtSdkPayloadManifestSha256=Hash $SdkPayloadManifest;python=$python;pythonVersion=$version;compiler=$compiler;compilerSha256=Hash $compiler;llvmRoot=$LlvmRoot;llvmVersion=$llvmVersion;libclang=$clang;adapterSha256=Hash $adapter;probeSha256=Hash $probe;producerSha256=Hash $PSCommandPath;jobs=$Jobs;scope='Build-only Shiboken C API extractor; uses unchanged QtCore SDK and existing LLVM/MSVC. No application or complete PySide acceptance implied.'}
$old=@{}
foreach ($name in @('TEMP','TMP','PATH','PYTHONHOME','PYTHONPATH','PYTHONDONTWRITEBYTECODE','LLVM_INSTALL_DIR','VSLANG')) { $old[$name]=[Environment]::GetEnvironmentVariable($name) }
try {
    $binding=Get-Content -Raw -LiteralPath $SdkPayloadManifest | ConvertFrom-Json -AsHashtable
    $selected=@($binding.Keys | Where-Object { $_ -match '^(include/QtCore/|lib/cmake/Qt6(Core|CoreTools|BuildInternals|Gui|)/|mkspecs/|bin/(Qt6Core\.dll|moc\.exe|rcc\.exe)|lib/Qt6Core\.lib)$' -or $_ -match '^(include/QtCore/|lib/cmake/Qt6(Core|CoreTools|BuildInternals)/|mkspecs/)' })
    if ($selected.Count -lt 100 -or $selected.Count -gt 10000) { throw 'Unexpected generator SDK input count' }
    foreach ($rel in $selected) { $path=Plain (Join-Path $qt $rel); if ((Hash $path) -ne $binding[$rel]) { throw "Generator SDK input changed: $rel" } }
    $record.sdkFilesRechecked=$selected.Count
    $record.qtCoreSha256=Hash (Join-Path $qt 'bin/Qt6Core.dll')
    $vs='D:\Microsoft Visual Studio\2026'
    Import-Module (Join-Path $vs 'Common7/Tools/Microsoft.VisualStudio.DevShell.dll')
    Enter-VsDevShell -VsInstallPath $vs -Arch x64 -HostArch x64 -SkipAutomaticLocation
    if ((Get-Command cl.exe).Source -ne $compiler) { throw 'DevShell selected a different compiler' }
    $env:TEMP=$temp; $env:TMP=$temp; $env:PYTHONHOME=$PythonRoot; $env:PYTHONPATH=''; $env:PYTHONDONTWRITEBYTECODE='1'; $env:VSLANG='1033'
    $env:LLVM_INSTALL_DIR=$LlvmRoot
    $env:PATH=(Join-Path $qt 'bin')+';'+(Join-Path $LlvmRoot 'bin')+';'+$env:PATH
    $cmake=$sdk.cmake; $ninja=$sdk.ninja
    if ((& $ninja --version).Trim() -ne '1.13.2' -or -not ((& $cmake --version | Out-String).StartsWith('cmake version 4.4.4'))) { throw 'CMake/Ninja baseline changed' }
    $probeExe=Join-Path $WorkRoot 'libclang-probe.exe'
    & $compiler /nologo /std:c++17 /EHsc /MD /O2 "/I$(Join-Path $LlvmRoot 'include')" (Join-Path $AuditRoot 'pyside_libclang.cpp') "/Fo$(Join-Path $WorkRoot 'libclang-probe.obj')" "/Fe$probeExe" $clang.lib.path 2>&1 | Tee-Object -FilePath (Join-Path $AuditRoot 'libclang-probe-compile.log')
    if ($LASTEXITCODE -ne 0) { throw 'libclang C API compile/link probe failed' }
    & $probeExe '23.1.4' 2>&1 | Tee-Object -FilePath (Join-Path $AuditRoot 'libclang-probe-run.log')
    if ($LASTEXITCODE -ne 0) { throw 'libclang C API runtime/parse probe failed' }
    $record.libclangProbe=@{status='PASS';executable=$probeExe;sha256=Hash $probeExe;standard='c++17';api='clang_parseTranslationUnit2';expectedVersion='23.1.4'}
    $options=[ordered]@{
        CMAKE_BUILD_TYPE='Release'; CMAKE_INSTALL_PREFIX=$install; CMAKE_PREFIX_PATH=$qt
        CMAKE_MAKE_PROGRAM=$ninja; CMAKE_C_COMPILER=$compiler; CMAKE_CXX_COMPILER=$compiler; CMAKE_MSVC_RUNTIME_LIBRARY='MultiThreadedDLL'
        Python_ROOT_DIR=$PythonRoot; Python_EXECUTABLE=$python; USE_PYTHON_VERSION='3.13'; QFP_FIND_NEW_PYTHON_PACKAGE='ON'; QFP_PYTHON_SITE_PACKAGES=(Join-Path $install 'site-packages')
        BUILD_TESTS='OFF'; BUILD_DOCS='OFF'; STANDALONE='OFF'; DISABLE_DOCSTRINGS='ON'
        Clang_DIR=(Join-Path $AuditRoot 'clang-config'); UMI_LIBCLANG_ROOT=$LlvmRoot; UMI_LIBCLANG_VERSION='23.1.4'
        UMI_LIBCLANG_DLL_SHA256=$clang.dll.sha256; UMI_LIBCLANG_LIB_SHA256=$clang.lib.sha256; UMI_LIBCLANG_HEADER_SHA256=$clang.header.sha256
    }
    $argv=@('-S',(Join-Path $SourceRoot 'sources/shiboken6_generator'),'-B',$build,'-G','Ninja')
    foreach ($key in $options.Keys) { $argv+="-D${key}=$(([string]$options[$key]).Replace('\','/'))" }
    $record.configureArgv=@($cmake)+$argv; $record.options=$options; $record.status='CONFIGURING'
    $record | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $AuditRoot 'inputs.json') -Encoding utf8NoBOM
    & $cmake @argv 2>&1 | Tee-Object -FilePath (Join-Path $AuditRoot 'configure.log')
    if ($LASTEXITCODE -ne 0) { throw 'Shiboken generator configure failed' }
    Copy-Item -LiteralPath (Join-Path $build 'CMakeCache.txt') -Destination (Join-Path $AuditRoot 'CMakeCache.txt')
    & $cmake --build $build --parallel $Jobs 2>&1 | Tee-Object -FilePath (Join-Path $AuditRoot 'compile.log')
    if ($LASTEXITCODE -ne 0) { throw 'Shiboken generator compile failed' }
    & $cmake --install $build 2>&1 | Tee-Object -FilePath (Join-Path $AuditRoot 'install.log')
    if ($LASTEXITCODE -ne 0) { throw 'Shiboken generator install failed' }
    $exe=Plain (Join-Path $install 'bin/shiboken6.exe')
    $toolVersion=(& $exe --version 2>&1 | Out-String).Trim()
    $toolVersion | Set-Content -LiteralPath (Join-Path $AuditRoot 'generator-version.log') -Encoding utf8NoBOM
    if ($LASTEXITCODE -ne 0 -or $toolVersion -notmatch 'shiboken v6\.11\.2') { throw 'Installed Shiboken version probe failed' }
    $record.generator=@{path=$exe;sha256=Hash $exe;bytes=(Get-Item -LiteralPath $exe).Length;version=$toolVersion}
    foreach ($value in $clang.Values) { if ((Hash $value.path) -ne $value.sha256) { throw 'libclang input changed while building' } }
    $dirty=@(& git -C $SourceRoot status --porcelain --untracked-files=no)
    if ($LASTEXITCODE -ne 0 -or $dirty.Count) { $record.sourceChanged=$true; throw 'PySide tracked source changed while building' }
    $record.status='GENERATOR_COMPILED_VERSION_VERIFIED'
} catch { $record.status='FAILED'; $record.error=$_.Exception.Message; throw }
finally {
    $record.finishedUtc=[DateTime]::UtcNow.ToString('o')
    $record | ConvertTo-Json -Depth 14 | Set-Content -LiteralPath (Join-Path $AuditRoot 'result.json') -Encoding utf8NoBOM
    foreach ($name in $old.Keys) { [Environment]::SetEnvironmentVariable($name,$old[$name],'Process') }
}
