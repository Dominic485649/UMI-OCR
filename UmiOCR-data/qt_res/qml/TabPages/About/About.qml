// ===================================================
// =============== 功能页：关于/检查更新 ===============
// ===================================================

import QtQuick 2.15
import QtQuick.Controls 2.15

import ".."
import "../../Widgets"

TabPage {
    id: tabPage

    Panel{
        anchors.fill: parent
        anchors.margins: size_.line

        ScrollView {
            anchors.fill: parent
            anchors.margins: size_.spacing
            anchors.leftMargin: size_.line * 2
            anchors.rightMargin: size_.line * 2
            contentWidth: width
            clip: true

            Column {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.rightMargin: size_.spacing * 2
                spacing: size_.spacing
                clip: true

                // ==================== 标题 ====================

                Image {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    height: size_.line * 10
                    fillMode: Image.PreserveAspectFit
                    source: "../../../images/Umi-OCR_logo_full.png"
                }
                Text_ {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("开源、免费的离线OCR软件")
                }
                SplitLine {}

                // ==================== 软件 / 项目信息 ====================

                Text_ {text: qsTr("当前版本") + "   •   " + UmiAbout.version.string}
                Button_ { text_: qsTr("检查更新"); onClicked: UmiUpdates.check(true) }
                Text_ { id: updateStatus; width: parent.width; wrapMode: Text.Wrap }
                Connections {
                    target: UmiUpdates
                    function onStatus(value) { updateStatus.text = value }
                }
                Text_ { text: "PDF · PyMuPDF 1.28.2 / MuPDF 1.28.2 · " + qsTr("第三方声明见 licenses.tar") }
                UrlList {
                    title: qsTr("项目链接")
                    urlList: [
                        {text:qsTr("官方网站"), url:UmiAbout.url.home},
                        {text:qsTr("插件拓展"), url:UmiAbout.url.plugins},
                        {text:qsTr("问题反馈"), url:UmiAbout.url.issue},
                        {text:"QQ: AWJ | Umi-OCR", url:UmiAbout.url.contact},
                        {text:"Umi-OCR · hiroi-sora", url:UmiAbout.url.upstream},
                    ]
                }
                UrlList {
                    title: qsTr("发布地址")
                    urlList: [
                        {text:"Umi-OCR · GitHub Releases", url:UmiAbout.url.release},
                        {text:"CUDA · GitHub Releases", url:UmiAbout.url.pluginsRelease},
                    ]
                }
                UrlList {
                    title: qsTr("许可协议")
                    urlList: [
                        {text:UmiAbout.license.type, url:UmiAbout.license.url},
                    ]
                }
                SplitLine {}

                // ==================== 开发者 ====================

                UrlList {
                    title: qsTr("作者")
                    urlList: (() => {
                        let as = UmiAbout.authors, t = []
                        for(const i in as)
                            t.push({ text: as[i].name, url: as[i].url, })
                        return t
                    })()
                }
                Text_ {text: qsTr("译者")}
                Repeater {
                    model: UmiAbout.localization

                    UrlList {
                        anchors.leftMargin: size_.line * 2
                        textSize: size_.smallText
                        title: UmiAbout.localization[index].language
                        urlList: (() => {
                            let as = UmiAbout.localization[index].translators, t = []
                            for(const i in as)
                                t.push({ text: as[i].name, url: as[i].url, })
                            return t
                        })()
                    }
                }
                SplitLine {}

                // ==================== 系统 / Debug信息 ====================

                Row {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    spacing: size_.spacing
                    Text_ {
                        id: systemInfoTitle
                        width: Math.max(0, parent.width - copyInfoButton.width - parent.spacing)
                        font.pixelSize: size_.smallText
                        height: Math.max(implicitHeight, size_.smallLine + size_.spacing*2)
                        wrapMode: Text.Wrap
                        verticalAlignment: Text.AlignVCenter
                        text: qsTr("运行环境信息（如需请求协助，请提供给开发者）")
                    }
                    Button_ {
                        id: copyInfoButton
                        anchors.verticalCenter: systemInfoTitle.verticalCenter
                        height: size_.smallLine + size_.spacing*2
                        textSize: size_.smallText
                        text_: qsTr("复制")
                        textColor_: theme.yesColor
                        onClicked: {
                            const info = UmiSystemInfo.infoJson
                            qmlapp.utilsConnector.copyText(info)
                        }
                    }
                }
                Text_ {
                    anchors.left: parent.left
                    anchors.leftMargin: size_.line * 2
                    anchors.right: parent.right
                    wrapMode: Text.Wrap
                    font.pixelSize: size_.smallText
                    visible: text.length > 0
                    text: UmiSystemInfo.state === "pending" ? qsTr("正在后台采集系统信息…")
                        : UmiSystemInfo.state === "failed" ? qsTr("系统信息采集失败：%1").arg(UmiSystemInfo.error)
                        : UmiSystemInfo.state === "cancelled" ? qsTr("系统信息采集已取消") : ""
                }
                Text_ {
                    anchors.left: parent.left
                    anchors.leftMargin: size_.line * 2
                    anchors.right: parent.right
                    wrapMode: Text.Wrap
                    font.pixelSize: size_.smallText
                    text: UmiSystemInfo.infoJson
                }

                Item {width: 1; height: size_.line}
            }
        }
    }
}