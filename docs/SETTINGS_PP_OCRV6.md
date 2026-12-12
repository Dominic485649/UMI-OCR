# PP-OCRv6 Windows ML 设置

[手册目录](README.md)　/　[安装 PP-OCR](INSTALL.md)　/　模型与设备

适用于 PP-OCR 插件 3.2.1 与 Umi-OCR 3.2.3。插件 ID 为 `win32_PaddleOCRv6_WinML`。完整包已含文字检测、识别、方向分类和 UVDoc 所需的模型，安装后即可离线使用。

## 两处设置各管什么

- 在截图、批量图片或批量文档页的「识别模型」选择 **PP-OCRv6_medium**。文字识别页共享后端选择，各页可分别调整任务选项。
- 在「全局设置 → 插件管理 → PP-OCRv6 Windows ML」选择 **DirectML GPU** 或 **CPU**。插件默认使用 DirectML GPU，需要支持 DirectX 12 的物理显卡。设备不可用时会报告错误，可以手动选 CPU。运行中的任务完成后才会切换设备。

![从工作台进入插件管理，示例中手动选用了 CPU](images/3.2/models.png)

DirectML 适配器序号默认为 `-1`，自动选择物理显卡。CUDA 设备编号不能直接套用。旧版 PP-OCR CPU 和 CUDA 插件已退役。升级后检查当前设备与插件启用状态，原有配置会保留。

## 常用参数

| 参数 | 插件默认值 | 建议 |
| --- | --- | --- |
| 检测与识别模型 | `PP-OCRv6_medium` | 统一多语言模型，界面语言与识别语言相互独立。 |
| 文档方向分类 | 开启 | 页面旋转时先校正方向。 |
| 文档去扭曲 | `on` | 使用 UVDoc 校正文档。选择 `auto` 时，批量图片和普通文档开启，截图任务关闭。 |
| 文本行方向分类 | `on` | 用于旋转的文字行。 |
| 长边限制 | 4000 px | 范围 640–8000。长图支持重叠分块，坐标仍对应原图。 |
| 识别批量 | 6 | 范围 1–64。内存或显存紧张时可减小。 |
| 置信度阈值 | 0.45 | 范围 0–1。提高会过滤更多低分文字，细小或模糊文字也可能被滤掉。 |

部分参数只在「高级」或接口中提供。任务开始前可以预热模型，也可以首次使用时再加载。自动清理策略在全局设置中调整，正在处理的任务会先完成。

## 外部调用

[图片 OCR](http/api_ocr.md) 和 [普通文档 OCR](http/api_doc.md) 支持 `backendId=current` 或指定已启用的插件 ID。以 `get_options` 返回的实际参数为准。已退役的 CPU/CUDA 后端 ID 会返回 `UNSUPPORTED_CAPABILITY`。旧版 `ocr.preset` 仅用于 HTTP 兼容。

需要标题、插图和表格结构时，另看 [PaddleOCR-VL](MODEL_DOWNLOADS_VL18.md) 与[结构化文档接口](http/api_document.md)。
