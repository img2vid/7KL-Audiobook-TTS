# SPDX-License-Identifier: GPL-3.0-only
"""Stage explicitly allowlisted, redistributable original files with notices."""
import hashlib, json, pathlib, sys, urllib.request, zipfile, tarfile, os, shutil

COMMIT = "3cc2094d9c7123336eda7e299ac0bc90319ca9ff"
# Versions satisfy the upstream requirements. No automatic inclusion based on classifiers.
WHEELS = {"pypdf": ("5.9.0", "BSD-3-Clause"), "einops": ("0.7.0", "MIT"), "rich": ("13.4.2", "MIT")}
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent":"7KL-release-builder/3.2"}),timeout=120) as r:
        return r.read()
def save(path,data,digest=None):
    if digest and hashlib.sha256(data).hexdigest()!=digest: raise ValueError("Checksum mismatch: "+str(path))
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()
def main():
    dest=pathlib.Path(sys.argv[1]);dest.mkdir(parents=True,exist_ok=True)
    records=[]
    url=f"https://codeload.github.com/DigitalPhonetics/IMS-Toucan/tar.gz/{COMMIT}"
    name=f"IMS-Toucan-{COMMIT}.tar.gz"
    data=get(url);digest=save(dest/name,data)
    with tarfile.open(dest/name) as t:
        license_bytes=t.extractfile(f"IMS-Toucan-{COMMIT}/LICENSE").read()
        if b"Apache License" not in license_bytes: raise ValueError("Unexpected engine license")
        save(dest/"licenses"/"IMS-Toucan-LICENSE.txt",license_bytes)
    records.append({"file":name,"sha256":digest,"source":url,"license":"Apache-2.0"})
    for project,(version,license_id) in WHEELS.items():
        meta=json.loads(get(f"https://pypi.org/pypi/{project}/{version}/json"))
        wheels=[u for u in meta["urls"] if u["filename"].endswith("-none-any.whl")]
        if len(wheels)!=1: raise ValueError(f"Expected exactly one universal wheel for {project}")
        w=wheels[0];path=dest/"wheels"/w["filename"];digest=save(path,get(w["url"]),w["digests"]["sha256"])
        with zipfile.ZipFile(path) as z:
            notices=[n for n in z.namelist() if ".dist-info/" in n and any(k in pathlib.PurePosixPath(n).name.lower() for k in ("license","copying","notice","copyright")) and not n.endswith("/")]
            if not notices: raise ValueError(f"No license notice in {project}")
            for n in notices: save(dest/"licenses"/project/pathlib.PurePosixPath(n).name,z.read(n))
        records.append({"file":str(path.relative_to(dest)).replace("\\","/"),"sha256":digest,"source":w["url"],"license":license_id,"project_url":meta["info"].get("project_url")})
    core=os.environ.get("SEVENKL_CORE_PACK")
    if core:
        src=pathlib.Path(core)
        with zipfile.ZipFile(src) as z:
            expected={"ToucanTTS.pt","Vocoder.pt","embedding_gan.pt","iso_to_fullname.json","iso_lookup.json","supervised_languages.json","README.md","LICENSE-Apache-2.0.txt","NOTICE.txt","manifest.json"}
            names={n.removeprefix("ModelPack/") for n in z.namelist() if n.startswith("ModelPack/")}
            if names!=expected: raise ValueError("Unexpected model archive contents")
            manifest=json.loads(z.read("ModelPack/manifest.json"))
            for row in manifest:
                h=hashlib.sha256()
                with z.open("ModelPack/"+row["file"]) as stream:
                    for block in iter(lambda:stream.read(1024*1024),b""):h.update(block)
                if h.hexdigest()!=row["sha256"]:raise ValueError("Model checksum mismatch")
            if any(z.getinfo("ModelPack/"+n).file_size>1_500_000_000 for n in names): raise ValueError("Model exceeds size budget")
        target=dest/"core-models.zip";shutil.copyfile(src,target)
        h=hashlib.sha256()
        with target.open("rb") as stream:
            for block in iter(lambda:stream.read(1024*1024),b""):h.update(block)
        records.append({"file":target.name,"sha256":h.hexdigest(),"license":"Apache-2.0","source":"https://huggingface.co/Flux9665/ToucanTTS/tree/8c2c37a4e6023508d26f2ca382b1585f7ba10fd9"})
    save(dest/"manifest.json",json.dumps(records,indent=2).encode())
if __name__=="__main__":main()
