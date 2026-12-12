# 看图认识 Umi-OCR

[手册目录](README.md)　/　实机图集　·　[按步骤操作](USER_GUIDE.md)

下图来自 Windows x64 本体 **3.2.3**，搭配 **PP-OCR 3.2.1** 和 **PaddleOCR-VL 3.2.4**。示例图片、活动海报和《一滴水的旅行》为本次演示制作。点击图片可放大。

## 新标签页

左侧按任务打开功能，右侧查看组件版本与运行库状态。第一次安装时，插件行显示「下载安装」。从这里也能进入插件管理。

[![已安装两个插件的工作台](images/3.2/home-zh.png)](images/3.2/home-zh.png)

| English | 日本語 |
| --- | --- |
| ![English workbench](images/3.2/home-en.png) | ![日本語の新規タブ](images/3.2/home-ja.png) |

[安装插件](INSTALL.md) · [配置推理设备](SETTINGS_PP_OCRV6.md)

## 截图与批量识别

把活动海报拖入「截图OCR」，左边可以核对文字位置，右边保留识别记录。需要处理整组图片时用「批量OCR」，在开始前选好保存位置。

![PP-OCR 实际识别一张活动海报](images/3.2/ocr.png)

| 导入文件和设置输出 | 完成后按文件查看记录 |
| --- | --- |
| ![四张本地活动海报和保存选项](images/3.2/batch-options.png) | ![批量结果列表和识别记录](images/3.2/batch.png) |

## 文档解析

把同一页原稿与 Markdown 对照阅读。浅色和深色主题下，原图和插图保留各自的颜色。点「结构块」可检查标题、正文、插图及表格的分类。

![深色主题中的原图和 WebView2 预览](images/3.2/preview-dark.png)

| 查阅版面块 | 导出带插图的文字版 PDF |
| --- | --- |
| [![图片区域与文字标注](images/3.2/blocks.png)](images/3.2/blocks.png) | [![导出设置中同时选中两种 PDF](images/3.2/document-options.png)](PDF_EXPORT.md) |

[配置 VL 1.8](MODEL_DOWNLOADS_VL18.md) · [启用任务页](UI_UNLOCK.md) · [比较 PDF 输出](PDF_EXPORT.md)

## 二维码

二维码页可从图片读取码值，也可输入文字生成码图。本例编码的是[本项目首页](https://github.com/Dominic485649/UMI-OCR)。

![二维码页生成的项目网址及右侧参数](images/3.2/qr.png)

图中 OCR 输入来自本地文件。截图用于演示软件操作，不覆盖桌面捕获、HDR 和混合缩放多屏等设备测试。
