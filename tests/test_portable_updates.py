from pathlib import Path
import io
import json
import shutil
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"UmiOCR-data"))
import updater as u
from py_src.document import projects


class Portable(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_timing_and_compatibility(self):
        self.assertTrue(u.due(None,0))
        self.assertFalse(u.due(1,21601))
        self.assertTrue(u.due(1,21601.01))
        host=dict(version="3.2.1",abi=u.ABI,api=[2,11])
        current=dict(host=host,ppocr=dict(host,version="4.5.6"),paddlevl=dict(host,version="3.9.1"))
        u.validate_combo(current,{})
        with self.assertRaises(ValueError):
            u.validate_combo(current,dict(host=dict(host,abi="cp313")))
        with patch.object(u,'installed',return_value=current),patch.object(u,'fetch',side_effect=OSError("offline")):
            offers, errors=u.discover(self.root)
            self.assertFalse(offers)
            self.assertTrue(errors)

    def test_discovery(self):
        def spec(c,v,abi=u.ABI):
            return dict(component=c,version=v,abi=abi,api=[2,11],platform='win_amd64')
        old={c:spec(c,'3.2.1') for c in u.IDS}
        new=[spec('host','3.3.1'),spec('ppocr','4.0.1'),spec('paddlevl','3.5.2')]
        payload={}
        def api(repo):
            return f'https://api.github.com/repos/{repo}/releases?per_page=100&page=1'
        for row in [*new,spec('host','9.0.0','other'),spec('ppocr','5.0.0','future')]:
            c,v=row['component'],row['version']
            payload[u.release_url(c,v)+'release.json']=row
            payload.setdefault(api(u.HOST if c=='host' else u.PLUGINS),[]).append(
                dict(draft=False,prerelease=False,tag_name=u.TAGS[c]+v))
        payload[api(u.HOST)].append(dict(draft=False,prerelease=True,tag_name='v10.0.0'))
        with patch.object(u,'installed',return_value=old), patch.object(u,'fetch',
                side_effect=lambda url:io.BytesIO(json.dumps(payload[url]).encode())):
            offers, errors=u.discover(self.root)
            self.assertFalse(errors)
            self.assertEqual(offers,{s['component']:s for s in new})
            for c in offers:
                u.validate_combo(old,{c:offers[c]})

    def test_host_only_release_routes(self):
        host=dict(component="host",version="3.2.1",abi=u.ABI,api=[2,11],platform="win_amd64",
                  provides={"split_gpu":1})
        self.assertEqual(u.release_url("host","3.2.1"),
                         "https://github.com/Dominic485649/UMI-OCR/releases/download/v3.2.1/")
        listing="https://api.github.com/repos/Dominic485649/UMI-OCR_plugins/releases?per_page=100&page=1"
        base="https://github.com/Dominic485649/UMI-OCR_plugins/releases/download/"
        tags={"ppocr":"ppocr-v3.2.1","paddlevl":"paddlevl-v3.2.1"}
        rows=[dict(draft=False,prerelease=False,tag_name=t) for t in [*tags.values(),"v3.2.0"]]
        for c,t in tags.items():
            spec=dict(host,component=c,requires={"split_gpu":1} if c=="paddlevl" else {})
            urls={listing:rows,base+t+"/release.json":spec}
            with patch.object(u,"installed",return_value={"host":host}), patch.object(
                u,"fetch",side_effect=lambda url:io.BytesIO(json.dumps(urls[url]).encode())
            ):
                self.assertEqual(u.discover(self.root,c),({c:spec},[]))

    def test_transaction(self):
        work=self.root/u.WORK
        (work/'new').mkdir(parents=True)
        old=self.root/'file'
        old.write_text('old')
        new=work/'new/file'
        new.write_text('new')
        changes={'file':[u.facts(old),u.facts(new)]}
        u.save(work/'transaction.json',changes)
        def failed(root):
            self.assertEqual(old.read_text(),'new')
            raise RuntimeError('failed reboot')
        with self.assertRaises(RuntimeError):
            u.apply(self.root,work,failed)
        self.assertEqual(old.read_text(),'old')
        (work/'old/file').write_text('old')
        u.save(work/'journal.json',changes)
        old.write_text('new')
        u.rollback(self.root,work)
        self.assertEqual(old.read_text(),'old')
        new.write_text('new')
        with old.open('rb'),self.assertRaises(PermissionError):
            u.apply(self.root,work,lambda _:None)
        self.assertEqual(old.read_text(),'old')

    def test_archive(self):
        archive=self.root/'bad.tar.xz'
        with tarfile.open(archive,'w:xz') as tar:
            tar.addfile(tarfile.TarInfo('../outside'))
        for facts in (u.facts(archive),dict(bytes=1,sha256='wrong')):
            with self.assertRaises(ValueError):
                u.unpack(archive,facts,self.root,{'../outside':dict(bytes=0)})
        self.assertFalse(u.owns('host','UmiOCR-data/.settings'))
        self.assertFalse(u.owns('ppocr',u.prefix('paddlevl')+'api.py'))

    def test_split_gpu_install_reuse_repair_and_rollback(self):
        root = self.root / 'install'
        root.mkdir()
        host = dict(component='host', version='3.2.1', abi=u.ABI, api=[2,11],
                    provides={'split_gpu':1}, files={})
        u.save(root/u.receipt('host'),host)
        c = 'paddlevl'
        engine = u.prefix(c)+'resources/llama.cpp/engine.dll'
        app = u.prefix(c)+'api.py'
        retired = u.prefix(c)+'old.py'
        origin = self.root/'release'
        (origin/engine).parent.mkdir(parents=True)
        (origin/'runtime').mkdir()
        (origin/'updater.py').touch()
        self.enterContext(patch.object(u,'__file__',str(origin/'updater.py')))

        def pack(name, keys):
            with tarfile.open(origin/name,'w:xz') as tar:
                for k in keys:
                    tar.add(origin/k,k)
            return dict(name=name,**u.facts(origin/name))

        def release(v, payload, extra=()):
            (origin/engine).write_bytes(payload)
            for k in (app,*extra):
                (origin/k).write_text(v)
            spec=dict(component=c,version=v,abi=u.ABI,api=[2,11],platform='win_amd64',
                      requires={'split_gpu':1},gpu=pack('gpu.tar.xz',[engine]),
                      files={k:u.facts(origin/k) for k in (engine,app,*extra)})
            u.save(origin/u.receipt(c),spec)
            spec['receipt']=u.facts(origin/u.receipt(c))
            spec['update']=pack('app.tar.xz',[u.receipt(c),app,*extra])
            return {c:spec}

        requests=[]
        def fetch(url):
            name=url.rsplit('/',1)[1]
            requests.append(name)
            return (origin/name).open('rb')
        self.enterContext(patch.object(u,'fetch',fetch))

        def install(selected, fail=False, **opts):
            requests.clear()
            work=u.stage(root,selected,**opts)
            def check(_):
                if fail:
                    raise RuntimeError('startup failed')
            if work:
                try:
                    u.apply(root,work,check)
                finally:
                    shutil.rmtree(work)
            return requests

        first=release('3.2.1',b'one',[retired])
        self.assertFalse(u.compatible(dict(host,provides={}),first[c]))
        self.assertEqual(install(first),['app.tar.xz','gpu.tar.xz'])
        newer=release('3.2.2',b'one')
        self.assertEqual(install(newer),['app.tar.xz'])
        self.assertFalse((root/retired).exists())
        local={c:u.installed(root)[c]}
        self.assertEqual(install(local,gpu_only=True),[])
        (root/engine).write_bytes(b'bad')
        with self.assertRaises(ValueError):
            install(local,gpu_only=True,offline=origin/'app.tar.xz')
        self.assertEqual((root/engine).read_bytes(),b'bad')
        self.assertEqual(install(local,gpu_only=True),['gpu.tar.xz'])
        (root/engine).unlink()
        self.assertEqual(install(local,gpu_only=True,offline=origin/'gpu.tar.xz'),[])
        changed=release('3.2.3',b'two')
        with self.assertRaises(RuntimeError):
            install(changed,fail=True)
        self.assertEqual((root/engine).read_bytes(),b'one')
        self.assertEqual((root/app).read_text(),'3.2.2')
        self.assertEqual(u.installed(root)[c],local[c])
        self.assertEqual(install(changed),['app.tar.xz','gpu.tar.xz'])

    def test_job_eviction(self):
        with patch.object(projects,'LIMIT',10):
            project=projects.Project(self.root)
            (project.path/'p').write_bytes(b'x'*11)
            projects.new_job(self.root)
            self.assertTrue(project.path.exists())
            project.lease.close()
            self.assertTrue(project.path.exists())
            projects.new_job(self.root)
            self.assertFalse(project.path.exists())
            a,b=projects.Project(self.root),projects.Project(self.root)
            for p in (a,b):
                (p.path/'s').write_bytes(b'12345')
                p.lease.close()
            projects.new_job(self.root)
            self.assertTrue(a.path.exists())
            (b.path/'extra').write_bytes(b'x')
            projects.new_job(self.root)
            self.assertFalse(a.path.exists())
            self.assertTrue(b.path.exists())


if __name__=="__main__":
    unittest.main()
