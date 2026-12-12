# Umi-OCR 使用手册

[返回首页](../README.md)　·　[下载安装包](https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3)　·　[查看新版界面](UI_SHOWCASE.md)

第一次使用，先[安装本体和 PP-OCR](INSTALL.md)。已经能识别图片，想把一本带插图的扫描件整理成电子书，直接看[文档解析](USER_GUIDE.md#文档解析)和[两种 PDF 的区别](PDF_EXPORT.md)。

[![在本地对照原稿和解析出的图文](images/3.2/preview-zh.png)](UI_SHOWCASE.md)

## 按任务查找

| 我想做什么 | 入口 | 继续阅读 |
| --- | --- | --- |
| 在没有网络的电脑上安装 | 新标签页 → 当前版本 → 离线安装 | [需要带走的文件](INSTALL.md#离线安装) |
| 从截图、照片、长图里提取文字 | 截图OCR、批量OCR | [校对与批处理](USER_GUIDE.md#图片识别) · [PP-OCRv6 参数](SETTINGS_PP_OCRV6.md) |
| 提取 PDF 原文或跳过页眉页脚 | 批量文档 | [页码、忽略区域和保存位置](USER_GUIDE.md#批量文档) |
| 保留表格、公式、插图和阅读顺序 | 文档解析 | [VL 1.8 模型](MODEL_DOWNLOADS_VL18.md) · [启用界面](UI_UNLOCK.md) |
| 搜索插图里的文字 | 文档解析 → 导出 | [实际导出对比与排查](PDF_EXPORT.md) |
| 从脚本调用识别 | 全局设置 → 服务 | [命令行](README_CLI.md) · [HTTP 路由选择](http/README.md) |
| 扫码或生成码图 | 二维码 | [界面示例](UI_SHOWCASE.md#二维码) · [二维码 API](http/api_qrcode.md) |

## 开发与版本

本手册对应 Windows x64 本体 **3.2.3**、PP-OCR **3.2.1** 和 PaddleOCR-VL **3.2.4**。开发分支独有的改动在[更新日志](../CHANGE_LOG.md)单列。仍使用 VL 插件 3.2.1 的用户请看 [VL 1.6 与 V3 旧版指南](MODEL_DOWNLOADS.md)。

- **接入应用**　[图片 OCR](http/api_ocr.md) · [普通文档 OCR](http/api_doc.md) · [结构化文档解析](http/api_document.md) · [命令行转发](http/argv.md)
- **开发插件**　[Host API 2.11](PLUGIN_API.md) · [插件仓库](https://github.com/Dominic485649/UMI-OCR_plugins) · [构建与校验](BUILD_WINDOWS_WINML.md)
- **项目资料**　[对应源码](../SOURCE-CODE.md) · [组合发行许可](../LICENSES/COMBINED_DISTRIBUTION.md) · [作者与译者](ACKNOWLEDGEMENTS.md) · [问题反馈](https://github.com/Dominic485649/UMI-OCR/issues)
