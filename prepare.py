"""Build an offline SR7420 Plus test candidate locally from exact upstream bytes."""
# SPDX-License-Identifier: GPL-2.0-only
import argparse
import copy
import gzip
import io
import json
import posixpath
import re
import tarfile
import zipfile
from pathlib import Path
from check_usb import PINS, TAG, archive, manifest, require, sha

SCRIPT = "sr7420-usb.sh"
SCRIPT_PIN = "5d200f6a3b40a6a6e7fd003ce18b8cb92b7fce4b86f4ecd1377bd0d48adb36d9"
OLD = '  [ -f "$base/$name" ] && [ ! -L "$base/$name" ] || return 1'
OUTPUT = "sr7420-plus-launcher-0.2-test.tar.gz"

def original(source):
    def verify(k, data):
        require([len(data), sha(data)] == PINS[k], "Not the pinned release: "+k)
        return data
    keys = ("sr7420-usb44-launcher.tar.gz", "sr7420-usb44-offline.tar.gz")
    if source.is_dir():
        return tuple(verify(k,(source/k).read_bytes()) for k in keys)
    with zipfile.ZipFile(source) as z:
        result=[]
        for k,n in zip(keys,("launcher.tar.gz","firmware.tar.gz")):
            require(z.namelist().count(n)==1 and z.getinfo(n).file_size==PINS[k][0],"Unexpected ZIP member: "+n)
            result.append(verify(k,z.read(n)))
        return tuple(result)

def mapping(tree, name):
    """Record each hop from the pinned tar, never the host filesystem."""
    path=name
    links=[]
    seen=set()
    while True:
        require((path in ("usr/bin/[","usr/bin/[[") or re.fullmatch(r"[a-zA-Z0-9_./+-]+",path)) and
                all(c not in ("",".","..") for c in path.split("/")), "Bad link path: "+path)
        require(path in tree and path not in seen,"Missing or cyclic: "+path)
        seen.add(path)
        parts=path.split("/")
        for i in range(1,len(parts)):
            require("/".join(parts[:i]) not in tree,"Unexpected parent")
        target=tree[path]
        if isinstance(target,bytes):
            return links,path
        require(re.fullmatch(r"[a-zA-Z0-9_./+-]+",target) and not target.startswith("/"),"Unexpected target")
        links.append((path,target))
        path=posixpath.normpath(posixpath.join(posixpath.dirname(path),target))

def generate(script, pkg, root):
    require(sha(script)==SCRIPT_PIN,"Wrong launcher script")
    text=script.decode("utf8")
    require(text.count(OLD)==1 and text.count("verify_manifest() {")==1,"Wrong source revision")
    pins=[]
    cases=[]
    for kind,tree in (("bundle",pkg),("root",root)):
        raw=pkg[kind+".sha256"]
        pins.append('  '+kind+'.sha256) plus_kind='+kind+'; plus_pin='+sha(raw)+' ;;')
        for name in manifest(tree,raw)[1]:
            hops,final=mapping(tree,name)
            cases.append("  '"+kind+":"+name+"')")
            for rel,target in hops:
                cases.append('   [ -L "$base/'+rel+'" ] && [ "$(readlink "$base/'+rel+'" && printf .)" = "$(printf \'%s\\n.\' \''+target+'\')" ] || return 1')
            cases.append('   plus_final='+final+' ;;')
    # BusyBox readlink prints a newline. Appending a sentinel preserves trailing newlines.
    start=r'''# SR7420 Plus 0.2: pin the two static manifests and their complete link graphs.
plus_check_member() (
 case "$plus_kind:$name" in
@CASES@
  *) [ ! -L "$base/$name" ] || return 1
     plus_final=$name ;;
 esac
 [ -f "$base/$plus_final" ] && [ ! -L "$base/$plus_final" ] || return 1
 [ "$(readlink -f "$base/$name")" = "$plus_base/$plus_final" ] || return 1
 [ "$(readlink -f "$base/$plus_final")" = "$plus_base/$plus_final" ] || return 1
)
verify_manifest() {
 base=$1; manifest=$2
 plus_kind=other; plus_pin=
 case "${manifest##*/}" in
@PINS@
 esac
 [ -f "$manifest" ] && [ ! -L "$manifest" ] || return 1
 if [ -n "$plus_pin" ]; then
  [ "$(hash_file "$manifest")" = "$plus_pin" ] || return 1
 fi
 plus_base=$(readlink -f "$base") || return 1
 [ -n "$plus_base" ] || return 1'''.replace("@PINS@", "\n".join(pins)).replace("@CASES@", "\n".join(cases))
    key='verify_manifest() {\n base=$1; manifest=$2'
    require(text.count(key)==1,"Unexpected verify_manifest body")
    text=text.replace(key,start).replace(OLD,"  plus_check_member || return 1")
    require('  [ "$(hash_file "$base/$name")" = "$digest" ] || return 1' in text,"Missing digest check")
    return text.encode()

