# 普通文档 OCR 与 PDF

[HTTP 手册](README.md)　·　[图片 OCR](api_ocr.md)　·　[普通文档](api_doc.md)　·　[结构化文档](api_document.md)　·　[二维码](api_qrcode.md)　·　[命令行](argv.md)

这个流程与桌面端「批量文档」对应。需要标题层级、表格或插图资源时，转到[结构化文档接口](api_document.md)。

查询选项可用 `GET /api/doc/get_options?backendId=current`。上传时可将 `backendId` 作为与 `file`、`json` 并列的表单字段传入。`json` 仍为扁平的参数字典，不需要再包一层 `options`。

`json` 可设置 `maxPages`（默认 2000）、`uploadMiB` 和 `downloadMiB`（默认各 2048）。上传与下载的服务端上限可在「全局设置 → 服务」的高级设置中分别调整。请求可在此范围内指定更小的额度。`pageList` 和连续页范围均按实际选择页数检查。

<a id="/api/doc"></a>

---

## 文档识别流程

调用文档识别的流程为：

- 准备工作：开发之前，先查询确认一下参数。👉 [说明](#/api/doc/get_options)
- 第1步：上传要识别的文件，获取任务ID。👉 [说明](#/api/doc/upload)
- 第2步：通过ID，轮询任务状态，直到OCR任务结束。👉 [说明](#/api/doc/result)
- 第3步：生成目标文件（如双层可搜索PDF），获取下载链接。👉 [说明](#/api/doc/download)
- 第4步：下载目标文件。👉 [说明](#/api/doc/download/id)
- 第5步：清理任务。👉 [说明](#/api/doc/clear)

### 运行示例

- [Python 示例](api_doc_demo.py) 需要 `requests`。保存脚本后运行 `python api_doc_demo.py "示例.pdf"`，默认使用本机 1224 端口。可用 `--base-url http://127.0.0.1:端口` 指定实际服务。结果保存到运行目录下的 `download/`，下载完成自动清理任务。
- [网页示例](api_doc_demo.html) 保存到本机后用浏览器打开，填写本地服务地址和待识别文件。完成后先下载 PDF，再点「Stop/Clear Task」清理。

<a id="/api/doc/get_options"></a>

---

## 准备工作：参数查询

> 在不同的情况下（比如使用不同的OCR引擎插件）， **第1步-上传文件** 时可以传入不同的参数。   
> 通过 **参数查询接口** ，可以获取所有参数的定义、默认值、可选值等信息。   
> 你可以调用查询接口来确认信息，也可以通过查询接口返回的字典来自动化生成前端UI。   


URL：`/api/doc/get_options`

例：`http://127.0.0.1:1224/api/doc/get_options`

### 0.1. 请求格式

方法：`GET`

### 0.2. 响应格式

返回一个json字符串，记录 **[文档上传接口](#/api/doc/upload)** 的参数定义。

<details>
<summary>PP-OCRv6 Windows ML 与文档任务主要返回项示例（点击展开）</summary>

```json
{
    "ocr.detModel": {"type":"enum", "default":"PP-OCRv6_medium"},
    "ocr.recModel": {"type":"enum", "default":"PP-OCRv6_medium"},
    "ocr.docOrientation": {"type":"boolean", "default":true},
    "ocr.undistort": {"type":"enum", "default":"on"},
    "ocr.textlineOrientation": {"type":"enum", "default":"on"},
    "ocr.longSide": {"type":"number", "default":4000},
    "ocr.recBatchSize": {"type":"number", "default":6},
    "ocr.scoreThreshold": {"type":"number", "default":0.45},
    "tbpu.parser": {"type":"enum", "default":"multi_para"},
    "tbpu.ignoreArea": {"type":"var", "default":[]},
    "tbpu.ignoreRangeStart": {"type":"number", "default":1},
    "tbpu.ignoreRangeEnd": {"type":"number", "default":-1},
    "pageRangeStart": {"type":"number", "default":1},
    "pageRangeEnd": {"type":"number", "default":-1},
    "pageList": {"type":"var", "default":[]},
    "password": {"type":"text", "default":""},
    "doc.extractionMode": {"type":"enum", "default":"mixed"}
}
```

实际响应还包含 `title`、`toolTip`、`optionsList`、范围和高级标记，应以运行中程序的查询结果为准。

</details></br>

上述返回值中，每个参数有这些属性：

- `title`：参数名称。
- `toolTip`：参数说明。
- `default`：默认值。
- `type`：参数值的类型，具体如下：
  - `enum`：枚举。参数值必须为 `optionsList` 中某一项的 `[0]` 。
  - `boolean`：布尔。参数值必须为 `true/false` 。
  - `text`：字符串。
  - `number`：数字。如果属性`isInt==true`，那么必须为整数。
  - `var`：特殊类型，具体见 `toolTip` 的说明。

所有参数都是可选的。任一参数不填时，将被设为默认值。

<a id="/api/doc/get_options/table"></a>
对上述参数的完整解释：

| 键                      | 默认值                        | 类型/范围 | 说明 |
| ----------------------- | ----------------------------- | --------- | ---- |
| `ocr.preset`（仅旧输入兼容） | 不传则不展开 | `speed` / `balanced` / `accuracy` / `custom` | 当前查询不返回此项，GUI 不显示；前三种旧值覆盖受管字段，自定义参数请用 `custom` 或不传。 |
| `ocr.detModel`          | `"PP-OCRv6_medium"`           | 固定枚举 | 当前 PP-OCRv6 Windows ML 插件固定使用 medium 检测模型。 |
| `ocr.recModel`          | `"PP-OCRv6_medium"`           | 固定枚举 | 当前 PP-OCRv6 Windows ML 插件固定使用统一多语言模型，不提供识别语言包参数。 |
| `ocr.docOrientation`    | `true`                        | 布尔 | 文档方向分类。 |
| `ocr.undistort`         | `"auto"`                      | `off` / `auto` / `on` | 文档任务的 `auto` 启用 UVDoc 去扭曲。 |
| `ocr.textlineOrientation` | `"on"`                     | `off` / `auto` / `on` | 文本行方向分类。 |
| `ocr.longSide`          | `4000`                        | 640-8000 整数 | 提高改善大图小字质量，但增加耗时、显存和内存。 |
| `ocr.recBatchSize`      | `6`                           | 1-64 整数 | 提高增加吞吐和显存/内存。 |
| `ocr.scoreThreshold`    | `0.45`                        | 0-1 数字 | 提高减少误识别，但可能漏掉低对比文字。 |
| `tbpu.parser`           | `"multi_para"`                | 查询接口枚举 | 排版解析方案。 |
| `tbpu.ignoreArea`       | `[]`                          | 嵌套整数列表                                                                                                                                                                                                         | 忽略区域：处于任意一个忽略区域内的OCR文本块将被舍弃。每个忽略区域用矩形坐标`[[左上角x,y],[右下角x,y]]`表示。总列表中可存放多个忽略区域，示例：`[[[0,0],[100,50]], [[10,100],[110,150]]]`      |
| `tbpu.ignoreRangeStart` | `1`                           | 整数                                                                                                                                                                                                                 | 忽略区域生效的页数范围起始。从1开始。                                                                                                                                                         |
| `tbpu.ignoreRangeEnd`   | `-1`                          | 整数                                                                                                                                                                                                                 | 忽略区域生效的页数范围结束。可以用负数`-X`表示倒数第X页。                                                                                                                                     |
| `pageRangeStart`        | `1`                           | 整数                                                                                                                                                                                                                 | OCR的页数范围起始。从1开始。                                                                                                                                                                  |
| `pageRangeEnd`          | `-1`                          | 整数                                                                                                                                                                                                                 | OCR的页数范围结束。可以用负数`-X`表示倒数第X页。                                                                                                                                              |
| `pageList`              | `[]`                          | 整数列表                                                                                                                                                                                                             | 页数列表：可指定单个或多个页数。例：`[1,2,5]`表示仅对第1、2、5页进行OCR。如果与页数范围（pageRangeStart、pageRangeEnd）同时填写，则 pageList 优先。                                           |
| `password`              | `""`                          | 字符串                                                                                                                                                                                                               | 若要识别加密的文档，则需填写文档密码。                                                                                                                                                        |
| `doc.extractionMode`    | `"mixed"`                     | 枚举，可选值为字符串： `mixed`、 `fullPage`、 `imageOnly`、 `textOnly`                                                                                                                                               | 内容提取模式：若一页文档既存在图片又存在文本，如何进行处理。可选值的含义依次为：`混合OCR/原文本`、`整页强制OCR`、`仅OCR图片`、`仅拷贝原有文本`                                                |


对于上述参数示例，可以组装出以下的设置字典，最终这些设置将在 **第1步：上传待识别文档** 时发送给服务器：

```json
{
    "ocr.preset": "custom",
    "ocr.docOrientation": true,
    "ocr.undistort": "on",
    "ocr.textlineOrientation": "on",
    "ocr.longSide": 4000,
    "ocr.recBatchSize": 6,
    "ocr.scoreThreshold": 0.45,
    "tbpu.parser": "multi_none",
    "tbpu.ignoreArea": [[[0,0],[100,50]], [[10,100],[110,150]], [[200,50],[300,80]]],
    "pageRangeStart": 1,
    "pageRangeEnd": 10,
    "doc.extractionMode": "fullPage"
}
```

### 0.3. 参数查询 示例代码

<details>
<summary>JavaScript 示例：（点击展开）</summary>

```javascript
const url = "http://127.0.0.1:1224/api/doc/get_options";
fetch(url, {
        method: "GET",
        headers: { "Content-Type": "application/json" },
    })
    .then(response => response.json())
    .then(data => { console.log(data); })
    .catch(error => { console.error(error); });
```

</details>

<details>
<summary>Python 示例：（点击展开）</summary>

```python
import json, requests

response = requests.get("http://127.0.0.1:1224/api/doc/get_options")
res_dict = json.loads(response.text)
print(json.dumps(res_dict, indent=4, ensure_ascii=False))
```

</details></br>

手动调用：
- 确保 Umi-OCR 已在运行。
- 浏览器访问 http://127.0.0.1:1224/api/doc/get_options
- 使用浏览器的 JSON 查看功能，或用上方 Python 示例在本机格式化结果，不需要上传到第三方网站。

<a id="/api/doc/upload"></a>

---

## 第1步：上传待识别文档

上传一个文档文件（及配置参数），启动识别任务，返回任务ID。

URL：`/api/doc/upload`

例：`http://127.0.0.1:1224/api/doc/upload`

### 1.1. 请求格式

方法：`POST`

参数：表单 `formData` ，具有两个键值：

- **file** ：必填。要上传的文件。
- **json** ：可选。设置参数字典（json字符串），详情见 [查询接口](#/api/doc/get_options/table) 。



<details>
<summary>JavaScript 示例：（点击展开）</summary>

```JavaScript
    const fileInput = document.getElementById('file_path').files[0]; // 文件对象
    const missionOptions = { // 配置参数字典
        "doc.extractionMode": "mixed",
    };
    // 必须要将字典转换为json字符串
    const missionOptionsJSON = JSON.stringify(missionOptions)
    // 组装表单
    const formData = new FormData();
    formData.append('file', fileInput);
    formData.append('json', missionOptionsJSON);

    let response = await fetch("http://127.0.0.1:1224/api/doc/upload", {
        method: 'POST',
        body: formData
    });
```

</details>

### 1.2. 响应格式

返回json字符串，内容为一个字典，键值为：

- **code** ：（int）任务状态码。`100`为上传成功，其余为失败。
- **data** ：（string）如果上传成功，则为任务ID。失败，则为失败原因。

<a id="/api/doc/result"></a>

---

## 第2步：查询任务状态

传入任务ID，返回任务的当前执行状态（进行中/已完成）和识别文本。

URL：`/api/doc/result`

例：`http://127.0.0.1:1224/api/doc/result`

### 2.1. 请求格式

方法：`POST`

参数： json字符串，内容为一个字典，键值为：

- **id** ：必填，字符串。文件上传接口执行成功后，返回的任务ID。
- **is_data** ：布尔值。非必填。
  - `true` ：返回值中包含识别结果。
  - `false` （默认）：返回值中不包含识别结果，只有简略的任务状态信息。
- **is_unread** ：布尔值。非必填。
  - `true` （默认）：返回未读过的识别结果条目。
  - `false` ：返回全部识别结果条目。
- **format** ：字符串。非必填。
  - `"dict"` （默认）：以字典形式返回详细的识别结果。
  - `"text"` ：以字符串形式返回识别结果文本。

### 2.2. 响应格式

返回json字符串，内容为一个字典，键值为：

- **code** ：（int）任务状态码。`100`为查询成功，其余为失败。
- **data** ：（string）如果查询失败，则为失败原因。如果查询成功且`is_data=true`，则为识别内容。如果查询成功且`is_data=false`，则为空数组。

以下内容只有 `code==100` 时才存在：

- **processed_count** ：（int）已经识别完的页数。
- **pages_count** ：（int）总页数。
- **is_done** ：（boolean）`true`表示任务已结束（state可能为`success`或`failure`），`false`表示任务仍在进行中。
- **state** ：（string）任务状态。值的含义：`waiting` 任务排队中，`running` 任务进行中，`success` 任务成功，`failure` 任务失败。
- **message** ：（string）只有 `state=="failure"` 才存在此项，表示任务失败的原因。注意，就算任务失败，仍可能通过 `data` 获取已完成的部分任务结果。

<a id="/api/doc/download"></a>

---

## 第3步：获取结果下载链接

必须在任务成功结束后才能调用，即第2步查询得知 `is_done==true && state=="success"` 。

传入任务ID和目标文件类型，生成目标文件，返回目标文件的下载链接。

URL：`/api/doc/download`

例：`http://127.0.0.1:1224/api/doc/download`

### 3.1. 请求格式

方法：`POST`

参数： json字符串，内容为一个字典，键值为：

- **id** ：必填，字符串。任务ID。
- **file_types** ：数组，每一项为字符串。只填写一个值时，返回单个文件的下载链接。填写多个值时，返回单个zip压缩包下载链接，其中打包了多个文件。
    - `"pdfLayered"` （默认）：双层可搜索PDF。
    - `"pdfOneLayer"` 输出单层纯文字 PDF。保留整页原图请选 `"pdfLayered"`。VL 的[保留插图文字版](../PDF_EXPORT.md)由桌面端文档解析单独导出。
    - `"md"` ：Markdown 图文文件，推荐使用。
    - `"txt"`、`"txtPlain"` ：仅供旧客户端兼容。自 3.1.2 起，两者都是与 `md` 相同的 UTF-8 Markdown，扩展名为 `.md.txt`，不再生成另一份纯文本；同时请求这两个别名只生成一个兼容文件。
    - `"jsonl"` ：与 `result` 接口， `format="dict"` 的格式类似。每行为一个json对象。
- **ignore_blank** ：布尔值。是否忽略空页（没有文字的页数）。
  - `true` （默认）：如 Markdown、JSONL 等文件中，会跳过空页。
  - `false` ：不跳过空页，文件中空页的内容记为空字符串。

**从 3.2.3 起，`file_types` 不再接受 `"csv"`。** 混合请求也会整体返回业务码 `203`，不会只跳过不支持的部分。需要图文加逐页数据时，使用下例，并逐行读取 JSONL 文件。

```json
{
    "id": "上传返回的任务ID",
    "file_types": ["md", "jsonl"],
    "ignore_blank": false
}
```

### 3.2. 响应格式

返回json字符串，内容为一个字典，键值为：

- **code** ：（int）任务状态码。`100`为成功生成目标文件，其余为无法生成目标文件。
- **data** ：（string）如果成功，则为下载链接。如果失败，则为失败原因。
- **name** ：（string）只有成功时才存在此项。下载链接对应的文件名。

<a id="/api/doc/download/id"></a>

---

## 第4步：通过链接下载结果文件

第3步获取的下载链接，可通过get请求下载，或者直接用浏览器打开下载。

链接中类似id的部分， **不是** 任务ID。 **不能** 通过任务ID拼接出下载链接。

<a id="/api/doc/clear"></a>

---

## 第5步：任务清理

在URL中拼接任务ID，清理对应的任务。

URL：`/api/doc/clear/<id>`

例：`http://127.0.0.1:1224/api/doc/clear/cbe2f874-84a9-48b4-a6c0-9157245f7bae`

### 5.1. 请求格式

方法：`GET`

### 5.2. 响应格式

返回json字符串，内容为一个字典，键值为：

- **code** ：（int）状态码。`100`为清理成功，其余为清理失败（或者不存在对应任务）。
- **data** ：（string）原因。

### 5.3. 清理时机

先保存输出，再请求清理。清理成功后服务器删除该任务的临时文件，原来的查询和下载链接也随之失效。

- 任务仍在执行时，清理请求先发起取消，暂时保留后端可能正在使用的输入。等待任务结束再调用清理接口，检查返回的 `code`。
- 当前进程每 30 分钟检查一次已结束的任务，回收完成超过 24 小时的任务。这个时间从任务结束起算。重启时不会清空所有历史临时目录。
