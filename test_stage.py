# SPDX-License-Identifier: GPL-2.0-only
import unittest, tempfile, contextlib, io
from pathlib import Path
from stage import put

class Stage(unittest.TestCase):
    def test_stage(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root=Path(tmp)
            with self.assertRaises(ValueError): put(root)
            for path in ["include/toplevel.mk","files/usr/sbin/sr7420-radio-start","files/etc/config/network"]:
                p=root/path
                p.parent.mkdir(parents=True,exist_ok=True)
                p.touch()
            p.write_text("config interface 'wan'\n option device 'eth0'\n")
            with self.assertRaises(ValueError): put(root)
            p.write_text("config interface 'wan'\n option device 'lan4'\n")
            put(root)
            self.assertTrue((root/"files/www/luci-static/resources/view/status/sr7420.js").is_file())
            with self.assertRaises(ValueError): put(root)
