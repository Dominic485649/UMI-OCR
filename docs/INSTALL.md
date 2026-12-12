# 安装、更新与迁移

[手册目录](README.md)　/　安装　→　[第一次识别](USER_GUIDE.md)

适用于 Windows 10 / 11 x64。本体自带运行环境，文字识别由插件提供。**只需要提取图片文字，安装本体和 PP-OCR 即可。** 二维码和已有文本的提取可以独立使用。

![从本体到第一次识别](images/3.2/start-zh.svg)

## 在线安装

1. 打开[本体 v3.2.3](https://github.com/Dominic485649/UMI-OCR/releases/tag/v3.2.3)，在 **Assets** 下载 `Umi-OCR_v3.2.3_Windows_x64.tar.xz`。完整解开 `.xz` 和 `.tar` 两层，放入有写权限的空目录。确认 `Umi-OCR.exe` 与 `UmiOCR-data` 在同一级目录，双击启动。
2. 看「新标签页」右侧的「当前版本」。在所需插件旁点 **下载安装**，检查「组件更新」中的勾选项。程序会重启，确认前先导出需要保存的结果。
3. 重启后检查插件旁的版本号。打开「截图OCR」粘贴一张图。如果识别速度或设备不合适，前往「全局设置 → 插件管理」调整推理设备。

![干净安装的工作台。右侧两行插件均为未安装，可直接点击下载安装](images/3.2/install.png)

| 用途 | 选择 | 准备工作 |
| --- | --- | --- |
| 截图、批量图片、常规 PDF | [PP-OCR 3.2.1](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/ppocr-v3.2.1) | 完整包含模型。支持 CPU 或 DirectML GPU，设备错误时可手动改用 CPU。 |
| 版面解析、图表、图文 PDF | [PaddleOCR-VL 3.2.4](https://github.com/Dominic485649/UMI-OCR_plugins/releases/tag/paddlevl-v3.2.4) | 需要支持 CUDA 的 NVIDIA 显卡与驱动、配套 GPU 运行库以及 [VL 1.8 和 V4 模型](MODEL_DOWNLOADS_VL18.md)。 |

两个插件可以共存。在 OCR 页的「识别模型」切换文字识别后端。使用 VL 的「文档解析」还需[启用任务页](UI_UNLOCK.md)。系统 WebView2 用于富预览，缺少它时仍可查看和导出 Markdown 源码。

## 离线安装

在联网电脑上下载本体，并为每个插件各建一个文件夹。下列文件取自上表中各自的发布页，**保留原文件名和压缩格式**。两个 `release.json` 的内容不同，务必分开放。

```text
离线安装/
├─ Umi-OCR_v3.2.3_Windows_x64.tar.xz
├─ PP-OCR/
│  ├─ release.json
│  └─ Umi-OCR-Plugin_PPOCR_v3.2.1_Windows_x64.tar.xz
└─ PaddleOCR-VL/
   ├─ release.json
   ├─ Umi-OCR-Plugin_PaddleVL_v3.2.4_Windows_x64.tar.xz
   └─ Umi-OCR-Plugin_PaddleVL_v3.2.4_Windows_x64_gpu.tar.xz
```

1. 按每个发布页的 `SHA256SUMS.txt` 核对文件。只使用 PP-OCR 时可省略整个 PaddleOCR-VL 文件夹。使用 VL 时，另带[三项模型](MODEL_DOWNLOADS_VL18.md#手动导入)。
2. 在目标电脑上解压本体并启动，在「当前版本 → 离线安装」中**选择插件的 `release.json`**。安装器会从同目录读取压缩包。重启后可继续安装另一个插件。
3. 安装 VL 后，查看「VL 运行库」一行。缺失时可用「下载」，已有文件时用「校验修复」。离线修复点「导入」，这次直接选择**同一 VL 版本**的 `_gpu.tar.xz`。随后配置模型。

![已装好两款插件的工作台，版本号分开显示，VL 运行库可校验或导入](images/3.2/home-zh.png)

## 更新现有版本

- **3.2.1 及以后**　在「当前版本」点击「检查更新」。有兼容更新时看版本旁的红点，再点「点击更新」。启动时的自动检查间隔超过 6 小时，安装需要确认。各组件独立升级，版本号可以不同。
- **只更新插件**　PP-OCR 安装与更新使用同一个完整包。VL 会优先复用校验通过的运行库。升级前备份外部模型和设置，保留原路径。VL 1.6 用户另看[模型迁移](MODEL_DOWNLOADS_VL18.md#从旧模型迁移)。
- **程序文件冲突**　先退出软件，备份提示中列出的本地修改，移出冲突文件后再试。不要清空整个安装目录，尤其要保留 `UmiOCR-data/.settings`、模型以及自己添加的文件。

## 从 3.2.0 迁移

1. 备份原安装目录，退出旧版。在另一个空目录安装新版，并装齐原来使用的插件，再正常退出新版。
2. 在**新目录**打开 PowerShell，运行下面的命令。选择**旧安装目录**，核对路径后确认。

   ```powershell
   .\UmiOCR-data\runtime\python.exe -I -B .\UmiOCR-data\updater.py migrate
   ```

3. 迁移完成后继续使用原目录。检查插件版本、模型路径和推理设备，再用一页样例试跑。

[图文操作指南](USER_GUIDE.md) · [下载与导入模型](MODEL_DOWNLOADS_VL18.md) · [常见问题](USER_GUIDE.md#常见问题)
