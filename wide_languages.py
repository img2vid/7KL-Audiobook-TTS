# SPDX-License-Identifier: GPL-3.0-only
"""CPU-only experimental multilingual G2P bridge. No torch imports."""
import collections, functools, hashlib, io, json, math, os, pickle, re, shutil, tarfile, unicodedata, urllib.request, zipfile
from pathlib import Path
from language_catalog_data import CATALOG
from language_regions import REGIONS

PAIR_TEXT='aa aar ab abk ae ave af afr ak aka am amh an arg ar ara as asm av ava ay aym az aze ba bak be bel bg bul bh bih bi bis bm bam bn ben bo bod br bre bs bos ca cat ce che ch cha co cos cr cre cs ces cu chu cv chv cy cym da dan de deu dv div dz dzo ee ewe el ell en eng eo epo es spa et est eu eus fa fas ff ful fi fin fj fij fo fao fr fra fy fry ga gle gd gla gl glg gn grn gu guj gv glv ha hau he heb hi hin ho hmo hr hrv ht hat hu hun hy hye hz her ia ina id ind ie ile ig ibo ii iii ik ipk io ido is isl it ita iu iku ja jpn jv jav ka kat kg kon ki kik kj kua kk kaz kl kal km khm kn kan ko kor kr kau ks kas ku kur kv kom kw cor ky kir la lat lb ltz lg lug li lim ln lin lo lao lt lit lu lub lv lav mg mlg mh mah mi mri mk mkd ml mal mn mon mr mar ms msa mt mlt my mya na nau nb nob nd nde ne nep ng ndo nl nld nn nno no nor nr nbl nv nav ny nya oc oci oj oji om orm or ori os oss pa pan pi pli pl pol ps pus pt por qu que rm roh rn run ro ron ru rus rw kin sa san sc srd sd snd se sme sg sag si sin sk slk sl slv sm smo sn sna so som sq sqi sr srp ss ssw st sot su sun sv swe sw swa ta tam te tel tg tgk th tha ti tir tk tuk tl tgl tn tsn to ton tr tur ts tso tt tat tw twi ty tah ug uig uk ukr ur urd uz uzb ve ven vi vie vo vol wa wln wo wol xh xho yi yid yo yor za zha zh zho zu zul'
_parts=PAIR_TEXT.split();ISO=dict(zip(_parts[::2],_parts[1::2]))
ALIASES={'zho':'cmn','ara':'arb','aze':'azj','fas':'pes','msa':'zlm','ori':'ory','kok':'gom','est':'ekk','grn':'gug','nor':'nob','lav':'lvs','nep':'npi','uzb':'uzn','swa':'swh','mon':'khk'}
MODEL_URL='https://github.com/xinjli/transphone/releases/download/v1.0/042801_base.tar.gz'
MODEL_SHA256='370dc3d7d550c2272e798ee89bd0181cc318dcf4391cc50d622384e61a703648' # Observed and verified by the original-provider download in CI.
MODEL_LIMIT=180*1024**2

def iso3(code):
    c=str(code or '').lower().replace('_','-').split('-')[0]
    c=ISO.get(c,c)
    return ALIASES.get(c,c)
def same_language(a,b):return iso3(a)==iso3(b)
def nearest(code,candidates,limit=3):
    candidates=set(candidates)
    if code in candidates:return [code]
    code=iso3(code)
    if code in candidates:return [code]
    path=CATALOG.get(code,('',[]))[1]
    def score(c):
        other=CATALOG.get(c,('',[]))[1];common=0
        for a,b in zip(path,other):
            if a!=b:break
            common+=1
        return common, -(len(path)+len(other)-2*common)
    related=[c for c in candidates if score(c)[0]>0]
    return sorted(related,key=lambda c:(-score(c)[0],-score(c)[1],c))[:limit]
def native_espeak(target,voices):
    target=iso3(target)
    matches=[code for code in voices if iso3(code)==target]
    return min(matches,key=lambda x:('-' in x,len(x),x)) if matches else None
