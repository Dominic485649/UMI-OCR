# Umi-OCR 3.2.1

本体と必要なプラグインの完全版を空の同一フォルダーに展開します。3.2.0 からの移行は旧版を終了して新版の `.\UmiOCR-data\runtime\python.exe -I -B .\UmiOCR-data\updater.py migrate` を実行します。Markdown のプレビューには WebView2 が必要です。[詳細](README.md)

---

## 旧版 3.2.0 の記録

# Umi-OCR

[中文](README.md) · [English](README_en.md) · **日本語**

Windows 10/11 x64 向けのオフライン OCR ツールです。画像・PDF の一括認識、画面 OCR、QR コード、Markdown 出力、CLI、HTTP API に対応します。

本 fork の開発・保守は [Dominic485649](https://github.com/Dominic485649)、原作者は [hiroi-sora](https://github.com/hiroi-sora/Umi-OCR) です。元の著作権表示と[翻訳への貢献](docs/ACKNOWLEDGEMENTS.md)を保持しています。

## 画面と機能

![3.1.4 候補の機能選択画面](docs/images/workbench-3.1.4-ja.png)

各機能の用途を常に表示し、マウスを合わせなくても選べます。導入済みの本体・プラグインのバージョンを個別に表示し、モデル設定とプラグイン管理を直接開けます。狭いウィンドウでは縦に配置し、キーボード操作、明暗テーマ、文字の拡大に対応します。

画像の貼り付け・読み込みは「画面 OCR」、画像やフォルダーの一括処理は「一括 OCR」、原文の抽出や検索可能 PDF の作成は「一括文書」を使用します。QR コードには OCR プラグインは不要です。PaddleVL の構造化解析は [HTTP 文書 API](docs/http/api_document.md) から利用し、専用文書タスク画面は標準では表示しません。[実際の画面と展示範囲](docs/UI_SHOWCASE.md)。

## ダウンロードと導入

公開済みのバージョン、添付ファイル、チェックサムは[本体 Releases](https://github.com/Dominic485649/UMI-OCR/releases)と[プラグイン Releases](https://github.com/Dominic485649/UMI-OCR_plugins/releases)で確認してください。以下は **3.2.0 Windows x64 のローカル提供用**の構成であり、公開を意味しません。

- `Umi-OCR_v3.2.0_Windows_x64.tar.xz`（本体）
- `Umi-OCR-Plugin_PPOCR_v3.2.0_Windows_x64.tar.xz`（PP-OCRv6 Windows ML）
- `Umi-OCR-Plugin_PaddleVL_v3.2.0_Windows_x64.tar.xz`（ランタイムを含む PaddleVL プラグイン）

1. 本体 `.tar.xz` を書き込み可能な場所へ完全に展開します。
2. 必要なプラグインを、相対パスを保ったまま**同じ本体ルート**へ展開します。PaddleVL のアーカイブにはアダプターとランタイムが含まれます。旧 Paddle/CUDA の実行ファイルと混在させないでください。
3. `Umi-OCR.exe` を起動し、全体設定のプラグイン管理でバックエンドを有効にします。

プラグインの場所は `UmiOCR-data/plugins/<plugin-id>/` です。本体には推論プラグインを含みません。更新前に正常終了し、設定、ログ、タスク資産、ユーザーモデルを保持してください。実行中のディレクトリを上書きしないでください。

最小実行パッケージには、別途提供するソースツリー、ソース ZIP、開発文書、監査レポートを含めません。実行に必要な依存関係、HTTPS 証明書、必要なライセンス表示は保持します。通常の利用にソースパッケージの取得は不要です。[対応ソースの提供](SOURCE-CODE.md)

3.2.0 の両プラグインは Host API `>=2.10,<3.0` に対応します。PP-OCR は Windows ML で動作し、CPU または DirectML を明示的に選択します。GPU の失敗時に CPU へ自動切り替えはしません。PaddleVL はレイアウト解析に Windows ML、文書処理の制御に PaddleX、領域認識に既存の llama.cpp を使用します。llama.cpp 自体が必要とする CUDA ランタイム、cuBLAS、ドライバーは引き続き必要ですが、旧 PaddlePaddle、CUDA 12.x、cuDNN は不要です。画面操作、QR コード、既存テキストの抽出に OCR プラグインは不要です。

## PaddleVL モデル

主 GGUF、視覚投影 GGUF、レイアウトモデルの各パス行で、ファイル選択の左にある**ダウンロード**ボタンを押せます。確認後、固定リビジョンの PaddlePaddle 公式ファイルを HTTPS で取得します。進捗表示とキャンセルに対応します。

保存先は**ユーザーが実際に導入したプラグイン自身の `model/`** に固定されます。

```text
<導入先>/UmiOCR-data/plugins/win32_PaddleOCRVL_1_6/model/
```

公式 GGUF 2 ファイルの合計は約 1.69 GiB です。完全な文書解析には約 124.5 MiB の PP-DocLayoutV3 ONNX（`document_layout/inference.onnx`）を使います。Spotting はレイアウトモデルを必要とせず、旧 Paddle 形式からの自動変換も行いません。量子化版への変更は行いません。サイズ、SHA-256、内容の検証が完了してから設定にパスを反映します。同名の異なる既存ファイルを上書きせず、権限不足でも別の場所へ黙って保存しません。手動でのモデル指定と既存の外部パスは引き続き使用でき、起動時の自動ダウンロードはありません。

PaddleVL の文書解析は標準では [HTTP](docs/http/api_document.md) から利用し、文書タスクの UI は標準では表示しません。モデル取得で HTTP の有効化・待受・認証設定は変わりません。

## 文書とライセンス

[利用ガイド](docs/USER_GUIDE.md) · [モデル取得](docs/MODEL_DOWNLOADS.md) · [CLI](docs/README_CLI.md) · [HTTP](docs/http/README.md) · [文書一覧](docs/README.md)

[Windows ML ビルド](docs/BUILD_WINDOWS_WINML.md) · [プラグイン API](docs/PLUGIN_API.md) · [変更ログ](CHANGE_LOG.md)

元の Umi-OCR は MIT [LICENSE](LICENSE)、本 fork の追加・変更部分および PyMuPDF を組み合わせた配布物は [AGPL-3.0-or-later](COPYING) に従います。有償提供によって受領者の権利を制限しません。モデル、NVIDIA、その他の第三者コンポーネントには各々の条件が適用され、新たな商標・モデルの使用許諾を主張しません。

画面キャプチャ、HDR、混在・複数ディスプレイの検証は **NOT_RUN** のままです。他の検証結果を代用しません。今回の対象は Windows x64 のみです。

[不具合報告](https://github.com/Dominic485649/UMI-OCR/issues) · [サポート](https://qm.qq.com/q/5XHoXCOU26)
