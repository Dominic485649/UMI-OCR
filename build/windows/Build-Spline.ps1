# Run from the repository in the x64 VS developer PowerShell.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$s = Resolve-Path build/staging/321
$z = "$s/zimg-release-3.0.6"
if (!(Test-Path "$s/zimg.zip")) {
    Invoke-WebRequest https://codeload.github.com/sekrit-twc/zimg/zip/refs/tags/release-3.0.6 -OutFile "$s/zimg.zip"
}
if ((Get-FileHash "$s/zimg.zip").Hash -ne '1AE4D5F3BA154D982270F672772DB00443655DCD8F8CECD6106403EC20C194AA') {
    throw 'zimg source checksum mismatch'
}
Expand-Archive "$s/zimg.zip" -DestinationPath $s -Force
$old = $env:_CL_
try {
    $env:_CL_ = '/Z7 /MP6'
    msbuild "$z/_msvc/zimg/zimg.vcxproj" /p:Platform=x64 /p:Configuration=Release /p:PlatformToolset=v145 "/p:IntDir=$s\zobj\\" "/p:OutDir=$s\zlib\\" /v:m
} finally { $env:_CL_ = $old }
cl /nologo /LD /O2 /MD /EHsc /std:c++17 /I "$z/src/zimg/api" build/windows/spline36.cpp "$s/zlib/z.lib" "/Fo$s/zlib/bridge.obj" "/Fe$s/zlib/UmiSpline.dll" /link /LTCG
