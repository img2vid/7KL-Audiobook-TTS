# SPDX-License-Identifier: GPL-3.0-only
"""Stage explicitly allowlisted, redistributable original files with notices."""
import hashlib, json, pathlib, sys, urllib.request, zipfile, tarfile, os, shutil, concurrent.futures
from pip._vendor.packaging.tags import cpython_tags, compatible_tags
from pip._vendor.packaging.utils import parse_wheel_filename

COMMIT = "3cc2094d9c7123336eda7e299ac0bc90319ca9ff"
# Versions satisfy the upstream requirements. No automatic inclusion based on classifiers.
# Explicit version/license allowlist; original wheels and all embedded notices are retained.
# For binary wheels with multiple components the identifier is the project license,
# not a representation that every embedded component has that license.
WHEELS = {
 "pypdf":("5.9.0","BSD-3-Clause"),"einops":("0.7.0","MIT"),"rich":("13.4.2","MIT"),
 "torch-complex":("0.4.4","MIT"),"tqdm":("4.64.1","MPL-2.0"),"librosa":("0.9.2","ISC"),
 "pypinyin":("0.47.1","MIT"),"pyloudnorm":("0.1.1","MIT"),"phonemizer":("3.2.1","GPL-3.0-or-later"),
 "gradio":("5.23.3","Apache-2.0"),"gradio-client":("1.8.0","Apache-2.0"),
 "pyqtgraph":("0.13.7","MIT"),"wandb":("0.13.11","MIT"),"speechbrain":("0.5.13","Apache-2.0"),
 "dragonmapper":("0.2.6","MIT"),"dotwiz":("0.4.0","MIT"),"geopy":("2.4.1","MIT"),
 "datasets":("2.10.1","Apache-2.0"),"imageio":("2.34.2","BSD-2-Clause"),"jamo":("0.4.1","Apache-2.0"),
 "huggingface-hub":("0.30.2","Apache-2.0"),"networkx":("3.3","BSD-3-Clause"),
 "fsspec":("2024.12.0","BSD-3-Clause"),"setuptools":("80.9.0","MIT"),
 "filelock":("3.16.1","Unlicense"),"typing-extensions":("4.12.2","PSF-2.0"),"sympy":("1.13.1","BSD-3-Clause"),
 "mpmath":("1.3.0","BSD-3-Clause"),"jinja2":("3.1.6","BSD-3-Clause"),
 "packaging":("24.2","Apache-2.0 OR BSD-2-Clause"),"requests":("2.32.5","Apache-2.0"),
 "urllib3":("2.5.0","MIT"),"idna":("3.10","BSD-3-Clause"),"charset-normalizer":("3.4.3","MIT"),
 "certifi":("2025.8.3","MPL-2.0"),"pygments":("2.19.2","BSD-2-Clause"),
 "markdown-it-py":("3.0.0","MIT"),"mdurl":("0.1.2","MIT"),
 "joblib":("1.4.2","BSD-3-Clause"),"threadpoolctl":("3.5.0","BSD-3-Clause"),
 "python-dateutil":("2.9.0.post0","Apache-2.0 OR BSD-3-Clause"),"pytz":("2025.2","MIT"),
 "six":("1.17.0","MIT"),"decorator":("5.1.1","BSD-2-Clause"),"audioread":("3.0.1","MIT"),
 "pooch":("1.8.2","BSD-3-Clause"),"platformdirs":("4.3.8","MIT"),
 "soundfile":("0.12.1","BSD-3-Clause"),"numpy":("1.23.5","BSD-3-Clause"),
 "scipy":("1.9.3","BSD-3-Clause"),"pandas":("1.5.3","BSD-3-Clause"),
 "pyarrow":("14.0.2","Apache-2.0"),"scikit-learn":("1.5.2","BSD-3-Clause"),
 "matplotlib":("3.9.4","PSF-based"),"pillow":("11.3.0","HPND"),
 "pyyaml":("6.0.2","MIT"),"cffi":("1.17.1","MIT"),"pycparser":("2.22","BSD-3-Clause"),
 "contourpy":("1.3.2","BSD-3-Clause"),"cycler":("0.12.1","BSD-3-Clause"),
 "kiwisolver":("1.4.7","BSD-3-Clause"),"fonttools":("4.59.0","MIT"),
 "fastapi":("0.115.12","MIT"),"starlette":("0.46.2","BSD-3-Clause"),"anyio":("4.9.0","MIT"),
 "httpx":("0.28.1","BSD-3-Clause"),"httpcore":("1.0.9","BSD-3-Clause"),"h11":("0.16.0","MIT"),
 "uvicorn":("0.34.3","BSD-3-Clause"),"click":("8.1.8","BSD-3-Clause"),
 "aiofiles":("24.1.0","Apache-2.0"),"ffmpy":("0.5.0","MIT"),"tomlkit":("0.13.2","MIT"),
 "semantic-version":("2.10.0","BSD-2-Clause"),"orjson":("3.10.18","Apache-2.0 OR MIT"),
 "pydantic":("2.11.7","MIT"),"pydantic-core":("2.33.2","MIT"),
 "annotated-types":("0.7.0","MIT"),"typing-inspection":("0.4.1","MIT"),
 "safehttpx":("0.1.6","Apache-2.0"),"python-multipart":("0.0.20","Apache-2.0"),
 "protobuf":("3.20.3","BSD-3-Clause"),"gitpython":("3.1.44","BSD-3-Clause"),
 "gitdb":("4.0.12","BSD-3-Clause"),"smmap":("5.0.2","BSD-3-Clause"),
 "sentry-sdk":("1.45.1","BSD-2-Clause"),"docker-pycreds":("0.4.0","Apache-2.0"),
 "setproctitle":("1.3.6","BSD-3-Clause"),"psutil":("6.1.1","BSD-3-Clause"),
 "dill":("0.3.6","BSD-3-Clause"),"multiprocess":("0.70.14","BSD-3-Clause"),
 "xxhash":("3.5.0","BSD-2-Clause"),"aiohttp":("3.11.18","Apache-2.0"),
 "attrs":("25.3.0","MIT"),"yarl":("1.20.1","Apache-2.0"),"multidict":("6.4.4","Apache-2.0"),
 "frozenlist":("1.6.0","Apache-2.0"),"aiosignal":("1.3.2","Apache-2.0"),
 "propcache":("0.3.2","Apache-2.0"),"aiohappyeyeballs":("2.6.1","PSF-2.0"),
 "regex":("2024.11.6","Apache-2.0"),"safetensors":("0.5.3","Apache-2.0"),
 "sentencepiece":("0.2.0","Apache-2.0"),"numba":("0.60.0","BSD-2-Clause"),
 "llvmlite":("0.43.0","BSD-2-Clause"),"resampy":("0.4.3","ISC"),
}
# Wheel variants with native third-party licensing that is not yet traced are
# deliberately not redistributed. In particular leave LLVM, BLAS/GFortran,
# libsndfile, FFmpeg, Qt, CUDA and official Torch wheels to upstream providers.
DEFER_NATIVE={"soundfile","numpy","scipy","llvmlite","numba","pillow","matplotlib","pyarrow","scikit-learn","pandas","contourpy","kiwisolver","fonttools","orjson","pydantic-core","aiohttp","yarl","multidict","frozenlist","propcache","regex","safetensors","sentencepiece","cffi","charset-normalizer","setproctitle","psutil","xxhash","pyyaml"}
# MPL/GPL wheel source must accompany the distributed object code; include the exact sdist.
SOURCE_REQUIRED={"tqdm","certifi","phonemizer"}
# Skip permissive packages with uncertain or mismatched metadata rather than
# silently labelling them with an assumed license. No third-party data padding.
REQUIRED={"pypdf","einops","rich"}
def stage_wheel(dest, project, version, license_id, tags):
    meta=json.loads(get(f"https://pypi.org/pypi/{project}/{version}/json"))
    candidates=[]
    for item in meta["urls"]:
        if not item["filename"].endswith(".whl") or item.get("yanked"):continue
        _,_,_,wtags=parse_wheel_filename(item["filename"])
        ranks=[tags[t] for t in wtags if t in tags]
        if not ranks:continue
        if project in DEFER_NATIVE and not item["filename"].endswith("-none-any.whl"):continue
        candidates.append((min(ranks),item["filename"],item))
    if not candidates:raise ValueError("no approved compatible wheel")
    _,_,w=min(candidates)
    data=get(w["url"])
    if hashlib.sha256(data).hexdigest()!=w["digests"]["sha256"]:raise ValueError("checksum mismatch")
    import io
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        notices=[n for n in z.namelist() if ".dist-info/" in n and any(k in pathlib.PurePosixPath(n).name.lower() for k in ("license","copying","notice","copyright")) and not n.endswith("/")]
        if not notices:raise ValueError("no embedded license notice")
        if project not in DEFER_NATIVE and any(n.lower().endswith((".dll",".so",".dylib",".pyd")) or ".so." in n.lower() for n in z.namelist()):
            raise ValueError("native code needs component-level review")
        for n in notices:
            sub=pathlib.PurePosixPath(n.split(".dist-info/",1)[1])
            if ".." in sub.parts:raise ValueError("unexpected notice path")
            save(dest/"licenses"/project/pathlib.Path(*sub.parts),z.read(n))
    # Keep exact source for copyleft packages, including source-only license text.
    if project in SOURCE_REQUIRED:
        src=next((u for u in meta["urls"] if u["packagetype"]=="sdist" and not u.get("yanked")),None)
        if not src:raise ValueError("matching source archive missing")
        save(dest/"sources"/src["filename"],get(src["url"]),src["digests"]["sha256"])
    path=dest/"wheels"/w["filename"];digest=save(path,data,w["digests"]["sha256"])
    return {"file":str(path.relative_to(dest)).replace("\\","/"),"sha256":digest,"source":w["url"],"license":license_id,"version":version,"bytes":len(data),"project_url":meta["info"].get("project_url")}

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
    platforms=["win_amd64"] if os.name=="nt" else ["manylinux_2_17_x86_64","manylinux2014_x86_64","manylinux_2_28_x86_64","manylinux_2_24_x86_64","manylinux_2_12_x86_64","manylinux2010_x86_64","linux_x86_64"]
    ordered=list(cpython_tags((3,10),platforms=platforms))+list(compatible_tags((3,10),interpreter="cp310",platforms=platforms))
    tags={t:i for i,t in enumerate(ordered)}
    skipped=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        jobs={name:pool.submit(stage_wheel,dest,name,version,license_id,tags) for name,(version,license_id) in WHEELS.items()}
        for name,job in jobs.items():
            try:
                records.append(job.result())
                print("Bundled:",name,flush=True)
            except Exception as exc:
                if name in REQUIRED:raise
                skipped.append({"project":name,"reason":str(exc)})
                print("Provider download retained:",name,str(exc),flush=True)
    save(dest/"not-bundled.json",json.dumps(skipped,indent=2).encode())
    # Official uv and Python archives; retain upstream notices inside original archives.
    # The source and build recipes are identified in the license inventory.
    win=os.name=="nt"
    uvname="uv-x86_64-pc-windows-msvc.zip" if win else "uv-x86_64-unknown-linux-gnu.tar.gz"
    uvsha="5049375aa2a5162f132b2c1cb992e25d42d47d934cab8c174dbe6f60973dcc12" if win else "741ff1f5742c5a4a25d2f829e8395355e43f7a5ae2ebc6368e9ae2df0efb69cf"
    uvurl="https://github.com/astral-sh/uv/releases/download/0.8.22/"+uvname
    # uv's original release archives and pinned license files.
    uvdata=get(uvurl)
    for notice in ("LICENSE-APACHE","LICENSE-MIT"):
        save(dest/"licenses"/"uv"/notice,get("https://raw.githubusercontent.com/astral-sh/uv/0.8.22/"+notice))
    digest=save(dest/"runtime"/uvname,uvdata,uvsha)
    records.append({"file":"runtime/"+uvname,"sha256":digest,"source":uvurl,"license":"Apache-2.0 OR MIT","source_tree":"https://github.com/astral-sh/uv/tree/0.8.22"})
    pyname="cpython-3.10.18+20250814-x86_64-"+("pc-windows-msvc" if win else "unknown-linux-gnu")+"-install_only.tar.gz"
    pysha="c03f820a22dceed603d810efa82bb0c041db2a7e58a5e4f6c50561664e543413" if win else "62a48f22b868d848efa350cc783e22bbb32734829bc556a0c2db3dc966d0a8e8"
    pyurl="https://github.com/astral-sh/python-build-standalone/releases/download/20250814/"+pyname.replace("+","%2B")
    # Linux and Windows builds are kept unmodified. Require original license files.
    import io
    pydata=get(pyurl)
    with tarfile.open(fileobj=io.BytesIO(pydata)) as archive:
        notices=[x for x in archive.getmembers() if x.isfile() and ("/licenses/" in x.name.lower() or pathlib.PurePosixPath(x.name).name.lower().startswith("license"))]
        if not notices:
            print("Python archive does not expose notices; retaining provider download",flush=True)
        else:
            for item in notices:
                name=pathlib.PurePosixPath(item.name)
                if ".." not in name.parts:save(dest/"licenses"/"python"/pathlib.Path(*name.parts),archive.extractfile(item).read())
            digest=save(dest/"runtime"/"python.tar.gz",pydata,pysha)
            records.append({"file":"runtime/python.tar.gz","sha256":digest,"source":pyurl,"license":"PSF-2.0 and bundled component terms","source_tree":"https://github.com/astral-sh/python-build-standalone/tree/20250814","cpython_source":"https://www.python.org/ftp/python/3.10.18/Python-3.10.18.tar.xz"})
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
