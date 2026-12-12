# Windows x64 构建与校验

[手册目录](README.md)　/　开发　·　[插件 API](PLUGIN_API.md)　·　[对应源码](../SOURCE-CODE.md)

日常使用请看[安装与更新](INSTALL.md)。以下是开发者在具备锁定输入后复现构建的入口。仓库不包含完整运行包、用户模型和所有原生构建输入。

## 版本与源码

| 组件 | 对应源码 | 运行包 |
| --- | --- | --- |
| Umi-OCR 3.2.3 | [v3.2.3](https://github.com/Dominic485649/UMI-OCR/tree/v3.2.3) | Windows x64 便携本体，提供 Host API 2.11 |
| PP-OCR 3.2.1 | [ppocr-v3.2.1](https://github.com/Dominic485649/UMI-OCR_plugins/tree/ppocr-v3.2.1) | 含全部内置模型的完整包，安装与更新共用 |
| PaddleOCR-VL 3.2.4 | [paddlevl-v3.2.4](https://github.com/Dominic485649/UMI-OCR_plugins/tree/paddlevl-v3.2.4) | 插件程序包及同一标签的 `_gpu.tar.xz` |

复现时分别检出对应标签，包括插件间共用的源文件。`main` 还包含后续改动。下方假设两个仓库同级，插件目录名为 `Umi-OCR-Plugin`。使用单独的暂存目录，保留日常安装和用户数据。

## 准备输入

- 在 PowerShell 7 使用 CPython 3.15 x64、7-Zip 和 pefile。`build/staging/321` 是脚本约定的工作路径，版本号来自 `about.json` 和各插件的 `umi-plugin.json`。
- 准备嵌入版 `python.zip`、`launcher/Release/Umi-OCR.exe`、本地 pyclipper 1.4.0 cp315 wheel 和 zimg 输入。根据[本体锁文件](../build/portable-windows.lock)与[插件锁文件](https://github.com/Dominic485649/UMI-OCR_plugins/blob/paddlevl-v3.2.4/portable-windows.lock)，通过 `pip install --require-hashes --no-deps --target` 分别安装至 `wheels`、`vldeps`。
- 将 HDR 原生组件、插件运行库、模型与锁文件按构建脚本放入 `inputs/`。VL 还需要 `inputs/postprocess.tar.gz` 等输入，见[插件源码说明](https://github.com/Dominic485649/UMI-OCR_plugins/blob/paddlevl-v3.2.4/SOURCE-CODE.md)与 [llama.cpp 输入说明](https://github.com/Dominic485649/UMI-OCR_plugins/blob/paddlevl-v3.2.4/EXTERNAL_LLAMA_INPUT.md)。

## 构建一个组件

先从本体仓库根目录创建干净的本体暂存树。首次构建时 `build/staging/321/host` 应为空。

```powershell
./build/windows/Build-Spline.ps1
python build/tools/build_portable.py
python build/tools/release_component.py host
```

每款插件分别使用对应标签的源码和配套输入，在独立准备的本体暂存树上执行相应两行。只构建需要的组件。

```powershell
# PP-OCR
python ../Umi-OCR-Plugin/tools/build_portable.py ppocr build/staging/321
python build/tools/release_component.py ppocr

# PaddleOCR-VL
python ../Umi-OCR-Plugin/tools/build_portable.py paddlevl build/staging/321
python build/tools/release_component.py paddlevl
```

## 校验与交付

交付目录为本体仓库的 `release/v<组件版本>/`，插件分别在各自版本的 `ppocr/` 和 `paddlevl/` 下。程序包、`licenses.tar`、`release.json`、`SHA256SUMS.txt` 和发布说明放在一起。已准备对应三套产物时可运行以下校验。

```powershell
python build/tools/check_portable.py release/v3.2.3 release/v3.2.1/ppocr release/v3.2.4/paddlevl
```

- PP-OCR 的 `install` 和 `update` 指向同一个完整包，`models` 为空。内置模型仍在 `files` 中逐项记录。
- VL 程序包包含方向、去扭曲与跨页处理模型。`_gpu.tar.xz` 包含完整的 `resources/llama.cpp/`。支持 `split_gpu=1` 的本体按 `gpu` 和文件摘要复用通过校验的运行库。用户另行获取 [VL 1.8 和 V4 权重](MODEL_DOWNLOADS_VL18.md)。
- 在隔离目录验证安装、更新、回滚、迁移、自检和目标设备。记录未执行的平台和场景，保留设置、用户模型及其他非受管文件。
- 发布时按各自标签和校验清单选取文件，单独附上校验清单本身。不要将本机安装目录、私有构建材料或整个交付目录加入仓库。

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

1. 本体通过 [Build-Release.ps1](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/windows/Build-Release.ps1) 的 `-LocalCandidate`、`-StagingRoot`、`-WinMLHostSeed`、`-WinMLHostSeedSha256`、`-WinMLHostPython`、`-WinMLHostEvidence`、`-WinMLAllocatedBytes` 构建。种子可以是已验纯本体归档，或已重装的依赖目录加 `-WinMLHostSeedReceipt`。后者的 `-WinMLHostSeedSha256` 指独立收据的摘要，依赖逐文件比对原归档清单。启动器、本体源码及 `app.zip` 从当前源码重建，不沿用旧程序。
2. 按[运行时锁](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/winml-runtime-windows-x64.lock.json)、[模型锁](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/winml-models-windows-x64.lock.json)和[工具 wheel 锁](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/requirements-winml-tooling-windows.lock)准备输入。以 [prepare_winml_sdk.py](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/tools/prepare_winml_sdk.py) 验证 NuGet，用 [WindowsMLWorker](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/windows/WindowsMLWorker/CMakeLists.txt) 和 `WINML_SDK` 构建原生 worker，或仅复用已核对的相同字节。用 [Build-WinMLPlugin.ps1](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/windows/Build-WinMLPlugin.ps1) 封存 PP-OCR。模型工具只有显式授权才下载或为 UVDoc 暴露原网格。
3. PaddleVL 仓运行 `Build-Plugin.ps1 -LocalCandidate`，传入新 `-StagingRoot`、`-Python`、`-WinMLNativeCandidate`、`-WinMLRuntimeArchive`、`-RepositoryAllocatedBytes`。同版 Runtime 按独立锁复用原字节；不从旧 Paddle 闭包或旧固定安装构建。
4. 以 [Audit-Package.ps1](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/windows/Audit-Package.ps1) 的 `-LocalCandidate` 分别审计 `winml-host`（另需 `-HostBuildReceipt`）、`winml`、`winml-vl`。用隔离的 CPython 3.13 调用 [package_winml_archives.py](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/tools/package_winml_archives.py)，提供 `--base`、`--base-receipt`、`--ppocr`、`--vl`、`--output`、`--allocated`。该步骤生成四份用于封存和重装验收的归档。发行目录提供一份 PaddleVL `.tar.xz`，包含已验证的适配器与运行依赖。安装归档见[主 README](../README.md#下载发行版)。
5. 通过 [Assemble-Candidate.ps1](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/windows/Assemble-Candidate.ps1) 的 `-WinMLArchiveSet`、`-Destination`、`-PythonExe`、`-RepositoryAllocatedBytes` 从四包重装。它验证版本、归属和字节摘要，生成独立的固定更新输入 `winml-assembly.json`；测试设置和审计内容不属于 `payload`。从指定目录复验四份原始归档时，使用 `-WinMLArchiveRoot`。
6. 用重装本体的 `runtime/python.exe -I -B -S -X utf8` 运行 [probe_winml_installed.py](https://github.com/Dominic485649/UMI-OCR/blob/v3.2.0/build/tools/probe_winml_installed.py)：先 `--mode host`，再 CPU 和本机各 DirectML 适配器。PaddleVL 的 `tools/probe_winml_document.py` 验证 Spotting、完整文档、CPU/DirectML 版面和取消／部分结果。在新重装目录另验实际启动、批量和本机接口。只有通过本机验收并检查无占用，才在固定目录内按文件事务替换程序，保留用户状态。

Windows 10 1903、Turing、RTX 50 是兼容目标或支持预期，不由本机验收代替实际测试。截图、HDR、混屏仍不在验收内。PyMuPDF 官方成品不做专项复核；复用 llama.cpp 只验应用衔接。

## 公开门禁

Windows ML 原许可的 DLL 分发范围（含 `DirectML.dll`）、PaddleVL 配套包的分发形式、AGPL 对应源码、模型原件与 UVDoc 派生件的分发权利，均须走相应门禁。模型本地使用不等于允许上传；用户须另行审查当次实际程序与文案。当前仅允许本地交付。
