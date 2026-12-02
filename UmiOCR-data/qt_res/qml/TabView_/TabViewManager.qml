// ====================================================
// =============== 标签页整体的逻辑管理器 ===============
// ====================================================


import QtQuick 2.15
import "../TabPages"
import "../Configs"
import "../Widgets/Sequence.js" as Sequence

Item {
    id: tabViewManager
    // ========================= 【子管理器】 =========================

    PagesManager{ id: page } // 页管理器
    property alias page: page
    property var bar: undefined // 栏管理器
    // 连接别名
    property alias infoList: page.infoList
    property alias pageList: page.pageList
    // 控制属性
    property bool barIsLock: false // 栏是否已锁定
    property int showPageIndex: -1 // 当前展示的标签页序号
    property var openPageList: [] // 当前已打开的的标签页列表，存放稳定页面 key，兼容旧 URL

    // 持久化存储
    Settings_ { 
        id: settings
        category: "TabPageManager" // 自定义类别名称
        Component.onCompleted: {
            const savedPages = value("openPageList", [])
            tabViewManager.openPageList = Sequence.isSequence(savedPages) ? Array.from(savedPages) : []
            tabViewManager.showPageIndex = Number(value("showPageIndex", -1))
        }
        function save(){ // 手动刷新
            setValue("openPageList", tabViewManager.openPageList)
            setValue("showPageIndex", tabViewManager.showPageIndex)
            sync()
        }
    }

    // ========================= 【初始化】 =========================

    function savedPageIndex(value) {
        const saved = String(value).replace(/\\/g, "/")
        return infoList.findIndex(info => saved === info.key || saved === info.url || saved.endsWith("/"+info.key+".qml"))
    }

    function init() { // 需要延迟加载，全局初始化完毕后执行
        page.initListUrl() // 页管理器初始化文件
        const previous = openPageList.length ? Array.from(openPageList) : ["ScreenshotOCR"]
        openPageList = []
        addTabPage(-1, 0)
        let restoredHome = false
        for(const saved of previous) {
            if(!page.isSavedPageAvailable(saved)) continue
            const i = savedPageIndex(saved)
            if(i < 0 || !page.getComp(i)) continue
            if(i === 0 && !restoredHome) { restoredHome = true; continue }
            if(i > 0 && openPageList.includes(infoList[i].key)) continue
            addTabPage(-1, i)
        }
        const target = qmlapp.globalConfigs.getValue("window.startPage")
        if(!openTabPageByKey(target)) showTabPage(0)
        settings.save()
        console.log("TabViewManager 初始化页面完毕！")
    }

    // ========================= 【增删改查】 =========================

    // 增： 在 index 处，插入一个 infoList[infoIndex] 标签页。
    function addTabPage(index, infoIndex){ // index=-1 代表尾部插入
        if(index===0 && pageList.length) return
        if(index<0) index = pageList.length // 尾部添加
        else if(index>pageList.length){
            console.error("【Error】添加标签页失败：页面下标"+index+"超出范围"+pageList.length+"！")
            return
        }
        if(!isIndex(infoIndex, infoList, "【Error】添加标签页失败：信息"))
            return
        if(!page.addPage(index, infoIndex)) return
        bar.addTab(index, infoList[infoIndex].title)
        openPageList.splice(index, 0, infoList[infoIndex].key)
        if(showPageIndex >= index) { // 若选中页在被添加页之前
            showPageIndex++ // 选中页序号后移
        }
        settings.save()
    }

    // 增： 在最后，添加一个导航页，并选中该页
    function addNavi(){
        addTabPage(-1, 0) // 添加页
        showTabPage(-1) // 选中页
    }

    function openTabPageByKey(key) {
        let infoIndex = -1
        for(let i in infoList) {
            if(infoList[i].key === key) {
                infoIndex = Number(i)
                break
            }
        }
        if(infoIndex < 0 || !bar)
            return undefined
        for(let i in pageList) {
            if(pageList[i].info.key === key) {
                showTabPage(Number(i))
                return pageList[i].obj
            }
        }
        addTabPage(-1, infoIndex)
        const index = pageList.length - 1
        if(index < 0 || pageList[index].infoIndex !== infoIndex)
            return undefined
        showTabPage(index)
        return pageList[index].obj
    }

    // 删：关闭页面（点击关闭按钮），不立刻删除
    function closeTabPage(index){
        if(index > 0) page.closePage(index)
    }

    // 删： 在 index 处，删除该标签页。
    function delTabPage(index){
        if(index <= 0) return
        if(!isIndex(index, pageList, "【Error】删除标签页失败：页面"))
            return
        page.delPage(index)
        bar.delTab(index)
        openPageList.splice(index, 1)
        if(showPageIndex > index) { // 若选中页在被删除页之后
            showPageIndex-- // 选中页序号前移
        }
        else if(showPageIndex == index){ // 若选中页就是被删除页
            if(pageList.length == 0){ // 已经没页了，就补充一个导航页
                addNavi()
            } else if (index == pageList.length){ // 原本在队尾，则展示当前队尾页
                showTabPage(-1)
            } else { // 原本不在队尾，则展示原本的后一个页
                showTabPage(index)
            }
        }
        settings.save()
    }

    // 改： 将 index 处的标签页，改为 infoIndex 页。
    function changeTabPage(index, infoIndex){
        if(!isIndex(index, pageList, "【Error】更改标签页失败：页面"))
            return
        if(!isIndex(infoIndex, infoList, "【Error】更改标签页失败：信息"))
            return
        const temporary = index > 0 && pageList[index].info.key === "Navigation"
        const target = openTabPageByKey(infoList[infoIndex].key)
        if(target && temporary) {
            delTabPage(index)
            showTabPageObj(target)
        }
        return target
    }

    // 改： 展示 index 页。index=-1 代表尾部
    function showTabPage(index){
        if(index<0) index = pageList.length-1
        if(!isIndex(index, pageList, "【Error】展示页面失败：页面"))
            return
        showPageIndex = index
        page.showPage(index)
        bar.showTab(index)
    }

    // 改： 展示 obj 页。
    function showTabPageObj(obj){
        const index = getTabPageIndex(obj)
        if(index < 0) {
            return // 未找到对应页下标
        }
        showTabPage(index)
    }

    // 改： 将一个原本在 index 的页移到 go 处。
    function moveTabPage(index, go){
        if(index <= 0 || go <= 0) return
        if(!isIndex(index, pageList, "【Error】移动页面失败：起点"))
            return
        if(!isIndex(go, pageList, "【Error】移动页面失败：终点"))
            return
        const selectedPage = pageList[showPageIndex]
        page.movePage(index, go)
        bar.moveTab(index, go)
        // 无论拖动哪一页，都以原活动对象保持选中，不保存跨越后的错误下标。
        if(selectedPage) showPageIndex = Number(getTabPageIndex(selectedPage.obj))
        for(let i in pageList){ // 记录新URL顺序
            openPageList[i] = pageList[i].info.key
        }
        settings.save()
    }

    // 查： 传入页面对象 obj ，返回该对象的下标。
    function getTabPageIndex(obj){
        for(let i in pageList){
            if(pageList[i].obj===obj)
                return i
        }
        return -1
    }

    // 查： 传入下标 index 列表 list 报错内容前缀 msg ，返回下标是否合法。
    function isIndex(index, list, msg=""){
        if(index<0 || index>=list.length){
            if(msg)
                console.error(msg+"下标"+index+"超出范围"+(pageList.length-1)+"！")
            return false
        }
        return true
    }

    // 查： 返回 infoList
    function getInfoList() {
        return infoList
    }
    // 查： 返回 pageList
    function getPageList() {
        return pageList
    }
}