def voice_language(voice_id,config):
    lang=config.get('language',{})
    return iso3(lang.get('code') if isinstance(lang,dict) and lang.get('code') else config.get('espeak',{}).get('voice') or voice_id)
def route(cfg,voice_iso,espeak_codes):
    target=cfg.get('target');mode=cfg.get('language_mode','native')
    if not target:return 'native',cfg.get('lang','en')
    if target not in CATALOG and iso3(target) not in CATALOG:raise ValueError('Unknown catalog language: '+target)
    direct=native_espeak(target,espeak_codes)
    if cfg.get('engine')=='espeak':
        if mode not in ('native','hybrid'):raise ValueError('Transphone and custom IPA modes require Piper.')
        selected=cfg.get('lang')
        if selected in espeak_codes and same_language(selected,target):return 'native',selected
        if direct:return 'native',direct
        if mode=='hybrid' and cfg.get('lang') in espeak_codes:return 'surrogate',cfg['lang']
        raise ValueError('No native eSpeak voice. Choose Piper experimental mode or explicitly choose a surrogate in hybrid mode.')
    if mode=='custom':return 'custom',None
    if mode in ('transphone','transphone-wide'):return mode,None
    if same_language(target,voice_iso):return 'native',None
    if mode=='hybrid':
        if direct:return 'hybrid',direct
        surrogate=cfg.get('lang')
        if surrogate in espeak_codes:return 'hybrid-surrogate',surrogate
    raise ValueError('Selected Piper voice does not match target language. Download a matching voice, choose eSpeak, or explicitly select an experimental pronunciation mode.')
def model_folder(data):return Path(data)/'ExtendedG2P'
def model_ready(data):
    d=model_folder(data)
    return all((d/n).is_file() for n in ('model.pt','grapheme.vocab','phoneme.vocab','manifest.json'))
def download_model(data):
    """Fetch original asset; never execute arbitrary pickle globals or extract archive paths."""
    d=model_folder(data);d.mkdir(parents=True,exist_ok=True)
    temp=d/'download.tar.gz.partial'
    try:
        if shutil.disk_usage(d).free<350*1024**2:raise OSError('Free at least 350 MiB before downloading the extended pronunciation model.')
        h=hashlib.sha256();n=0
        with urllib.request.urlopen(MODEL_URL,timeout=90) as src,temp.open('wb') as dst:
            while True:
                block=src.read(1024*1024)
                if not block:break
                n+=len(block)
                if n>MODEL_LIMIT:raise ValueError('Unexpected model archive size')
                h.update(block);dst.write(block)
                if n%(8*1024**2)==0:print(f'Extended model: {n//1024**2} MiB downloaded',flush=True)
        digest=h.hexdigest()
        if MODEL_SHA256 and digest!=MODEL_SHA256:raise ValueError('Extended model checksum mismatch')
        with tarfile.open(temp,'r:gz') as t:
            members=[x for x in t.getmembers() if x.isfile()]
            def select(name):
                found=[x for x in members if Path(x.name).name==name]
                if len(found)!=1:raise ValueError('Unexpected archive member: '+name)
                return found[0]
            try:model=select('model.pt')
            except ValueError:
                options=[x for x in members if re.fullmatch(r'model_[0-9.]+\.pt',Path(x.name).name)]
                if not options:raise
                model=min(options,key=lambda x:float(Path(x.name).stem.split('_')[1]))
            (d/'manifest.json').unlink(missing_ok=True)
            for member,name,cap in ((model,'model.pt',150*1024**2),(select('grapheme.vocab'),'grapheme.vocab',2*1024**2),(select('phoneme.vocab'),'phoneme.vocab',2*1024**2)):
                if not 0<member.size<=cap:raise ValueError('Unexpected member size: '+name)
                part=d/(name+'.partial')
                with t.extractfile(member) as src,part.open('wb') as dst:shutil.copyfileobj(src,dst,1024*1024)
                os.replace(part,d/name)
        m=G2P(d);print('Model SHA-256:',digest,flush=True);print('Supervised language tags:',len(m.tags),flush=True)
        (d/'manifest.json').write_text(json.dumps({'source':MODEL_URL,'sha256':digest,'upstream':'https://github.com/xinjli/transphone','note':'Direct upstream download; separate model redistribution terms have not been independently verified.'},indent=2),encoding='utf-8')
    finally:
        temp.unlink(missing_ok=True)
        for n in ('model.pt','grapheme.vocab','phoneme.vocab'):(d/(n+'.partial')).unlink(missing_ok=True)

