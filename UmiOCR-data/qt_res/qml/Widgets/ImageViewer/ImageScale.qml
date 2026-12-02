// ==================================================
// =============== 可缩放的图片预览组件 ===============
// ==================================================

import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Window 2.15

import ".."

Rectangle {
    id: iRoot
    // ========================= 【接口】 =========================

    // 可设置
    property real scaleMax: 4.0 // 比例上下限
    property real scaleMin: 0.1 // 比例上下限
    property Item overlayLayer // 图片叠加层
    property var border: bRect.border // 边框
    // 只读
    property alias showImage: showImage // 图片组件
    property real scale: 1.0 // 图片缩放比例
    property int imageSW: 0 // 图片原始宽高
    property int imageSH: 0
    // 子类重写
    property var beforeShow: undefined // 展示图片之前执行的操作

    // 设置图片源，展示一张图片
    function setSource(source) {
        if(source) {
            // 特殊字符#替换为%23
            if(source.startsWith("file:///") && source.includes("#"))
                source = source.replace(new RegExp("#", "g"), "%23");
            showImage.source = source // 设置源
        }
        else
            showImage.source = ""
    }

    // 传入路径，展示图片
    function showPath(path) {
        if(beforeShow) beforeShow()
        showImage.showPath(path)
    }

    // 传入imgID，展示图片
    function showImgID(imgID) {
        if(beforeShow) beforeShow()
        showImage.showImgID(imgID)
    }

    // 清空展示
    function clear() {
        if(beforeShow) beforeShow()
        // showImage.clear()
        showImage.source = ""
        imageSW = imageSH = 0
    }

    // 复制当前图片
    function copyImage() {
        if(showImage.source == "") return
        const res = qmlapp.imageManager.copyImage(showImage.source)
        if(res === "[Success]")
            qmlapp.popup.simple(qsTr("复制图片"), "")
        else
            qmlapp.popup.simple(qsTr("复制图片失败"), res)
    }

    // 用系统默认应用打开图片
    function openImage() {
        if(showImage.source == "") return
        const res = qmlapp.imageManager.openImage(showImage.source)
        if(res === "[Success]")
            qmlapp.popup.simple(qsTr("打开图片"), "")
        else
            qmlapp.popup.simple(qsTr("打开图片失败"), res)
    }

    // 保存当前图片
    function saveImage() {
        if(showImage.source == "") return
        saveDialog.open()
    }

    FileDialog_ {
        id: saveDialog
        title: qsTr("保存图片")
        selectExisting: false
        selectFolder: false
        nameFilters: ["*.png", "*.jpg"]
        onAccepted: {
            if(!fileUrl) {
                console.log("文件对话框：未选择任何文件")
                return
            }
            let filePath = fileUrl
            const res = qmlapp.imageManager.saveImage(showImage.source, filePath)
            if(res.startsWith("[Success]"))
                qmlapp.popup.simple(qsTr("保存图片"), res)
            else
                qmlapp.popup.simple(qsTr("保存图片失败"), res)
        }
    }

    // ========================= 【处理】 =========================

    Component.onCompleted: {
        // 叠加层挂父级
        if(overlayLayer)
            overlayLayer.parent = showImage
    }
    

    // 图片组件的状态改变
    function imageStatusChanged(s) {
        // 已就绪
        if(s == Image.Ready) {
            imageSW = showImage.sourceSize.width // 记录图片原始宽高
            imageSH = showImage.sourceSize.height
            imageFullFit() // 初始大小
        }
        else {
            zoom.stop()
            imageSW = imageSH = 0
            iRoot.scale = 1 
        }
    }

    function imagePointAt(viewX, viewY) {
        const visualX = (showImageContainer.width - imageSW * iRoot.scale) / 2
        const visualY = (showImageContainer.height - imageSH * iRoot.scale) / 2
        return [
            Math.max(0, Math.min(imageSW,
                (flickable.contentX + viewX - visualX) / iRoot.scale)),
            Math.max(0, Math.min(imageSH,
                (flickable.contentY + viewY - visualY) / iRoot.scale)),
        ]
    }

    // 缩放，传入 flag>0 放大， <0 缩小 ，0回归100%。默认以相框中心为锚点。
    function imageScaleAddSub(flag=0, step=0.1, anchorX=undefined, anchorY=undefined) {
        zoom.stop()
        if(showImage.status != Image.Ready) return
        const ax = anchorX === undefined ? flickable.width / 2 : anchorX
        const ay = anchorY === undefined ? flickable.height / 2 : anchorY
        const sourcePoint = imagePointAt(ax, ay)
        // 计算缩放比例
        let s = 1.0 // flag==0 时复原
        if (flag > 0) {  // 放大
            s = iRoot.scale * (1 + step)
            // 禁止大于上限 或 图片填满大小（裁切）
            const max = Math.min(4,scaleMax)
            if(s > max) s = max
        }
        else if(flag < 0) {  // 缩小
            s = iRoot.scale / (1 + step)
            // 禁止小于下限 或 图片填满大小（不裁切）
            const min = Math.min(flickable.width/imageSW, flickable.height/imageSH, scaleMin)
            if(s < min) s = min
        }

        applyScale(s, ax, ay, sourcePoint)
    }

    property real wheelScale: 1
    property point wheelAnchor
    property var wheelPoint
    onWheelScaleChanged: if(zoom.running) applyScale(wheelScale, wheelAnchor.x, wheelAnchor.y, wheelPoint)
    NumberAnimation {
        id: zoom
        target: iRoot
        property: "wheelScale"
        duration: 135
        easing.type: Easing.OutCubic
    }
    Connections {
        target: showImage
        function onSourceChanged() { zoom.stop() }
    }

    function applyScale(s, ax, ay, sourcePoint) {
        iRoot.scale = Number(s)
        const newVisualX = (showImageContainer.width - imageSW * iRoot.scale) / 2
        const newVisualY = (showImageContainer.height - imageSH * iRoot.scale) / 2
        const targetX = newVisualX + sourcePoint[0] * iRoot.scale - ax
        const targetY = newVisualY + sourcePoint[1] * iRoot.scale - ay
        flickable.contentX = Math.max(0, Math.min(
            Math.max(0, showImageContainer.width - flickable.width), targetX))
        flickable.contentY = Math.max(0, Math.min(
            Math.max(0, showImageContainer.height - flickable.height), targetY))
    }

    // 图片填满组件，不裁切
    function imageFullFit() {
        zoom.stop()
        if(showImage.source == "" || imageSW <= 0) return
        iRoot.scale = Math.min(4,scaleMax,flickable.width/imageSW, flickable.height/imageSH)
        // 图片中心对齐相框
        flickable.contentY =  - (flickable.height - showImageContainer.height)/2
        flickable.contentX =  - (flickable.width - showImageContainer.width)/2
    }
    
    // ======================== 【布局】 =========================
    color: theme.bgColor


    // 滑动区域，显示图片，监听左键拖拽
    Flickable {
        id: flickable
        anchors.fill: parent
        contentWidth: showImageContainer.width
        contentHeight: showImageContainer.height
        clip: true
        
        // 图片容器，大小不小于滑动区域
        Item {
            id: showImageContainer
            width: Math.max( imageSW * iRoot.scale , flickable.width )
            height: Math.max( imageSH * iRoot.scale , flickable.height )
            Image_ {
                id: showImage
                anchors.centerIn: parent
                width: sourceSize.width
                height: sourceSize.height
                scale: iRoot.scale
                onStatusChanged: imageStatusChanged(status)
                // Preserve the original coordinate system for text and ignore-area overlays.
                Image {
                    id: detail
                    objectName: "splineTile"
                    asynchronous: true
                    cache: false
                    z: 0
                    visible: status === Image.Ready && original === String(showImage.source)
                    property string original: ""
                    readonly property real ratio: Screen.devicePixelRatio * iRoot.scale
                    readonly property real leftEdge: Math.max(0,(flickable.contentX-(parent.parent.width-imageSW*iRoot.scale)/2)/iRoot.scale)
                    readonly property real topEdge: Math.max(0,(flickable.contentY-(parent.parent.height-imageSH*iRoot.scale)/2)/iRoot.scale)
                    readonly property real spanX: Math.max(0,Math.min(imageSW-leftEdge,flickable.width/iRoot.scale))
                    readonly property real spanY: Math.max(0,Math.min(imageSH-topEdge,flickable.height/iRoot.scale))
                    readonly property string request: [leftEdge,topEdge,spanX,spanY,
                        Math.max(1,Math.round(spanX*ratio)),Math.max(1,Math.round(spanY*ratio))].join(",")
                        + "/" + encodeURIComponent(String(showImage.source))
                    onRequestChanged: redraw.restart()
                    Timer {
                        id: redraw
                        interval: 50
                        onTriggered: {
                            if(typeof UmiTiles === "undefined" || !detail.spanX || !detail.spanY || showImage.status!==Image.Ready) {
                                detail.source = ""
                                return
                            }
                            detail.x=detail.leftEdge; detail.y=detail.topEdge
                            detail.width=detail.spanX; detail.height=detail.spanY
                            detail.original=String(showImage.source)
                            detail.source="image://spline/"+detail.request
                        }
                    }
                    Rectangle { anchors.fill:parent; color:iRoot.color; z:-1 }
                }
            }
        }

        // 滚动条
        ScrollBar.vertical: ScrollBar { }
        ScrollBar.horizontal: ScrollBar { }
    }

    // 监听滚轮缩放
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.NoButton
        // 滚轮缩放
        onWheel: function(wheel) {
            let delta = wheel.angleDelta.y
            if(delta === 0 && wheel.pixelDelta)
                delta = wheel.pixelDelta.y
            if(delta === 0) return
            if(showImage.status !== Image.Ready || !imageSW || !imageSH) return
            const base = zoom.running ? zoom.to : iRoot.scale
            const min = Math.min(flickable.width/imageSW, flickable.height/imageSH, scaleMin)
            const max = Math.min(4,scaleMax)
            zoom.stop()
            wheelAnchor = Qt.point(wheel.x, wheel.y)
            wheelPoint = imagePointAt(wheel.x, wheel.y)
            wheelScale = iRoot.scale
            zoom.from = wheelScale
            zoom.to = Math.max(min, Math.min(max, base * Math.pow(1.1,delta / 120)))
            zoom.start()
            wheel.accepted = true
        }
    }

    // 边框
    Rectangle {
        id: bRect
        anchors.fill: parent
        color: "#00000000"
        border.width: 1
        border.color: theme.coverColor4
    }
}
