import argparse
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "build" / "tools"))
from staging_smoke import configure_runtime


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("data_root", type=Path)
    args = parser.parse_args()
    data_root = args.data_root.resolve()
    handles = configure_runtime(data_root)

    from PySide6.QtCore import QCoreApplication
    from PySide6.QtQml import QJSEngine
    from py_src.utils.portable_settings import PortableSettings

    app = QCoreApplication.instance() or QCoreApplication([])
    engine = QJSEngine()
    with tempfile.TemporaryDirectory() as temp:
        path = str(Path(temp) / ".settings")
        settings = PortableSettings(path)
        payload = engine.evaluate("({name: 'Umi-OCR', values: [1, 2, 3]})")
        settings.setValue("Test", "payload", payload)
        settings.sync()

        restored = PortableSettings(path).value("Test", "payload", None)
        assert restored == {"name": "Umi-OCR", "values": [1, 2, 3]}
        assert settings.contains("Test", "payload")
        settings.remove("Test", "payload")
        assert not settings.contains("Test", "payload")

    verify_ui_unlock(app, PortableSettings)

    del engine, app, handles
    print("Portable .settings QVariant, UI unlock expiry and annotated first line passed.")


def verify_ui_unlock(app, settings_type):
    from py_src.utils import portable_settings

    start = 1_800_000_000_000
    duration = 72 * 60 * 60 * 1000
    with tempfile.TemporaryDirectory() as temp, patch.object(portable_settings.time, "time_ns") as clock:
        path = Path(temp) / ".settings"
        path.write_text("[Global]\nexample=preserved\nuiUnlock=unrelated\n", encoding="utf-8")
        clock.return_value = start * 1_000_000
        locked = settings_type(str(path), ui_unlock=True)
        assert not locked.ui_unlock_active
        assert path.read_text("utf-8").splitlines()[0] == "uiUnlock=false ; false 未解锁，改为 true 后重启可解锁 72 小时"
        assert locked.value("Global", "uiUnlock") == "unrelated"

        saved = path.read_bytes()
        path.write_bytes(saved.replace(b"uiUnlock=false ;", b"uiUnlock=true ;", 1))
        active = settings_type(str(path), ui_unlock=True)
        assert active.ui_unlock_active
        assert int(active.value("UiUnlock", "startedAtUtcMs")) == start
        active.setValue("Global", "example", "changed")
        app.processEvents()  # QSettings deferred save.
        assert path.read_bytes().startswith(b"uiUnlock=true ;")
        active.setValue("Global", "another", "explicit")
        active.sync()
        assert path.read_bytes().startswith(b"uiUnlock=true ;")

        clock.return_value = (start + duration - 1) * 1_000_000
        restarted = settings_type(str(path), ui_unlock=True)
        assert restarted.ui_unlock_active
        assert int(restarted.value("UiUnlock", "startedAtUtcMs")) == start

        clock.return_value += 1_000_000
        restarted.check_ui_unlock_expiry()
        assert restarted.ui_unlock_active
        assert path.read_bytes().startswith(b"uiUnlock=false ;")
        fresh = settings_type(str(path), ui_unlock=True)
        assert not fresh.ui_unlock_active
        assert not fresh.contains("UiUnlock", "startedAtUtcMs")
        assert fresh.value("Global", "example") == "changed"
        assert fresh.value("Global", "another") == "explicit"

        saved = path.read_bytes()
        path.write_bytes(saved.replace(b"uiUnlock=false ;", b"uiUnlock=true ;", 1))
        renewed = settings_type(str(path), ui_unlock=True)
        assert renewed.ui_unlock_active
        assert int(renewed.value("UiUnlock", "startedAtUtcMs")) == start + duration

        clock.return_value += duration * 1_000_000
        expired_while_closed = settings_type(str(path), ui_unlock=True)
        assert not expired_while_closed.ui_unlock_active
        assert path.read_bytes().startswith(b"uiUnlock=false ;")


if __name__ == "__main__":
    main()
