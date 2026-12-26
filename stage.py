"""Add the two LuCI files to a configured SR7420 build tree only."""
# SPDX-License-Identifier: GPL-2.0-only
import argparse, json, re, shutil
from pathlib import Path

def put(top):
    files = top.resolve()/"files"
    src = Path(__file__).resolve().parent
    if files.is_symlink() or not (top/"include/toplevel.mk").is_file() or not (files/"usr/sbin/sr7420-radio-start").is_file():
        raise ValueError("需要已经 configure 的 SR7420 构建树")
    network=(files/"etc/config/network").read_text(encoding="utf8")
    if not re.search(r"config interface 'wan'\s+option device 'lan4'",network):
        raise ValueError("默认 WAN 映射不匹配，请人工复核")
    paths=["usr/share/luci/menu.d/luci-app-sr7420.json","www/luci-static/resources/view/status/sr7420.js"]
    json.loads((src/Path(paths[0]).name).read_text(encoding="utf8"))
    for key in paths:
        dst=files/key
        if dst.exists() or dst.is_symlink() or dst.resolve()!=dst or not (src/Path(key).name).is_file():
            raise ValueError("目标已存在、含链接或来源缺失 "+key)
    for key in paths:
        dst=files/key
        dst.parent.mkdir(exist_ok=True,parents=True)
        with (src/Path(key).name).open("rb") as r, dst.open("xb") as w:
            shutil.copyfileobj(r,w)
        dst.chmod(0o644)
        print(dst)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topdir",type=Path)
    args=parser.parse_args()
    try:
        put(args.topdir)
    except (ValueError,OSError) as e:
        parser.error(str(e))
