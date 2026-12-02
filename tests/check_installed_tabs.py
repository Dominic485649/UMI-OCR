"""Run in an isolated UmiOCR-data with the packaged interpreter."""
import sys
from pathlib import Path
import main
main.initRuntimeEnvironment()
sys.path[:0] = ['py_src/imports','plugins']
import umi_about
assert umi_about.init('../Umi-OCR.exe',deferSystemInfo=True)
from py_src.run import runQml
from PySide6.QtCore import QTimer
from PySide6.QtQml import QQmlExpression, QQmlEngine
from PySide6.QtWidgets import QApplication

testfile=Path(sys.argv[1]).resolve()
assert testfile.name.endswith(".testsettings")
ok=False
mode=sys.argv[2]
def run():
    global ok
    app=QApplication.instance()
    root=app.qmlEngine.rootObjects()[0]
    def js(code):
        expr=QQmlExpression(QQmlEngine.contextForObject(root),root,
              "(function(){const t=qmlapp.tab,g=qmlapp.globalConfigs;"+code+"})()")
        value,_=expr.evaluate()
        assert not expr.hasError(),expr.error().toString()
        return value
    try:
        active=lambda:js("return t.openPageList[t.showPageIndex]")
        tabs=lambda:js("return t.openPageList.join(',')")
        print("initial",tabs(),active(),flush=True)
        if mode=="new":
            assert tabs()=="Navigation,ScreenshotOCR" and active()=="Navigation"
            from py_src.event_bus.key_mouse.keyboard import HotkeyCtrl, PubSubService
            assert any(h['keySet']=={'win','alt','c'} and h['title']=='<<screenshot>>'
                       for group in HotkeyCtrl._hotkeyList for h in group)
            assert PubSubService._eventDict.get('<<screenshot>>')
            js("t.closeTabPage(0);t.delTabPage(0);t.moveTabPage(1,0);t.addNavi();t.changeTabPage(2,1)")
            assert tabs()=="Navigation,ScreenshotOCR" and active()=="ScreenshotOCR"
            js("t.changeTabPage(0,3); t.moveTabPage(2,1);g.setValue('window.startPage','BatchOCR',true)")
            assert tabs()=="Navigation,BatchDOC,ScreenshotOCR"
            print(js("return JSON.stringify(g.originDict['window.startPage'].optionsList)"))
        elif mode=="saved":
            assert tabs()=="Navigation,BatchDOC,ScreenshotOCR,BatchOCR" and active()=="BatchOCR"
            js("t.delTabPage(2);g.setValue('window.startPage','missing-plugin',true)")
        else:
            assert tabs()=="Navigation,BatchDOC,BatchOCR" and active()=="Navigation"
            js("t.openTabPageByKey('ScreenshotOCR')")
            assert active()=="ScreenshotOCR"
        ok=True
    finally:
        app.exit(0)

original=QApplication.exec
def execute(self):
    QTimer.singleShot(700,run)
    result = original()
    from PySide6.QtCore import QCoreApplication, QEvent
    for root in self.qmlEngine.rootObjects():
        root.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    return result
QApplication.exec=execute
runQml("site-packages/PySide6/qml",7000,settingsPath=str(testfile))
assert ok
