# 构建 3.2.1

在 PowerShell 7 下使用 Python 3.15 x64、7-Zip、pefile。以 build/staging/321 为工作目录准备官方嵌入包 python.zip，按两个 portable-windows.lock 使用 pip install --require-hashes --no-deps --target 分别安装至 wheels 和 vldeps。pyclipper 1.4.0 的 cp315 本地 wheel 放在工作目录。使用 PyStand 的 Release 启动器（launcher/Release/Umi-OCR.exe），保留 inputs 中已锁定的 HDR 和插件原生资源与模型。构建需要空的 host 子目录，勿在用户安装目录构建。

从本体仓库根目录运行

    ./build/windows/Build-Spline.ps1
    python build/tools/build_portable.py
    python ../Umi-OCR-Plugin/tools/build_portable.py ppocr build/staging/321
    python ../Umi-OCR-Plugin/tools/build_portable.py paddlevl build/staging/321
    python build/tools/release_component.py host ppocr paddlevl

本地交付件集中在本体仓库的 `release/v<组件版本>/`。本体在根层，两个插件分别在 `ppocr/` 和 `paddlevl/`。例如，三者均为 3.2.1 时可运行以下命令校验。

    python build/tools/check_portable.py release/v3.2.1 release/v3.2.1/ppocr release/v3.2.1/paddlevl

获准发布到 GitHub 时，按各组件的校验清单分别选取文件。本体使用本体仓库的 `v<版本>`，插件使用插件仓库的 `ppocr-v<版本>` 和 `paddlevl-v<版本>`。不要递归上传本地版本目录。

PP-OCR 后续安装和更新共用带模型的完整包。单独保留许可包、清单和发布说明，不再分发精简更新包或单项模型包。

PaddleOCR-VL 程序包内含方向与去扭曲模型，配套的 `_gpu.tar.xz` 包含整个 `resources/llama.cpp/`。两包使用同一个插件发布标签。本体须声明支持 `split_gpu=1`。运行库附件的大小、摘要和文件名同时写入发行清单与本机组件清单。即使插件版本变化，只要运行库文件和新清单一致，就直接复用。

可只构建指定组件。版本取自 about.json 或相应 umi-plugin.json。升级共享 ABI 或库主版本时同步修改兼容声明。版本对应的发行目录下，release.json 与文件名必须保持原样。授权发布前应重新跑迁移、健康检查及设备回归。

---

## 以下为 3.2.0 历史记录

# Windows ML 3.2.0 构建与本地交付

本体、PP-OCRv6 Windows ML、PaddleVL 适配器和运行包本次同为 **3.2.0**；Host API 仍为 2.10。纯本体不含推理插件。本地归档不是公开 Release。

## 运行边界

- 私有原生 worker 使用 Microsoft Windows ML `2.5.96`、ONNX Runtime `1.28.3` 和 DirectML，宿主 ABI 是 CPython 3.13 x64。选择 CPU 或物理 DirectX 12 GPU；GPU 不可用或关键算子未分配到 GPU 时明确失败，不下载新执行提供程序或自动切换到 CPU。
- PP-OCR 的检测、识别、页面与行方向、UVDoc 不依赖 PaddlePaddle、CUDA 或另装 ORT。UVDoc 增加原有采样网格作为输出，不改算子和权重；坐标转换以网格为准。用锁定的 `pyclipper` 配合宿主的图像依赖。
- PaddleVL 的官方 PP-DocLayoutV3 ONNX 执行版面；固定 PaddleX Python 负责裁切、顺序和文档重组，区域识别和 Spotting 仍用本地 llama.cpp 与 GGUF/mmproj。运行包保留 llama.cpp 所需的 CUDA runtime、cuBLAS 和驱动前提，不再需要 Paddle 专用 CUDA 12.x 或 cuDNN。DirectML 设备序号不是 CUDA 序号。
- PaddleVL 安装包内的适配器与运行依赖须同版，并按运行清单摘要绑定。完整文档的版面根包含 `document_layout/inference.onnx`。旧 Paddle 版面目录不自动转换。Spotting 不加载版面模型。模型由用户导入或确认下载，HTTP 的启用、监听、鉴权与文档 UI 开关不随安装改变。

## 构建、封存及重装

