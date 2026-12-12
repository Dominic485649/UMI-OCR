// ==================================================
// ===============     简单通知弹窗    ===============
// =============== 无确认，计时自动消失 ===============
// ==================================================

import QtQuick 2.15
import QtQuick.Window 2.15

import "../Widgets"

Item {
    id: notifications
    // ========================= 【对外接口】 =========================

    function show(title, msg, showType) {
        if(showType=="default") {
            showType = qmlapp.globalConfigs.getValue("window.simpleNotificationType")
        }
        if(showType=="none") {
            return // 不发送
        }
        const time = 3000
        // 强制发送外部
        if(showType=="onlyOutside") { 
            notificationWindow.show(title, msg, time)
        }
        // 主窗口可见，发送内部
        else if(qmlapp.mainWin.getVisibility()) {
            if(showType=="inside" || showType=="onlyInside") {
                notificationPopup.show(title, msg, time)
            }
        }
        // 主窗口不可见，发送外部
        else {
            if(showType=="inside") {
                // 发送外部通知
                notificationWindow.show(title, msg, time)
            }
        }
    }

    // ========================= 【内部模式】 =========================

    // WebView2 有独立的原生子窗口。通知也要使用窗口，随主窗移动，不抢焦点。
    Window {
        id: notificationPopup
        objectName: "internalNotification"
        transientParent: notifications.Window.window
        flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint
        color: "transparent"
        width: nscPopup.width + nscPopup.shadowWidth
        height: nscPopup.height + nscPopup.shadowWidth
        x: transientParent ? transientParent.x + Math.round((transientParent.width - width) / 2) : 0
        y: transientParent ? transientParent.y + transientParent.height - height - Math.round(nscPopup.height / 2) : 0
        onTransientParentChanged: if(!notificationPopup.transientParent) visible = false
        Connections {
            target: notificationPopup.transientParent
            function onVisibilityChanged() {
                if(!target || !target.visible || target.visibility === Window.Minimized) notificationPopup.visible = false
            }
        }

        function show(title, msg, time) {
            fadeOut.stop()
            nscPopup.show(title, msg, time)
            opacity = 1
            visible = true
            raise()
            if(qmlapp.enabledEffect) fadeIn.restart()
        }
        function dismiss() {
            fadeIn.stop()
            if(qmlapp.enabledEffect) fadeOut.restart()
            else visible = false
        }
        MessageSimpleComp {
            id: nscPopup
            width: Math.min(size_.line * 20, Math.max(size_.line * 6,
                (notificationPopup.transientParent ? notificationPopup.transientParent.width : size_.line * 20) - size_.spacing * 2))
            anchors.centerIn: parent
            onHided: notificationPopup.dismiss
        }
        NumberAnimation {
            id: fadeIn
            target: notificationPopup
            property: "opacity"
            duration: 150
            from: 0
            to: 1
        }
        NumberAnimation {
            id: fadeOut
            target: notificationPopup
            property: "opacity"
            duration: 150
            to: 0
            onFinished: notificationPopup.visible = false
        }
    }

    // ========================= 【外部模式】 =========================

    Window  {
        id: notificationWindow

        /* TODO
        当：主窗口初始隐藏，弹出通知弹窗，隐藏通知弹窗，恢复主窗口。会报错：
        Conflicting properties 'visible' and 'visibility' for Window 'notificationWindow'
        似乎不影响使用，待调查。
        */

        // 显示通知弹窗
        function show(title, msg, time) {
            let screenWidth = Screen.width
            let screenHeight = Screen.height
            x = (screenWidth - width) / 2 // 水平居中
            nscWindow.show(title, msg, time) // 传入信息
            if(qmlapp.enabledEffect) { // 出现动画
                enterAnimeWin.start()
            }
            else { // 无动画时，y瞬间出现
                y = screenHeight-showY
            }
            visibility = Window.Windowed
        }
        // 隐藏通知弹窗
        function hide() {
            if(qmlapp.enabledEffect) { // 关闭动画
                exitAnimeWin.start()
            }
            else { // 无动画时，瞬间关闭
                visibility = Window.Hidden
            }
        }
        // 属性
        property real showY: nscWindow.height+100 // 显示位置高度
        visibility: Window.Hidden
        flags: Qt.Popup | Qt.NoDropShadowWindowHint | Qt.WindowStaysOnTopHint // 弹出式，无阴影，置顶
        color: "#00000000"
        width: nscWindow.width+nscWindow.shadowWidth // 长宽要加上阴影宽度
        height: nscWindow.height+nscWindow.shadowWidth
        Component.onCompleted: y=Screen.height-showY // 初始y值，防止theme未加载导致第一次调用异常
        MessageSimpleComp {
            id: nscWindow
            anchors.centerIn: parent
            onHided: notificationWindow.hide // 关闭事件
        }
        // 进入动画
        ParallelAnimation {
            id: enterAnimeWin
            running: false
            NumberAnimation { 
                target: notificationWindow
                property: "y"
                duration: 200
                from: Screen.height
                to: Screen.height-notificationWindow.showY
                easing.type: Easing.OutCubic
            }
        }
        // 关闭动画
        ParallelAnimation {
            id: exitAnimeWin
            running: false
            onStopped: {
                notificationWindow.visibility = Window.Hidden
            }
            NumberAnimation { 
                target: notificationWindow
                property: "y"
                duration: 200
                from: Screen.height-notificationWindow.showY
                to: Screen.height
                easing.type: Easing.InCubic
            }
        }
    }
}
