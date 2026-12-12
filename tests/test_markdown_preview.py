"""在真实 Qt Quick WebView2 验证离线富预览，不进行桌面捕获。"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--packaged", action="store_true", help="仅加载给定包内代码与资源，不注入仓库源码")
    args = parser.parse_args()
    data, work = args.data.resolve(), args.work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    os.chdir(work)
    os.environ["QML_DISABLE_DISK_CACHE"] = "1"
    os.environ["WEBVIEW2_USER_DATA_FOLDER"] = str(work / "web-data")
    if os.environ.get("QTWEBENGINE_DISABLE_SANDBOX") or "--no-sandbox" in os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""):
        raise RuntimeError("验收不能关闭 Chromium 沙箱")
    module_root = data if args.packaged else ROOT / "UmiOCR-data"
    sys.path[:0] = [str(module_root), str(module_root / "py_src/imports"), str(module_root / "app.zip"), str(module_root / "app.zip/py_src/imports"), str(data / "site-packages"), str(data / "dependencies.zip")]
    handles = [os.add_dll_directory(str(data / "site-packages/PySide6"))]
    from PySide6.QtCore import QObject, Qt, QUrl, Slot, QCoreApplication, QEvent, QResource, QFile, QIODevice
    from PySide6.QtGui import QColor, QGuiApplication
    from PySide6.QtQml import QQmlComponent, qmlRegisterType
    from PySide6.QtQuick import QQuickView
    from PySide6.QtQuickControls2 import QQuickStyle
    from py_src.document.markdown_preview import initialize_preview, MarkdownPreviewConnector, _plain_file
    QGuiApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    initialize_preview()
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication([])
    qmlRegisterType(MarkdownPreviewConnector, "MarkdownPreviewConnector", 1, 0, "MarkdownPreviewConnector")
    view = QQuickView()
    view.setFlag(Qt.WindowType.WindowDoesNotAcceptFocus)
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    view.resize(860, 680)
    engine = view.engine()
    engine.addImportPath(str(data / "site-packages/PySide6/qml"))
    context = engine.rootContext()
    context.setContextProperty("theme", {**{key: QColor(value) for key, value in {
        "bgColor": "#ffffff", "textColor": "#24292f", "subTextColor": "#57606a", "specialTextColor": "#0969da", "specialBgColor": "#eeeeee", "coverColor1": "#11000000", "coverColor2": "#22000000", "coverColor3": "#d0d7de", "coverColor4": "#55000000"}.items()}, "dataFontFamily": "Microsoft YaHei", "fontFamily": "Microsoft YaHei"})
    context.setContextProperty("size_", {"text": 16, "smallText": 13, "spacing": 8, "smallSpacing": 4, "line": 22, "smallLine": 18, "btnRadius": 4, "panelRadius": 6})
    class MainWindow(QObject):
        @Slot(result=bool)
        def getVisibility(self):
            return view.isVisible()
    main_window = MainWindow()
    context.setContextProperty("qmlapp", {"enabledEffect": False, "mainWin": main_window})
    class Observer(QObject):
        value = None
        @Slot("QVariant")
        def receive(self, value): self.value = value.toVariant() if hasattr(value, "toVariant") else value
    observer = Observer()
    engine.globalObject().setProperty("observer", engine.newQObject(observer))
    import py_src.document.markdown_preview as preview_module
    assert Path(preview_module.__file__).absolute().is_relative_to(module_root.absolute()), preview_module.__file__
    if args.packaged and (data / "ui.rcc").is_file():
        assert QResource.registerResource(str(data / "ui.rcc"))
        qml_path = ":/qt_res/qml/Widgets/DocumentMarkdownPreview.qml"
        qml_url = QUrl("qrc" + qml_path)
    else:
        qml_path = str(module_root / "qt_res/qml/Widgets/DocumentMarkdownPreview.qml")
        qml_url = QUrl.fromLocalFile(qml_path)
    view.setSource(qml_url)
    assert view.status() != QQuickView.Status.Error, view.errors()
    reader = view.rootObject()
    engine.globalObject().setProperty("reader", engine.newQObject(reader))
    view.setPosition(-7000, -7000)
    view.show()
    view.setPosition(-7000, -7000)
    def wait(predicate, timeout=30):
        deadline = time.monotonic() + timeout
        while not predicate():
            assert time.monotonic() < deadline, ("等待超时", reader.property("errorText"))
            app.processEvents()
            time.sleep(0.01)
    app.processEvents()
    assert not reader.property("ready")
    reader.setProperty("text", "预览")
    wait(lambda: reader.property("painted"))
    browser = reader.property("browser")
    assert browser is not None
    engine.globalObject().setProperty("web", engine.newQObject(browser))
    def js(expression):
        sentinel = object()
        observer.value = sentinel
        result = engine.evaluate("web.runJavaScript(" + json.dumps(expression) + ", function(value){observer.receive(value)})")
        assert not result.isError(), result.toString()
        wait(lambda: observer.value is not sentinel)
        return observer.value
    asset_root = work / "temp_doc/current-assets"
    asset_root.mkdir(parents=True)
    asset = asset_root / "图 一.png"
    from PIL import Image
    Image.new("RGB", (60, 40), "white").save(asset)
    private = work / "private.png"
    private.write_bytes(asset.read_bytes())
    source = """# 离线解析标题

