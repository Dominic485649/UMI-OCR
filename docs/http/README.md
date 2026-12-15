# HTTP 接口手册

[手册目录](../README.md)　·　[命令行](../README_CLI.md)　·　[安装识别插件](../INSTALL.md)

适用于 Umi-OCR 3.2.4。先从「全局设置 → 服务」核对实际端口。下面以默认的 `http://127.0.0.1:1224` 为例。

## 按输出选择接口

| 任务 | 起点 | 可以得到什么 |
| --- | --- | --- |
| [图片 OCR](api_ocr.md) | `POST /api/ocr` | 文字块、坐标或纯文本 |
| [普通文档 OCR](api_doc.md) | `POST /api/doc/upload` | 逐页结果，以及双层 PDF、纯文字 PDF、Markdown、JSONL |
| [结构化文档](api_document.md) | `POST /api/document/upload` | 版面结构、表格和图片资源，可下载 Markdown、JSON、ZIP |
| [识别或生成码图](api_qrcode.md) | `POST /api/qrcode`，传入 `base64` 或 `text` | 解码结果或生成的码图，不需要 OCR 插件 |
| [转发命令](argv.md) | `/argv` | 向本机正在运行的实例发送命令 |

**迁移提示**　`/api/doc/download` 已移除 CSV。`file_types` 包含 `"csv"` 会使整个请求返回业务码 `203`，即使还选了其他格式。可改用 `["md", "jsonl"]`。VL 生成的[保留插图的文字版 PDF](../PDF_EXPORT.md) 由桌面端导出。

## 第一次调用

在 PowerShell 查看可用能力，再查询要使用的接口。只需运行所需的查询。

```powershell
$base = "http://127.0.0.1:1224"
Invoke-RestMethod "$base/api/backends"
Invoke-RestMethod "$base/api/ocr/get_options?backendId=current"
Invoke-RestMethod "$base/api/doc/get_options?backendId=current"
Invoke-RestMethod "$base/api/document/get_options?backendId=current"
```

图片 OCR 和普通文档使用 `ocr` 能力。结构化接口需要 `document` 能力和[完整的 VL 模型](../MODEL_DOWNLOADS_VL18.md)，可独立于文档解析任务页使用。`backendId=current` 在接收任务时选定当前后端。显式指定其他已启用后端只影响本次请求。`options` 在能力默认值上叠加，截图页自定义参数不会自动带入。

## 基础说明

图片 OCR 与二维码读取接受 Base64 图片，支持 JPEG、PNG、AVIF、WebP、JPEG XL、JPEG XR/WDP/HDP、BMP 和 TIFF，仍会校验实际解码内容和资源预算，不仅检查扩展名。

在“全局设置 → 服务”中开启 HTTP，缺省为 **开启、127.0.0.1:1224**；已有安装沿用保存的配置，端口占用时实际端口可能递增。普通 API **没有 API token、密码认证或 TLS**，并返回宽松 CORS 头；不要直接暴露到不可信网络。把主机改为 **任何可用地址（0.0.0.0）** 会扩大暴露面。

`/argv` 另有本机环回地址和浏览器 Origin 同源检查，非环回返回 `401`，不满足 Origin 检查返回 `403`；它不是独立认证机制，也不能据此宣称已防护 DNS rebinding 或所有浏览器攻击。UI 解锁不属于 HTTP 安全凭据。模型下载不改变 HTTP 启停、监听或鉴权配置。

### 请求与排队

1. 退出软件时，当前正在处理的HTTP请求会被中断。
2. HTTP 连接由有限线程服务处理，共享连接许可上限为 16；socket I/O 超时为 30 秒，不等于模型任务总超时。重型任务仍受后端队列与共享执行许可限制，不要用并发请求绕过队列或显存预算。
3. 遇到 `ECONNREFUSED`、超时或 HTTP 错误时，先检查服务开关、实际监听端口、应用状态和日志。不要无条件重试文档上传等会创建新任务的请求，以免重复提交。

---

## 服务基础路由

| 方法 | 路径 | 响应 |
| --- | --- | --- |
| GET | `/`、`/umiocr` | 返回当前应用名称。 |
| OPTIONS | 任意路径 | CORS 预检响应 `204`，不会执行对应路径的 GET 或 POST 操作。 |

当前 CORS 响应使用 `Access-Control-Allow-Origin: *`、`Access-Control-Allow-Headers: *` 和 `Access-Control-Allow-Methods: GET, POST, PUT, OPTIONS`。服务按声明的 `Content-Length` 对超过 **100 MiB（104,857,600 字节）** 的请求返回 `413`；Base64 编码后的体积计入该值。这不是对所有无长度、分块请求及解码后占用的统一验收保证，具体接口还可能有更小的上传、像素、页数和结果预算。
