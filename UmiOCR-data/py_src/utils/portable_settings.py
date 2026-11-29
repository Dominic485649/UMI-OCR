from codecs import BOM_UTF8
from pathlib import Path
import time

from PySide6.QtCore import QEvent, QIODevice, QLockFile, QObject, QSaveFile, QSettings, QTimer, Qt, Slot
from PySide6.QtQml import QJSValue


_UNLOCK_KEY = "uiUnlock"
_UNLOCK_START = "UiUnlock/startedAtUtcMs"
_UNLOCK_DURATION_MS = 72 * 60 * 60 * 1000
_UNLOCK_COMMENT = " ; false 未解锁，改为 true 后重启可解锁 72 小时".encode("utf-8")
_UNLOCK_PREFIX = _UNLOCK_KEY.encode("ascii") + b"="


class _UiUnlockSettings(QSettings):
    def sync(self):
        super().sync()
        self._restore_unlock_header()

    def event(self, event):
        handled = super().event(event)
        if event.type() == QEvent.Type.UpdateRequest:
            self._restore_unlock_header()
        return handled

    def _restore_unlock_header(self):
        if self.status() != QSettings.Status.NoError:
            return
        path = Path(self.fileName())
        try:
            with path.open("rb") as stream:
                first = stream.readline().removeprefix(BOM_UTF8).rstrip(b"\r\n")
            if first in (_UNLOCK_PREFIX + b"false" + _UNLOCK_COMMENT, _UNLOCK_PREFIX + b"true" + _UNLOCK_COMMENT):
                return
            lock = QLockFile(str(path) + ".lock")
            if not lock.tryLock(0):
                return
            try:
                self._write_unlock_header(path)
            finally:
                lock.unlock()
        except FileNotFoundError:
            pass  # QSettings creates the file on its first write.
        except OSError as error:
            from umi_log import logger
            logger.warning(f"无法恢复配置文件首行的 UI 解锁说明：{error}")

    @staticmethod
    def _write_unlock_header(path):
        # QSettings 保存时把根键移入 [General] 并移除注释。
        original = path.read_bytes()
        bom = BOM_UTF8 if original.startswith(BOM_UTF8) else b""
        newline = b"\r\n" if b"\r\n" in original else b"\n"
        body = []
        value = None
        general = True
        for line in original.removeprefix(BOM_UTF8).splitlines(keepends=True):
            stripped = line.strip()
            if stripped.startswith(b"["):
                general = stripped.partition(b"]")[0] == b"[General"
            key, separator, raw = stripped.partition(b"=")
            if general and separator and key.strip() == _UNLOCK_PREFIX[:-1]:
                value = raw.partition(b";")[0].strip()
                continue
            body.append(line)
        if value not in (b"false", b"true"):
            return
        updated = bom + _UNLOCK_PREFIX + value + _UNLOCK_COMMENT + newline + b"".join(body)
        output = QSaveFile(str(path))
        if not output.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(output.errorString())
        if output.write(updated) != len(updated) or not output.commit():
            raise OSError(output.errorString())


def _to_variant(value):
    if isinstance(value, QJSValue):
        if value.isUndefined():
            return None
        return _to_variant(value.toVariant())
    if isinstance(value, dict):
        return {key: _to_variant(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_variant(item) for item in value]
    return value


class PortableSettings(QObject):
    def __init__(self, file_name, parent=None, *, ui_unlock=False):
        super().__init__(parent)
        settings_type = _UiUnlockSettings if ui_unlock else QSettings
        self._settings = settings_type(file_name, QSettings.Format.IniFormat)
        self._settings.setFallbacksEnabled(False)
        self._unlock_timer = None
        self._unlock_started_at = None
        self.ui_unlock_active = ui_unlock and self._start_ui_unlock()

    def _start_ui_unlock(self):
        settings = self._settings
        settings.sync()
        if settings.status() != QSettings.Status.NoError:
            return False
        value = settings.value(_UNLOCK_KEY)
        if value is not True and value != "true":
            if (value is not False and value != "false") or settings.contains(_UNLOCK_START):
                self._reset_ui_unlock()
            return False

        now = time.time_ns() // 1_000_000
        if not settings.contains(_UNLOCK_START):
            settings.setValue(_UNLOCK_START, now)
            settings.sync()
            if settings.status() != QSettings.Status.NoError:
                return False
        try:
            started = int(settings.value(_UNLOCK_START))
        except (TypeError, ValueError, OverflowError):
            started = 0
        if not 0 < started <= now < started + _UNLOCK_DURATION_MS:
            self._reset_ui_unlock()
            return False

        self._unlock_started_at = started
        self._unlock_timer = QTimer(self)
        self._unlock_timer.setSingleShot(True)
        self._unlock_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._unlock_timer.timeout.connect(self.check_ui_unlock_expiry)
        self._unlock_timer.start(started + _UNLOCK_DURATION_MS - now)
        return True

    def _reset_ui_unlock(self):
        self._settings.setValue(_UNLOCK_KEY, False)
        self._settings.remove(_UNLOCK_START)
        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError:
            from umi_log import logger
            logger.warning("无法将配置文件的 UI 解锁开关写回 false。")

    def check_ui_unlock_expiry(self):
        if self._unlock_started_at is None:
            return
        now = time.time_ns() // 1_000_000
        started = self._unlock_started_at
        if started <= now < started + _UNLOCK_DURATION_MS:
            self._unlock_timer.start(started + _UNLOCK_DURATION_MS - now)
            return
        self._settings.sync()
        saved = self._settings.value(_UNLOCK_START, "", type=str)
        if saved == str(started):
            self._reset_ui_unlock()
        self._unlock_timer.stop()
        self._unlock_started_at = None

    def file_name(self):
        return self._settings.fileName()

    @staticmethod
    def _key(category, key):
        return f"{category}/{key}" if category else key

    @Slot(str, str, "QVariant", result="QVariant")
    def value(self, category, key, default=None):
        value = self._settings.value(self._key(category, key), _to_variant(default))
        if isinstance(value, QJSValue):
            value = _to_variant(value)
            self._settings.setValue(self._key(category, key), value)
        return value

    @Slot(str, str, result=bool)
    def contains(self, category, key):
        return self._settings.contains(self._key(category, key))

    @Slot(str, str, "QVariant")
    def setValue(self, category, key, value):
        self._settings.setValue(self._key(category, key), _to_variant(value))

    @Slot(str, str)
    def remove(self, category, key):
        self._settings.remove(self._key(category, key))

    @Slot()
    def sync(self):
        self._settings.sync()
