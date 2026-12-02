# Umi-OCR 3.2.1 · Windows x64

[中文](README.md) · **English** · [日本語](README_ja.md)

Offline OCR for Windows 10/11 x64. Supports image and PDF batches, screenshot OCR, QR/barcodes, Markdown results, CLI and HTTP APIs.

Maintained by [Dominic485649](https://github.com/Dominic485649), based on [hiroi-sora/Umi-OCR](https://github.com/hiroi-sora/Umi-OCR). Original attribution and [translation credits](docs/ACKNOWLEDGEMENTS.md) are retained.

## Install from the home tab

1. Get `Umi-OCR_v3.2.1_Windows_x64.tar.xz` from the [host release](https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.1). Extract it to an empty writable folder and launch `Umi-OCR.exe`. Markdown preview needs WebView2.
2. On the leftmost tab, under **Current version (当前版本)**, choose **Download and install (下载安装)** beside a plugin. Export any unsaved results before confirming. After restart, repeat for the other plugin if needed.
3. [PP-OCR](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/ppocr-v3.2.1) includes its models. [PaddleOCR-VL](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/paddlevl-v3.2.1) installs the GPU runtime as needed and requires the models below. Choose the recognition model on the OCR task page.

For **offline installation (离线安装)**, put each plugin's `release.json` and its original `.tar.xz` archives in a separate folder. Include both the plugin and `_gpu.tar.xz` for a fresh VL install. Verify against the release's `SHA256SUMS.txt`, then select the plugin's **`release.json`** on the home tab.

## VL runtime and models

- **GPU runtime** — Requires a compatible NVIDIA GPU and driver. Under **VL 运行库** on the home tab, choose **下载** to download or **校验修复** to verify and repair. Compatible, verified files are reused. For offline repair, use **导入** to select the unopened **`_gpu.tar.xz`** from the installed VL version's release.
- **Models** — Open **Global settings → Plugin management → PaddleOCR-VL 1.6**. Use **Download** on each required row. After verification, the app fills in the path under the plugin's `model/` folder. Offline, use the folder buttons to select the [main and projector GGUF files](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6-GGUF) separately. Full document parsing also needs [PP-DocLayoutV3](https://huggingface.co/PaddlePaddle/PP-DocLayoutV3_onnx). Place the file at `PP-DocLayoutV3-ONNX/document_layout/inference.onnx` and select **`PP-DocLayoutV3-ONNX`**. Keep external files in place.

See the [Chinese guide](README.md) for exact filenames and migration from 3.2.0.

## Guides and licensing

- [User guide](docs/USER_GUIDE.md) · [Model downloads](docs/MODEL_DOWNLOADS.md)
- [CLI](docs/README_CLI.md) · [HTTP](docs/http/README.md) · [Documentation index](docs/README.md)
- [Windows ML build guide](docs/BUILD_WINDOWS_WINML.md) · [Plugin API](docs/PLUGIN_API.md)
- [Changelog](CHANGE_LOG.md)

Original Umi-OCR remains under its MIT [LICENSE](LICENSE). Fork additions/modifications and the combined PyMuPDF distribution are [AGPL-3.0-or-later](COPYING). Paid delivery or support does not restrict recipients' rights. Third-party runtimes and models retain their respective terms. No additional trademark/model authorization is claimed.

Capture, HDR and mixed/multiple-monitor validation remains **NOT_RUN**, not a pass inferred from unrelated tests. Other platforms are not built in this round.

[Issues](https://github.com/Dominic485649/UMI-OCR/issues) · [Support group](https://qm.qq.com/q/5XHoXCOU26)
