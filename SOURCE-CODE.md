# 3.2.2 源码与依赖

本体源码位于 [UMI-OCR](https://github.com/Dominic485649/UMI-OCR)，插件源码位于 [UMI-OCR_plugins](https://github.com/Dominic485649/UMI-OCR_plugins)。各组件对应源码见各自发布标签。本体提供共享的 [zimg 3.0.6](https://github.com/sekrit-twc/zimg/tree/release-3.0.6) Spline36，桥接代码和锁定构建步骤见本体 build/windows/Build-Spline.ps1。Windows x64 共用 Python 3.15.2，Host API 2.11。下载与构建输入见本体 build/portable-windows.lock、插件 portable-windows.lock 和原生依赖锁。可用同版本 PyPI 项目页查阅 wheel 的上游源码链接。

PDF 使用 PyMuPDF 1.28.2 官方 wheel，包含 MuPDF 1.28.2 原生库和上游声明。按项目约定原样分发，未作专项核验或许可处理。VL 使用 WinML、llama.cpp 和提取自 PaddleX 的文档处理代码。来源和修改记录见插件 doc_core/UPSTREAM.json。完整 PaddleX 和 PaddlePaddle 不属于运行依赖。保留原有适用的第三方来源记录，历史归档摘要不适用于本轮。

---

## 以下为 3.2.0 历史记录

# 3.2.0 对应源码与分发方式

本体、PP-OCR Windows ML 和包含适配器及运行依赖的 PaddleVL 安装包均为 3.2.0。运行包和源码材料分开保存；运行包保留其必需文件、许可与获取源码的说明。

项目源码快照和逐路径摘要核对记录见 [3.2.0 精简快照](build/audit/winml-320-cutover-r1/source-review-clean-20261129-r1/README.md)。该快照从原验收源码精简，保留了原验收映射中的 315 个源码成员；原快照 ZIP 已删除，原验收摘要不能用于声称精简包字节相同。Windows ML Worker 使用的通用 manifest 已迁至当前 Worker 目录，快照中的原路径保持原始构建输入。

本轮核对并保留了部分当前安装使用的第三方源码和构建输入，以及 PaddleVL 内置 llama.cpp 运行时对应的已核验来源材料。项目快照不代表完整第三方对应源码已经验收：PyMuPDF 1.28.0 官方 wheel 报告使用 MuPDF 1.29 原生核心，该二进制的准确源码和构建来源仍未确认。不能把 PyMuPDF 绑定源码、实验快照或版本号当成其原生核心来源证明。

## 分发与许可

原 Umi-OCR 的 MIT 许可与署名见 `LICENSE`；本 fork 新增或修改部分及 PyMuPDF 组合发行的条款见 `COPYING`。模型和第三方组件各自适用其许可，相关声明见 `LICENSES`。

若公开分发，须在运行包的交付位置清晰、免费地提供与实际二进制匹配的对应源码、修改、构建及安装信息，并单独完成第三方和模型的许可及来源核验。本地构建和测试通过不等于公开发行已获批准。

默认运行包不含私有 UI 解锁 DLL；本地私有组件和用户数据不属于公开源码集。当前本地交付的构建与重装步骤见 [Windows ML 构建说明](docs/BUILD_WINDOWS_WINML.md)。
