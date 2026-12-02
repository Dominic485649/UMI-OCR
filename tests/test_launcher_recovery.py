"""Start the Windows launcher on an interrupted transaction, without user state."""
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def verify(installation):
    data = installation / 'UmiOCR-data'
    sys.path.insert(0,str(data))
    import updater as u
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        exe = root/'Umi-OCR.exe'
        shutil.copy2(installation/exe.name,exe)
        work = root/u.WORK
        for folder in (work, root/data.name):
            shutil.copytree(data/'runtime',folder/'runtime')
        shutil.copy2(data/'updater.py',work/'updater.py')
        name = 'UmiOCR-data/main.py'
        backup = work/'old'/name
        backup.parent.mkdir(parents=True)
        stamp = root/'restored'
        backup.write_text(f"from pathlib import Path\nPath({str(stamp)!r}).touch()\n",encoding="utf8")
        (root/name).write_text("raise SystemExit(1)")
        u.save(work/'journal.json',{name:[u.facts(backup),u.facts(root/name)]})
        subprocess.run([exe],check=True,timeout=15)
        for _ in range(150):
            if stamp.is_file():
                break
            time.sleep(.1)
        assert stamp.is_file() and not (work/'journal.json').exists()
        time.sleep(.5)
        print("Interrupted update: rollback and relaunch OK")


if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve())
