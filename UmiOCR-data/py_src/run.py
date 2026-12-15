# Umi-OCR
# OCR software, free and offline. 开源、免费的离线OCR软件。
# Website - https://github.com/hiroi-sora/Umi-OCR
# Author - hiroi-sora
#
# You are free to use, modify, and distribute Umi-OCR, but it must include
# the original author's copyright statement and the following license statement.
# 您可以免费地使用、修改和分发 Umi-OCR ，但必须包含原始作者的版权声明和下列许可声明。
"""
Copyright (c) 2023 hiroi-sora

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


"""
=========================================
========== Umi-OCR 软件启动入口 ==========
=========================================

说明：
本文件必须在运行环境初始化之后调用。
负责 Umi-OCR 的信息初始化并启动主事件循环。
"""

import os
import sys
import site


# 启动主qml。工作路径必须为 UmiOCR-data
def runQml(engineAddImportPath, quitAfterMs=0, startupTrace=None, settingsPath="./.settings"):
    # ==================== 0. 导入包 ====================
    from PySide6.QtCore import Qt, QTimer, qInstallMessageHandler
    from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterType
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtWidgets import QApplication

    from umi_about import UmiAbout, collectSystemInfo  # 项目信息
    from umi_log import get_qt_message_handler, logger, initialize_logs
    initialize_logs(settingsPath)
    from .utils import app_opengl  # 渲染器
    from .utils.portable_settings import PortableSettings
    from .utils.ui_unlock import get_ui_unlock_state

    # ==================== 0. QT 日志重定向到 Umi 日志模块 ====================
    qInstallMessageHandler(get_qt_message_handler())

    # ==================== 1. 全局参数设置 ====================
    # 启用 OpenGL 上下文之间的资源共享
    QApplication.setAttribute(
        Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True
    )
    QQuickStyle.setStyle("Basic")
    # 初始化渲染器
    app_opengl.initOpengl()

    # QtWebView 后端选择 必须先于 QApplication 初始化。
    from .document.markdown_preview import initialize_preview, MarkdownPreviewConnector
    initialize_preview()

    # ==================== 2. 启动qt ====================
    if startupTrace is not None:
        startupTrace.detail("qt-application", "begin")
    qtApp = QApplication(sys.argv)
    if startupTrace is not None:
        startupTrace.detail("qt-application", "end", outcome="ok")
    log_maintenance = QTimer(qtApp)
    log_maintenance.timeout.connect(logger.hourly.maintain)
    log_maintenance.start(60 * 60 * 1000)
    qtApp.setQuitOnLastWindowClosed(False)
    qtApp.setApplicationName(UmiAbout["name"])
    qtApp.setOrganizationName(UmiAbout["authors"][0]["name"])
    qtApp.setOrganizationDomain(UmiAbout["url"]["home"])
    styleHints = qtApp.styleHints()
    styleHints.setWheelScrollLines(max(styleHints.wheelScrollLines(), 8))

    # ==================== 3. OpenGlES 兼容性检查 ====================
    app_opengl.checkOpengl()

    # ==================== 4. 注册连接器Python类 ====================
    if startupTrace is not None:
        startupTrace.detail("connectors-import", "begin")
    from .tag_pages.tag_pages_connector import TagPageConnector  # 页面连接器
    from .mission.mission_connector import MissionConnector  # 任务连接器
    from .mission.doc_preview_connector import DocPreviewConnector  # 文档预览连接器
    from .event_bus.pubsub_connector import PubSubConnector  # 发布/订阅连接器
    from .event_bus.key_mouse.key_mouse_connector import (  # 键盘/鼠标连接器
        KeyMouseConnector,
    )
    from .plugins_controller.plugins_connector import PluginsConnector  # 插件连接器
    from .utils.utils_connector import UtilsConnector  # 通用连接器
    from .utils.global_configs_connector import GlobalConfigsConnector  # 全局配置连接器
    from .utils.theme_connector import ThemeConnector  # 主题连接器
    from .image_controller.image_connector import ImageConnector  # 图片处理连接器
    from .image_controller.image_provider import PixmapProvider  # 图片提供器
    from .utils.i18n_configs import I18n  # 语言
    if startupTrace is not None:
        startupTrace.detail("connectors-import", "end", outcome="ok")
        startupTrace.detail("connectors-register", "begin")

    qmlRegisterType(MarkdownPreviewConnector, "MarkdownPreviewConnector", 1, 0, "MarkdownPreviewConnector")
    qmlRegisterType(TagPageConnector, "TagPageConnector", 1, 0, "TagPageConnector")
    qmlRegisterType(MissionConnector, "MissionConnector", 1, 0, "MissionConnector")
    qmlRegisterType(PubSubConnector, "PubSubConnector", 1, 0, "PubSubConnector")
    qmlRegisterType(KeyMouseConnector, "KeyMouseConnector", 1, 0, "KeyMouseConnector")
    qmlRegisterType(UtilsConnector, "UtilsConnector", 1, 0, "UtilsConnector")
    qmlRegisterType(PluginsConnector, "PluginsConnector", 1, 0, "PluginsConnector")
    qmlRegisterType(ThemeConnector, "ThemeConnector", 1, 0, "ThemeConnector")
    qmlRegisterType(ImageConnector, "ImageConnector", 1, 0, "ImageConnector")
    qmlRegisterType(
        GlobalConfigsConnector, "GlobalConfigsConnector", 1, 0, "GlobalConfigsConnector"
    )
    qmlRegisterType(
        DocPreviewConnector, "DocPreviewConnector", 1, 0, "DocPreviewConnector"
    )
    if startupTrace is not None:
        startupTrace.detail("connectors-register", "end", outcome="ok")

    # ==================== 5. 启动翻译 ====================
    if startupTrace is not None:
        startupTrace.detail("translation", "begin")
    I18n.init(qtApp)
    if startupTrace is not None:
        startupTrace.detail("translation", "end", outcome="ok")
        startupTrace.mark("S2", origin="Qt-connectors-and-translation-ready")

    # ==================== 6. 启动qml引擎 ====================
    engine = QQmlApplicationEngine()
    qtApp.qmlEngine = engine
    engine.quit.connect(qtApp.quit)
    if engineAddImportPath:
        engine.addImportPath(engineAddImportPath)  # 相对路径重新导入包
    from .image_controller.resample import TileProvider
    engine.addImageProvider("spline",TileProvider(PixmapProvider))
    engine.rootContext().setContextProperty("UmiTiles",True)
    engine.addImageProvider("pixmapprovider", PixmapProvider)  # 注册图片提供器
    rootContext = engine.rootContext()  # 注册常量
    # 基本信息只提交一次。后台诊断只更新 Python 原字典及专用通知对象，
    # 不重设全局上下文，避免触发配置默认值/任务页面的全局绑定重算。
    qmlAbout = {**UmiAbout, "app": dict(UmiAbout["app"])}
    from .utils.updates import Updates
    updates = Updates(qtApp)
    rootContext.setContextProperty("UmiUpdates", updates)
    rootContext.setContextProperty("UmiAbout", qmlAbout)
    from .utils.system_info import SystemInfo
    systemInfo = SystemInfo(qtApp, UmiAbout["app"], collectSystemInfo, startupTrace)
    rootContext.setContextProperty("UmiSystemInfo", systemInfo)
    windows = sys.platform == "win32"
    portableSettings = PortableSettings(settingsPath, qtApp, ui_unlock=windows)
    unlockState = get_ui_unlock_state(settings_unlocked=portableSettings.ui_unlock_active)
    rootContext.setContextProperty("UmiSettings", portableSettings)
    rootContext.setContextProperty("UmiUiUnlock", {
        "needsPrompt": windows and not unlockState.enabled,
        "settingsFile": os.path.normpath(portableSettings.file_name()),
    })
    qtApp.applicationStateChanged.connect(
        lambda state: portableSettings.check_ui_unlock_expiry()
        if state == Qt.ApplicationState.ApplicationActive else None
    )
    qtApp.aboutToQuit.connect(portableSettings.sync)
    startupObserver = startupTrace.attach_qt(qtApp, engine) if startupTrace is not None else None
    from PySide6.QtCore import QResource
    merged_ui = os.path.isfile("ui.rcc")
    if merged_ui and not QResource.registerResource(os.path.abspath("ui.rcc")):
        raise RuntimeError("Unable to mount ui.rcc")
    if startupTrace is not None:
        startupTrace.mark("qml-load-begin", mergedUi=merged_ui)
    engine.load("qrc:/qt_res/qml/Main.qml" if merged_ui else "qt_res/qml/Main.qml")  # 通过本地文件启动
    if not engine.rootObjects():
        raise RuntimeError("QML root object could not be created; see Qt diagnostics above.")
    if startupObserver is not None:
        startupTrace.mark("qml-load-returned")
        startupObserver.loaded(engine.rootObjects()[0])
    if not quitAfterMs and startupTrace is None:
        QTimer.singleShot(1800, lambda: updates.check(False))
    systemInfo.start()  # 无论 trace/关于页是否启用，都只启动一次非阻塞诊断。

    def shutdownBackends():
        # 先完成批量页面的输出收尾，再关闭它仍可能依赖的识别后端。
        # 未打开过批量页时不为退出而额外导入页面、文档或输出依赖。
        import sys

        batchRuntime = sys.modules.get("py_src.tag_pages.batch_runtime")
        if batchRuntime is not None:
            try:
                if not batchRuntime.shutdownBatchIO(30000):
                    logger.error("批量后台任务未能在退出等待期限内完成收尾。")
            except Exception:
                logger.error("关闭批量后台任务失败。", exc_info=True)
        # 每种能力类型的任务管理器都要单独收尾：document 后端可能持有
        # 外部服务进程或连接，只关 OCR 会留下孤儿进程。
        from .mission.mission_ocr import MissionOCR
        from .mission.mission_document import MissionDocument

        for mission in (MissionOCR, MissionDocument):
            try:
                mission.shutdown()
            except Exception:
                logger.error("关闭任务后端失败。", exc_info=True)
        try:
            from .plugins_controller.services import PluginServices

            PluginServices.shutdownAll()
        except Exception:
            logger.error("关闭插件共享服务失败。", exc_info=True)

    qtApp.aboutToQuit.connect(shutdownBackends)
    if quitAfterMs > 0:
        QTimer.singleShot(quitAfterMs, lambda: qtApp.exit(0))
    try:
        res = qtApp.exec()
    finally:
        systemInfo.stop()  # 只取消提交/轮询；绝不等待后台采集线程。
    if startupTrace is not None:
        startupTrace.mark("qt-exec-returned", exitCode=res)
        startupTrace.close()
    if res != 0:
        msg = f"Umi-OCR 异常退出。代码：{str(res)}\nUmi-OCR exited abnormally. Code: {str(res)}"
        logger.critical(msg)
        os.MessageBox(msg)
    logger.info("QML引擎关闭")


def main(app_path, engineAddImportPath="", quitAfterMs=0, startupTrace=None):
    """
    `app_path`: 程序入口文件 路径\n
    `engineAddImportPath`: 可选，qml包路径\n
    """
    # 初始化运行信息
    site.addsitedir("./py_src/imports")  # 自定义库添加到搜索路径
    if startupTrace is not None:
        startupTrace.detail("about-import", "begin")
    import umi_about
    if startupTrace is not None:
        startupTrace.detail("about-import", "end", outcome="ok")

    aboutReady = umi_about.init(app_path, startupTrace=startupTrace, deferSystemInfo=True)
    if not aboutReady:  # 初始化版本信息，失败则结束运行
        sys.exit(0)
    if startupTrace is not None:
        startupTrace.mark("about-ready", scope="basic-version-path-system", diagnostics="deferred")

    from .utils import pre_configs
    from .server.cmd_client import initCmd

    # 安装某些软件时可能在系统中写入 QMLSCENE_DEVICE 环境变量，影响本软件的渲染方式，因此屏蔽该环境变量
    if "QMLSCENE_DEVICE" in os.environ:
        del os.environ["QMLSCENE_DEVICE"]

    pre_configs.readConfigs()  # 初始化预配置项
    if not initCmd():  # 初始化命令行，如果已有Umi-OCR在运行则结束运行
        sys.exit(0)
    if startupTrace is not None:
        startupTrace.mark("preconfigs-and-single-instance-ready")
    runQml(engineAddImportPath, quitAfterMs, startupTrace)  # 启动qml
    sys.exit(0)
