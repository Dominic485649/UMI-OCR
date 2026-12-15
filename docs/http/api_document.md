# 结构化文档 HTTP API

[HTTP 手册](README.md)　·　[普通文档 OCR](api_doc.md)　·　[模型配置](../MODEL_DOWNLOADS_VL18.md)

本接口需要插件的 `document` 能力。本体 3.2.4 搭配 PaddleOCR-VL 插件 3.2.5 时，请先配置 VL 1.8 的主模型、视觉投影与 PP-DocLayoutV4。图形任务页可单独启用。只需逐页文字或普通可搜索 PDF 时可使用 [`/api/doc/*`](api_doc.md)。

`upload` 上传一次，带返回的 `jobId` 轮询 `result`。完成后用 `download` 下载，或在执行期间用 `cancel` 取消。查询成功与任务成功分别判断。

## 后端与配置

- `GET /api/backends` 返回已启用的 OCR/document 后端列表，不代表已完成 GPU 健康检查。
- `GET /api/document/get_options?backendId=current` 返回结构化文档参数。
- `backendId` 为 `current` 时，在接纳任务时冻结当前 document 后端及有效配置。也可以显式指定已启用插件 ID。
- 请求选用的后端不会改变界面的选择。界面、HTTP 与预热任务复用模型资源。版面检测使用 Windows ML，区域识别使用本地 llama.cpp 服务。图片文字定位无需加载版面模型。
- 只提供 OCR 能力的插件不能冒充结构化文档后端。

## 上传与执行

`POST /api/document/upload` 使用 multipart/form-data：

- `file`：PDF，或与图片 OCR 共用的 JPG/JPE/JPEG/JFIF、PNG、WebP、AVIF、JXL、JXR/WDP/HDP、BMP、TIF/TIFF 图片（后缀不区分大小写）。图片统一处理 EXIF 方向及透明白底；TIFF 保留逐帧／页范围，其他多帧图片与图片 OCR 一样取首帧。格式能力仍受文件、解码像素及时间预算约束，损坏或超限输入会明确失败。
- `json`：以下 JSON 对象，可省略。

```json
{
  "backendId": "current",
  "options": {
    "maxOutputTokens": 4096,
    "maxPages": 2000,
    "maxAssets": 0,
    "maxAssetMiB": 2048
  },
  "pageRange": [1, 3],
  "uploadMiB": 2048,
  "downloadMiB": 2048,
  "taskTimeoutSeconds": 3600
}
```

`options` 只允许能力查询返回的局部参数，不接受程序路径、模型路径、端口、服务地址或任意导出路径。页范围从正整数开始，在推理前应用。任务时限从开始执行时计算，收到进度事件不会重置计时。

### 单次任务的限制

以下默认值适用于结构化 HTTP 任务，省略字段即可采用默认值。所有数值均为整数。`GET /api/document/get_options` 的 `options` 返回后端任务选项，`limits` 返回当前服务器的上传和下载额度。

| 参数 | 默认值 | 含义 |
| --- | ---: | --- |
| `uploadMiB` | 2048 | 非空文件的最大体积，按实际字节数计算，表单封装另计 |
| `downloadMiB` | 2048 | 任务资源合计和单次下载文件的大小上限，ZIP 包括文档内容和目录 |
| `options.maxPages` | 2000 | 本次选中页数上限，`pageRange` 含起止页 |
| `options.maxAssets` | 0 | 插图数量上限，0 表示不限张数 |
| `options.maxAssetMiB` | 随下载额度 | 插图合计上限，有效值取该参数与下载额度中的较小值 |
| `taskTimeoutSeconds` | 3600 | 任务执行秒数，优先于 `options.taskTimeoutSeconds` |

在「全局设置 → 服务」的高级设置中可分别修改服务器的上传和下载额度。请求可以降低单次额度，不能超过服务器设置。1 MiB 为 1,048,576 字节。上述设置不会修改桌面端的文档解析参数。

成功返回：

```json
{"code": 100, "data": "不透明任务ID", "jobId": "不透明任务ID"}
```

服务按上传和下载额度预留任务空间，执行后按实际文件大小结算。任务数或临时空间不足时返回错误。请为上传文件、临时页面和下载归档留出磁盘空间。导出的插图使用 JPEGli Q95 编码。

## 状态、部分结果与取消

`POST /api/document/result`：

```json
{"jobId": "上传返回的任务ID", "includeResult": true}
```

响应包含 `state`、`stage`、`warnings`、`completedPages`、`result` 与已完成的 `partialPages`。

状态包括：

- `queued`：等待执行。
- `running`：正在初始化或解析。
- `succeeded`：完成，可能正常无内容。
- `partial`：仅部分页、区域或资源完成，必须检查警告。
- `failed`：失败且没有可用部分结果。
- `cancelled`：取消完成，已完成的部分结果仍可读取。

`code=100` 表示读取任务成功，不能仅凭它认定整份文档解析成功。必须检查状态和警告。

`POST /api/document/cancel` 接受相同的 `jobId`，只取消该任务，不终止其他 GUI/HTTP 任务。取消返回前后的状态以查询接口为准；后端退出与资源租约释放完成前，不删除仍可能在使用的输入。

## 下载与图片资源

`POST /api/document/download`：

```json
{"jobId": "上传返回的任务ID", "format": "zip"}
```

| `format` | 结果 |
| --- | --- |
| `md` | `document.md`，UTF-8 Markdown |
| `json` | 结构化结果，包含版面块和资源信息 |
| `zip` | `document.md`、`document.json` 和图片资源，归档内使用相对路径 |
| `txt` | 旧客户端兼容，与 `md` 字节相同，MIME 为 `text/plain`，文件名为 `document.md.txt` |

本接口不提供 CSV、JSONL 或 PDF 下载。需要按页处理时可读取结果中的逐页数据。需要文字版 PDF 保留插图时，请使用[桌面端文档解析](../PDF_EXPORT.md)。

结束后可下载完整或部分结果，正文不混入警告。仅完成部分页时，Markdown 按原页号排序导出；JSON 保留部分标记和逐页结果。ZIP 内 Markdown 和 JSON 的资源地址均改为归档内的相对路径。结果中的 `text` 字段及旧接口 `format=text` 仍保留，不受文件格式迁移影响。

结果中的图片通过 `/api/document/assets/<jobId>/<assetId>` 返回。资源 ID 由宿主为当前任务生成，不接受客户端本地路径，不开放其他任务或模型目录。未知资源返回 404。

仅本进程登记、已经结束且无人使用的任务目录会按保留期回收。不会在服务器启动时清空整个 `temp_doc`，也不会清理用户模型、配置或未知历史数据。

## 旧接口兼容

`/api/ocr` 和旧 `/api/doc/*` 的既有响应结构保留。旧文档通过 multipart 表单的 `backendId` 字段指定后端，`json` 仍为既有扁平 options。显式指定已退役的 `win32_PaddleOCRv6_CPU` 或 `win32_PaddleOCRv6_CUDA` 会返回 `UNSUPPORTED_CAPABILITY`，不会静默换到 WinML。

旧 `/api/doc/*` 仍是分页渲染/提图后执行文字 OCR，不返回这里的版面、表格、公式与结构化资源协议。旧 `ocr.preset` 只在 HTTP 兼容边界展开，不恢复 GUI 的识别预设。
