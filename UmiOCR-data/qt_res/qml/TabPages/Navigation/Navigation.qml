// ================================================
// =============== 导航页（识别工作台） ===============
// ================================================

import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

import ".."
import "../.."
import "../../Widgets"

TabPage {
    id: naviPage
    component HomeButton: Button_ {
        activeFocusOnTab: true
        onActiveFocusChanged: if(activeFocus) naviPage.revealItem(this)
        bgColor_: theme.coverColor1
        borderWidth: visualFocus ? 2 : 1
        borderColor: visualFocus ? theme.specialTextColor : theme.coverColor3
        Accessible.name: text_
    }
    ListModel { id: pageModel }

    // 保留独立链接文本与安装版本；入口焦点和悬停均不替换它们。
    property string welcomeText: qsTr("项目链接")+`   •   [`+qsTr("仓库链接")+`](${UmiAbout.url.home})    [`+qsTr("插件拓展")+`](${UmiAbout.url.plugins})    [`+qsTr("问题反馈")+`](${UmiAbout.url.issue})`
    property string introText: welcomeText
    onWelcomeTextChanged: introText = welcomeText
    property var installedVersions: versionLines()
    readonly property bool hasOcrPlugin: qmlapp.globalConfigs.pluginStates.some(
        info => info.state === "ready" && (info.capabilities || []).indexOf("ocr") >= 0)

    readonly property var updater: typeof UmiUpdates === "undefined" ? null : UmiUpdates
    readonly property var localVersions: updater ? updater.local() : ({})
    readonly property bool hasUpdates: !!updater && packages.some(
        item => localVersions[item.key] && updater.available[item.key])
    readonly property var packages: [
        {key: "host", name: "Umi-OCR", id: ""},
        {key: "ppocr", name: "PP-OCR", id: "win32_PaddleOCRv6_WinML"},
        {key: "paddlevl", name: "PaddleOCR-VL", id: "win32_PaddleOCRVL_1_6"}
    ]
    function versionLines() {
        const lines = ["Umi-OCR  " + UmiAbout.version.string]
        for(const info of qmlapp.globalConfigs.pluginStates) {
            const state = info.state === "ready" ? "" : "  [" + qmlapp.globalConfigs.pluginStateText(info.state) + "]"
            lines.push((info.name || info.id) + "  " + (info.version || "-") + state)
        }
        return lines
    }
    function initData() {
        introText = welcomeText
        pageModel.clear()
        const f = qmlapp.tab.infoList
        for(let i = 1, c = f.length; i < c; i++) {
            pageModel.append({
                "title": f[i].title,
                "intro": f[i].intro,
                "pageKey": f[i].key || "",
                "infoIndex": i,
            })
        }
    }
    function summaryFor(intro) {
        // 页面简介的首段是用途，后面的格式／协议清单留在对应页面说明中。
        return String(intro || "").replace(/^#{1,6}[^\n]*(?:\n|$)/, "").trim()
            .split(/\n\s*\n/)[0].replace(/`/g, "")
    }
    function openTask(infoIndex) {
        const index = qmlapp.tab.getTabPageIndex(naviPage)
        if(index >= 0) return qmlapp.tab.changeTabPage(index, infoIndex)
    }
    // 键盘到达视口外入口时滚动呈现焦点，不把可聚焦误当成可见。
    function revealItem(item) {
        const view = workbench.contentItem
        if(!view || view.contentY === undefined) return
        const top = item.mapToItem(view.contentItem, 0, 0).y
        let y = view.contentY
        if(top < y) y = top
        else if(top + item.height > y + view.height) y = top + item.height - view.height
        view.contentY = Math.max(0, Math.min(y, Math.max(0, view.contentHeight - view.height)))
    }
    function openSettings(groupKey) {
        const page = openTask(qmlapp.tab.infoList.findIndex(item => item.key === "GlobalConfigsPage"))
        if(page && groupKey) page.focusGroup(groupKey)
    }
    Connections {
        target: qmlapp.tab
        function onInfoListChanged() { naviPage.initData() }
    }
    Component.onCompleted: initData()

    ScrollView {
        id: workbench
        objectName: "navigationWorkbench"
        anchors.fill: parent
        anchors.margins: size_.spacing * 2
        contentWidth: availableWidth
        clip: true

        Column {
            width: workbench.availableWidth
            spacing: size_.spacing * 2

            Column {
                width: parent.width
                spacing: size_.smallSpacing
                Text_ {
                    width: parent.width
                    text: qsTr("欢迎使用 Umi-OCR")
                    font.pixelSize: size_.largeText * 1.25
                    font.bold: true
                    wrapMode: Text.Wrap
                }
            }

            GridLayout {
                id: workspaceLayout
                width: parent.width
                columns: width >= size_.line * 46 ? 2 : 1
                columnSpacing: size_.spacing * 2
                rowSpacing: size_.spacing * 2

                // 标题跨列，下方两区从同一行上沿开始；窄窗仍按功能区、版本卡片排列。
                RowLayout {
                    Layout.columnSpan: workspaceLayout.columns
                    Layout.fillWidth: true
                    spacing: size_.spacing
                    Text_ {
                        objectName: "navigationTaskHeading"
                        Layout.fillWidth: true
                        text: qsTr("功能页")
                        font.bold: true
                    }
                    HomeButton { objectName: "navigationSettings"; text_: qsTranslate("PagesManager", "全局设置"); onClicked: naviPage.openSettings("") }
                    HomeButton { objectName: "navigationAbout"; text_: qsTranslate("PagesManager", "关于"); onClicked: naviPage.openTask(qmlapp.tab.infoList.findIndex(item => item.key === "About")) }
                }

                GridLayout {
                    id: taskGrid
                    objectName: "navigationTaskGrid"
                    Layout.fillWidth: true
                    Layout.preferredWidth: size_.line * 29
                    Layout.minimumWidth: 0
                    Layout.fillHeight: false
                    Layout.alignment: Qt.AlignTop
                    columns: width >= size_.line * 28 ? 2 : 1
                    columnSpacing: size_.spacing
                    rowSpacing: size_.spacing
                    Repeater {
                        model: pageModel
                        NavigationTask {
                            objectName: "navigationTask_" + pageKey
                            onActiveFocusChanged: if(activeFocus) naviPage.revealItem(this)
                            visible: pageKey !== "GlobalConfigsPage" && pageKey !== "About"
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            Layout.fillHeight: true
                            Layout.minimumWidth: 0
                            text_: title
                            description: naviPage.summaryFor(intro)
                            onClicked: naviPage.openTask(infoIndex)
                        }
                    }
                }

                Panel {
                    objectName: "navigationVersionCard"
                    Layout.fillWidth: true
                    Layout.preferredWidth: size_.line * 17
                    Layout.minimumWidth: 0
                    Layout.fillHeight: false
                    Layout.alignment: Qt.AlignTop
                    implicitHeight: environmentColumn.implicitHeight + size_.spacing * 4
                    Column {
                        id: environmentColumn
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: size_.spacing * 2
                        spacing: size_.spacing
                        RowLayout {
                            width: parent.width
                            Text_ { Layout.fillWidth: true; text: qsTr("当前版本"); font.bold: true }
                            HomeButton {
                                objectName: "navigationCheck"
                                Layout.alignment: Qt.AlignRight
                                text_: hasUpdates ? qsTr("点击更新") : qsTr("检查更新")
                                Accessible.name: qsTr("全部组件") + " " + text_
                                enabled: !!updater && !updater.busy
                                onClicked: hasUpdates ? updater.installAvailable() : updater.check(true)
                            }
                        }
                        Repeater {
                            model: packages
                            RowLayout {
                                id: packageRow
                                width: environmentColumn.width
                                readonly property var info: qmlapp.globalConfigs.pluginStates.find(i => i.id === modelData.id)
                                readonly property string current: localVersions[modelData.key] ||
                                    (modelData.key === "host" ? UmiAbout.version.string : info && info.version || "")
                                readonly property string nextVersion: updater && updater.available[modelData.key] || ""
                                Flow {
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    Layout.preferredWidth: 1
                                    spacing: size_.smallSpacing
                                    Text_ {
                                        width: Math.min(implicitWidth, parent.width)
                                        text: modelData.name
                                        elide: Text.ElideRight
                                    }
                                    Text_ {
                                        id: versionLabel
                                        text: packageRow.current || qsTr("未安装")
                                        textFormat: Text.PlainText
                                        rightPadding: dot.visible ? dot.width + 2 : 0
                                        Rectangle {
                                            id: dot
                                            objectName: "navigationDot_" + modelData.key
                                            visible: !!packageRow.current && !!packageRow.nextVersion
                                            width: Math.max(6, Math.round(size_.text * 0.35))
                                            height: width
                                            radius: width / 2
                                            color: "#f23d50"
                                            anchors.top: parent.top
                                            anchors.right: parent.right
                                        }
                                    }
                                    Text_ {
                                        visible: !!info && info.state !== "ready"
                                        text: visible ? qmlapp.globalConfigs.pluginStateText(info.state) : ""
                                        color: theme.subTextColor
                                    }
                                }
                                HomeButton {
                                    objectName: "navigationUpdate_" + modelData.key
                                    Layout.alignment: Qt.AlignRight
                                    text_: !packageRow.current ? qsTr("下载安装") : packageRow.nextVersion ? qsTr("点击更新") : qsTr("检查更新")
                                    Accessible.name: modelData.name + " " + text_ + " " + packageRow.nextVersion
                                    enabled: !!updater && !updater.busy
                                    onClicked: updater.component(modelData.key)
                                }
                            }
                        }
                        RowLayout {
                            width: parent.width
                            visible: !!localVersions.gpu
                            enabled: !!updater && !updater.busy
                            Text_ {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                text: qsTr("VL 运行库")
                                wrapMode: Text.Wrap
                            }
                            HomeButton { objectName: "navigationGpu"; text_: localVersions.gpu === "present" ? qsTr("校验修复") : qsTr("下载"); onClicked: updater.runtime(false) }
                            HomeButton { objectName: "navigationGpuOffline"; text_: qsTr("导入"); onClicked: updater.runtime(true) }
                        }
                        Repeater {
                            model: qmlapp.globalConfigs.pluginStates
                            Text_ {
                                width: environmentColumn.width
                                visible: !packages.some(item => item.id === modelData.id)
                                text: installedVersions[index+1] || ""
                                textFormat: Text.PlainText
                                wrapMode: Text.Wrap
                                color: theme.subTextColor
                            }
                        }
                        Text_ {
                            width: parent.width
                            visible: !!text
                            text: updater ? updater.caption : ""
                            textFormat: Text.PlainText
                            wrapMode: Text.Wrap
                            color: theme.subTextColor
                        }
                        Flow {
                            width: parent.width
                            spacing: size_.spacing
                            HomeButton {
                                objectName: "navigationImport"
                                text_: qsTr("离线安装")
                                enabled: !!updater && !updater.busy
                                onClicked: updater.importPackage()
                            }
                            HomeButton {
                                objectName: "navigationPluginSettings"
                                text_: qsTranslate("GlobalConfigs", "插件管理")
                                onClicked: naviPage.openSettings("plugins")
                            }
                        }
                    }
                }
            }

            MarkdownView {
                id: introView
                width: parent.width
                height: Math.max(size_.line * 2.5, Math.min(contentHeight, size_.line * 7))
                text: introText
            }
        }
    }
    DropArea_ {
        id: addDocsDropArea
        anchors.fill: parent
        tips: qsTr("请打开对应标签页（如批量OCR、批量文档），再拖入文件。")
    }
}
