"""GUI-thread controls for the portable updater."""
from pathlib import Path
import shutil
import threading
import time
from PySide6.QtCore import QObject, Signal, Slot, QTimer, Property

NAMES = {"host":"Umi-OCR","ppocr":"PP-OCR","paddlevl":"PaddleOCR-VL"}


class Updates(QObject):
    checked = Signal(object, object)
    prepared = Signal(object, str)
    status = Signal(str)
    changed = Signal()
    confirmRequested = Signal(str, str, "QVariantList")
    alert = Signal(str, str, str)

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.root = Path.cwd().parent
        self._busy = False
        self.offers = {}
        self.target = None
        self.pending = None
        self.message = ""
        self.status.connect(self.setMessage)
        self.checked.connect(self.show)
        self.prepared.connect(self.finish)

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @busy.setter
    def busy(self, value):
        self._busy = value
        self.changed.emit()

    @Slot(str)
    def setMessage(self, message):
        self.message = message
        self.changed.emit()

    @Property(str, notify=changed)
    def caption(self):
        return self.message

    @Property("QVariantMap", notify=changed)
    def available(self):
        return {k:s["version"] for k,s in self.offers.items()}

    @Slot(result="QVariantMap")
    def local(self):
        import updater as u
        result = {}
        for c in NAMES:
            try:
                spec = u.read(self.root/u.receipt(c))
                result[c] = spec["version"]
                if c=="paddlevl" and "gpu" in spec:
                    result["gpu"] = "missing"
                    if all((self.root/k).stat().st_size == v["bytes"] for k,v in u.gpu_files(spec).items()):
                        result["gpu"] = "present"
            except (OSError, ValueError, KeyError):
                pass
        return result

    @Slot(str)
    def component(self, c):
        if not self.busy and c in NAMES:
            if c in self.offers:
                self.offerInstall({c:self.offers[c]},c)
            else:
                self.check(True,c)

    @Slot()
    def installAvailable(self):
        if not self.busy and self.offers:
            self.offerInstall(self.offers)

    @Slot(bool)
    def check(self, manual=True,target=None):
        import updater as u
        if self.busy:
            return
        if not (self.root/"component.json").is_file():
            self.status.emit("此目录没有发行清单")
            return
        self.manual = manual
        self.target = target
        self.busy = True
        self.status.emit("正在检查更新…")

        def work():
            try:
                folder = u.safe(self.root,u.WORK)
                if (folder/"done").exists() and not (folder/"journal.json").exists():
                    shutil.rmtree(folder)
                state = self.root/"UmiOCR-data/.last-update"
                now = time.time()
                try:
                    last = float(state.read_text())
                except (ValueError, OSError):
                    last = None
                if not self.manual and not u.due(last,now):
                    self.checked.emit(None,[])
                    return
                if not target:
                    u.save(state,now)
                self.checked.emit(*u.discover(self.root,target))
            except Exception as exc:
                self.checked.emit({},[str(exc)])
        threading.Thread(target=work, daemon=True).start()

    @Slot(object,object)
    def show(self, offers, errors):
        import updater as u
        self.busy = False
        if offers is None:
            self.status.emit("")
            return
        current=u.installed(self.root) if offers else {}
        if self.target:
            self.offers.pop(self.target,None)
            self.offers.update(offers)
        else:
            self.offers=offers
        if not self.manual:
            offers={k:v for k,v in offers.items() if k in current}
        if not offers:
            self.status.emit("检查失败 "+str(errors[0]) if errors else
                             "没有可单独安装的兼容新版，可检查全部组件或离线安装。" if self.target else "已是最新兼容版本")
            return
        self.status.emit("有可用更新")
        if not self.manual:
            return
        self.offerInstall(offers,self.target,errors)

    def offerInstall(self,offers,target=None,errors=()):
        import updater as u
        current=u.installed(self.root)
        rows=[]
        prompt="选择要下载并安装的组件。请先导出结果，安装后软件会重启。"
        for c,spec in offers.items():
            old=current.get(c,{}).get("version","未安装")
            rows.append(dict(key=c, checked=target==c or len(offers)==1,
                             label=f"{NAMES[c]}   {old} → {spec['version']}   ({spec['update']['bytes']/2**20:.1f} MiB)"))
            if spec.get("gpu"):
                prompt+=f"\nVL 运行库仅在需要时下载（{spec['gpu']['bytes']/2**20:.1f} MiB）。"
        if errors:
            prompt+="\n部分组件检查失败，可稍后重试。"
        self.ask("组件更新",prompt,offers,rows)

    def ask(self,title,prompt,chosen,rows=None,**options):
        if self.busy:
            return
        self.pending=(chosen,options,bool(rows))
        self.busy=True
        self.confirmRequested.emit(title,prompt,rows or [])

    @Slot(bool,"QVariantList")
    def respond(self,accepted,keys):
        if self.pending is None:
            return
        chosen,options,selectable=self.pending
        self.pending=None
        self.busy=False
        if not accepted:
            return
        if selectable:
            chosen={c:s for c,s in chosen.items() if c in keys}
            if not chosen:
                return
        self.prepare(chosen,**options)

    @Slot()
    def importPackage(self):
        import updater as u
        from PySide6.QtWidgets import QFileDialog
        if self.busy:
            return
        path,_=QFileDialog.getOpenFileName(None,"选择与程序包放在同一目录的组件清单","","组件清单 (release.json)")
        if not path:
            return
        try:
            path=Path(path)
            if path.stat().st_size > 16<<20:
                raise ValueError("清单过大")
            spec=u.read(path)
            c=spec["component"]
            u.version(spec["version"])
            prompt=f"安装 {NAMES[c]} {spec['version']} 并重启？\n{path}\n仅导入可信来源的清单和程序包。请先导出结果。"
            self.ask("离线安装",prompt,{c:spec},offline=path.parent)
        except Exception as exc:
            self.status.emit("无法导入 "+str(exc))

    @Slot(bool)
    def runtime(self, offline):
        import updater as u
        from PySide6.QtWidgets import QFileDialog
        if self.busy:
            return
        try:
            spec=u.installed(self.root)["paddlevl"]
            asset=spec["gpu"]
            path=None
            if offline:
                path,_=QFileDialog.getOpenFileName(None,"选择 VL GPU 运行库","","运行库 (*.tar.xz)")
                if not path:
                    return
            action="离线导入" if offline else f"下载（{asset['bytes']/2**20:.1f} MiB）"
            prompt=f"校验现有运行库，仅在需要时{action}并重启。请先导出结果。继续吗？"
            self.ask("VL GPU 运行库",prompt,{"paddlevl":spec},gpu_only=True,offline=Path(path) if path else None)
        except Exception as exc:
            self.status.emit("请先安装配套的 PaddleOCR-VL 程序包 "+str(exc))

    def prepare(self,chosen,**options):
        import updater as u
        if self.busy:
            return
        self.busy=True
        self.status.emit("正在校验本地文件…")
        def prepare():
            try:
                self.prepared.emit(u.stage(self.root,chosen,progress=self.status.emit,**options),"")
            except Exception as exc:
                self.prepared.emit(None,str(exc))
        threading.Thread(target=prepare).start()

    @Slot(object,str)
    def finish(self,work,error):
        import updater as u
        if not error:
            if work is None:
                self.busy=False
                self.status.emit("运行库完整且兼容，无需重新安装。")
                return
            from ..mission.backend_runtime import BackendRuntime
            from ..mission.mission_document import MissionDocument
            from ..mission.mission_ocr import MissionOCR
            from ..mission.mission_doc import MissionDOC
            if BackendRuntime.configuration_busy() or any(m.getMissionListsLength() for m in (MissionDocument,MissionOCR,MissionDOC)):
                self.status.emit("等待当前任务完成…")
                QTimer.singleShot(1000,lambda:self.finish(work,""))
                return
            try:
                u.spawn(self.root,work)
                self.app.quit()
                return
            except OSError as exc:
                shutil.rmtree(work,ignore_errors=True)
                error=str(exc)
        self.busy=False
        self.status.emit(error)
        self.alert.emit("更新失败",error,"error")
