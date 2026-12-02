# Umi-OCR 3.2.1 · Windows x64

[中文](README.md) · [English](README_en.md) · **日本語**

Windows 10/11 x64 向けのオフライン OCR ツールです。画像・PDF の一括認識、画面 OCR、QR コード、Markdown 出力、CLI、HTTP API に対応します。

本 fork の開発・保守は [Dominic485649](https://github.com/Dominic485649)、原作者は [hiroi-sora](https://github.com/hiroi-sora/Umi-OCR) です。元の著作権表示と[翻訳への貢献](docs/ACKNOWLEDGEMENTS.md)を保持しています。

## ホームからプラグインをインストール

1. [本体のリリース](https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.1)から `Umi-OCR_v3.2.1_Windows_x64.tar.xz` を入手します。書き込み可能な空のフォルダーに展開し、`Umi-OCR.exe` を起動します。Markdown のプレビューには WebView2 が必要です。
2. 左端のタブの「現在のバージョン（当前版本）」で、使いたいプラグインの「下载安装」をクリックします。未保存の結果を先にエクスポートしてから確定します。再起動後、もう一方のプラグインも同じ手順で追加できます。
3. [PP-OCR](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/ppocr-v3.2.1) はモデルを同梱しています。[PaddleOCR-VL](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/paddlevl-v3.2.1) は必要に応じて GPU ランタイムも取得します。以下のモデルを設定し、OCR の作業画面で認識モデルを選択します。

オフラインでは、各リリースの `release.json` と `.tar.xz` を元の名前のままプラグイン別のフォルダーに保存します。VL の初回導入には `_gpu.tar.xz` も必要です。`SHA256SUMS.txt` で照合し、ホームの「离线安装」で該当する **`release.json`** を選びます。

## VL のランタイムとモデル

- **GPU ランタイム** — 対応する NVIDIA GPU とドライバーが必要です。ホームの「VL 运行库」で「下载」または「校验修复」を選びます。検証済みの互換ファイルは再利用されます。オフラインでは「导入」でインストール済みの VL と同じリリースの **`_gpu.tar.xz`** を展開せずに選びます。
- **モデル** — 「全体設定 → プラグイン管理 → PaddleOCR-VL 1.6」で必要な項目のダウンロードボタンを押します。検証後、プラグイン内の `model/` にあるファイルのパスが自動で設定されます。オフラインでは各行のフォルダーボタンで[主モデルと視覚投影の GGUF](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6-GGUF) を個別に選びます。文書全体の解析には [PP-DocLayoutV3](https://huggingface.co/PaddlePaddle/PP-DocLayoutV3_onnx) も必要です。`PP-DocLayoutV3-ONNX/document_layout/inference.onnx` に配置し、**`PP-DocLayoutV3-ONNX`** を選びます。外部ファイルは元の場所に保管してください。

ファイル名と 3.2.0 からの移行手順は[中国語のガイド](README.md)を参照してください。

## 文書とライセンス

[利用ガイド](docs/USER_GUIDE.md) · [モデル取得](docs/MODEL_DOWNLOADS.md) · [CLI](docs/README_CLI.md) · [HTTP](docs/http/README.md) · [文書一覧](docs/README.md)

[Windows ML ビルド](docs/BUILD_WINDOWS_WINML.md) · [プラグイン API](docs/PLUGIN_API.md) · [変更ログ](CHANGE_LOG.md)

元の Umi-OCR は MIT [LICENSE](LICENSE)、本 fork の追加・変更部分および PyMuPDF を組み合わせた配布物は [AGPL-3.0-or-later](COPYING) に従います。有償提供によって受領者の権利を制限しません。モデル、NVIDIA、その他の第三者コンポーネントには各々の条件が適用され、新たな商標・モデルの使用許諾を主張しません。

画面キャプチャ、HDR、混在・複数ディスプレイの検証は **NOT_RUN** のままです。他の検証結果を代用しません。今回の対象は Windows x64 のみです。

[不具合報告](https://github.com/Dominic485649/UMI-OCR/issues) · [サポート](https://qm.qq.com/q/5XHoXCOU26)
