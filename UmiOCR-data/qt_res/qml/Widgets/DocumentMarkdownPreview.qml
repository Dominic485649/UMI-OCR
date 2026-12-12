import QtQuick 2.15
import QtQuick.Window 2.15
import QtWebView
import MarkdownPreviewConnector 1.0

Rectangle {
    id: reader
    color: theme.bgColor
    property bool painted: false
    readonly property bool empty: !text.trim().length
    property bool obscured: typeof qmlapp !== "undefined" && !!qmlapp.popup && !!qmlapp.popup.modalVisible
    property string text: ""
    property var resources: []
    property string errorText: ""
    property bool ready: false
    property bool visited: false
    onEmptyChanged: if(empty) visited = false
    property real previewZoom: 1.0
    property int revision: 0
    property alias browser: browserLoader.item
    property var presentation: ({
        background: String(theme.bgColor), foreground: String(theme.textColor),
        muted: String(theme.subTextColor), link: String(theme.specialTextColor || theme.textColor),
        border: String(theme.coverColor3), font: theme.dataFontFamily,
        fontSize: size_.text,
        dark: (theme.bgColor.r * 0.2126 + theme.bgColor.g * 0.7152 + theme.bgColor.b * 0.0722) < 0.5,
        empty: qsTr("解析结果将在这里渲染。可切换到 Markdown 源码查看原始内容。"),
        blocked: qsTr("部分图片缺失、无法唯一关联、未获授权或超出预览预算，已阻止加载。原始 Markdown 未改变。"),
        longBlock: qsTr("此段内容较长，按源码显示以保持预览响应。")
    })

    onWidthChanged: {
        if(ready && browserLoader.item) browserLoader.item.runJavaScript("umiPreview.reflow()")
    }
    function resetScroll() {
        if(refreshTimer.running) painted = false
        if(ready && browserLoader.item) browserLoader.item.runJavaScript("umiPreview.resetScroll()")
    }
    property bool dirty: true
    property string request: ""
    function refresh() {
        revision++
        dirty = true
        reveal.stop()
        pump.stop()
        refreshTimer.restart()
    }
    function renderDocument() {
        if(!ready || !browserLoader.item || !visible || empty || !dirty) return
        refreshTimer.stop()
        dirty = false
        errorText = ""
        request = ""
        browserLoader.item.controller.prepare(text, resources, reader.pageSpans || [])
        pump.interval = 1
        pump.restart()
    }
    // One WebView call in flight. Prioritize new visible text over a pending raster tile.
    Timer {
        id: pump
        onTriggered: {
            const web = reader.browser, ticket = reader.revision
            if(!web || !web.controller || !reader.ready || !reader.visible || reader.obscured || reader.dirty) return
            let script = web.controller.nextScript(reader.request)
            reader.request = ""
            if(script === "pending") { interval = 12; restart(); return }
            if(script === "size") {
                reader.errorText = qsTr("文档超过 16 MiB 预览预算，请查看 Markdown 源码或导出文件。")
                web.runJavaScript("umiPreview.clear()")
                return
            }
            const busy = script === "busy"
            if(busy) script = ""
            if(script.startsWith("umiPreview.begin(")) {
                script = "umiPreview.theme(" + JSON.stringify(reader.presentation) + ");" + script
                reveal.restart()
            }
            web.runJavaScript(script + ";umiPreview.nextRequest(" + !busy + ")", job => {
                if(ticket !== reader.revision || !reader.ready || web !== reader.browser) return
                if(job === "sleep") return
                reader.request = job || ""
                pump.interval = job || script || busy ? 1 : 48
                if(reader.visible && !reader.obscured) pump.restart()
            })
        }
    }
    function resume() {
        if(!visible || !ready || obscured) return
        if(dirty) refreshTimer.restart()
        else if(!errorText) pump.restart()
    }
    onVisibleChanged: resume()
    onObscuredChanged: resume()
    onTextChanged: refresh()
    onResourcesChanged: refresh()
    onPresentationChanged: {
        if(ready && browserLoader.item)
            browserLoader.item.runJavaScript("umiPreview.theme(" + JSON.stringify(presentation) + ")")
    }
    Timer { id: refreshTimer; interval: 80; onTriggered: reader.renderDocument() }

    Row {
        id: zoomControls
        anchors.top: parent.top
        anchors.right: parent.right
        height: size_.line * 1.5
        spacing: size_.spacing / 2
        Button_ { objectName: "markdownZoomOut"; height: parent.height; text_: "−"; toolTip: qsTr("缩小"); onClicked: reader.previewZoom = Math.max(0.5, reader.previewZoom / 1.1) }
        Button_ { objectName: "markdownZoomReset"; height: parent.height; text_: Math.round(reader.previewZoom * 100) + "%"; toolTip: qsTr("重置缩放"); onClicked: reader.previewZoom = 1.0 }
        Button_ { objectName: "markdownZoomIn"; height: parent.height; text_: "+"; toolTip: qsTr("放大"); onClicked: reader.previewZoom = Math.min(4, reader.previewZoom * 1.1) }
    }
    WheelHandler {
        target: null
        acceptedModifiers: Qt.ControlModifier
        onWheel: event => {
            reader.previewZoom = Math.max(0.5, Math.min(4, reader.previewZoom * Math.pow(1.1,(event.angleDelta.y || event.pixelDelta.y)/120)))
            event.accepted = true
        }
    }
    MarkdownPreviewConnector { id: environment }
    Component.onCompleted: if (!environment.available) reader.loadError()
    Loader {
        id: browserLoader
        anchors.fill: parent
        anchors.topMargin: zoomControls.height + size_.spacing / 2
        // 逻辑测试、未显示页签和未入窗口的组件不创建 Chromium 页面。
        active: !reader.empty && !!environment && environment.available && (reader.visible || reader.visited) && reader.Window.window !== null
        onActiveChanged: if(!active) { reader.ready = reader.painted = false; reader.dirty = true; reader.revision++; pump.stop() }
        sourceComponent: WebView {
            id: web
            objectName: "markdownWebView"
            property alias controller: controller
            MarkdownPreviewConnector { id: controller }
            settings.allowFileAccess: true
            Component.onCompleted: url = controller.shellUrl
            // Mount the native child before navigation. Creating it hidden can leave a
            // transparent HWND when first shown. Keep its layout, outside the client.
            property bool mounted: false
            x: !reader.painted || reader.obscured || reader.errorText ? -2 * (reader.Window.window ? reader.Window.window.width : width) : 0
            visible: !mounted || (!reader.obscured && !reader.errorText)
            Connections {
                target: reader
                function onPaintedChanged() { if(reader.painted) web.mounted = true }
            }
            onLoadingChanged: request => {
                if(request.status === WebView.LoadSucceededStatus && url.toString() === controller.shellUrl.toString()) {
                    reader.ready = true
                    reader.visited = true
                    reader.errorText = ""
                    reader.updateZoom()
                    reader.renderDocument()
                } else if(request.status === WebView.LoadFailedStatus) reader.loadError()
            }
        }
    }
    Timer {
        id: reveal
        interval: reader.browser && !reader.browser.mounted ? 240 : 32
        onTriggered: {
            const ticket = reader.revision
            if(!reader.ready || !reader.browser || refreshTimer.running) return
            reader.browser.runJavaScript("Boolean(umiPreview.firstFrame)", ok => {
                if(ticket!==reader.revision) return
                if(ok) { reader.errorText = ""; reader.painted=true }
                else reveal.restart()
            })
        }
    }
    function loadError() {
        reader.errorText = qsTr("请安装或修复 Microsoft Edge WebView2 Runtime。仍可查看源码或导出文件。")
    }
    Timer {
        interval: 12000
        running: browserLoader.active && reader.visible && !reader.painted && !reader.obscured && !reader.errorText
        onTriggered: reader.loadError()
    }
    function updateZoom() {
        if(ready && browserLoader.item) browserLoader.item.runJavaScript("document.body.style.zoom=" + previewZoom)
    }
    onPreviewZoomChanged: updateZoom()
    Text_ {
        anchors.fill: parent
        anchors.margins: size_.spacing
        visible: !!reader.errorText || reader.empty || !reader.painted
        text: reader.errorText || (reader.empty ? reader.presentation.empty : qsTr("正在加载预览…"))
        anchors.topMargin: zoomControls.height + size_.spacing
        wrapMode: Text.Wrap
        color: theme.subTextColor
    }
}