每阶段使用最近的 NTFS 双仓实际分配空间，加上盘点后新增写入上界。双仓始终低于 300 GiB，D 盘至少保留 10 GiB。使用全新的项目暂存和审计目录，不从解包目录运行未验证的解释器或脚本。

1. 本体通过 [Build-Release.ps1](../build/windows/Build-Release.ps1) 的 `-LocalCandidate`、`-StagingRoot`、`-WinMLHostSeed`、`-WinMLHostSeedSha256`、`-WinMLHostPython`、`-WinMLHostEvidence`、`-WinMLAllocatedBytes` 构建。种子可以是已验纯本体归档，或已重装的依赖目录加 `-WinMLHostSeedReceipt`。后者的 `-WinMLHostSeedSha256` 指独立收据的摘要，依赖逐文件比对原归档清单。启动器、本体源码及 `app.zip` 从当前源码重建，不沿用旧程序。
2. 按[运行时锁](../build/winml-runtime-windows-x64.lock.json)、[模型锁](../build/winml-models-windows-x64.lock.json)和[工具 wheel 锁](../build/requirements-winml-tooling-windows.lock)准备输入。以 [prepare_winml_sdk.py](../build/tools/prepare_winml_sdk.py) 验证 NuGet，用 [WindowsMLWorker](../build/windows/WindowsMLWorker/CMakeLists.txt) 和 `WINML_SDK` 构建原生 worker，或仅复用已核对的相同字节。用 [Build-WinMLPlugin.ps1](../build/windows/Build-WinMLPlugin.ps1) 封存 PP-OCR。模型工具只有显式授权才下载或为 UVDoc 暴露原网格。
3. PaddleVL 仓运行 `Build-Plugin.ps1 -LocalCandidate`，传入新 `-StagingRoot`、`-Python`、`-WinMLNativeCandidate`、`-WinMLRuntimeArchive`、`-RepositoryAllocatedBytes`。同版 Runtime 按独立锁复用原字节；不从旧 Paddle 闭包或旧固定安装构建。
4. 以 [Audit-Package.ps1](../build/windows/Audit-Package.ps1) 的 `-LocalCandidate` 分别审计 `winml-host`（另需 `-HostBuildReceipt`）、`winml`、`winml-vl`。用隔离的 CPython 3.13 调用 [package_winml_archives.py](../build/tools/package_winml_archives.py)，提供 `--base`、`--base-receipt`、`--ppocr`、`--vl`、`--output`、`--allocated`。该步骤生成四份用于封存和重装验收的归档。发行目录提供一份 PaddleVL `.tar.xz`，包含已验证的适配器与运行依赖。安装归档见[主 README](../README.md#下载发行版)。
5. 通过 [Assemble-Candidate.ps1](../build/windows/Assemble-Candidate.ps1) 的 `-WinMLArchiveSet`、`-Destination`、`-PythonExe`、`-RepositoryAllocatedBytes` 从四包重装。它验证版本、归属和字节摘要，生成独立的固定更新输入 `winml-assembly.json`；测试设置和审计内容不属于 `payload`。从指定目录复验四份原始归档时，使用 `-WinMLArchiveRoot`。
6. 用重装本体的 `runtime/python.exe -I -B -S -X utf8` 运行 [probe_winml_installed.py](../build/tools/probe_winml_installed.py)：先 `--mode host`，再 CPU 和本机各 DirectML 适配器。PaddleVL 的 `tools/probe_winml_document.py` 验证 Spotting、完整文档、CPU/DirectML 版面和取消／部分结果。在新重装目录另验实际启动、批量和本机接口。只有通过本机验收并检查无占用，才在固定目录内按文件事务替换程序，保留用户状态。

Windows 10 1903、Turing、RTX 50 是兼容目标或支持预期，不由本机验收代替实际测试。截图、HDR、混屏仍不在验收内。PyMuPDF 官方成品不做专项复核；复用 llama.cpp 只验应用衔接。

## 公开门禁

Windows ML 原许可的 DLL 分发范围（含 `DirectML.dll`）、PaddleVL 配套包的分发形式、AGPL 对应源码、模型原件与 UVDoc 派生件的分发权利，均须走相应门禁。模型本地使用不等于允许上传；用户须另行审查当次实际程序与文案。当前仅允许本地交付。
