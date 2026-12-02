// ===========================================
// =============== 右键弹出菜单 ===============
// ===========================================

import QtQuick 2.15
import QtQuick.Controls 2.15
import "Sequence.js" as Sequence

Popup {
    id: mRoot
    focus: true
    function popup() {
        x = parent.mouseX || 0
        y = parent.mouseY || 0
        open()
    }
    property var menuList: []
    property var childMenu_: null
    signal actionTriggered()
    property bool showTips: true
    property int highlighted: -1
    property var parentMenu_: null
    property point origin: Qt.point(0,0)

    function hover(i, pos) {
        if(!visible) return
        if(childMenu_ && highlighted !== i) {
            // Keep the old row while crossing the triangle to either near edge.
            const child = childMenu_
            const edge = child.contentItem.mapToItem(mRect, child.x > 0 ? 0 : child.width-2*child.padding, 0)
            const t = (pos.x-origin.x)/(edge.x-origin.x)
            if(t > 0 && t <= 1 &&
                pos.y >= origin.y + t*(edge.y-child.padding-origin.y) &&
                pos.y <= origin.y + t*(edge.y+child.height-origin.y)) {
                grace.row = i
                grace.restart()
                return
            }
        }
        grace.stop()
        origin = pos
        selectRow(i)
    }
    function selectRow(i) {
        if(highlighted === i && childMenu_) return
        if(highlighted !== i) closeChild()
        highlighted = i
        if(value(menuList[i],"children",5,[]).length)
            activate(menuList[i],rows.itemAt(i).y)
    }
    Timer {
        id: grace
        property int row
        interval: 450
        onTriggered: if(rows.itemAt(row) && rows.itemAt(row).hovered) mRoot.selectRow(row)
    }
    function key(event) {
        const n = menuList.length
        const step = event.key === Qt.Key_Up ? -1 : event.key === Qt.Key_Down ? 1 : 0
        if(step && n) {
            closeChild()
            for(let i=0;i<n;i++) {
                highlighted = highlighted < 0 ? (step > 0 ? 0 : n-1) : (highlighted+n+step)%n
                if(isEnabled(menuList[highlighted])) break
            }
        } else if(event.key === Qt.Key_Left && parentMenu_) {
            const parent = parentMenu_
            parent.closeChild()
            parent.contentItem.forceActiveFocus()
        } else if(highlighted>=0 && [Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space,Qt.Key_Right].includes(event.key)) {
            const entry = menuList[highlighted]
            if(event.key !== Qt.Key_Right || value(entry,"children",5,[]).length)
                activate(entry,rows.itemAt(highlighted).y)
            if(childMenu_) childMenu_.contentItem.forceActiveFocus()
        } else return
        event.accepted = true
    }
    onOpened: if(!parentMenu_) contentItem.forceActiveFocus()
    padding: size_.smallSpacing
    width: size_.line * 10
    // 兼容旧条目 [func, text, color]；新条目可含 enabled、tip、children。
    function value(entry, key, legacyIndex, fallback) {
        if(Sequence.isSequence(entry)) return entry.length > legacyIndex ? entry[legacyIndex] : fallback
        return entry && entry[key] !== undefined ? entry[key] : fallback
    }
    function isEnabled(entry) { return !!value(entry, "enabled", 3, true) }
    function closeChild() {
        if(!childMenu_) return
        const child = childMenu_
        childMenu_ = null
        child.close()
        child.destroy()
    }
    function activate(entry, y) {
        if(!isEnabled(entry)) return
        const children = value(entry, "children", 5, [])
        if(children.length) {
            if(childMenu_ && childMenu_.visible && highlighted === menuList.indexOf(entry)) return
            closeChild()
            highlighted = menuList.indexOf(entry)
            // 延迟创建同一菜单类型，避免静态递归实例化；沿用 Menu_ 的全部样式。
            const component = Qt.createComponent(Qt.resolvedUrl("Menu_.qml"))
            const child = component.createObject(mRect, {menuList: children, parentMenu_: mRoot, showTips:mRoot.showTips, focus:false})
            if(!child) return
            childMenu_ = child
            child.actionTriggered.connect(function() { mRoot.actionTriggered(); mRoot.close() })
            const rect = mRect.mapToItem(null,0,0)
            const windowWidth = mRect.Window.window ? mRect.Window.window.width : Infinity
            child.x = rect.x + mRect.width + child.width <= windowWidth ? mRect.width : -child.width
            child.y = y - child.padding
            child.open()
            return
        }
        const callback = value(entry, "action", 0, undefined)
        if(callback) callback()
        actionTriggered()
        close()
    }
    onClosed: { grace.stop(); closeChild(); highlighted = -1 }
    onMenuListChanged: closeChild() // 状态变化后不保留带旧 enabled/产物链接的子菜单。

    contentItem: Rectangle {
        id: mRect
        Keys.onPressed: event => mRoot.key(event)
        color: "transparent"
        implicitHeight: menuColumn.implicitHeight
        Column {
            id: menuColumn
            width: parent.width
            spacing: 2
            Repeater {
                id: rows
                model: menuList
                Item {
                    id: menuRow
                    readonly property bool hovered: rowHover.containsMouse
                    width: menuColumn.width
                    height: size_.line + size_.smallSpacing * 2
                    property var entry: mRoot.menuList[index]
                    Button_ {
                        objectName: mRoot.value(menuRow.entry, "objectName", 6, "")
                        anchors.fill: parent
                        radius: size_.btnRadius
                        bgColor_: mRoot.highlighted === index ? theme.coverColor2 : "transparent"
                        enabled: mRoot.isEnabled(menuRow.entry)
                        opacity: enabled ? 1 : 0.45
                        contentItem: Text_ {
                            id: menuText
                            text: mRoot.value(menuRow.entry, "text", 1, "")
                                + (mRoot.value(menuRow.entry, "children", 5, []).length ? "  ›" : "")
                            property string colorKey: mRoot.value(menuRow.entry, "color", 2, "textColor")
                            color: theme[colorKey] || theme.textColor
                            verticalAlignment: Text.AlignVCenter
                            function fitWidth() {
                                mRoot.width = Math.max(mRoot.width, implicitWidth + size_.spacing * 3)
                            }
                            Component.onCompleted: fitWidth()
                            onImplicitWidthChanged: fitWidth()
                        }
                        onClicked: mRoot.activate(menuRow.entry, menuRow.y)
                    }
                    // 禁用项仍可解释原因，不让悬停层接管鼠标点击。
                    MouseArea {
                        id: rowHover
                        anchors.fill: parent
                        hoverEnabled: true
                        acceptedButtons: Qt.NoButton
                        onPositionChanged: mouse => mRoot.hover(index,mapToItem(mRect,mouse.x,mouse.y))
                    }
                    ToolTip_ {
                        visible: mRoot.showTips && rowHover.containsMouse && text.length > 0
                        text: mRoot.value(menuRow.entry, "tip", 4, "")
                    }
                }
            }
        }
    }
    background: Rectangle {
        color: theme.specialBgColor
        border.width: 1
        border.color: theme.coverColor4
        radius: size_.panelRadius
    }
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 140 }
        NumberAnimation { property: "scale"; from: 0.98; to: 1; duration: 140; easing.type: Easing.OutCubic }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 100 } }
}
