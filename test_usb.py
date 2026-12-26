# SPDX-License-Identifier: GPL-2.0-only
import io, tarfile, tempfile, unittest, contextlib
from pathlib import Path
from unittest.mock import patch
import check_usb as u

def pack(entries):
    buf=io.BytesIO()
    with tarfile.open(mode="w:gz",fileobj=buf) as t:
        for k,v in entries.items():
            x=tarfile.TarInfo(k)
            if isinstance(v,str):
                x.type=tarfile.SYMTYPE
                x.linkname=v
                t.addfile(x)
            else:
                x.size=len(v)
                t.addfile(x,io.BytesIO(v))
    return buf.getvalue()

def line(name, data):
    return (u.sha(data)+"  "+name+"\n").encode()

class Audit(unittest.TestCase):
    def test_links(self):
        f={"lib/a":"b","lib/b":b"abc","b":"/lib/a"}
        self.assertEqual(u.resolve(f,"b"),b"abc")
        self.assertEqual(u.manifest(f,line("lib/a",b"abc")),(1,["lib/a"]))
    def test_bad_paths(self):
        for f in [{"a":"../x"},{"a":"a"},{"a":"none"}]:
            with self.assertRaises(ValueError): u.resolve(f,"a")
        with self.assertRaises(ValueError): u.archive(pack({"../x":b"x"}))
    def test_integrity(self):
        for raw in [line("a",b"no"),b"",line("a",b"a")*2]:
            with self.assertRaises(ValueError): u.manifest({"a":b"a"},raw)
    def test_combined(self):
        for cond,expected in [(" && [ ! -L \"$name\" ]",2),("",0)]:
            sh=("verify_manifest() {\n [ -f \"$name\" ]"+cond+" || return 1\n}\n").encode()
            pk=pack({"bin/lib":b"a","bin/alias":"lib"})
            files={"sr7420-usb44-launcher.tar.gz":pack({"sr7420-usb.sh":sh,"launcher.sha256":line("sr7420-usb.sh",sh)}),
                   "sr7420-usb44-offline.tar.gz":pack({"boot/k":b"boot","boot/boot.sha256":line("k",b"boot"),
                   "rootfs.tar.gz":pk,"bundle.sha256":line("rootfs.tar.gz",pk),"root.sha256":line("bin/alias",b"a")})}
            with tempfile.TemporaryDirectory() as tmp, patch.object(u,"PINS",{k:[len(v),u.sha(v)] for k,v in files.items()}),contextlib.redirect_stdout(io.StringIO()):
                for k,v in files.items(): (Path(tmp)/k).write_bytes(v)
                self.assertEqual(u.check(Path(tmp)),expected)
                (Path(tmp)/k).write_bytes(b"x"*len(v))
                with self.assertRaises(ValueError): u.check(Path(tmp))
    def test_unknown(self):
        self.assertIsNone(u.rejects_links("unknown"))
