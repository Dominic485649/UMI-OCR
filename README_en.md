<p align="center">
  <a href="README.md">简体中文</a> · <a href="README_en.md">English</a> · <a href="README_ja.md">日本語</a>
</p>

<h1 align="center">
  <img src="docs/images/icon-256.png" width="78" alt=""><br>
  Umi-OCR
</h1>

<p align="center"><strong>Read text from images, organize scans, and turn illustrated pages into Markdown or searchable PDFs. All on your PC.</strong></p>

<p align="center">
  <a href="https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3"><img alt="Umi-OCR v3.2.3" src="https://img.shields.io/badge/Umi--OCR-v3.2.3-087F73?style=flat-square"></a>
  <img alt="Windows 10 / 11 x64" src="https://img.shields.io/badge/Windows-10%20%2F%2011%20x64-25638B?style=flat-square">
  <a href="COPYING"><img alt="AGPL-3.0-or-later" src="https://img.shields.io/badge/AGPL-3.0%2B-465967?style=flat-square"></a>
</p>

<p align="center">
  <a href="https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3"><strong>Download for Windows</strong></a>　·　<a href="docs/README.md">Guides (中文)</a>　·　<a href="https://github.com/Dominic485649/UMI-OCR_plugins">Plugins</a>　·　<a href="CHANGE_LOG.md">Changelog</a>
</p>

<img src="docs/images/3.2/preview-en.png" width="100%" alt="Document parsing in Umi-OCR. The detected regions are shown on the left and the illustrated Markdown preview on the right.">

<p align="center"><sub>A field note about the water cycle, parsed with PaddleOCR-VL 1.8. Compare the page layout with the Markdown preview.</sub></p>

## Your first scan in three steps

![Extract the app, install an OCR plugin, and paste an image](docs/images/3.2/start-en.svg)

1. **Extract the app.** Download `Umi-OCR_v3.2.3_Windows_x64.tar.xz` from [Assets in v3.2.3](https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3). Extract both layers into an empty folder you can write to, then run `Umi-OCR.exe`.
2. **Install a plugin.** Under **New Tab → Current version**, choose **下载安装** next to PP-OCR. Confirm and let the app restart. The package includes the models and runs on a CPU or DirectML GPU.
3. **Read an image.** Open **Screenshot OCR**, paste or drop an image, and review the text on the right before copying it. Once the models are available, recognition works offline.

Use [PP-OCR 3.2.1](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/ppocr-v3.2.1) for everyday OCR. For page layout, tables and figures, choose [PaddleOCR-VL 3.2.4](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/paddlevl-v3.2.4). It requires a compatible NVIDIA GPU, the matching GPU runtime and [three model components](docs/MODEL_DOWNLOADS_VL18.md). [Enable the document parsing tab](docs/UI_UNLOCK.md) to use the view above. Rich previews require WebView2.

[Offline setup and updates](docs/INSTALL.md) · [Screenshots](docs/UI_SHOWCASE.md) · [Document parsing API](docs/http/api_document.md) · Detailed guides are in Chinese.

## From one image to a whole book

| Screenshot OCR | Batch OCR |
| :--- | :--- |
| [![Screenshot OCR](docs/images/3.2/ocr.png)](docs/USER_GUIDE.md) | [![Batch OCR](docs/images/3.2/batch.png)](docs/USER_GUIDE.md) |
| Paste a picture or drop a file. Check the text against the highlighted regions and copy it. | Add files or a folder, review each result and save Markdown or JSONL. |

- **Work with PDFs.** Batch Documents can extract existing text or run OCR page by page. Document parsing exports Markdown, JSON and PDF. The preview loads as you scroll, and you can keep reading during PDF export.
- **Keep the illustrations.** Layered PDFs preserve the original page. Text PDFs fit the text into its detected regions and keep illustrations in place. Both let you search text recognized inside figures. [Compare actual exports](docs/PDF_EXPORT.md)
- **Automate a workflow.** Read or generate QR codes and barcodes, or integrate the [CLI](docs/README_CLI.md) and [HTTP API](docs/http/README.md) with your tools.

## Project and community

[Dominic485649](https://github.com/Dominic485649) maintains this fork of [hiroi-sora/Umi-OCR](https://github.com/hiroi-sora/Umi-OCR). Thanks to the [original author, translators and contributors](docs/ACKNOWLEDGEMENTS.md). [Report an issue](https://github.com/Dominic485649/UMI-OCR/issues), [build a plugin](docs/PLUGIN_API.md) or join [AWJ | Umi-OCR on QQ](https://qm.qq.com/q/5XHoXCOU26).

The original project retains its [MIT license](LICENSE). Additions and modifications in this fork and the combined distribution are covered by [AGPL-3.0-or-later](COPYING). Third-party components and models have their own terms. Paid delivery or support does not limit recipients’ open-source rights.

[Build on Windows](docs/BUILD_WINDOWS_WINML.md) · [Corresponding source](SOURCE-CODE.md) · [Distribution terms](LICENSES/COMBINED_DISTRIBUTION.md)
