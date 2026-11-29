# PP-OCRv6 Windows ML 设置说明

适用于 Umi-OCR 3.2.0 Windows x64 本地交付。PP-OCRv6 的检测、识别、方向与 UVDoc 使用 Windows ML；独立插件 ID 为 `win32_PaddleOCRv6_WinML`。宿主不内置 OCR，不加载退役的 CPU/CUDA 插件。

## 选择模型和设备

- 在 OCR 页面用「识别模型」选 `PP-OCRv6_medium`。各 OCR 页共享模型选择，任务参数仍按页面分别保存；HTTP 用当前有效后端或请求指定的已启用后端。
- 在全局设置的插件／模型分组选 `CPU` 或 `DirectML GPU`。`DirectML 适配器序号` 默认 `-1`（自动选择物理显卡）；不要照抄 `gpu:N` 的 CUDA 序号。指定 GPU 不可用时明确报错，不自动回退 CPU。
- 从旧 CPU/CUDA 更新且没有有效的 WinML 设备设置时，只把旧选择映射为本次有效默认的 CPU／DirectML，不改写旧选择。WinML 禁用时不会被自动启用。
- 懒加载、预热、空闲或内存清理仍由宿主管理。任务中修改模型或设备，已接纳任务安全收尾后才应用新设置。

## 本地任务选项

| 参数 | 3.2.0 默认 | 说明 |
| --- | --- | --- |
| 检测／识别模型 | `PP-OCRv6_medium` | 当前封存模型；界面不重复展示单选项下拉框。 |
| 文档方向分类 | 开启 | 校正页面旋转。 |
| 文档去扭曲 | 按任务自动 | 快速截图型任务关闭；批量图片和普通文档开启。 |
| 文本行方向 | 开启 | 校正旋转文字行。 |
| 长边限制 | 4000 px | 640–8000；长图重叠分块，结果仍用原图坐标。 |
| 识别批量 | 6 | 1–64；推理按字节及张量边界继续拆批。 |
| 置信度阈值 | 0.45 | 0–1；提高可减少低分结果，也可能漏掉难识别文字。 |

较少使用的选项可能需开启「高级」。界面语言不改变多语言模型，GUI 不提供可切换的识别预设。旧 HTTP `ocr.preset` 仍只在兼容边界处理；以能力查询返回的当前参数为准。显式指定旧 CPU/CUDA `backendId` 会收到 `UNSUPPORTED_CAPABILITY`，不会被改为其它后端。详见[图片 OCR](http/api_ocr.md)和[普通文档 OCR](http/api_doc.md)。PaddleVL 结构化文档是[单独的能力](http/api_document.md)。

本机通过的 GPU 不代表 Windows 10、Turing 或 RTX 50 实机通过。截图捕获、HDR、混屏／多屏不在本轮验收内；详情见[构建和本地交付](BUILD_WINDOWS_WINML.md)。
