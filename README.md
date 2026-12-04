# Umi-OCR 3.2.2 · Windows x64

把本体解压到空目录并运行 Umi-OCR.exe。在首页“当前版本”选择插件下载安装，也可逐项检查更新。请在安装前导出结果，安装完成会重启。富文本预览需要系统 WebView2。

离线安装时，把可信的插件 release.json 与对应程序包放在一起，从首页“离线安装”选中该清单。PP-OCR 只需一个含模型的完整包。PaddleOCR-VL 首次安装还需配套的 _gpu.tar.xz，后续校验通过即可复用已有运行库。已手动解压 VL 程序包的用户可在首页下载或导入运行库。VL 主模型、视觉投影和版面模型在设置中从官方仓库下载或手动导入。

从 3.2.0 迁移时，先退出旧版。在新目录放好原先安装的全部插件，运行 `.\UmiOCR-data\runtime\python.exe -I -B .\UmiOCR-data\updater.py migrate`，选择旧目录并确认。迁移后继续使用原目录。日常可在“关于”手动检查并勾选组件。启动时会在距上次检查超过 6 小时后查询，未经确认不会下载安装。

[本体](https://github.com/Dominic485649/UMI-OCR)使用 v 标签，[两个插件](https://github.com/Dominic485649/UMI-OCR_plugins)分别使用 ppocr-v 和 paddlevl-v 标签。版本可不同，安装组合须满足 Host API、Python ABI 和共享库声明。运行包保留必要声明，其余材料见各发行版的 licenses.tar。

---

## 以下为 3.2.0 历史记录

# Umi-OCR

[中文](README.md) · [English](README_en.md) · [日本語](README_ja.md)

面向 Windows 10/11 x64 的离线 OCR 工具。支持图片与 PDF 批量识别、截图 OCR、二维码、Markdown 结果、命令行和 HTTP 接口。

本 fork 由 [Dominic485649](https://github.com/Dominic485649) 维护，基于 [hiroi-sora/Umi-OCR](https://github.com/hiroi-sora/Umi-OCR)。保留原始版权、署名和[翻译贡献](docs/ACKNOWLEDGEMENTS.md)。

## 界面与功能

![3.1.4 候选的识别工作台](docs/images/workbench-3.1.4-light.png)

功能入口直接显示用途，不必悬停查简介；右侧按实际安装清单展示主程序和插件版本，可直达模型设置与插件管理。窄窗口会改为纵向排列，支持键盘操作、浅／深色和字体缩放。

| 想做什么 | 从哪里开始 |
| --- | --- |
| 粘贴图片、快速识别 | 截图 OCR 页；也支持本地图片，不必执行屏幕捕获 |
| 识别一组图片或目录 | 批量 OCR 页 |
| 提取文档原文、生成可搜索 PDF | 批量文档页 |
| 读取或生成二维码／条形码 | 二维码页，不依赖 OCR 推理插件 |
| 使用 PaddleVL 结构化解析 | [HTTP 文档接口](docs/http/api_document.md)，默认不显示独立文档任务页 |

[更多真实界面与展示边界](docs/UI_SHOWCASE.md) · [常用操作](docs/USER_GUIDE.md)

## 下载发行版

实际公开版本、附件与摘要以[主程序 Releases](https://github.com/Dominic485649/UMI-OCR/releases)和[插件 Releases](https://github.com/Dominic485649/UMI-OCR_plugins/releases)为准。下面是 **3.2.0 Windows x64 本地交付**的配套档案，不代表这些文件已公开发布：

| 组件 | 归档 |
| --- | --- |
| 纯本体（不含推理插件） | `Umi-OCR_v3.2.0_Windows_x64.tar.xz` |
| PP-OCRv6 Windows ML | `Umi-OCR-Plugin_PPOCR_v3.2.0_Windows_x64.tar.xz` |
| PaddleVL 插件（含运行时） | `Umi-OCR-Plugin_PaddleVL_v3.2.0_Windows_x64.tar.xz` |

本次配套产品统一为 3.2.0，宿主 API 仍为 **2.10**；两个插件声明 `>=2.10,<3.0`。PP-OCR 检测、识别、方向与去扭曲走 Windows ML，可明确选择 CPU 或 DirectML，不在 GPU 失败时切换 CPU。PaddleVL 的版面也走 Windows ML，文档编排仍用 PaddleX，区域识别与 Spotting 仍用既有 llama.cpp，其 CUDA runtime、cuBLAS 和驱动前提保留。无需 PaddlePaddle、旧 Paddle 专用 CUDA 12.x 或 cuDNN。界面、二维码和适用的文档原文提取可在没有 OCR 插件时使用。

## 安装与更新

1. 将主程序 `.tar.xz` **完整解压**到可写目录，不在压缩包内运行。
2. 将所需插件 `.tar.xz` 解压到**同一主程序根目录**，保留归档内的相对路径。PaddleVL 包含适配器和运行依赖。不与旧 Paddle/CUDA 文件混装。
3. 启动 `Umi-OCR.exe`，在“全局设置 → 插件管理”中启用并选择模型。

```text
用户选择的安装目录/
├── Umi-OCR.exe
└── UmiOCR-data/
    └── plugins/
        ├── win32_PaddleOCRv6_WinML/
        └── win32_PaddleOCRVL_1_6/
            └── model/                 按钮下载的模型
```

更新前正常退出软件，不覆盖运行中的目录。保留原配置、日志、任务资源和用户模型，不用新包的默认/测试配置覆盖它们。最简运行包不再额外附送顶层开发源码树、源码 ZIP 或内部审计报告；运行依赖、HTTPS 证书和必要许可仍保留。PaddleVL 原生闭包的完整性校验仍要求保留其原始来源材料，见[具体边界](SOURCE-CODE.md)。完整对应源码另行获取，普通使用不需要下载源码包。

旧版超大归档若以 `.tar.xz.001` 等分卷提供，须下载全部分卷及该 Release 配套的恢复工具，校验恢复后再解压；不要把单卷当成插件安装。[旧分卷恢复说明](build/windows/Restore-ReleaseArchive.ps1)

## PaddleVL 模型下载

在“插件管理 → PaddleOCR-VL 1.6”的**主 GGUF、视觉投影 GGUF、版面模型目录**行，文件选择按钮左侧提供“下载”。点击确认后通过官方 HTTPS 直链后台下载，显示进度，可取消。

- 主 GGUF 与视觉投影使用固定版本的 PaddlePaddle 官方模型，不自动选择量化版；合计约 **1.69 GiB**。
- PP-DocLayoutV3 ONNX 约 **124.5 MiB**，路径为 `document_layout/inference.onnx`，仅完整文档解析需要。Spotting 不加载版面模型，旧 Paddle 版面目录不自动转换。
- 目标固定为**当前用户实际安装的对应插件根目录 `model/`**，不是开发仓库、系统缓存或 `D:\AI\models`。
- 完整下载并通过大小、SHA-256 和内容校验后才回填模型路径；同名不匹配文件不覆盖。失败或只读目录会明确报错，不静默换目录。
- 原有手动导入继续可用，外部模型不搬迁、不修改。软件启动时不自动下载，模型与依赖就绪后仍可离线运行。

详见[模型获取说明](docs/MODEL_DOWNLOADS.md)。PaddleVL 文档解析默认通过 [HTTP](docs/http/api_document.md) 使用，默认界面不展示文档任务页；模型下载不改变 HTTP 的启用、监听或鉴权配置。

## 常用功能

- **图片 OCR**：粘贴、拖入或批量导入 JPEG、PNG、WebP、AVIF、JXL、JXR/WDP/HDP、BMP、TIFF；支持忽略区域、排版后处理和四点多边形预览。
- **文档 OCR**：处理 PDF 等文档，提取原有文字或执行 OCR，输出可搜索 PDF。
- **结果**：默认 Markdown，支持结构化 JSON、CSV 和适用的 PDF 输出；旧 TXT 设置兼容迁移。
- **模型设置**：统一选择后端、CPU／DirectML 设备、预热和自动清理；任务运行时的模型切换安全延后生效。
- **界面**：多语言、浅/深色与跟随系统、字体缩放、标签页、快捷键和托盘。
- **外部调用**：[命令行](docs/README_CLI.md)、[HTTP API](docs/http/README.md)。

[使用指南](docs/USER_GUIDE.md) · [PP-OCRv6 设置](docs/SETTINGS_PP_OCRV6.md) · [文档目录](docs/README.md)

## 开发与许可证

- [Windows ML 构建](docs/BUILD_WINDOWS_WINML.md) · [插件 API](docs/PLUGIN_API.md)
- [独立源码交付](SOURCE-CODE.md) · [组合发行许可](LICENSES/COMBINED_DISTRIBUTION.md)

原 Umi-OCR 保留 MIT [LICENSE](LICENSE)；本 fork 新增/修改部分及包含 PyMuPDF 的组合发行遵循 [AGPL-3.0-or-later](COPYING)。收费交付或支持不限制接收者的开源许可权利；模型、NVIDIA 与其他第三方组件按各自条款使用，不新增模型或商标授权主张。

问题反馈：[Issues](https://github.com/Dominic485649/UMI-OCR/issues)。额外交付与支持可联系 QQ 群 [【AWJ | Umi-OCR】](https://qm.qq.com/q/5XHoXCOU26)。第三方插件开发和接入开放。

## 验证边界与历史

每次候选的实际验收以当轮记录为准。截图捕获、HDR、混屏/多屏继续 **NOT_RUN**；其它验证不能代替这些场景，也不要求补做截图测试。当前目标仅为 Windows x64。

[更新日志](CHANGE_LOG.md)
