# 配置 PaddleOCR-VL 1.8 与 PP-DocLayoutV4

[手册目录](README.md)　/　[安装插件](INSTALL.md)　→　模型　→　[解析和导出](PDF_EXPORT.md)

适用于 [PaddleOCR-VL 插件 3.2.4](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/paddlevl-v3.2.4)。插件版本、视觉语言模型版本和版面模型版本各自独立。只用 [PP-OCR](SETTINGS_PP_OCRV6.md) 时可以跳过本页。

| 使用场景 | 主 GGUF | 视觉投影 GGUF | V4 版面模型 |
| --- | :---: | :---: | :---: |
| 图片文字识别与定位 | 需要 | 需要 | — |
| 文档解析与结构化 HTTP | 需要 | 需要 | 需要 |

开始前，在首页确认 **VL 运行库** 已安装。它包含 llama.cpp、CUDA 和 cuBLAS。方向和去扭曲模型随插件提供。VL 的区域识别需要兼容的 NVIDIA 显卡和驱动，选择 CPU 做版面检测也不会改变这项要求。

## 在软件内下载

1. 从首页点「插件管理」，或打开「全局设置 → 插件管理」，找到 **PaddleOCR-VL 1.8**。
2. 在「主 GGUF」「视觉投影 GGUF」旁分别点 **下载**。需要解析文档时，再下载「WinML 版面检测」中的「版面检测模型目录」。
3. 核对保存位置和大小，确认后等待校验完成。路径会自动填入。可在「检查服务」查看本地服务状态，再用一页带标题和插图的文档测试。

![全局设置中的两个 GGUF 文件、版面推理设备和版面检测模型目录](images/3.2/models.png)

模型来自 PaddlePaddle 的官方仓库。软件启动时不会自动下载模型。已有文件与清单完全匹配时可复用，同名内容冲突时先备份并核对文件。下载期间手动改过路径的，以新的选择为准。

## 手动导入

在联网机器下载下表中的文件。链接固定到[插件清单](https://github.com/Dominic485649/UMI-OCR_plugins/blob/paddlevl-v3.2.4/win32_PaddleOCRVL_1_6/umi-plugin.json)使用的修订。两个 GGUF 合计约 1.69 GiB，另需约 131 MiB 的版面模型。

| 设置项 | 官方仓库与文件 | 字节数 |
| --- | --- | ---: |
| 主 GGUF | [PaddleOCR-VL-1.8-GGUF.gguf](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8-GGUF/blob/160d75aebaf1c56c6bd3b8b195e14d2a2b9b52a2/PaddleOCR-VL-1.8-GGUF.gguf) | 935,768,736 |
| 视觉投影 GGUF | [PaddleOCR-VL-1.8-GGUF-mmproj.gguf](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8-GGUF/blob/160d75aebaf1c56c6bd3b8b195e14d2a2b9b52a2/PaddleOCR-VL-1.8-GGUF-mmproj.gguf) | 881,770,560 |
| 版面检测模型目录 | [PP-DocLayoutV4 的 inference.onnx](https://huggingface.co/PaddlePaddle/PP-DocLayoutV4_onnx/blob/70eac53301e3c064b848e7c9ec89b30a6f8d65ff/inference.onnx) | 136,864,450 |

在线下载的默认目录如下。离线导入也可以放在其他位置，保留同样的版面模型子目录即可。

```text
UmiOCR-data/plugins/win32_PaddleOCRVL_1_6/model/
├─ PaddleOCR-VL-1.8-GGUF.gguf
├─ PaddleOCR-VL-1.8-GGUF-mmproj.gguf
└─ PP-DocLayoutV4-ONNX/           ← 选这个目录
   └─ document_layout/
      └─ inference.onnx
```

前两项用文件夹按钮分别选择文件。第三项选择 **`PP-DocLayoutV4-ONNX`**，让程序可以从中找到 `document_layout/inference.onnx`。手动选择的外部模型保留在原位置，移动后需要重新选择。

<details>
<summary>离线校验 SHA-256</summary>

在模型目录打开 PowerShell，可用 `Get-FileHash -Algorithm SHA256 -LiteralPath .\PaddleOCR-VL-1.8-GGUF.gguf` 获取主模型摘要。替换文件路径可检查另外两项。

| 文件 | SHA-256 |
| --- | --- |
| 主模型 | `01583c92c074f87c87b6b79f40097848fdc79c752eb312dd77dfed4af61414ac` |
| 视觉投影 | `7562bdda11508e21e988791409a01b2e65a7e7dd97d8ecd5baec475ec76ab567` |
| 版面模型 | `88729081d05408c7435a0c8766dc62f03d655767cca220bae00742e7a0cdf49a` |

</details>

## 从旧模型迁移

- **插件 3.2.1** 使用 VL 1.6 与 PP-DocLayoutV3，原版说明和下载地址保留在[旧版模型指南](MODEL_DOWNLOADS.md)。升级时先记下旧路径，再为 1.8 选择配套的主模型、投影和 V4 版面目录。保留旧文件，方便切回对应版本。
- **插件 3.2.2 或 3.2.3** 已使用 1.8 与 V4。路径仍有效时可直接复用。运行库由组件管理器单独校验。
- **目录名仍有 `1_6`** 是因为保留了插件 ID `win32_PaddleOCRVL_1_6`。手动改名会影响发现和已有配置。模型版本请看插件设置中的名称。

## 常见问题

| 现象 | 优先检查 |
| --- | --- |
| 图片能识别，文档提示 `LAYOUT_MODEL_MISSING` | 核对 V4 文件大小与摘要，确认所选目录下还有一层 `document_layout`。 |
| 已选模型，服务仍启动失败 | 先在首页校验 VL 运行库，再检查 NVIDIA 驱动、可用显存、端口占用和两份 GGUF 是否成对。 |
| 版面检测设备不可用 | 手动切换版面推理设备，核对 DirectML 适配器序号。版面与区域识别使用不同的设备设置。 |
| 主页没有文档任务页 | 检查插件是否启用，再按[界面启用说明](UI_UNLOCK.md)操作。[结构化 HTTP 接口](http/api_document.md)可单独调用。 |
