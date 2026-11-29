@echo off
setlocal
rem 只转换 MuPDF 上游包装器发起的两个 Release x64 构建。
if not defined UMI_MUPDF_MSBUILD exit /b 2
if not defined UMI_MUPDF_MSVC exit /b 2
if not defined UMI_MUPDF_WINSDK exit /b 2
if not defined UMI_MUPDF_USER_PROPS exit /b 2
if /i not "%~1"=="platform/win32/mupdf.sln" exit /b 2
if /i not "%~2"=="/Build" exit /b 2
if /i not "%~3"=="ReleaseTofuCjkExt|x64" exit /b 2
if /i not "%~4"=="/Project" exit /b 2
if not "%~6"=="" exit /b 2
if /i "%~5"=="mupdfcpp" goto build
if /i not "%~5"=="libmuthreads" exit /b 2
:build
"%UMI_MUPDF_MSBUILD%" "%~1" /noAutoResponse /nologo /m:2 /nr:false /t:%~5 /p:Platform=x64 /p:Configuration=ReleaseTofuCJKExt /p:PlatformToolset=v145 /p:VCToolsVersion=%UMI_MUPDF_MSVC% /p:WindowsTargetPlatformVersion=%UMI_MUPDF_WINSDK% /p:PreferredToolArchitecture=x64 /p:UserRootDir="%UMI_MUPDF_USER_PROPS%" /p:ImportDirectoryBuildProps=false /p:ImportDirectoryBuildTargets=false /v:minimal
exit /b %errorlevel%