def read_checkpoint(path):
    """Restricted tensor-only ZIP reader. Reject arbitrary imports and legacy pickle checkpoints."""
    import numpy as np
    with zipfile.ZipFile(path) as z:
        entries=z.infolist()
        if sum(x.file_size for x in entries)>MODEL_LIMIT:raise ValueError('Checkpoint exceeds size budget')
        pickles=[x for x in entries if x.filename.endswith('/data.pkl')]
        if len(pickles)!=1 or pickles[0].file_size>4*1024**2:raise ValueError('Unsupported checkpoint layout')
        prefix=pickles[0].filename.rsplit('/',1)[0]
        byteorder=prefix+'/byteorder'
        if byteorder in z.namelist() and z.read(byteorder).strip()!=b'little':raise ValueError('Big-endian checkpoint not supported')
        buffers={}
        def rebuild(storage,offset,shape,stride,*ignored):
            if not isinstance(storage,np.ndarray) or len(shape)!=len(stride) or len(shape)>4 or any(not isinstance(x,int) or x<0 for x in (*shape,*stride,offset)):raise ValueError('Invalid tensor metadata')
            if math.prod(shape)>30_000_000:raise ValueError('Oversized tensor')
            return np.ndarray(tuple(shape),dtype=storage.dtype,buffer=storage,offset=offset*storage.itemsize,strides=tuple(x*storage.itemsize for x in stride)).copy()
        def rebuild_parameter(tensor,*ignored):return tensor
        class Safe(pickle.Unpickler):
            def find_class(self,module,name):
                if (module,name)==('collections','OrderedDict'):return collections.OrderedDict
                if module=='torch._utils' and name in ('_rebuild_tensor','_rebuild_tensor_v2'):return rebuild
                if module=='torch._utils' and name in ('_rebuild_parameter','_rebuild_parameter_with_state'):return rebuild_parameter
                if module=='torch' and name in ('FloatStorage','DoubleStorage','LongStorage','IntStorage','HalfStorage','ByteStorage','BoolStorage'):
                    return np.dtype({'FloatStorage':'<f4','DoubleStorage':'<f8','LongStorage':'<i8','IntStorage':'<i4','HalfStorage':'<f2','ByteStorage':'u1','BoolStorage':'?'}[name])
                raise pickle.UnpicklingError('Unsupported checkpoint global: '+module+'.'+name)
            def persistent_load(self,item):
                if not isinstance(item,tuple) or len(item)!=5 or item[0]!='storage':raise pickle.UnpicklingError('Unexpected storage metadata')
                _,dtype,key,location,count=item
                if not isinstance(dtype,np.dtype) or not isinstance(key,str) or not re.fullmatch(r'[0-9]+',key) or not isinstance(count,int) or not 0<=count<=30_000_000:raise ValueError('Invalid storage metadata')
                if key not in buffers:
                    info=z.getinfo(prefix+'/data/'+key)
                    if info.file_size!=count*dtype.itemsize:raise ValueError('Storage size mismatch')
                    buffers[key]=np.frombuffer(z.read(info),dtype=dtype)
                return buffers[key]
        state=Safe(io.BytesIO(z.read(pickles[0]))).load()
    if not isinstance(state,dict) or not all(isinstance(k,str) and isinstance(v,np.ndarray) for k,v in state.items()):raise ValueError('Expected a plain tensor state dictionary')
    return {k.removeprefix('module.'):np.asarray(v,dtype=np.float32) for k,v in state.items()}

