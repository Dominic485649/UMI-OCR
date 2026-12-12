<p align="center">
  <a href="README.md">简体中文</a> · <a href="README_en.md">English</a> · <a href="README_ja.md">日本語</a>
</p>

<h1 align="center">
  <img src="docs/images/icon-256.png" width="78" alt=""><br>
  Umi-OCR
</h1>

<p align="center"><strong>在本地识别图片、整理扫描件，把图文带进 Markdown 和可搜索的 PDF。</strong></p>

<p align="center">
  <a href="https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3"><img alt="Umi-OCR v3.2.3" src="https://img.shields.io/badge/Umi--OCR-v3.2.3-087F73?style=flat-square"></a>
  <img alt="Windows 10 / 11 x64" src="https://img.shields.io/badge/Windows-10%20%2F%2011%20x64-25638B?style=flat-square">
  <a href="COPYING"><img alt="AGPL-3.0-or-later" src="https://img.shields.io/badge/AGPL-3.0%2B-465967?style=flat-square"></a>
</p>

<p align="center">
  <a href="https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3"><strong>下载 Windows 版</strong></a>　·　<a href="docs/README.md">使用手册</a>　·　<a href="https://github.com/Dominic485649/UMI-OCR_plugins">插件</a>　·　<a href="CHANGE_LOG.md">更新日志</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/3.2/preview-dark.png">
  <img src="docs/images/3.2/preview-zh.png" width="100%" alt="文档解析实机画面。左侧标出版面块，右侧预览《一滴水的旅行》的标题、正文和插图。">
</picture>

<p align="center"><sub>同一页自然观察手记，左侧核对版面，右侧阅读 Markdown。示例使用 PaddleOCR-VL 1.8。</sub></p>

<a id="从首页安装插件"></a>

<a id="下载发行版"></a>

<a id="安装与更新"></a>

## 三步上手

![解压本体，安装识别插件，粘贴第一张图片](docs/images/3.2/start-zh.svg)

1. **解压本体**　到 [v3.2.3 的 Assets](https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3) 下载 `Umi-OCR_v3.2.3_Windows_x64.tar.xz`，完整解压至可写的空文件夹，运行 `Umi-OCR.exe`。
2. **安装插件**　在「新标签页 → 当前版本」点击 **PP-OCR → 下载安装**。确认后等待程序重启。完整包已含模型，可用 CPU 或 DirectML GPU。
3. **识别第一张图**　打开「截图OCR」，粘贴或拖入图片，在右侧校对并复制文字。模型就绪后可离线识别。

[PP-OCR 3.2.1](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/ppocr-v3.2.1) 适合日常提字。需要识别版面、表格和插图时，选 [PaddleOCR-VL 3.2.4](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/paddlevl-v3.2.4)。后者需要兼容的 NVIDIA 显卡、配套运行库和[三项模型](docs/MODEL_DOWNLOADS_VL18.md)。[启用文档解析页](docs/UI_UNLOCK.md)后即可使用上图的界面，富预览需要 WebView2。

[离线安装与升级](docs/INSTALL.md) · [界面图集](docs/UI_SHOWCASE.md) · [文档解析 HTTP 接口](docs/http/api_document.md)

## 从一张图到一整本书

| 截图与粘贴 | 批量识别 |
| :--- | :--- |
| [![截图与粘贴](docs/images/3.2/ocr.png)](docs/USER_GUIDE.md) | [![批量识别](docs/images/3.2/batch.png)](docs/USER_GUIDE.md) |
| 对照高亮区域校对文字。也可以拖入本地图片，识别后直接复制。 | 一次加入多张图片或整个目录，按文件核对结果，保存 Markdown 或 JSONL。 |

- **整理 PDF**　「批量文档」可提取原有文字或逐页 OCR。「文档解析」可按版面导出 Markdown、JSON 和 PDF。整篇预览随滚动加载，导出 PDF 时可以继续阅读。
- **保留插图**　双层 PDF 保留整页原貌，文字版 PDF 在版面块内重排正文、原位保留插图。两者都能检索已识别的图中文字。[对比实际导出效果](docs/PDF_EXPORT.md)
- **二维码与自动化**　识别或生成二维码、条码。用[命令行](docs/README_CLI.md)或 [HTTP API](docs/http/README.md) 接入自己的工作流。

## 项目与社区

本分支由 [Dominic485649](https://github.com/Dominic485649) 维护，基于 [hiroi-sora/Umi-OCR](https://github.com/hiroi-sora/Umi-OCR)。感谢[原作者、译者及贡献者](docs/ACKNOWLEDGEMENTS.md)。欢迎[反馈问题](https://github.com/Dominic485649/UMI-OCR/issues)、开发[第三方插件](docs/PLUGIN_API.md)，或加入 [QQ 群「AWJ | Umi-OCR」](https://qm.qq.com/q/5XHoXCOU26)。

原项目保留 [MIT](LICENSE) 许可。本分支新增和修改的代码及组合发行遵循 [AGPL-3.0-or-later](COPYING)。第三方组件与模型按各自条款使用。付费交付或支持不限制接收者的开源许可权利。

[Windows 构建](docs/BUILD_WINDOWS_WINML.md) · [对应源码](SOURCE-CODE.md) · [组合发行说明](LICENSES/COMBINED_DISTRIBUTION.md)
