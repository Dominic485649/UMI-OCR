# Umi-OCR 3.2.1

Extract the host and selected full plugin packages together into an empty directory. For 3.2.0, close the old instance and run `.\UmiOCR-data\runtime\python.exe -I -B .\UmiOCR-data\updater.py migrate` in the new directory. Check individual updates in About. Markdown preview requires WebView2. See [release instructions](README.md).

---

## Historical 3.2.0 instructions

# Umi-OCR

[中文](README.md) · **English** · [日本語](README_ja.md)

Offline OCR for Windows 10/11 x64: image and PDF batches, screenshot OCR, QR/barcodes, Markdown results, CLI and HTTP APIs.

Maintained by [Dominic485649](https://github.com/Dominic485649), based on [hiroi-sora/Umi-OCR](https://github.com/hiroi-sora/Umi-OCR). Original attribution and [translation credits](docs/ACKNOWLEDGEMENTS.md) are retained.

## Interface and workflows

![The 3.1.4 candidate task workbench](docs/images/workbench-3.1.4-en.png)

Task descriptions stay visible without hovering. Installed host/plugin versions are shown separately, with shortcuts to model settings and plugin management. Narrow windows use a vertical layout; keyboard focus, light/dark themes and text scaling are supported.

Use **Screenshot OCR** for pasted/local images as well as capture, **Batch OCR** for image folders, **Batch documents** for text extraction/searchable PDFs, and **QR codes** without an OCR plugin. PaddleVL structured parsing is available through the [HTTP document API](docs/http/api_document.md); its separate document-task UI remains hidden by default. [More real interface views and their scope](docs/UI_SHOWCASE.md).

## Download and install

Use the asset lists and checksums on [application Releases](https://github.com/Dominic485649/UMI-OCR/releases) and [plugin Releases](https://github.com/Dominic485649/UMI-OCR_plugins/releases) for published versions. The **3.2.0 Windows x64 local delivery** uses these three archives.

- `Umi-OCR_v3.2.0_Windows_x64.tar.xz` (base application)
- `Umi-OCR-Plugin_PPOCR_v3.2.0_Windows_x64.tar.xz` (PP-OCRv6 Windows ML)
- `Umi-OCR-Plugin_PaddleVL_v3.2.0_Windows_x64.tar.xz` (PaddleVL with its adapter and runtime)

1. Fully extract the base `.tar.xz` into a writable application directory.
2. Extract each desired plugin into **the same application root**, preserving its paths. The PaddleVL archive includes its adapter and runtime. Keep old Paddle/CUDA program files out of the new installation.
3. Run `Umi-OCR.exe`, then enable/select the backend in global settings → plugin management.

Plugins are installed in `UmiOCR-data/plugins/<plugin-id>/`. The base has no OCR inference plugin. Shut down normally before updating; retain user settings, logs, task assets and models. Never overwrite a running installation.

The minimal runtime packages omit separate source mirrors, source ZIPs, development docs and audit reports. They retain all required runtime files, HTTPS certificates and applicable license notices. Matching corresponding source is delivered separately; ordinary use does not require downloading it. See [source delivery](SOURCE-CODE.md).

The two 3.2.0 plugins require Host API `>=2.10,<3.0`. PP-OCR runs on Windows ML with an explicit choice of CPU or DirectML; GPU failures do not silently fall back. PaddleVL also uses Windows ML for layout. It retains PaddleX document orchestration and the local llama.cpp service, including the matching CUDA runtime, cuBLAS and driver requirements for llama.cpp. Neither plugin needs PaddlePaddle or its old CUDA 12.x/cuDNN stack. The interface, QR and existing-text extraction still work without an OCR plugin.

## PaddleVL models

The main GGUF, visual projection GGUF and layout-model path rows provide a **Download** button to the left of the file picker. After confirmation, the app downloads pinned official PaddlePaddle files over HTTPS in the background, with progress and cancellation.

Files are installed in **the currently installed plugin's own `model/` directory**:

```text
<your installation>/UmiOCR-data/plugins/win32_PaddleOCRVL_1_6/model/
```

The official GGUF pair is approximately 1.69 GiB. The 124.5 MiB PP-DocLayoutV3 ONNX file (`document_layout/inference.onnx`) is needed for full document parsing, not Spotting. The old Paddle layout directory is not converted. No alternate quantization is selected. Paths are filled only after complete size/hash/content checks. Existing conflicting files are not overwritten; write failures do not silently redirect the download elsewhere. Manual imports and existing external model paths remain supported. Nothing downloads automatically at startup.

PaddleVL document parsing is available through [HTTP](docs/http/api_document.md) by default; its document-task UI is not shown by default. Downloading a model does not enable or reconfigure HTTP.

## Guides and licensing

- [User guide](docs/USER_GUIDE.md) · [Model downloads](docs/MODEL_DOWNLOADS.md)
- [CLI](docs/README_CLI.md) · [HTTP](docs/http/README.md) · [Documentation index](docs/README.md)
- [Windows ML build guide](docs/BUILD_WINDOWS_WINML.md) · [Plugin API](docs/PLUGIN_API.md)
- [Changelog](CHANGE_LOG.md)

Original Umi-OCR remains under its MIT [LICENSE](LICENSE). Fork additions/modifications and the combined PyMuPDF distribution are [AGPL-3.0-or-later](COPYING). Paid delivery or support does not restrict recipients' rights. Third-party runtimes and models retain their respective terms; no additional trademark/model authorization is claimed.

Capture, HDR and mixed/multiple-monitor validation remains **NOT_RUN**, not a pass inferred from unrelated tests. Other platforms are not built in this round.

[Issues](https://github.com/Dominic485649/UMI-OCR/issues) · [Support group](https://qm.qq.com/q/5XHoXCOU26)
