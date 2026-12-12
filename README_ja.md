<p align="center">
  <a href="README.md">简体中文</a> · <a href="README_en.md">English</a> · <a href="README_ja.md">日本語</a>
</p>

<h1 align="center">
  <img src="docs/images/icon-256.png" width="78" alt=""><br>
  Umi-OCR
</h1>

<p align="center"><strong>画像から文字を読み取り、図入りの資料を Markdown や検索可能な PDF に。処理は PC 内で完結します。</strong></p>

<p align="center">
  <a href="https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3"><img alt="Umi-OCR v3.2.3" src="https://img.shields.io/badge/Umi--OCR-v3.2.3-087F73?style=flat-square"></a>
  <img alt="Windows 10 / 11 x64" src="https://img.shields.io/badge/Windows-10%20%2F%2011%20x64-25638B?style=flat-square">
  <a href="COPYING"><img alt="AGPL-3.0-or-later" src="https://img.shields.io/badge/AGPL-3.0%2B-465967?style=flat-square"></a>
</p>

<p align="center">
  <a href="https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3"><strong>Windows 版をダウンロード</strong></a>　·　<a href="docs/README.md">使い方（中国語）</a>　·　<a href="https://github.com/Dominic485649/UMI-OCR_plugins">プラグイン</a>　·　<a href="CHANGE_LOG.md">更新履歴</a>
</p>

<img src="docs/images/3.2/preview-ja.png" width="100%" alt="文書解析画面。左に元のページと検出領域、右に挿絵付きの Markdown プレビューが表示されています。">

<p align="center"><sub>PaddleOCR-VL 1.8 で水の循環をテーマにした観察ノートを解析。原稿のレイアウトと Markdown を見比べられます。</sub></p>

## 3 ステップで始める

![本体を展開し、プラグインを追加して画像を貼り付ける](docs/images/3.2/start-ja.svg)

1. **本体を展開**　[v3.2.3 の Assets](https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3) から `Umi-OCR_v3.2.3_Windows_x64.tar.xz` をダウンロードします。書き込み可能な空のフォルダーに最後まで展開し、`Umi-OCR.exe` を実行します。
2. **プラグインを追加**　「新規タブ → 現在のバージョン」で PP-OCR の横にある「下载安装」を選びます。確認後、再起動を待ちます。モデルは同梱されており、CPU または DirectML 対応 GPU で使えます。
3. **画像を読み取る**　「スクリーンショット OCR」に画像を貼り付けるか、ドラッグします。右側で文字を確認してコピーできます。モデルの準備が済めばオフラインで利用できます。

普段の文字起こしには [PP-OCR 3.2.1](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/ppocr-v3.2.1)、レイアウトや表、挿絵の解析には [PaddleOCR-VL 3.2.4](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/paddlevl-v3.2.4) が適しています。後者には対応する NVIDIA GPU、同じリリースの GPU ランタイム、[3 種類のモデル](docs/MODEL_DOWNLOADS_VL18.md) が必要です。上の画面を使うには[文書解析タブを有効にします](docs/UI_UNLOCK.md)。リッチプレビューには WebView2 が必要です。

[オフライン導入と更新](docs/INSTALL.md) · [画面例](docs/UI_SHOWCASE.md) · [文書解析 API](docs/http/api_document.md)　詳しい手順は中国語です。

## 画像 1 枚から書籍 1 冊まで

| スクリーンショット OCR | 一括 OCR |
| :--- | :--- |
| [![スクリーンショット OCR](docs/images/3.2/ocr.png)](docs/USER_GUIDE.md) | [![一括 OCR](docs/images/3.2/batch.png)](docs/USER_GUIDE.md) |
| 画像を貼り付けたり、ファイルをドロップしたりして、検出箇所を確認しながら文字をコピーできます。 | 複数の画像やフォルダーを追加し、結果をファイルごとに確認して Markdown や JSONL に保存できます。 |

- **PDF を整理**　文書の一括処理では、埋め込みテキストの抽出やページごとの OCR ができます。文書解析では Markdown、JSON、PDF に出力できます。プレビューはスクロールに合わせて読み込まれ、PDF の出力中も閲覧できます。
- **挿絵を原位置に保持**　2 層 PDF は元のページ全体を保持します。テキスト版 PDF は検出枠に合わせて本文を組み直し、挿絵を残します。どちらも図中で認識した文字を検索できます。[実際の出力を比較](docs/PDF_EXPORT.md)
- **自動化**　QR コードやバーコードの読み取りと生成に対応。[コマンドライン](docs/README_CLI.md) や [HTTP API](docs/http/README.md) からも利用できます。

## プロジェクトとコミュニティ

[hiroi-sora/Umi-OCR](https://github.com/hiroi-sora/Umi-OCR) を基に、[Dominic485649](https://github.com/Dominic485649) がこのフォークを保守しています。[原作者、翻訳者、貢献者の皆さま](docs/ACKNOWLEDGEMENTS.md) に感謝します。[不具合の報告](https://github.com/Dominic485649/UMI-OCR/issues)・[プラグイン開発](docs/PLUGIN_API.md)・[QQ グループ「AWJ | Umi-OCR」](https://qm.qq.com/q/5XHoXCOU26)

原プロジェクトの [MIT ライセンス](LICENSE) は維持されます。このフォークで追加・変更したコードと組み合わせて配布する成果物には [AGPL-3.0-or-later](COPYING) が適用されます。第三者のコンポーネントとモデルには各提供元の条件が適用されます。有償での提供やサポートによって、受領者のオープンソースライセンス上の権利が制限されることはありません。

[Windows ビルド](docs/BUILD_WINDOWS_WINML.md) · [対応するソースコード](SOURCE-CODE.md) · [配布条件](LICENSES/COMBINED_DISTRIBUTION.md)
