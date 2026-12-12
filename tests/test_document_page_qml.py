"""文档解析定向回归：内存设置、受控任务；可选真实 Windows Qt 输入。"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def verify_native(app, engine, page, evaluate, context, theme_values):
    from PySide6.QtCore import QBuffer, QEvent, QIODevice, QObject, QPoint, QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QKeyEvent, QMouseEvent, QWheelEvent
    from PySide6.QtQuick import QQuickWindow

    window = QQuickWindow()
    window.resize(int(os.environ.get("UMI_TEST_WIDTH", "1280")), 780)
    window.show()
    window.requestActivate()

    def until(test):
        deadline = time.monotonic() + 18
        while not test():
            assert time.monotonic() < deadline, '窗口、预览或弹出层未就绪'
            app.processEvents()
            time.sleep(.01)

    def scene(item):
        assert item.property('visible') and item.width() > 0 and item.height() > 0, item.objectName()
        return item.mapToScene(QPointF(item.width() / 2, item.height() / 2))

    def click(item):
        pos = scene(item)
        global_pos = QPointF(window.mapToGlobal(pos.toPoint()))
        for kind, buttons in ((QEvent.Type.MouseButtonPress, Qt.LeftButton), (QEvent.Type.MouseButtonRelease, Qt.NoButton)):
            app.sendEvent(window, QMouseEvent(kind, pos, global_pos, Qt.LeftButton, buttons, Qt.NoModifier))
        app.processEvents()

    def key(code, *, modifiers=Qt.NoModifier, text=''):
        for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            app.sendEvent(window, QKeyEvent(kind, code, modifiers, text))
        app.processEvents()

    wheel_down, wheel_up = -120, 120

    def wheel(item, delta, expected, mods=Qt.NoModifier):
        pos = scene(item)
        event = QWheelEvent(pos, QPointF(window.mapToGlobal(pos.toPoint())), QPoint(), QPoint(0, delta),
                            Qt.NoButton, mods, Qt.ScrollPhase.NoScrollPhase, False)
        app.sendEvent(window, event)
        app.processEvents()
        assert page.property('currentPage') == expected, (item.objectName(), delta, mods, page.property('currentPage'), expected)

    def named(name):
        item = page.findChild(QObject, name)
        assert item is not None, name
        return item

    try:
        until(lambda: window.isExposed() and window.contentItem().width() > 600)
        page.setParentItem(window.contentItem())
        app.processEvents()
        numbers = [named(prefix + 'PageNumber') for prefix in ('preview', 'result')]
        scope = named('structuredResultScope')
        preview, reader = named('structuredPagePreview'), named('structuredRenderedPreview')
        title = named('structuredTaskStatus')
        import PySide6
        PySide6.__path__.append(str(ROOT/'build/staging/321/wheels/PySide6'))
        from PySide6.QtTest import QTest
        left,right = named("structuredPreviewPanel"),named("structuredResultPanel")
        gap = (left.mapToScene(QPointF(left.width(),0)).x() + right.mapToScene(QPointF(0,0)).x()) / 2
        QTest.mouseMove(window, QPoint(round(gap),100))
        app.processEvents()
        assert window.cursor().shape() == Qt.SizeHorCursor, (gap,window.cursor().shape())
        actions = [named("structured"+k) for k in ("Open","Paste","Clear")]
        bar=actions[0].parentItem()
        header=bar.parentItem().parentItem()
        engine.globalObject().setProperty("testHeader",engine.newQObject(header))
        original = header.width()
        room = bar.property("room")
        for count, threshold in [(3,"third"),(2,"second"),(1,"first"),(0,None),(1,"first"),(2,"second"),(3,"third")]:
            target=original-room+(bar.property(threshold) if threshold else 0)+1
            evaluate("testHeader.anchors.rightMargin=testHeader.anchors.leftMargin+"+str(original-target))
            QTest.qWait(24)
            assert [bool(b.property("text_")) for b in actions] == [i<count for i in range(3)], (count,header.width(),target,bar.property("room"),[b.property("text_") for b in actions])
        evaluate("testHeader.anchors.rightMargin=testHeader.anchors.leftMargin")
        engine.globalObject().setProperty('testScope', engine.newQObject(scope))
        normalized = QImage(190, 130, QImage.Format.Format_RGB32)
        normalized.fill(QColor('#dabba0'))
        buffer = QBuffer()
        assert buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        assert normalized.save(buffer, 'PNG')
        url = 'data:image/png;base64,' + bytes(buffer.data().toBase64()).decode('ascii')
        buffer.close()

        evaluate('page.resetPage(); page.mainTab=1')
        assert not any(item.property('enabled') for item in numbers)
        wheel(title if title.property('visible') else named('structuredRunCancel'), wheel_down, 1, Qt.ControlModifier)
        result = {'code': 100, 'markdown': '# 结果\n\n' + '滚动验证。\n\n' * 180,
                  'data': {'pages': [{'page': n, 'markdown': f'# 页 {n}', 'blocks': [
                      {'id': 1, 'category': 'text', 'order': 1, 'content': f'结构块 {n}'}]} for n in range(1, 4)]}}
        evaluate('page.addPaths(["wheel.pdf"]); page.pageCount=3; page.previewLoading=false; page.mainTab=1;'
                 'page.documentResults={"wheel.pdf":' + json.dumps(result) + '}; page.wholeDocument=true')
        evaluate('page.resultTab=0')
        try:
            until(lambda: reader.property('ready'))
        except AssertionError as exc:
            chain, node = [], reader
            while node is not None:
                chain.append([node.metaObject().className(), node.objectName(), node.isVisible(), node.width(), node.height()])
                node = node.parentItem()
            raise AssertionError((page.property('mainTab'), page.property('resultTab'), reader.property('errorText'), chain)) from exc
        window.requestActivate()
        until(window.isActive)
        for number in numbers:
            assert number.property('activeFocus') is False
            wheel(number, wheel_down, 1)
            number.forceActiveFocus(Qt.TabFocusReason)
            wheel(number, wheel_down, 1)
            click(number)
            assert number.property('activeFocus') and number.property('wheelFocused'), (number.objectName(), scene(number),number.property('activeFocus'),number.property('wheelFocused'),window.isActive())
            assert number.property('borderColor') == theme_values['specialTextColor']
            assert number.property('background').property('radius') > 0
            wheel(number, wheel_down, 2)
            wheel(number, wheel_up, 1)
            wheel(number, wheel_down, 2, Qt.ControlModifier)
            key(Qt.Key_A, modifiers=Qt.ControlModifier)
            key(Qt.Key_9, text='9')
            key(Qt.Key_Return)
            assert all(item.property('text') == '3' for item in numbers)
            key(Qt.Key_A, modifiers=Qt.ControlModifier)
            key(Qt.Key_X, text='x')
            key(Qt.Key_Return)
            assert number.property('text') == '3'
            click(named('previewPrevious'))
            click(named('resultPrevious'))
            assert page.property('currentPage') == 1
            assert all(item.property('text') == '1' for item in numbers)
            named('structuredRunCancel').forceActiveFocus(Qt.TabFocusReason)

        evaluate('testedPreview.setSource(' + json.dumps(url) + ')')
        until(lambda: preview.property('imageSW') == 190)
        until(lambda: named("splineTile").isVisible())
        evaluate('testedPreview.scale = 2')
        def anchor():
            return evaluate('testedPreview.imagePointAt(testedPreview.width/2,testedPreview.height/2)').toVariant()
        before = anchor()
        wheel(preview, wheel_up, 1)
        until(lambda: abs(preview.property('scale') - 2.2) < .001)
        assert all(abs(x-y) < 1 for x,y in zip(anchor(),before))
        evaluate('testedPreview.imageScaleAddSub(1,8)')
        assert preview.property('scale') == 4
        wheel(named('structuredRunCancel'), wheel_down, 2, Qt.ControlModifier)
        wheel(preview, wheel_down, 3, Qt.ControlModifier)
        evaluate('testedPreview.setSource(' + json.dumps(url) + ')')
        until(lambda: preview.property('imageSW') == 190)
        scale = preview.property('scale')
        wheel(preview, wheel_down, 3, Qt.ControlModifier)
        assert preview.property('scale') == scale, '末页 Ctrl 滚轮仍触发原图缩放'
        until(lambda: reader.property("painted"))
        browser = reader.property('browser')
        zoom = reader.property('previewZoom')
        wheel(browser, wheel_down, 3, Qt.ControlModifier)
        wheel(browser, wheel_up, 2, Qt.ControlModifier)
        assert reader.property('previewZoom') == zoom, 'Ctrl 滚轮漏进 Markdown 缩放'
        click(named('markdownZoomIn'))
        assert reader.property('previewZoom') > zoom
        for index, name in ((1, 'structuredMarkdownScroll'), (2, 'structuredJsonScroll'), (3, 'structuredBlocks')):
            evaluate(f'page.resultTab={index}')
            item = named(name)
            until(lambda: item.isVisible() and 0 < item.mapToScene(QPointF(item.width() / 2, 0)).x() < window.width())
            wheel(item, wheel_up, 1, Qt.ControlModifier)
            wheel(item, wheel_down, 2, Qt.ControlModifier)
        evaluate('page.wholeDocument=false')
        click(scope)
        until(lambda: evaluate('testScope.popup.visible').toBool())
        assert evaluate('testScope.popup.background.radius').toNumber() > 0
        key(Qt.Key_Down)
        key(Qt.Key_Return)
        assert page.property('wholeDocument') is True, '键盘未激活结果范围'
        click(scope)
        until(lambda: evaluate('testScope.popup.visible').toBool())
        key(Qt.Key_Escape)
        assert page.property('wholeDocument') is True

        dark = {**theme_values, 'bgColor': QColor('#1d212a'), 'textColor': QColor('#f2f4f8'),
                'subTextColor': QColor('#d1d5dd'), 'specialBgColor': QColor('#2b313d'),
                'specialTextColor': QColor('#64a7ff')}
        context.setContextProperty('theme', dark)
        click(numbers[1])
        assert numbers[1].property('borderColor') == dark['specialTextColor']
        wheel(numbers[1], wheel_down, 3)
        assert scope.property('background').property('color') == dark['bgColor']
    finally:
        # 先卸载 WebView2，再关闭测试自有窗口。
        page.setParentItem(None)
        window.close()
        window.deleteLater()
        app.sendPostedEvents(window, QEvent.Type.DeferredDelete)
        app.processEvents()


def run(runtime, plugin, output, *, native=False):
    helper = load("document_page_source_helpers", ROOT / "tests/test_ignore_area_qml.py")
    handles = helper.configure_source_runtime(runtime, runtime)
    from shared_runtime_bootstrap import dll_paths, host_groups

    groups = host_groups(runtime, [p for p in (runtime / "app.zip", runtime / "dependencies.zip") if p.is_file()])
    sys.path[:0] = [str(group.site) for group in groups]
    if os.name == "nt":
        handles.extend(os.add_dll_directory(path) for path in dll_paths(groups))
    sys.path.insert(0, str(plugin.parent))
    os.environ["QML_DISABLE_DISK_CACHE"] = "1"
    from PySide6.QtCore import QCoreApplication, QEvent, QObject, Property, QUrl, Signal, Slot, QtMsgType, qInstallMessageHandler
    from PySide6.QtGui import QColor, QGuiApplication
    from PySide6.QtQml import QJSValue, QQmlComponent, QQmlEngine, qmlRegisterType
    from PySide6.QtQuickControls2 import QQuickStyle

    from py_src.document.markdown_preview import initialize_preview, MarkdownPreviewConnector
    initialize_preview()
    qmlRegisterType(MarkdownPreviewConnector, "MarkdownPreviewConnector", 1, 0, "MarkdownPreviewConnector")
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(["document-page-contracts"])
    engine = QQmlEngine()
    from py_src.image_controller.resample import TileProvider
    engine.addImageProvider("spline",TileProvider(None))
    engine.rootContext().setContextProperty("UmiTiles", True)
    engine.addImportPath(str(runtime / "site-packages/PySide6/qml"))
    messages, roots, components, checks = [], [], [], []
    old_handler = qInstallMessageHandler(lambda kind, _context, text: messages.append((kind, text)))

    def checkpoint():
        app.processEvents()
        assert not any(w.isVisible() or not native for w in app.allWindows()), "定向逻辑回归不能创建窗口"
        errors = [text for kind, text in messages
                  if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg)
                  and not (native and kind == QtMsgType.QtWarningMsg
                           and 'QML WebEngineProfile: Please use WebEngineProfilePrototype' in text)]
        assert not errors, errors[:15]

    def plain(value):
        return value.toVariant() if hasattr(value, "toVariant") else value

    class Settings(QObject):
        def __init__(self):
            super().__init__()
            self.values = {}
        @Slot(str, str, result=bool)
        def contains(self, category, key): return (category, key) in self.values
        @Slot(str, str, "QVariant", result="QVariant")
        def value(self, category, key, default): return self.values.get((category, key), plain(default))
        @Slot(str, str, "QVariant")
        def setValue(self, category, key, value): self.values[category, key] = plain(value)
        @Slot()
        def sync(self): pass

    class Bus(QObject):
        @Slot(str, "QVariant", str, str)
        def subscribeGroup(self, *_args): pass
        @Slot(str)
        def unsubscribeGroup(self, *_args): pass

    class Popup(QObject):
        dialogs = []
        @Slot(str, str, str)
        def message(self, *_args): pass
        @Slot(str, str)
        def simple(self, *_args): pass
        @Slot(str, str, "QJSValue", str, "QVariant")
        def dialog(self, *args): self.dialogs.append(args)

    class DocumentManager(QObject):
        active = ""
        @Property(str)
        def apiKey(self): return self.active
        @Slot("QVariant", str, result="QVariant")
        def deploy(self, *_args):
            return {"title": "文档解析设置", "type": "group", "output": {"title": "输出", "default": 4096}}

    class Connector(QObject):
        admission_error = False
        layout_ok = True
        calls = []
        @Slot(str, str, "QVariant", result="QVariant")
        def callPy(self, _key, name, args):
            self.calls.append((name, plain(args)))
            if name == "initPlugin": return {"ok": True, "details": {"pluginId": plugin.name}}
            if name == "checkLayoutModel": return {"ok": self.layout_ok, "errorType": "LAYOUT_MODEL_MISSING", "message": "错误版面路径"}
            if name == "parseDocuments": return "[Error] controlled rejection" if self.admission_error else "mission-1"
            return {"ok": True}

    class Tabs(QObject):
        page_key = group_key = ""
        @Slot(str, result=QObject)
        def openTabPageByKey(self, key):
            self.page_key = key
            return self
        @Slot(str)
        def focusGroup(self, key): self.group_key = key

    class Paste(QObject):
        @Slot(bool, result="QVariant")
        def pasteDocuments(self,batch): return {"imgID": "controlled-clipboard"}

    class Preview(QObject):
        previewInfo = Signal("QVariant")
        previewImg = Signal(str)
        instances = []
        def __init__(self, *args):
            super().__init__(*args)
            self.requests = []
            self.instances.append(self)
        @Slot(str, int, str)
        def preview(self, *args): self.requests.append(args)
        @Slot()
        def clear(self): pass

    qmlRegisterType(Preview, "DocPreviewConnector", 1, 0, "DocPreviewConnector")
    settings, bus, popup, document_manager, connector = Settings(), Bus(), Popup(), DocumentManager(), Connector()
    tabs, paste = Tabs(), Paste()

    class App(QObject):
        @Property(QObject, constant=True)
        def globalConfigs(self): return self.shared
        @Property(QObject, constant=True)
        def pubSub(self): return bus
        @Property(QObject, constant=True)
        def popup(self): return popup
        @Property(QObject, constant=True)
        def tab(self): return tabs
        @Property(QObject, constant=True)
        def imageManager(self): return paste
        @Property(bool, constant=True)
        def enabledEffect(self): return False

    stub = App()
    stub.shared = None
    context = engine.rootContext()
    context.setContextProperty("qmlapp", stub)
    context.setContextProperty("UmiSettings", settings)
    theme_values = {**{key: QColor(value) for key, value in {
        "bgColor": "#ffffff", "textColor": "#111111", "subTextColor": "#555555", "noColor": "#bb3322",
        "yesColor": "#228844", "specialBgColor": "#eeeeee", "specialTextColor": "#1166cc",
        "coverColor1": "#11000000", "coverColor2": "#22000000", "coverColor3": "#33000000", "coverColor4": "#55000000",
    }.items()}, "fontFamily": "Microsoft YaHei", "dataFontFamily": "Microsoft YaHei"}
    context.setContextProperty("theme", theme_values)
    context.setContextProperty("baseTheme", theme_values)
    qml = runtime / "qt_res/qml"

    def create(component, properties=None):
        components.append(component)
        deadline = time.monotonic() + 8
        while component.isLoading():
            assert time.monotonic() < deadline
            app.processEvents()
        assert component.isReady(), component.errorString()
        item = component.createWithInitialProperties(properties or {})
        assert item is not None, component.errorString()
        roots.append(item)
        return item

    def evaluate(code):
        value = engine.evaluate(code)
        assert not value.isError(), value.toString() + "\n" + value.property("stack").toString()
        return value

    try:
        size = create(QQmlComponent(engine, QUrl.fromLocalFile(str(qml / "MainWindow/Size_.qml"))))
        context.setContextProperty("size_", size)
        assert size.property("scale") == 1.25
        engine.globalObject().setProperty("size_", engine.newQObject(size))
        extract = load("document_page_function_extractor", ROOT / "tests/test_optional_backend_configs.py")
        scale_component = QQmlComponent(engine)
        scale_component.setData(('import QtQuick 2.15\nimport "' + QUrl.fromLocalFile(str(qml / "Configs")).toString() + '"\nConfigs { lazyPanel:true; '
            + 'property var theme: Object.assign({},baseTheme,{manager:{getOptionsList:function(){return []},followSystemKey:"system"}})\n'
            + 'property var utilsDicts: ({getSimpleNotificationType:function(){return {}}})\n'
            + 'property var globalConfigConn: ({open_logs_dir:function(){}})\n'
            + 'function _getI18n(){return {}}\nfunction openFontPanel(){}\n'
            + 'configDict: ({ui:{type:"group",scale:makeConfigDict().ui.scale}})\n'
            + extract.qml_function(qml / "Configs/GlobalConfigs.qml", "makeConfigDict") + '\n}').encode(), QUrl.fromLocalFile(str(qml / "default-scale-contract.qml")))
        fresh = create(scale_component, {"category_": "NewScale"})
        engine.globalObject().setProperty("fresh", engine.newQObject(fresh))
        checkpoint()
        assert evaluate('fresh.getValue("ui.scale")').toNumber() == 1.25
        settings.values["SavedScale", "ui.scale"] = 0.9
        saved = create(scale_component, {"category_": "SavedScale"})
        engine.globalObject().setProperty("saved", engine.newQObject(saved))
        assert evaluate('saved.getValue("ui.scale")').toNumber() == 0.9
        assert settings.values["SavedScale", "ui.scale"] == 0.9
        size.setProperty("scale", 1.25)
        assert 'messageMemory("globalConfigsKey"' not in (qml / "TabPages/GlobalConfigsPage/GlobalConfigsPage.qml").read_text(encoding="utf-8")
        checks.append("125%初始和缺失键默认生效，已有90%原值保留，小贴士自动调用已移除")

        shared_component = QQmlComponent(engine)
        shared_component.setData(('import QtQuick 2.15\nimport "' + QUrl.fromLocalFile(str(qml / "Configs")).toString() + '"\nConfigs { lazyPanel:true; property var documentManager: null }').encode(), QUrl.fromLocalFile(str(qml / "document-page-global-test.qml")))
        stub.shared = create(shared_component, {"category_": "Global", "documentManager": document_manager,
            "configDict": {"window": {"type": "group", "doubleLayout": {"type": "var", "default": {}}}}})
        component = QQmlComponent(engine)
        source = plugin / "StructuredDocument.qml"
        # 内容来自插件源码；虚拟基址只令相对 imports 指向宿主源码，不冒称包内运行。
        component.setData(source.read_bytes(), QUrl.fromLocalFile(str(runtime / "plugins" / plugin.name / "StructuredDocument.qml")))
        page = create(component, {"connector": connector, "ctrlKey": "test-page", "width": 1280, "height": 800})
        engine.globalObject().setProperty("page", engine.newQObject(page))
        status = page.findChild(QObject, "structuredTaskStatus")
        progress = page.findChild(QObject, "structuredTaskProgress")
        checkpoint()
        assert page.property("statusText") == "" and status.property("text") == ""
        assert not status.property("visible") and progress.property("visible")
        preview = Preview.instances[-1]
        evaluate('page.addPaths(["A.pdf","B.pdf"])')
        preview.previewInfo.emit({"path": "A.pdf", "page": 1, "pageCount": 3, "error": ""})
        checkpoint()
        assert evaluate('page.pageCount').toInt() == 3
        assert status.property("visible") and status.property("text") == "已选择 2 个文件。"
        evaluate('page.setCurrentPage(3)')
        assert preview.requests[-1] == ("A.pdf", 3, "")
        assert not evaluate('page.parsing').toBool()
        preview.previewInfo.emit({"path": "B.pdf", "page": 1, "pageCount": 999, "error": ""})
        preview.previewInfo.emit({"path": "A.pdf", "page": 1, "pageCount": 888, "error": ""})
        assert evaluate('page.pageCount').toInt() == 3
        checks.append("无需解析即可用实际页数跳到第3页，旧文档/旧页元信息不能覆盖当前状态")

        evaluate('page.startParse(); page.onMissionStart("mission-1"); page.selectDocument("B.pdf")')
        page.onMissionProgress("mission-1", "正在识别")
        assert evaluate('page.currentPath').toString() == "B.pdf"
        assert status.property("visible") and status.property("text") == "正在识别…"
        assert progress.property("visible")
        checks.append("初始不显示引导文字，文件选择、解析状态及进度条仍正常")
        record = {"page": 2, "text": "第二页", "markdown": "# 第二页", "blocks": [{"id": "b2", "globalId": "g2", "content": "第二页块", "bbox": [[0,0],[20,0],[20,20],[0,20]]}]}
        event = {"path": "A.pdf", "page": 2, "completedPages": 1, "totalPages": 3,
            "result": {"code": 100, "data": {"pages": [record], "assets": []}}}
        evaluate('page.onMissionPartial("mission-old",' + json.dumps(event, ensure_ascii=False) + ')')
        assert evaluate('Object.keys(page.documentResults).length').toInt() == 0
        page.onMissionPartial("mission-1", event)
        assert evaluate('page.currentPath').toString() == "B.pdf"
        evaluate('page.selectDocument("A.pdf")')
        preview.previewInfo.emit({"path": "A.pdf", "page": 1, "pageCount": 3, "error": ""})
        evaluate('page.setCurrentPage(2)')
        assert evaluate('page.resultText(0)').toString() == "# 第二页"
        assert json.loads(evaluate('page.resultText(2)').toString())["page"] == 2
        assert evaluate('page.resultBlocks[0].content').toString() == "第二页块"
        assert evaluate('page.structuredResult.partial').toBool()
        checks.append("逐页回调在整篇完成前可查看文本/JSON/结构块，不抢占另一文档，不接受旧任务结果")

        evaluate('page.cancelParse(); page.onMissionEnd("mission-1","[Warning] cancelled")')
        assert not evaluate('page.parsing').toBool()
        assert evaluate('page.resultText(0)').toString() == "# 第二页"
        assert evaluate('page.documentStates["A.pdf"]').toString() == "partial"
        evaluate('page.onMissionPartial("mission-1",' + json.dumps({**event, "page": 3}, ensure_ascii=False) + ')')
        assert evaluate('page.documentResults["A.pdf"].data.pages.length').toInt() == 1
        checks.append("取消后保留已完成页，任务结束后的迟到回调不能写入")

        evaluate('page.startParse(); page.setCurrentPage(3)')
        final = {"code": 100, "text": "最终整篇", "markdown": "# 最终", "data": {"pages": [{**record, "text": "最终第二页"}], "assets": []}, "metadata": {"pageCount": 1}}
        page.onMissionGet("mission-1", "A.pdf", final)
        # A successful range with no page 3 opens the first returned page.
        assert evaluate('page.currentPage').toInt() == 2
        assert evaluate('page.pageCount').toInt() == 3
        evaluate('page.wholeDocument=true')
        assert evaluate('page.resultText(0)').toString() == "# 最终"
        evaluate('page.selectBlock(page.resultBlocks[0])')
        assert evaluate('page.currentPage').toInt() == 2
        assert evaluate('page.selectedBlockKey').toString() == "2:g2"
        evaluate('page.onMissionEnd("mission-1","[Success]")')
        document_manager.active = plugin.name
        connector.layout_ok = False
        evaluate('page.startParse(); page.paste()')
        assert connector.calls[-2:] == [('checkLayoutModel', ['']), ('checkLayoutModel', [''])]
        assert page.property('parsing') is False and len(popup.dialogs) == 2
        assert evaluate('page.inputPaths.length').toInt() == 2
        assert evaluate('page.structuredResult.text').toString() == '最终整篇'
        popup.dialogs[-1][2].call([QJSValue(False)])
        assert not tabs.page_key
        popup.dialogs[-2][2].call([QJSValue(True)])
        assert tabs.page_key == 'GlobalConfigsPage' and tabs.group_key == 'document.' + plugin.name + '.pipeline'
        connector.layout_ok = True
        evaluate('page.startParse()')
        assert [name for name, _ in connector.calls[-2:]] == ['checkLayoutModel', 'parseDocuments']
        assert evaluate('page.structuredResult.text').toString() == '最终整篇'
        evaluate('page.onMissionEnd("mission-1", "[Error] LAYOUT_MODEL_MISSING: digest mismatch")')
        assert evaluate('page.structuredResult.text').toString() == '最终整篇'
        checks.append('活动 PaddleVL 缺模型拦截文件和剪贴板；设置直达；真正启动校验失败保留旧结果')
        document_manager.active = 'other_document_backend'
        connector.layout_ok = False
        connector.admission_error = True
        evaluate('page.startParse()')
        assert connector.calls[-1][0] == 'parseDocuments' and len(popup.dialogs) == 2
        assert not evaluate('page.parsing').toBool()
        assert evaluate('page.structuredResult.text').toString() == "最终整篇"
        evaluate('page.configsComp.setValue("document.output",777,true); page.resetPage()')
        assert evaluate('page.configsComp.getValue("document.output")').toInt() == 777
        assert evaluate('page.runPaths.length + page.finishedPaths.length + page.pageProgress').toNumber() == 0
        checkpoint()
        checks.append("最终结果保留原文档页数，当前页不在所选范围时显示首个结果页，整篇结构块跳转对应页面，清空不重置参数")

        geometry = {"geometry.pdf": {"code": 100, "data": {"pages": [{"page": 1, "width": 1200, "height": 800,
            "blocks": [{"id": "geometry", "bbox": [[100, 80], [500, 80], [500, 240], [100, 240]]}]}]}}}
        evaluate('page.addPaths(["geometry.pdf"]); page.documentResults=' + json.dumps(geometry))
        preview_item = page.findChild(QObject, "structuredPagePreview")
        engine.globalObject().setProperty("testedPreview", engine.newQObject(preview_item))
        evaluate('testedPreview.imageSW=600; testedPreview.imageSH=400; page.previewLoading=false')
        checkpoint()
        def regions(item):
            yield item
            for child in item.childItems(): yield from regions(child)
        overlay = preview_item.property("overlayLayer")
        region = next(item for item in regions(overlay) if item.objectName() == "documentRegion:1:geometry")
        assert [region.property(key) for key in ("x", "y", "width", "height")] == [50, 40, 200, 80]
        evaluate('testedPreview.scale=1.75')
        assert [region.property(key) for key in ("x", "y", "width", "height")] == [50, 40, 200, 80], "视图缩放不能再乘到源几何上"
        evaluate('testedPreview.imageSW=900; testedPreview.imageSH=600')
        checkpoint()
        assert [region.property(key) for key in ("x", "y", "width", "height")] == [75, 60, 300, 120]
        checks.append("真实版面委托按推理页到预览像素转换，视图缩放不重复计算，异步尺寸变化重映射")

        cases = helper.test_preview_connector_races(app, runtime)
        checkpoint()
        checks.append("真实SimpleMission/CallFunc元信息与图片竞争回归通过，页数可早于渲染交付")
        if native:
            verify_native(app, engine, page, evaluate, context, theme_values)
            checkpoint()
            checks.extend(['原生鼠标/键盘及 Ctrl 滚轮覆盖两栏、原图、WebView2 和结果子页，无重复翻页或误缩放',
                           '浅/深主题边框、结果下拉键盘选择、独立 Markdown 缩放'])
        report = {"status": "PASS", "checks": checks, "preview_race_cases": cases, "qwindow_count": int(native),
            "settings": "memory-only", "model_inference": "NOT_RUN", "source_sha256": {
                str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in (source, runtime / "py_src/mission/doc_preview_connector.py", Path(__file__))}}
        with output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except BaseException:
        for _kind, text in messages[-25:]:
            print(text, file=sys.stderr)
        raise
    finally:
        for item in reversed(roots): item.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        qInstallMessageHandler(old_handler)
        del handles


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    try:
        run(args.runtime.resolve(), args.plugin.resolve(), args.output.resolve(), native=args.native)
    except Exception:
        import traceback
        if not args.output.exists():
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump({"status": "FAIL", "traceback": traceback.format_exc(),
                    "driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
        raise
