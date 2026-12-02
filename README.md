# Umi-OCR 3.2.1 · Windows x64

[中文](README.md) · [English](README_en.md) · [日本語](README_ja.md)

面向 Windows 10/11 x64 的离线 OCR 工具。支持图片与 PDF 批量识别、截图 OCR、二维码、Markdown 结果、命令行和 HTTP 接口。

本 fork 由 [Dominic485649](https://github.com/Dominic485649) 维护，基于 [hiroi-sora/Umi-OCR](https://github.com/hiroi-sora/Umi-OCR)。保留原始版权、署名和[翻译贡献](docs/ACKNOWLEDGEMENTS.md)。

Markdown 预览需要系统 WebView2。

## 从首页安装插件

1. 打开[本体 3.2.1 正式版](https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.1)，在 **Assets** 中下载 `Umi-OCR_v3.2.1_Windows_x64.tar.xz`。完整解压到可写的空文件夹，运行 `Umi-OCR.exe`。
2. 在最左侧的 **新标签页 → 当前版本**，点所需插件右侧的 **下载安装**。在“组件更新”中确认勾选项。安装完成会重启软件，请先导出未保存的结果。
3. 重启后，该行会显示已安装的版本号。可按同样步骤安装另一个插件。使用时在 OCR 功能页选择 **识别模型**。

| 插件 | 装好后还需要什么 |
| --- | --- |
| [PP-OCR](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/ppocr-v3.2.1) | 完整包已含识别、方向和去扭曲模型，可直接识别。 |
| [PaddleOCR-VL](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/paddlevl-v3.2.1) | 方向和去扭曲模型已内置。首次在线安装会按需下载 GPU 运行库。还需配置下文的 VL 模型。 |

各组件独立更新。点 **检查更新** 可手动检查。已安装组件有兼容新版时，版本号旁显示红点，按钮变为 **点击更新**。自动检查只在启动时进行，两次间隔超过 6 小时。安装前仍需确认。

## 离线安装插件

从上表中对应的正式版页面下载附件。每个插件用单独的文件夹，保留文件原名，避免两个 `release.json` 相互覆盖。

| 文件夹 | 放在一起的文件 |
| --- | --- |
| PP-OCR | `release.json`、`Umi-OCR-Plugin_PPOCR_v3.2.1_Windows_x64.tar.xz` |
| PaddleOCR-VL | `release.json`、`Umi-OCR-Plugin_PaddleVL_v3.2.1_Windows_x64.tar.xz`、`Umi-OCR-Plugin_PaddleVL_v3.2.1_Windows_x64_gpu.tar.xz` |

按各自的 `SHA256SUMS.txt` 核对文件。保持插件包压缩状态，在 **当前版本 → 离线安装** 中选一个插件的 **`release.json`**，确认安装。重启后可继续安装另一个插件。

## 下载或导入 VL 运行库

安装 VL 后，首页 **当前版本 → VL 运行库** 提供以下操作。运行库包含 llama.cpp、CUDA 和 cuBLAS。VL 推理需要兼容的 NVIDIA 显卡和驱动。

- **在线** — 缺少运行库时点 **下载**。已有运行库时点 **校验修复**。升级或修复会优先复用本地文件，只有缺失、损坏或不兼容时才下载。
- **离线** — 点 **导入**，直接选择与已装 VL 同一 Release 的 **`_gpu.tar.xz`** 文件，无需解压。确认后按提示重启。

## 下载或导入 VL 模型

从首页点 **插件管理**，或打开 **全局设置 → 插件管理 → PaddleOCR-VL 1.6**。图片文字识别需要前两项，完整文档解析还需要第三项。

| 设置项 | 离线时选择什么 |
| --- | --- |
| 主 GGUF | [PaddleOCR-VL-1.6-GGUF.gguf](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6-GGUF/tree/511b09642bb324401f15f97cc23bc67e8f0a291d) |
| 视觉投影 GGUF | 同一仓库中配套的 `PaddleOCR-VL-1.6-GGUF-mmproj.gguf` |
| 版面检测模型目录 | 含 `document_layout/inference.onnx` 的文件夹。权重取自 [PP-DocLayoutV3 ONNX](https://huggingface.co/PaddlePaddle/PP-DocLayoutV3_onnx/tree/46bbdf188bb0a772c08aed74882ce7e51a8f1ea6)。 |

- **在线** — 逐项点 **下载**，核对大小和保存位置后确认。软件从 PaddlePaddle 官方模型仓库下载到当前插件的 `model/`，校验成功后自动填入路径。
- **离线** — 点各行的文件夹按钮，分别选择两个 GGUF 文件。将版面模型放在 `PP-DocLayoutV3-ONNX/document_layout/inference.onnx`，第三项选 **`PP-DocLayoutV3-ONNX`**。外部模型保留在原处，请保持路径可用。

两个 GGUF 合计约 1.69 GiB，版面模型约 124.5 MiB。模型不会随软件启动自动下载。若提示“文档解析界面未解锁”，可按弹窗中的 **查看配置解锁方法** 操作。

[模型目录、大小与常见问题](docs/MODEL_DOWNLOADS.md) · [文档解析 HTTP 接口](docs/http/api_document.md)

## 从 3.2.0 迁移

先备份设置和模型，再退出旧版。在新目录安装 3.2.1 本体及旧目录已有的全部插件，退出新版。在新目录中运行 `.\UmiOCR-data\runtime\python.exe -I -B .\UmiOCR-data\updater.py migrate`，选择旧目录并确认。迁移后继续使用原目录。

## 常用功能

- **图片 OCR** — 粘贴、拖入或批量导入 JPEG、PNG、WebP、AVIF、JXL、JXR/WDP/HDP、BMP、TIFF。支持忽略区域、排版后处理和四点多边形预览。
- **文档 OCR** — 处理 PDF 等文档，提取原有文字或执行 OCR，输出可搜索 PDF。
- **结果** — 默认 Markdown，支持结构化 JSON、CSV 和适用的 PDF 输出。旧 TXT 设置兼容迁移。
- **模型设置** — 按插件配置设备、预热和自动清理。任务运行时的模型切换安全延后生效。
- **界面** — 多语言、浅/深色与跟随系统、字体缩放、标签页、快捷键和托盘。
- **外部调用** — [命令行](docs/README_CLI.md)、[HTTP API](docs/http/README.md)。

[使用指南](docs/USER_GUIDE.md) · [PP-OCRv6 设置](docs/SETTINGS_PP_OCRV6.md) · [文档目录](docs/README.md)

## 开发与许可证

- [Windows ML 构建](docs/BUILD_WINDOWS_WINML.md) · [插件 API](docs/PLUGIN_API.md)
- [独立源码交付](SOURCE-CODE.md) · [组合发行许可](LICENSES/COMBINED_DISTRIBUTION.md)

原 Umi-OCR 保留 MIT [LICENSE](LICENSE)。本 fork 新增/修改部分及包含 PyMuPDF 的组合发行遵循 [AGPL-3.0-or-later](COPYING)。收费交付或支持不限制接收者的开源许可权利。模型、NVIDIA 与其他第三方组件按各自条款使用，不新增模型或商标授权主张。

问题反馈 — [Issues](https://github.com/Dominic485649/UMI-OCR/issues)。额外交付与支持可联系 QQ 群 [【AWJ | Umi-OCR】](https://qm.qq.com/q/5XHoXCOU26)。第三方插件开发和接入开放。

## 验证边界与历史

每次候选的实际验收以当轮记录为准。截图捕获、HDR、混屏/多屏继续 **NOT_RUN**。其它验证不能代替这些场景，也不要求补做截图测试。当前目标仅为 Windows x64。

[更新日志](CHANGE_LOG.md)
