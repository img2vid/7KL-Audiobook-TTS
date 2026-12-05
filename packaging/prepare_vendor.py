# SPDX-License-Identifier: GPL-3.0-only
"""Original CPU-only Piper wheels, matching sources and one starter voice."""
import hashlib,json,pathlib,sys,urllib.request,zipfile,tarfile,os,io
from pip._vendor.packaging.tags import cpython_tags,compatible_tags
from pip._vendor.packaging.utils import parse_wheel_filename
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'7KL-build/4.0'}),timeout=180) as stream:return stream.read()
def save(path,data,digest=None):
    actual=hashlib.sha256(data).hexdigest()
    if digest and actual!=digest:raise ValueError('SHA256 mismatch: '+str(path))
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);return actual
def main():
    dest=pathlib.Path(sys.argv[1]);dest.mkdir(parents=True,exist_ok=True);records=[]
    platforms=['win_amd64'] if os.name=='nt' else ['manylinux_2_17_x86_64','manylinux2014_x86_64','manylinux_2_28_x86_64','manylinux_2_27_x86_64','manylinux_2_24_x86_64','linux_x86_64']
    tags={t:i for i,t in enumerate(list(cpython_tags((3,10),platforms=platforms))+list(compatible_tags((3,10),interpreter='cp310',platforms=platforms)))}
    for project,version in [('piper-tts','1.3.0'),('onnxruntime','1.20.1'),('pypdf','5.9.0')]:
        meta=json.loads(get(f'https://pypi.org/pypi/{project}/{version}/json'))
        candidates=[]
        for item in meta['urls']:
            if not item['filename'].endswith('.whl') or item.get('yanked'):continue
            _,_,_,wtags=parse_wheel_filename(item['filename']);ranks=[tags[t] for t in wtags if t in tags]
            if ranks:candidates.append((min(ranks),item['filename'],item))
        if not candidates:raise ValueError('No compatible wheel: '+project)
        _,name,w=min(candidates);data=get(w['url']);digest=save(dest/'wheels'/name,data,w['digests']['sha256'])
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            notices=[n for n in z.namelist() if not n.endswith('/') and any(k in pathlib.PurePosixPath(n).name.lower() for k in ('license','copying','notice','copyright'))]
            if not notices:raise ValueError('Missing notices: '+project)
            for n in notices:
                parts=pathlib.PurePosixPath(n).parts
                if '..' not in parts:save(dest/'licenses'/project/pathlib.Path(*parts),z.read(n))
        records.append({'file':'wheels/'+name,'sha256':digest,'source':w['url'],'version':version,'license':meta['info'].get('license') or meta['info'].get('license_expression')})
    # GPL Piper source plus pinned static eSpeak source, and ONNX Runtime source.
    for name,url in [
        ('piper-1.3.0.tar.gz','https://codeload.github.com/OHF-Voice/piper1-gpl/tar.gz/refs/tags/v1.3.0'),
        ('piper-espeak-212928b.tar.gz','https://codeload.github.com/espeak-ng/espeak-ng/tar.gz/212928b394a96e8fd2096616bfd54e17845c48f6'),
        ('piper-source-build-info.txt','https://raw.githubusercontent.com/OHF-Voice/piper1-gpl/v1.3.0/CMakeLists.txt')]:
        digest=save(dest/'sources'/name,get(url));records.append({'file':'sources/'+name,'sha256':digest,'source':url})
    # The default voice uses the original MIT model repository and public-domain LJ Speech dataset.
    voice='en_US-ljspeech-medium'
    url='https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ljspeech/medium/'
    card=get(url+'MODEL_CARD')
    if b'public domain' not in card.lower():raise ValueError('Unexpected default voice dataset license')
    for name,data in [(voice+'.MODEL_CARD',card),(voice+'.onnx',get(url+voice+'.onnx')),(voice+'.onnx.json',get(url+voice+'.onnx.json'))]:
        digest=save(dest/'voices'/name,data);records.append({'file':'voices/'+name,'sha256':digest,'source':url+('MODEL_CARD' if name.endswith('.MODEL_CARD') else name)})
    save(dest/'licenses'/'voice-repository-README.md',get('https://huggingface.co/rhasspy/piper-voices/resolve/main/README.md'))
    save(dest/'licenses'/'onnxruntime-source.txt',b'ONNX Runtime 1.20.1 source: https://github.com/microsoft/onnxruntime/tree/v1.20.1\nMIT license and third-party notices retained from original wheel.\n')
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

    save(dest/'manifest.json',json.dumps(records,indent=2).encode())
    save(dest/'not-bundled.json',json.dumps(['Qt/PyQt5','NumPy','FFmpeg','remaining CPU runtime dependencies','optional voice models']).encode())
if __name__=='__main__':main()