公式 $x_1^2 + y_2$，以及 \\(a_b\\)。

$$
\\int_0^1 x^2 \\, dx = \\frac{1}{3}
$$

| 列一 | 列二 |
| --- | --- |
| 中文 | 123 |

```python
value = 42
print(value)
```

![公式配图](ASSET)

<div><img src="ASSET"><p>图片说明与 $c_d$</p></div>

非法公式 $\\unknowncommand{x}$ 后仍有文字。

<script>window.injected=1</script><iframe src="https://example.com"></iframe>
<img src="https://example.com/private" onerror="window.injected=2">
<a href="javascript:window.injected=3">危险链接</a>
<img src="PRIVATE"><div onclick="window.injected=4">安全保留文字</div>

传输边界：`</script>` 与中文、反引号及 U+2028：\u2028
""".replace("ASSET", asset.as_uri()).replace("PRIVATE", private.as_uri())
    reader.setProperty("resources", [{"path": str(asset), "uri": asset.as_uri()}, {"path": str(private), "uri": private.as_uri()}])
    reader.setProperty("text", source)
    wait(lambda: js("Boolean(window.umiPreview?.rendered && document.querySelector('h1'))"))
    wait(lambda: js("document.querySelectorAll('img[src]').length === 2"))
    dom = js("JSON.stringify({heading:document.querySelector('h1')?.textContent, formulas:document.querySelectorAll('.katex').length, errors:document.querySelectorAll('.katex-error').length, table:document.querySelectorAll('table').length, code:document.querySelector('pre code')?.textContent, highlighted:document.querySelectorAll('pre .hljs-number').length, gutter:document.querySelector('.code-lines')?.textContent, unsafe:document.querySelectorAll('script:not([src]),iframe,[onclick],[onerror],a[href^=javascript]').length, images:[...document.querySelectorAll('img[src]')].map(i=>({src:i.src,width:i.naturalWidth})), injected:window.injected||0, notice:document.querySelector('#notice').textContent, text:document.querySelector('#document').textContent})")
    dom = json.loads(dom)
    assert dom["heading"] == "离线解析标题", dom
    assert dom["formulas"] >= 4 and dom["errors"] >= 1, dom
    formula_sources = js("Array.from(document.querySelectorAll('annotation')).map(node => node.textContent)")
    assert "x_1^2 + y_2" in formula_sources and any(value.startswith(chr(92) + "int_0^1") for value in formula_sources), formula_sources
    assert dom["table"] == 1 and dom["highlighted"] > 0 and dom["gutter"] == "1\n2", dom
    assert dom["unsafe"] == 0 and dom["injected"] == 0, dom
    wait(lambda: js("Boolean(document.querySelector('img[src]')?.naturalWidth === 60)"))
    assert len(dom["images"]) == 2 and all(i["src"].startswith("data:image/png;base64,") for i in dom["images"]), dom
    assert "未获授权" in dom["notice"] and "安全保留文字" in dom["text"], dom
    assert reader.property("text") == source
    assert js("typeof window.qt === 'undefined'")
    js("document.querySelector('img[src]').scrollIntoView();true")
    wait(lambda: js("!!document.querySelector('img[src]').overlay?.style.backgroundImage"))
    reader.setProperty("obscured", True)
    app.processEvents()
    assert not browser.isVisible()
    reader.setProperty("obscured", False)
    app.processEvents()
    assert browser.isVisible()
    # Check native ownership and stacking while WebView2 stays visible.
    popup_url = qml_url.resolved(QUrl("../Popup_/MessageSimple.qml"))
    component = QQmlComponent(engine, popup_url)
    wait(lambda: not component.isLoading())
    assert component.isReady(), component.errorString()
    popup = component.create()
    popup.setParentItem(reader)
    popup.setParent(reader)
    popup.show("导出完成", "示例目录/报告.layered.pdf", "onlyInside")
    toast = next(w for w in app.allWindows() if w.objectName() == "internalNotification")
    wait(lambda: toast.isVisible() and toast.width() > 0)
    assert toast.transientParent() == view and browser.isVisible()
    assert toast.flags() & Qt.WindowDoesNotAcceptFocus
    if os.name == "nt":
        import ctypes
        import ctypes.wintypes as wt
        get_window = ctypes.windll.user32.GetWindow
        get_window.argtypes, get_window.restype = [wt.HWND, wt.UINT], wt.HWND
        hwnd = int(toast.winId())
        assert get_window(hwnd, 4) == int(view.winId())  # GW_OWNER
        while hwnd and hwnd != int(view.winId()):
            hwnd = get_window(hwnd, 2)  # GW_HWNDNEXT
        assert hwnd == int(view.winId()), "notification must stack above the native browser host"
    wait(lambda: not toast.isVisible(), 8)
    assert browser.isVisible()
    rejected = False
    try: _plain_file(private, work / "temp_doc")
    except ValueError: rejected = True
    assert rejected
    checks = ["内部通知窗口位于原生 WebView2 上方、不抢焦点、自动消失", "真实 WebView2 渲染标题、HTML 图片、表格、代码高亮／行号、行内与块级公式，非法公式局部报错",
              "识别脚本、事件、iframe、javascript 链接和外部／未授权图片被阻止，原始 Markdown 未改变",
              "不关闭沙箱，不对页面暴露 Python bridge"]
    # 实际按钮驱动 WebView2 缩放，而非临时修改 DOM 样式。
    for name, expected in (("markdownZoomIn", 1.1), ("markdownZoomReset", 1.0)):
        control = reader.findChild(QObject, name)
        assert control is not None
        engine.globalObject().setProperty("zoomControl", engine.newQObject(control))
        clicked = engine.evaluate("zoomControl.clicked()")
        assert not clicked.isError(), clicked.toString()
        wait(lambda: abs(float(js("document.body.style.zoom")) - expected) < 0.001)
    checks.append("实际放大／重置按钮驱动 WebView2 缩放")
    regression = r"$ \underline{R1} $阻值最小，$ S_{1} $合闸。金额 $12 和 $20。\$x\$ 和 " + chr(96)+"$y$"+chr(96)
    reader.setProperty("text", regression)
    wait(lambda: js("document.body.innerText.includes('合闸')"))
    assert js("[...document.querySelectorAll('annotation')].map(n => n.textContent)") == [r"\underline{R1}", "S_{1}"]
    assert js("document.body.innerText.includes('金额 $12 和 $20。$x$ 和 $y$')")
    assert reader.property("text") == regression
    checks.append("带空格的连续公式与正文、金额、转义美元符号和行内代码保持区分")
    other = asset_root / "p2" / asset.name
    other.parent.mkdir()
    Image.new("RGB", (30,20), "blue").save(other)
    reader.setProperty("resources",[{"source":"same.jpg","path":str(path),"uri":path.as_uri()} for path in (asset,other)])
    reader.setProperty("text",f"![a]({asset.as_uri()}) ![b]({other.as_uri()}) ![ambiguous](same.jpg)")
    wait(lambda: js("document.querySelectorAll('img').length===3 && document.querySelectorAll('img')[1].naturalWidth===30"))
    assert js("[...document.querySelectorAll('img')].map(i=>i.naturalWidth)")==[60,30,0]
    assert js("document.querySelector('#notice').textContent.includes('无法唯一关联')")
    other.unlink()
    reader.setProperty("text",f"![deleted]({other.as_uri()})")
    wait(lambda: js("!!document.querySelector('img[alt=deleted]') || document.body.innerText.includes('deleted')"))
    wait(lambda: js("!document.querySelector('img[src]') && document.querySelector('#notice').textContent.includes('缺失')"))
    reader.setProperty("resources",[])
    checks.append("跨页同名图片按各自 URI 渲染，歧义和缺失资源阻止显示并提示")
    # 主题更新不替换文档，也不改原始内容。
    engine.evaluate('reader.presentation=Object.assign({},reader.presentation,{dark:true,background:"#171a1f",foreground:"#eeeeee"})')
    wait(lambda: js("document.documentElement.dataset.dark === 'true'"))
    assert js("getComputedStyle(document.body).backgroundColor") == "rgb(23, 26, 31)"
    # 超过 loadHtml 约 2 MiB 的内容通过分块脚本传输和分段渲染。
    long_source = ("普通段落内容。" * 100 + "\n\n") * 1200 + "\n\n# 长文尾部"
    assert len(long_source.encode("utf-8")) > 2 * 1024 * 1024
    reader.setProperty("text", long_source)
    wait(lambda: js("document.body.innerText.includes('普通段落内容')"))
    assert js("document.querySelectorAll('section').length > 100 && document.querySelectorAll('section:not(:empty)').length <= 3")
    assert not js("document.body.innerText.includes('长文尾部')")
    js("window.scrollTo(0, document.documentElement.scrollHeight); true")
    wait(lambda: js("document.body.innerText.includes('长文尾部')"))
    assert js("document.querySelector('section').childElementCount === 0")
    js("window.scrollTo(0,0); true")
    wait(lambda: js("document.body.innerText.includes('普通段落内容') && !document.body.innerText.includes('长文尾部')"))
    assert reader.property("text") == long_source
    # Insert a paragraph above the current one while the viewport changes.
    paragraphs = "\n\n".join(f"段落 {i}。" + "正文。" * 20 for i in range(80))
    reader.setProperty("text", paragraphs)
    wait(lambda: js("document.body.innerText.includes('段落 79')"))
    js("document.querySelectorAll('p')[40].scrollIntoView(); true")
    wait(lambda: js("scrollY>0"))
    view.resize(550,620)
    reader.setProperty("text", "# 新标题\n\n" + paragraphs + "\n\n新增内容")
    wait(lambda: js("document.body.innerText.includes('新增内容')"))
    assert js("Math.abs(document.querySelectorAll('p')[40].getBoundingClientRect().top)<40")
    js("window.scrollTo(0,document.body.scrollHeight); true")
    engine.evaluate("reader.resetScroll()")
    wait(lambda: js("window.scrollY === 0"))
    checks.append("浅深主题切换、超过 2 MiB 文档按可视区加载、跳页、回收、滚动复位通过")
    def resource_bytes(relative):
        resource = QFile(":/qt_res/" + relative)
        if not resource.exists(): resource.setFileName(str(module_root / "qt_res" / relative))
        assert resource.open(QIODevice.OpenModeFlag.ReadOnly)
        content = bytes(resource.readAll()); resource.close(); return content
    report = {"status": "PASS", "mode": "packaged" if args.packaged else "source", "checks": checks, "runtime": str(data), "source": qml_path,
              "dom": {key: value for key, value in dom.items() if key != "text"}, "longDocumentBytes": len(long_source.encode("utf-8")),
              "desktopCapture": "NOT_RUN", "sandboxDisabled": False,
              "sourceSha256": {"qt_res/qml/Widgets/DocumentMarkdownPreview.qml": hashlib.sha256(resource_bytes("qml/Widgets/DocumentMarkdownPreview.qml")).hexdigest(),
                  "py_src/document/markdown_preview.py": hashlib.sha256(preview_module.__loader__.get_data(preview_module.__file__)).hexdigest(),
                  "qt_res/preview/render.js": hashlib.sha256(resource_bytes("preview/render.js")).hexdigest()}}
    (work / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": "PASS", "checks": checks}, ensure_ascii=False))
    view.close()
    view.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    del handles


if __name__ == "__main__":
    main()
