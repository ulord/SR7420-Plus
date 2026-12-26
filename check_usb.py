"""Read-only audit of the two pinned USB44 Plan 3 release archives. Python 3.10+."""
# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import io
import posixpath
import re
import sys
import tarfile
from pathlib import Path, PurePosixPath

PINS = {
    "sr7420-usb44-launcher.tar.gz": [
        4212042,
        "904241e7db9fa354e38318c2698845095119e9b377c7119ad31126b67cfb39ca"
    ],
    "sr7420-usb44-offline.tar.gz": [
        25912111,
        "27d36531d8c686778cdd33d2d1956c4c13fd4e1e7ba2bf407fa8e30942a23aec"
    ]
}
TAG = "usb44-plan3-full-20261218"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def require(ok, message):
    if not ok:
        raise ValueError(message)

def archive(data):
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for item in tar:
            p = PurePosixPath(item.name)
            require(not p.is_absolute() and ".." not in p.parts, "非法路径")
            if item.isdir():
                continue
            name = str(p)
            require(name not in files, "重复文件 "+name)
            if item.issym():
                files[name] = item.linkname
            elif item.isfile():
                files[name] = tar.extractfile(item).read()
            else:
                raise ValueError("不支持的条目 "+name)
    return files

def resolve(files, name):
    visited = set()
    while True:
        require(name in files and name not in visited, "缺失文件或循环链接 "+name)
        visited.add(name)
        value = files[name]
        if isinstance(value, bytes):
            return value
        target = posixpath.join(posixpath.dirname(name), value) if not value.startswith("/") else value.lstrip("/")
        name = posixpath.normpath(target)
        require(name != ".." and not name.startswith("../"), "越界链接")

def manifest(files, raw, prefix=""):
    seen, links = set(), []
    for line in raw.decode("utf8").splitlines():
        m = re.fullmatch(r"([a-f0-9]{64})\s+(\S+)", line)
        require(m, "清单格式错误")
        digest, path = m.groups()
        require(not path.startswith("/") and ".." not in path and path not in seen, "清单路径异常")
        seen.add(path)
        name = prefix+path
        require(sha(resolve(files, name)) == digest, "清单哈希不符 "+name)
        if isinstance(files[name], str):
            links.append(name)
    require(seen, "空清单")
    return len(seen), links

def rejects_links(script):
    block = re.search(r"(?ms)^\s*verify_manifest\s*\(\s*\)\s*\{(.*?)^\s*\}",script)
    if not block:
        return None
    return bool(re.search(r'!\s+-(?:L|h)\s+', block.group(1)))

def check(folder):
    # Never extract or execute archive members. Require both exact release hashes first.
    blobs = {}
    for name,(size,digest) in PINS.items():
        p = folder/name
        require(p.stat().st_size==size, "大小与目标发行不符 "+name)
        data = p.read_bytes()
        require(sha(data)==digest, "SHA-256 与目标发行不符 "+name)
        blobs[name] = data
    print(TAG, "两个发行文件的 SHA-256 匹配")
    pkg = archive(blobs["sr7420-usb44-offline.tar.gz"])
    launcher = archive(blobs["sr7420-usb44-launcher.tar.gz"])
    root = archive(pkg["rootfs.tar.gz"])
    script = launcher["sr7420-usb.sh"].decode("utf8")
    reject = rejects_links(script)
    risky = False
    for label,tree,raw,prefix in [
        ("bundle",pkg,pkg["bundle.sha256"],""),
        ("boot",pkg,pkg["boot/boot.sha256"],"boot/"),
        ("root",root,pkg["root.sha256"],""),
        ("launcher",launcher,launcher["launcher.sha256"],"")]:
        count, links = manifest(tree, raw, prefix)
        print(f"{label} 校验 {count} 项，符号链接 {len(links)} 项", *links[:1])
        if links and label!="launcher":
            risky = True
    if risky and reject:
        print("发现清单含链接，启动器校验函数含拒绝链接的条件。请暂停安装并核对上游修复。")
        return 2
    print("未识别校验函数，需人工复核。" if reject is None else "未同时检出上述两项特征。")
    print("仅静态检查，无法证明安装成功或可安全启动。")
    return 3 if reject is None else 0

if __name__=="__main__":
    try:
        sys.exit(check(Path(sys.argv[1] if len(sys.argv)>1 else ".")))
    except (OSError, ValueError, KeyError, tarfile.TarError, EOFError, AttributeError, TypeError) as e:
        print("检查未完成，请暂停安装。", e, file=sys.stderr)
        sys.exit(1)