# Broad fallback is deliberately opt-in: geography and writing system are not linguistic identity.
SCRIPT_TAGS={
 'BENGALI':('ben','asm'),'DEVANAGARI':('hin','mar','npi','nep','san'),
 'TAMIL':('tam',),'TELUGU':('tel',),'KANNADA':('kan',),'MALAYALAM':('mal',),
 'GUJARATI':('guj',),'GURMUKHI':('pan',),'ORIYA':('ory','ori'),
 'SINHALA':('sin',),'ARABIC':('arb','ara','pes','fas','urd','pus'),
 'CYRILLIC':('rus','ukr','bul','srp','kaz'),'GREEK':('ell',),
 'HEBREW':('heb',),'THAI':('tha',),'LAO':('lao',),'KHMER':('khm',),
 'MYANMAR':('mya',),'GEORGIAN':('kat',),'ARMENIAN':('hye',),
 'ETHIOPIC':('amh','tir'),'HANGUL':('kor',),'HIRAGANA':('jpn',),
 'KATAKANA':('jpn',),'CJK':('cmn','zho','jpn'),'TIBETAN':('bod',),
}
AREA_TAGS={
 'Africa':('swh','swa','hau','yor','zul','ibo','eng','fra'),
 'Papunesia':('ind','msa','zlm','tgl','eng'),
 'Australia':('eng','pjt','wbp'),
 'North America':('eng','spa','nav','cre','fra'),
 'South America':('spa','por','que','gug','eng'),
 'Eurasia':('eng','fra','spa','deu','rus','hin','tur','cmn')
}
def broad_tag(target,tags,text):
    counts=collections.Counter()
    for c in text:
        if c.isalpha():
            name=unicodedata.name(c,'')
            for script in SCRIPT_TAGS:
                if name.startswith(script+' '):counts[script]+=1;break
    if counts:
        script=counts.most_common(1)[0][0]
        for candidate in SCRIPT_TAGS[script]:
            if candidate in tags:return candidate,'script '+script
    area=REGIONS.get(target,REGIONS.get(iso3(target),'')).split(';')[0]
    for candidate in AREA_TAGS.get(area,())+('eng','spa','fra'):
        if candidate in tags:return candidate,'regional/general fallback '+(area or 'unknown region')
    raise ValueError('No broad pronunciation surrogate. Enter a trained ISO-639-3 tag or use custom IPA.')
