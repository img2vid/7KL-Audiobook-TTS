# SPDX-License-Identifier: GPL-3.0-only
"""Package only primary first-party Apache-2.0 weights and language JSON."""
import hashlib, json, pathlib, sys, urllib.request, zipfile, tempfile, shutil
REV="8c2c37a4e6023508d26f2ca382b1585f7ba10fd9"
REPO="Flux9665/ToucanTTS"
FILES=("ToucanTTS.pt","Vocoder.pt","embedding_gan.pt","iso_to_fullname.json","iso_lookup.json","supervised_languages.json")
BASE="https://huggingface.co"
def open_url(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"7KL-release-builder/3.2"}),timeout=180)
def main():
    out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
    with open_url(f"{BASE}/api/models/{REPO}/revision/{REV}?blobs=true") as r: info=json.load(r)
    if info.get("cardData",{}).get("license")!="apache-2.0": raise ValueError("Model card does not declare Apache-2.0")
    files={x["rfilename"]:x for x in info["siblings"]}
    archive=out/"7KL-Toucan-Core-ModelPack.zip"
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_STORED,allowZip64=True) as z:
        records=[]
        for name in (*FILES,"README.md"):
            url=f"{BASE}/{REPO}/resolve/{REV}/{name}"
            path=pathlib.Path(tmp)/name;h=hashlib.sha256()
            with open_url(url) as r,path.open("wb") as f:
                while True:
                    block=r.read(1024*1024)
                    if not block:break
                    f.write(block);h.update(block)
            expected=(files[name].get("lfs") or {}).get("sha256")
            if name.endswith(".pt") and not expected: raise ValueError("Missing LFS SHA-256: "+name)
            if expected and h.hexdigest()!=expected: raise ValueError("Checksum mismatch: "+name)
            z.write(path,"ModelPack/"+name);records.append({"file":name,"sha256":h.hexdigest(),"source":url});path.unlink()
        z.write("UPSTREAM-LICENSE.txt","ModelPack/LICENSE-Apache-2.0.txt")
        z.writestr("ModelPack/NOTICE.txt",f"Unmodified primary IMS-Toucan weights from {REPO}, revision {REV}, model card Apache-2.0. Original authors and upstream acknowledgements: https://github.com/DigitalPhonetics/IMS-Toucan. Auxiliary models and runtime dependencies are not included.")
        z.writestr("ModelPack/manifest.json",json.dumps(records,indent=2))
    h=hashlib.sha256()
    with archive.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
    (out/"SHA256SUMS-modelpack.txt").write_text(f"{h.hexdigest()}  {archive.name}\n")
if __name__=="__main__":main()
