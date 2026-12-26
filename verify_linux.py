"""Exercise only verify_manifest against pinned release files on a POSIX host."""
# SPDX-License-Identifier: GPL-2.0-only
import argparse
import os
import subprocess
import tempfile
from pathlib import Path
from prepare import original, generate, SCRIPT, mapping
from check_usb import archive, manifest, require

def verify(folder,kind,tree,raw,script,new):
    dest=folder/kind
    dest.mkdir()
    count,links=manifest(tree,raw)
    targets=set()
    hops=set()
    for line in raw.decode().splitlines():
        name=line.split()[1]
        edges,final=mapping(tree,name)
        targets.add(final)
        hops.update(edges)
    for name in sorted(targets):
        f=dest/name
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_bytes(tree[name])
    for name,target in sorted(hops):
        f=dest/name
        f.parent.mkdir(parents=True,exist_ok=True)
        f.symlink_to(target)
    m=folder/(kind+".sha256")
    m.write_bytes(raw)
    def run(source):
        code=source[source.index(b"plus_check_member() (" if b"plus_check_member() (" in source else b"verify_manifest() {"):source.index(b"verify_park_payload() (")]
        harness=b"""set -eu
hash_file() { sha256sum "$1" | awk '{print $1}'; }
"""+code+b'\nif verify_manifest "$1" "$2"; then exit 0; else exit 7; fi\n'
        return subprocess.run(["sh","-s","--",str(dest),str(m)],input=harness,
                              env={"PATH":"/usr/bin:/bin","LC_ALL":"C"},timeout=180).returncode
    require(run(script)==7,"Original did not reproduce rejection")
    require(run(new)==0,"Candidate rejected valid "+kind)
    name=links[0]
    f=dest/name
    f.unlink()
    f.symlink_to("./"+tree[name])
    require(run(new)==7,"Changed link text accepted")
    f.unlink()
    f.symlink_to(tree[name])
    target=dest/mapping(tree,name)[1]
    target.write_bytes(b"changed")
    require(run(new)==7,"Modified target accepted")
    print(kind,count,"entries:",len(links),"links; original rejected, candidate passed, mutations rejected")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    args=parser.parse_args()
    require(os.name=="posix","POSIX required")
    src,fw=original(args.source)
    script=archive(src)[SCRIPT]
    pkg=archive(fw)
    root=archive(pkg["rootfs.tar.gz"])
    new=generate(script,pkg,root)
    subprocess.run(["sh","-n"],input=new,check=True)
    with tempfile.TemporaryDirectory() as tmp:
        for kind,tree in [("bundle",pkg),("root",root)]:
            verify(Path(tmp),kind,tree,pkg[kind+".sha256"],script,new)

if __name__=="__main__":
    main()