class G2P:
    """Simplified NumPy inference of Transphone 042801_base (4+4 layers, 512 dims, 8 heads).
    Uses one related trained tag, not the original ensemble or inventory dictionaries.
    Architecture credit: xinjli/transphone, MIT, 7769dec083b90dab072fc7e4c592744592a35736.
    """
    def __init__(self,folder):
        import numpy as np
        self.np=np;folder=Path(folder);self.w=read_checkpoint(folder/'model.pt')
        self.graphemes=(folder/'grapheme.vocab').read_text(encoding='utf-8').splitlines()
        self.phones=(folder/'phoneme.vocab').read_text(encoding='utf-8').splitlines()
        self.ids={c:i for i,c in enumerate(self.graphemes)}
        self.tags={x[1:-1] for x in self.graphemes if re.fullmatch(r'<[a-z]{3}>',x)}
        self.dim=512;self.heads=8
        if not self.tags or self.w['src_tok_emb.embedding.weight'].shape[1]!=self.dim or self.w['tgt_tok_emb.embedding.weight'].shape[1]!=self.dim:raise ValueError('Unexpected Transphone model architecture')
        for side in ('encoder','decoder'):
            for i in range(4):
                if f'transformer.{side}.layers.{i}.self_attn.in_proj_weight' not in self.w:raise ValueError('Unexpected model layer count')
        self.pos=self.w['positional_encoding.pos_embedding'].reshape(-1,self.dim)
    def linear(self,x,p):return x@self.w[p+'.weight'].T+self.w[p+'.bias']
    def norm(self,x,p):
        n=self.np;mean=x.mean(axis=-1,keepdims=True);var=((x-mean)**2).mean(axis=-1,keepdims=True)
        return (x-mean)/n.sqrt(var+1e-5)*self.w[p+'.weight']+self.w[p+'.bias']
    def attention(self,q,k,v,p,causal=False):
        n=self.np;w=self.w[p+'.in_proj_weight'];b=self.w[p+'.in_proj_bias'];d=self.dim;h=self.heads;dh=d//h
        q=(q@w[:d].T+b[:d]).reshape(-1,h,dh).transpose(1,0,2)
        k=(k@w[d:2*d].T+b[d:2*d]).reshape(-1,h,dh).transpose(1,0,2)
        v=(v@w[2*d:].T+b[2*d:]).reshape(-1,h,dh).transpose(1,0,2)
        scores=(q@k.transpose(0,2,1))/math.sqrt(dh)
        if causal:scores=n.where(n.triu(n.ones(scores.shape[-2:],dtype=bool),1),-1e9,scores)
        scores=n.exp(scores-scores.max(axis=-1,keepdims=True));scores/=scores.sum(axis=-1,keepdims=True)
        return self.linear((scores@v).transpose(1,0,2).reshape(-1,d),p+'.out_proj')
    def ff(self,x,p):return self.linear(self.np.maximum(self.linear(x,p+'.linear1'),0),p+'.linear2')
    def embed(self,ids,p):return self.w[p+'.embedding.weight'][ids]*math.sqrt(self.dim)+self.pos[:len(ids)]
    def encode(self,ids):
        x=self.embed(ids,'src_tok_emb')
        for i in range(4):
            p=f'transformer.encoder.layers.{i}';x=self.norm(x+self.attention(x,x,x,p+'.self_attn'),p+'.norm1');x=self.norm(x+self.ff(x,p),p+'.norm2')
        return self.norm(x,'transformer.encoder.norm')
    def decode(self,ids,memory):
        x=self.embed(ids,'tgt_tok_emb')
        for i in range(4):
            p=f'transformer.decoder.layers.{i}';x=self.norm(x+self.attention(x,x,x,p+'.self_attn',True),p+'.norm1');x=self.norm(x+self.attention(x,memory,memory,p+'.multihead_attn'),p+'.norm2');x=self.norm(x+self.ff(x,p),p+'.norm3')
        return self.norm(x,'transformer.decoder.norm')
    @functools.lru_cache(maxsize=4096)
    def word(self,word,tag):
        from unidecode import unidecode
        graphemes=[]
        for c in word.lower():
            if c in self.ids:graphemes.append(c);continue
            if unicodedata.category(c).startswith('M'):continue
            converted=[x for x in unidecode(c).lower() if x in self.ids and not x.isspace()]
            if not converted:raise ValueError('No grapheme mapping for '+repr(c)+'; supply a custom pronunciation dictionary.')
            graphemes.extend(converted)
        if not graphemes:raise ValueError('No usable graphemes: '+word)
        ids=[self.ids['<'+tag+'>']]+[self.ids[x] for x in graphemes]
        memory=self.encode(ids);out=[1]
        for _ in range(min(len(ids)+4,72)):
            x=self.decode(out,memory);n=int(self.linear(x[-1:],'generator').argmax())
            if n==1:break
            if n<2 or n>=len(self.phones):raise ValueError('Invalid generated phoneme ID')
            out.append(n)
        if len(out)<2:raise ValueError('No phonemes generated for '+word)
        return ''.join(' ' if self.phones[i]=='<space>' else self.phones[i] for i in out[1:])
    def select_tag(self,target,hint=''):
        if hint:
            tag=iso3(hint)
            if hint in self.tags:return hint
            if tag not in self.tags:raise ValueError('Pronunciation surrogate is not a trained G2P tag: '+tag)
            return tag
        if target in self.tags:return target
        tags=nearest(target,self.tags,1)
        if not tags:raise ValueError('No related trained pronunciation language. Set a trained G2P surrogate or use custom IPA rules.')
        return tags[0]
    def phonemize(self,text,tag,lexicon=None):
        result=[];word=''
        def flush():
            nonlocal word
            if word:
                for i in range(0,len(word),40):
                    s=word[i:i+40]
                    result.append(lexicon.word(s) if lexicon and lexicon.can_map(s) else self.word(s,tag))
                word=''
        for c in text:
            if unicodedata.category(c)[0] in 'LMN' or (c in "'’" and word):word+=c
            else:flush();result.append(c)
        flush()
        return ''.join(result)