def repack(original_blob, changes):
    out=io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(original_blob), mode="r:gz") as src, \
         gzip.GzipFile(fileobj=out,mode="wb",mtime=0) as gz, \
         tarfile.open(fileobj=gz,mode="w",format=tarfile.GNU_FORMAT) as dest:
        for entry in src:
            item=copy.copy(entry)
            data=None
            if item.isfile():
                data=changes[item.name] if item.name in changes else src.extractfile(entry).read()
                item.size=len(data)
            dest.addfile(item,io.BytesIO(data) if data is not None else None)
    return out.getvalue()

def build(source):
    src,firmware=original(source)
    loader,pkg=archive(src),archive(firmware)
    root=archive(pkg["rootfs.tar.gz"])
    require(pkg["root.sha256"]==pkg["boot/root.sha256"],"Inconsistent root manifests")
    counts={}
    for kind,tree,raw,prefix in (
        ("launcher",loader,loader["launcher.sha256"],""),
        ("bundle",pkg,pkg["bundle.sha256"],""),
        ("boot",pkg,pkg["boot/boot.sha256"],"boot/"),
        ("root",root,pkg["root.sha256"],"")):
        count,links=manifest(tree,raw,prefix)
        counts[kind]={"entries":count,"links":len(links),"first_link":links[0] if links else None}
    new=generate(loader[SCRIPT],pkg,root)
    oldline=(SCRIPT_PIN+"  "+SCRIPT+"\n").encode()
    require(loader["launcher.sha256"].count(oldline)==1,"Launcher manifest mismatch")
    changes={SCRIPT:new,"launcher.sha256":loader["launcher.sha256"].replace(oldline,(sha(new)+"  "+SCRIPT+"\n").encode())}
    blob=repack(src,changes)
    actual=archive(blob)
    require(actual=={**loader,**changes},"Unexpected content change")
    manifest(actual,actual["launcher.sha256"])
    report={"release":TAG,"original_launcher_sha256":sha(src),"firmware_sha256":sha(firmware),
            "original_script_sha256":SCRIPT_PIN,"manifests":counts,"changed":sorted(changes),
            "candidate_launcher_sha256":sha(blob),"candidate_script_sha256":sha(new),
            "verified":"archive and manifest contents only","device_tested":False}
    return blob,report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path,help="Original GUI offline ZIP or folder with both upstream archives")
    parser.add_argument("--out",type=Path,help="New, non-existing local folder. Without this option, audit in memory only.")
    args=parser.parse_args()
    try:
        blob,report=build(args.source)
        output=json.dumps(report,indent=2)+"\n"
        if args.out:
            args.out.mkdir(parents=True,exist_ok=False)
            (args.out/OUTPUT).write_bytes(blob)
            (args.out/"audit.json").write_text(output, encoding="utf8")
        print(output)
    except (OSError,ValueError,KeyError,zipfile.BadZipFile,tarfile.TarError,EOFError) as e:
        parser.error(str(e))

if __name__=="__main__":
    main()
