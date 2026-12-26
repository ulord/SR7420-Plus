# SPDX-License-Identifier: GPL-2.0-only
import io, os, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import prepare as p
from test_usb import pack,line

class Prepare(unittest.TestCase):
    def test_paths(self):
        for name in ('usr/bin/[','usr/bin/[['):
            files={name:'../../bin/busybox','bin/busybox':b'a'}
            self.assertEqual(p.mapping(files,name)[1],'bin/busybox')
    def test_reject(self):
        for f in [{'a':'../outside'},{'a':'/bin/sh'},{'a':'a'}, {'a':"x'"},{'a':'b','b':'a'},{'a':'dir/x','dir':'foo','dir/x':b'bad'}]:
            with self.assertRaises(ValueError): p.mapping(f,'a')
    def test_wrong_launcher(self):
        with self.assertRaises(ValueError): p.generate(b'bad',{}, {})
    def test_roundtrip(self):
        src=pack({"a":b"one","b":"a"})
        result=p.repack(src,{"a":b"two"})
        self.assertEqual(p.archive(result),{"a":b"two","b":"a"})
    def test_real(self):
        if not os.environ.get('SR7420_INPUT'):
            self.skipTest("Use SR7420_INPUT for original release files")
        blob,report=p.build(Path(os.environ["SR7420_INPUT"]))
        self.assertEqual(report["manifests"]["root"]["links"],183)
        self.assertEqual(report["manifests"]["bundle"]["links"],1)
        script=p.archive(blob)[p.SCRIPT].decode()
        self.assertIn("'root:usr/bin/[[')",script)
        self.assertIn('plus_pin=19c047fd7c3bc68611ec976a964e8e4e5cf62e89707e4b54533650bd352da10f',script)
        self.assertNotIn(p.OLD,script)

    @unittest.skipUnless(os.name=="posix","Requires POSIX sh and symlinks")
    def test_shell(self):
        # Only run the generated verifier, with no installer or device operations.
        old=('verify_manifest() {\n base=$1; manifest=$2\n while read -r digest name; do\n'+
             p.OLD+'\n  [ "$(hash_file "$base/$name")" = "$digest" ] || return 1\n done <"$manifest"\n}\n').encode()
        files={'bin/true':'busybox','bin/busybox':b'x'}
        pkg={'root.sha256':line('bin/true',b'x'),'bundle.sha256':line('a',b'a'),'a':b'a'}
        with patch.object(p,'SCRIPT_PIN',p.sha(old)):
            shell=p.generate(old,pkg,files)
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/'bin').mkdir()
            target=folder/'bin/busybox'
            link=folder/'bin/true'
            target.write_bytes(b'x')
            link.symlink_to('busybox')
            m=folder/'root.sha256'
            m.write_bytes(pkg['root.sha256'])
            def run():
                code=b"""set -eu
hash_file() { sha256sum "$1" | awk '{ print $1 }'; }
"""+shell+b'\nverify_manifest "$1" "$1/root.sha256"\n'
                return subprocess.run(['sh','-s','--',tmp],input=code,timeout=10).returncode
            self.assertEqual(run(),0)
            target.write_bytes(b'y')
            self.assertNotEqual(run(),0)
            target.write_bytes(b'x')
            link.unlink()
            link.symlink_to('./busybox')
            self.assertNotEqual(run(),0)
            link.unlink()
            link.write_bytes(b'x')
            self.assertNotEqual(run(),0)
            link.unlink()
            link.symlink_to('busybox')
            m.write_bytes(line('bin/busybox',b'x'))
            self.assertNotEqual(run(),0)