class Lexicon:
    """JSON: words {word: IPA}, rules {grapheme: IPA}; longest match."""
    def __init__(self,path):
        d=json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(d,dict):raise ValueError('Lexicon must be a JSON object')
        self.words=d.get('words',{});self.rules=d.get('rules',{})
        for values in (self.words,self.rules):
            if not isinstance(values,dict) or any(not isinstance(k,str) or not k or not isinstance(v,str) for k,v in values.items()):raise ValueError('Invalid word/rule mapping')
        self.words={k.casefold():v for k,v in self.words.items()};self.rules={k.casefold():v for k,v in self.rules.items()}
        self.keys=sorted(self.rules,key=lambda x:(-len(x),x))
    def word(self,word):
        word=word.casefold()
        if word in self.words:return self.words[word]
        out=[]
        while word:
            key=next((k for k in self.keys if word.startswith(k)),None)
            if key is None:raise ValueError('Missing pronunciation rule for '+repr(word))
            out.append(self.rules[key]);word=word[len(key):]
        return ''.join(out)
    def can_map(self,word):
        try:self.word(word);return True
        except ValueError:return False
    def phonemize(self,text):
        out=[];word=''
        for c in text+' ':
            if unicodedata.category(c)[0] in 'LMN' or (c in "'’" and word):word+=c
            else:
                if word:out.append(self.word(word));word=''
                out.append(c)
        return ''.join(out).rstrip()

def compatible_phones(ipa,inventory):
    """Keep known symbols; approximate explicitly, never silently omit base phones."""
    replacements={'ɡ':'g','g':'ɡ','ɹ':'r','ɻ':'ɹ','ɐ':'ə','ɒ':'ɔ','ɯ':'u','ɨ':'i','ɘ':'ə','ɵ':'ø','ɜ':'ə','ɞ':'ɔ','ɶ':'œ','ɤ':'ə','ɬ':'l','ɮ':'l','ʙ':'b','ʀ':'r','ʁ':'r','ɺ':'r','ɽ':'r','ʂ':'ʃ','ʐ':'ʒ','ɕ':'ʃ','ʑ':'ʒ','ɥ':'j','ɰ':'w','ʜ':'h','ʕ':'h','ħ':'h','ʡ':'ʔ','ʢ':'ʔ','ʲ':'j','ʷ':'w','ǃ':'k','ǀ':'t','ǁ':'l','ǂ':'t','ʘ':'p'}
    out=[];loss=0
    for c in unicodedata.normalize('NFD',ipa):
        if c in inventory:out.append(c);continue
        if c.isspace():
            if ' ' in inventory:out.append(' ')
            continue
        replacement=replacements.get(c)
        if replacement and replacement in inventory:out.append(replacement);loss+=1;continue
        if unicodedata.category(c)[0] in 'MP' or c in 'ˈˌːˑ˥˦˧˨˩':loss+=1;continue
        raise ValueError('Piper voice cannot render IPA symbol '+repr(c)+'. Choose a different voice or correct pronunciation rules.')
    if not any(c.isalpha() for c in out):raise ValueError('No renderable speech phonemes')
    if loss:print(f'Approximate phoneme bridge: {loss} symbol(s) substituted or unsupported diacritics/punctuation omitted.',flush=True)
    return out

TRANSPHONE_CODE_LICENSE="Copyright (c) 2012-2022 Scott Chacon and others\n\nPermission is hereby granted, free of charge, to any person obtaining\na copy of this software and associated documentation files (the\n\"Software\"), to deal in the Software without restriction, including\nwithout limitation the rights to use, copy, modify, merge, publish,\ndistribute, sublicense, and/or sell copies of the Software, and to\npermit persons to whom the Software is furnished to do so, subject to\nthe following conditions:\n\nThe above copyright notice and this permission notice shall be\nincluded in all copies or substantial portions of the Software.\n\nTHE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND,\nEXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF\nMERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND\nNONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE\nLIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION\nOF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION\nWITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.\n"
