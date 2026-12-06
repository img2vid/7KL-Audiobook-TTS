# SPDX-License-Identifier: GPL-3.0-only
"""Disk-backed, restartable audiobook rendering. No torch dependency in project tools."""
import contextlib, html.parser, json, os, posixpath, re, shutil, sqlite3, subprocess, tempfile, wave, zipfile, hashlib
from pathlib import Path
from urllib.parse import unquote
import xml.etree.ElementTree as ET

SCHEMA=1
RATE=24000

@contextlib.contextmanager
def project_lock(folder, *, filename='.lock', busy_message='This audiobook project is open in another worker'):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    with (folder/filename).open('a+b') as f:
        f.seek(0,2)
        if not f.tell(): f.write(b'0'); f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            try: msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError: raise RuntimeError(busy_message)
        else:
            import fcntl
            try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError: raise RuntimeError(busy_message)
        yield # file close releases lock even after process termination

def connect(folder):
    db = (Path(folder) / 'book.sqlite3').resolve()
    if not db.is_file():
        raise FileNotFoundError('No audiobook project in this folder: ' + str(db.parent))
    c=sqlite3.connect(db.as_uri() + '?mode=rw', uri=True, timeout=10)
    c.row_factory=sqlite3.Row
    return c

@contextlib.contextmanager
def atomic_output(destination):
    """Publish a completed file once its writer has closed it, including on Windows."""
    destination = Path(destination)
    fd, name = tempfile.mkstemp(dir=destination.parent, prefix='.' + destination.name + '-', suffix='.tmp')
    os.close(fd)
    temporary = Path(name)
    try:
        yield temporary
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)

def split_text(text,limit):
    # The old character limit remains in project metadata for compatibility.
    from narration_quality import split_sentences
    yield from split_sentences(text)

def sentence_sections(source,encoding='utf-8-sig'):
    """Keep incomplete sentences across text blocks, pages and extraction groups."""
    from narration_quality import split_sentences
    pending='';label=None
    raw=Path(source).suffix.lower() in ('.txt','.md')
    for section,text in sections(source,encoding):
        if not text.strip():
            if pending:pending+=text or '\n'
            continue
        combined=pending+('' if raw else '\n')+text if pending else text
        pieces=iter(split_sentences(combined))
        previous=next(pieces,None)
        if previous is None:continue
        current_label=label or section
        for piece in pieces:
            yield current_label,previous
            current_label=section
            previous=piece
        pending=previous+combined[len(combined.rstrip()):]
        label=current_label
    if pending.strip():yield label,pending.strip()

class HTMLText(html.parser.HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','head','svg'):self.skip+=1
        if not self.skip and tag in ('p','div','br','li','h1','h2','h3','h4','section','blockquote','tr','td','th'):self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('script','style','head','svg') and self.skip:self.skip-=1
        if not self.skip and tag in ('p','div','li','h1','h2','h3','h4','section','blockquote','tr','td','th'):self.parts.append('\n')
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)
    def text(self):return '\n'.join(x.strip() for x in ''.join(self.parts).splitlines() if x.strip())

def sections(source,encoding='utf-8-sig'):
    """Yield named, bounded source units; EPUB follows spine, PDF follows page order."""
    p=Path(source);ext=p.suffix.lower()
    if ext in ('.txt','.md'):
        with p.open(encoding=encoding) as f:
            pending='';n=0
            while True:
                block=f.read(32768)
                if not block:
                    if pending.strip():yield f'{p.stem} — block {n+1}',pending
                    break
                pending+=block
                if len(pending)<32768:continue
                cut=max(pending.rfind('\n',0,32768),pending.rfind(' ',0,32768))
                if cut<16000:cut=32768
                else:cut+=1
                n+=1;yield f'{p.stem} — block {n}',pending[:cut];pending=pending[cut:]
    elif ext in ('.srt','.vtt'):
        cue_time = r'(?:\d+:)?\d{2}:\d{2}[,.]\d{3}'
        timing = re.compile(rf'^{cue_time}\s+-->\s+{cue_time}(?:\s|$)')
        with p.open(encoding=encoding) as f:
            batch=[];n=0;in_cue=False;metadata=False
            for line in f:
                t=line.strip()
                if not t:
                    in_cue=False;metadata=False
                elif not in_cue and ext=='.vtt' and re.match(r'^(?:WEBVTT|NOTE|STYLE|REGION)(?:\s|$)',t):
                    metadata=True
                elif not metadata and timing.match(t):
                    in_cue=True
                elif in_cue:
                    # A number can be spoken dialogue. Identifiers occur before the timing line.
                    batch.append(html.unescape(re.sub(r'</?[A-Za-z][^>]*>|<\d[\d:.]*>', '', t)))
                if len(batch)>=200:n+=1;yield f'Subtitles {n}', '\n'.join(batch);batch=[]
            if batch:yield f'Subtitles {n+1}', '\n'.join(batch)
    elif ext=='.fb2':
        with p.open('rb') as f:
            batch=[];n=0
            in_body=False
            for event,e in ET.iterparse(f,events=('start','end')):
                tag=e.tag.rsplit('}',1)[-1]
                if event=='start':
                    if tag=='body':in_body=True
                    continue
                if in_body and tag in ('p','v','subtitle','text-author','td','th'):
                    text=''.join(e.itertext()).strip()
                    if text:batch.append(text)
                    e.clear()
                    if len(batch)>=100:n+=1;yield f'Paragraph group {n}', '\n'.join(batch);batch=[]
                if tag=='body':in_body=False
                if not in_body or tag in ('section','poem','stanza'):e.clear()
            if batch:yield f'Paragraph group {n+1}', '\n'.join(batch)
    elif ext=='.pdf':
        from pypdf import PdfReader
        r=PdfReader(str(p))
        if r.is_encrypted and not r.decrypt(''):raise ValueError('Password-protected PDF; unlock your copy first.')
        for i,page in enumerate(r.pages,1):
            t=page.extract_text() or ''
            if not t.strip():print(f'Warning: page {i} has no extractable text; skipped (OCR not included).',flush=True)
            yield f'Page {i}',t
    elif ext=='.docx':
        ns='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        with zipfile.ZipFile(p) as z,z.open('word/document.xml') as f:
            parts=[];n=0
            for _,e in ET.iterparse(f,events=('end',)):
                if e.tag==ns+'p':
                    t=''.join((x.text or '') if x.tag==ns+'t' else ('\t' if x.tag==ns+'tab' else '\n') for x in e.iter() if x.tag in (ns+'t',ns+'tab',ns+'br',ns+'cr'));parts.append(t);e.clear()
                    if len(parts)>=100:
                        n+=1;yield f'Paragraph group {n}','\n'.join(parts);parts=[]
            if parts:yield f'Paragraph group {n+1}','\n'.join(parts)
    elif ext=='.epub':
        with zipfile.ZipFile(p) as z:
            container=ET.fromstring(z.read('META-INF/container.xml'));opf=container.find('.//{*}rootfile').attrib['full-path'];root=ET.fromstring(z.read(opf))
            manifest={x.attrib['id']:x.attrib for x in root.findall('.//{*}manifest/{*}item')}
            for i,ref in enumerate(root.findall('.//{*}spine/{*}itemref'),1):
                if ref.get('linear')=='no':continue
                item=manifest[ref.attrib['idref']];href=unquote(item['href'].split('#')[0]);name=posixpath.normpath(posixpath.join(posixpath.dirname(opf),href))
                if item.get('media-type') not in ('application/xhtml+xml','text/html'):continue
                data=z.read(name)
                encoding='utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
                parser=HTMLText();parser.feed(data.decode(encoding));parser.close()
                yield f'Spine {i}: {Path(href).stem}',parser.text()
    elif ext in ('.html','.htm'):
        parser=HTMLText();parser.feed(p.read_text(encoding=encoding));parser.close();yield p.stem,parser.text()
    else:raise ValueError('Supported source files: TXT, MD, PDF (text), DOCX, EPUB, HTML, FB2, SRT and VTT.')

def create_project(folder,source,config):
    folder=Path(folder);source=Path(source).resolve()
    if not source.is_file():raise FileNotFoundError(source)
    folder.mkdir(parents=True,exist_ok=True)
    db=folder/'book.sqlite3'
    if db.exists():raise ValueError('Project already exists. Use Resume, or select a new folder.')
    tmp=folder/'book.importing.sqlite3';tmp.unlink(missing_ok=True)
    try:
        with contextlib.closing(sqlite3.connect(str(tmp))) as c:
            c.executescript('CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL); CREATE TABLE chunks(id INTEGER PRIMARY KEY,part INTEGER NOT NULL,section TEXT NOT NULL,text TEXT NOT NULL,frames INTEGER); CREATE INDEX part_idx ON chunks(part,id); CREATE TABLE exports(part INTEGER PRIMARY KEY,filename TEXT NOT NULL,frames INTEGER NOT NULL);')
            config=dict(config);config['source']=str(source);config['schema']=SCHEMA
            c.execute('INSERT INTO meta VALUES (?,?)',('config',json.dumps(config,ensure_ascii=False)))
            i=0;part=1;used=0;limit=int(config['chunk']);target=int(config['part_chars'])
            if not 50<=limit<=1000 or target<limit:raise ValueError('Invalid chunk/part size')
            from narration_quality import canonical
            source_hash=hashlib.sha256();script_hash=hashlib.sha256();source_chars=0;script_chars=0;empty_sections=0
            for section,text in sections(source,config['encoding']):
                extracted=canonical(text);source_hash.update(extracted.encode('utf-8'));source_chars+=len(extracted)
                if not extracted:empty_sections+=1
            for section,piece in sentence_sections(source,config['encoding']):
                if used and used+len(piece)>target:part+=1;used=0
                preserved=canonical(piece);script_hash.update(preserved.encode('utf-8'));script_chars+=len(preserved)
                i+=1;used+=len(piece);c.execute('INSERT INTO chunks VALUES(?,?,?,?,NULL)',(i,part,section,piece))
                if i%1000==0: c.commit();print(f'Imported {i} sentences',flush=True)
            if not i:raise ValueError('No readable text found. Scanned books require OCR first.')
            if source_hash.digest()!=script_hash.digest() or source_chars!=script_chars:raise ValueError('Imported text coverage mismatch')
            c.execute('INSERT INTO meta VALUES (?,?)',('import_integrity',json.dumps({'sha256':source_hash.hexdigest(),'non_whitespace_chars':source_chars,'empty_sections':empty_sections})))
            print(f'Import integrity: {source_chars} non-whitespace characters preserved; {empty_sections} empty section(s)',flush=True)
            c.commit()
        os.replace(tmp,db)
    finally:tmp.unlink(missing_ok=True)
    print(f'Imported {i} segments in {part} parts',flush=True)

def config_for(c):return json.loads(c.execute("SELECT value FROM meta WHERE key='config'").fetchone()[0])

def stored_export_path(folder, name):
    if (not isinstance(name,str) or not name or name in ('.','..') or
            any(ch in '/\\:' or ord(ch)<32 for ch in name)):
        return None
    return Path(folder)/'audio'/name

def status(folder):
    db=Path(folder)/'book.sqlite3'
    if not db.is_file():return None
    with contextlib.closing(connect(folder)) as c:
        total,done,parts,frames=c.execute('SELECT count(*),count(frames),max(part),coalesce(sum(frames),0) FROM chunks').fetchone()
        names=[r[0] for r in c.execute('SELECT filename FROM exports ORDER BY part') if stored_export_path(folder,r[0])]
        return dict(total=total,done=done,parts=parts,exports=len(names),files=names,seconds=frames/RATE,config=config_for(c))

def segment_path(folder,i):return Path(folder)/'segments'/f'{i:08d}.wav'
def wav_frames(path):
    try:
        with wave.open(str(path),'rb') as f:
            if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(1,2,RATE):return 0
            n=f.getnframes();f.setpos(max(0,n-1));return n if n and len(f.readframes(1))==2 else 0
    except (OSError,EOFError,wave.Error):return 0

def write_segment(path,samples):
    import numpy as np
    samples=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not samples.size or not np.isfinite(samples).all():raise ValueError('Model returned empty or non-finite audio')
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp')
    try:
        with wave.open(str(tmp),'wb') as f:
            f.setparams((1,2,RATE,0,'NONE','not compressed'));f.writeframes((np.clip(samples,-1,1)*32767).astype('<i2').tobytes())
        if wav_frames(tmp)!=samples.size:raise OSError('Written WAV is incomplete')
        os.replace(tmp,path);return samples.size
    finally:tmp.unlink(missing_ok=True)

def ffmpeg(args):
    import imageio_ffmpeg
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-nostdin','-y',*map(str,args)],check=True)

def fixed_pcm_windows(blocks,size=12000):
    """Bounded memory; keep 250 ms windows aligned across source and decoded PCM."""
    pending=bytearray()
    for block in blocks:
        pending.extend(block)
        while len(pending)>=size:
            yield bytes(pending[:size]);del pending[:size]
    if pending:yield bytes(pending)

def compare_pcm(source,decoded,*,lossless=False):
    """Return decoded frame count and longest run of mismatched 250 ms windows."""
    import numpy as np,itertools
    def rms(data):
        if not data:return 0.
        x=np.frombuffer(data[:len(data)//2*2],dtype='<i2').astype(np.float32)/32768
        return float(np.sqrt(np.mean(x*x))) if x.size else 0.
    missing=0;longest=0;n=0
    for expected,actual in itertools.zip_longest(fixed_pcm_windows(source),fixed_pcm_windows(decoded),fillvalue=b''):
        n+=len(actual)
        mismatch=(expected!=actual) if lossless else (rms(expected)>.012 and rms(actual)<.004)
        if mismatch:missing+=1;longest=max(longest,missing)
        else:missing=0
    return n//2,longest

def export_valid(path,expected_frames,reference=None):
    """Validate duration and optionally compare decoded PCM with original narration.
    WAV and FLAC must match the original PCM exactly. For lossy exports, detect
    missing speech in 250 ms windows and allow for encoder padding.
    """
    if expected_frames<=0 or not path.is_file() or path.stat().st_size<=0:return False
    if path.suffix.lower()=='.wav':
        if wav_frames(path)!=expected_frames:return False
        if reference is None:return True
        try:
            with wave.open(str(path),'rb') as w:
                def blocks():
                    while True:
                        data=w.readframes(65536)
                        if not data:break
                        yield data
                n,missing=compare_pcm(reference(),blocks(),lossless=True)
                return n==expected_frames and missing==0
        except (OSError,ValueError,wave.Error,EOFError):return False
    import imageio_ffmpeg
    try:
        with subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-xerror','-nostdin','-i',str(path),'-map','0:a:0','-ac','1','-ar',str(RATE),'-f','s16le','-'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as process:
            def decoded():
                while True:
                    data=process.stdout.read(131072)
                    if not data:break
                    yield data
            try:
                if reference is None:n=sum(len(x) for x in decoded())//2;missing=0
                else:n,missing=compare_pcm(reference(),decoded(),lossless=path.suffix.lower()=='.flac')
            except BaseException:
                process.kill();process.wait();raise
            if process.wait()!=0 or n==0:return False
            if path.suffix.lower()=='.flac':return n==expected_frames and missing==0
            windows=(expected_frames+5999)//6000
            return missing<min(3,windows) and abs(n-expected_frames)<=max(2400,int(expected_frames*.001))
    except (OSError,ValueError):return False

def pcm_blocks(c,folder,part,gap):
    """Stream exact frames in original segment order; no compressed-audio concat."""
    cfg=config_for(c)
    for index,row in enumerate(c.execute('SELECT id,frames,text FROM chunks WHERE part=? ORDER BY id',(part,))):
        path=segment_path(folder,row['id'])
        if not row['frames'] or wav_frames(path)!=row['frames']:raise RuntimeError('Part contains missing/truncated segment; resume synthesis first')
        if cfg.get('engine') in ('piper','espeak'):
            issue = saved_audio_issue(c, row, path, cfg, bool(cfg.get('verification_passes')))
            if issue:raise RuntimeError(f"Segment {row['id']} failed silence scan: {issue}. Resume to repair automatically.")
        if index and gap:yield gap
        with wave.open(str(path),'rb') as src:
            remaining=row['frames']
            while remaining:
                data=src.readframes(min(65536,remaining))
                if not data or len(data)%2:raise OSError('Incomplete segment WAV')
                remaining-=len(data)//2
                yield data

def encode_pcm(blocks,args):
    import imageio_ffmpeg
    cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-nostdin','-y','-f','s16le','-ar',str(RATE),'-ac','1','-i','pipe:0',*map(str,args)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as process:
        try:
            for block in blocks:process.stdin.write(block)
            process.stdin.close()
            if process.wait():raise OSError('FFmpeg encoding failed')
        except BaseException:
            if process.poll() is None:process.kill()
            process.wait()
            raise

def expected_part(c,part,cfg):
    expected,count,complete=c.execute('SELECT coalesce(sum(frames),0),count(*),count(frames) FROM chunks WHERE part=?',(part,)).fetchone()
    if count!=complete or not count:raise RuntimeError('Part is incomplete')
    return expected+max(0,count-1)*int(float(cfg['gap'])*RATE)

def export_part(c,folder,part,cfg):
    folder=Path(folder);out=folder/'audio';out.mkdir(exist_ok=True)
    from production import part_title
    fmt=cfg['format'];name=f'Part-{part:05d}.{fmt}';dest=out/name
    old=c.execute('SELECT filename,frames FROM exports WHERE part=?',(part,)).fetchone()
    expected=expected_part(c,part,cfg)
    gap=b'\0\0'*int(float(cfg['gap'])*RATE)
    def reference():return pcm_blocks(c,folder,part,gap)
    # Compare with original PCM even when a damaged export has the correct duration.
    if old and old['filename']==name and old['frames']==expected and export_valid(dest,expected,reference):
        if not (out/'playlist.m3u8').exists():playlist(c,folder)
        return
    encoded=out/f'.part-{part:05d}.tmp.{fmt}'
    if old:_invalidate_part(c,folder,part);c.commit()
    for attempt in range(3):
        try:
            blocks=pcm_blocks(c,folder,part,gap)
            if fmt=='wav':
                with wave.open(str(encoded),'wb') as w:
                    w.setparams((1,2,RATE,0,'NONE','not compressed'))
                    for block in blocks:w.writeframesraw(block)
            else:
                codec={'mp3':['-c:a','libmp3lame'],'m4b':['-c:a','aac','-f','mp4'],'flac':['-c:a','flac'],'ogg':['-c:a','libvorbis'],'opus':['-c:a','libopus','-f','opus']}[fmt]
                encode_pcm(blocks,[*codec,*([] if fmt=='flac' else ['-b:a',f"{cfg['bitrate']}k"]),'-metadata',f"title={cfg['title']} — {part_title(c,part)}",'-metadata',f"artist={cfg['author']}",'-metadata',f"album={cfg.get('album') or cfg['title']}",'-metadata',f"composer={cfg.get('narrator','')}",'-metadata',f"comment={cfg.get('description','')}",'-metadata',f"genre={cfg.get('genre','Audiobook')}",'-metadata',f"date={cfg.get('year','')}",encoded])
            if not export_valid(encoded,expected,reference):raise OSError('Encoded audio failed duration/decode/silence validation')
            os.replace(encoded,dest)
            c.execute('INSERT OR REPLACE INTO exports VALUES(?,?,?)',(part,name,expected));c.commit();playlist(c,folder)
            print('Exported:',dest,flush=True)
            return
        except OSError as exc:
            print(f'Export retry {attempt+1}/3 for part {part}: {exc}',flush=True)
            if attempt==2:raise
        finally:encoded.unlink(missing_ok=True)

def playlist(c,folder):
    out=Path(folder)/'audio';tmp=out/'playlist.tmp';dest=out/'playlist.m3u8'
    with tmp.open('w',encoding='utf-8',newline='\n') as f:
        f.write('#EXTM3U\n')
        for row in c.execute('SELECT * FROM exports ORDER BY part'):
            if not stored_export_path(folder,row['filename']):continue
            f.write(f"#EXTINF:{row['frames']//RATE},{Path(row['filename']).stem}\n{row['filename']}\n")
    os.replace(tmp,dest)

def refresh_playlist(c,folder):
    if not (Path(folder)/'audio').is_dir():return
    if c.execute('SELECT 1 FROM exports LIMIT 1').fetchone():
        playlist(c,folder)
    else:
        (Path(folder)/'audio'/'playlist.m3u8').unlink(missing_ok=True)

def _invalidate_part(c,folder,part):
    row=c.execute('SELECT filename FROM exports WHERE part=?',(part,)).fetchone()
    if row:
        path=stored_export_path(folder,row[0])
        if path:path.unlink(missing_ok=True)
        c.execute('DELETE FROM exports WHERE part=?',(part,))
        refresh_playlist(c,folder)
    (Path(folder)/'audio'/'Audiobook.m4b').unlink(missing_ok=True)

def ensure_quality_proof(c):
    c.execute('CREATE TABLE IF NOT EXISTS quality_proof (id INTEGER PRIMARY KEY, signature TEXT NOT NULL, sha256 TEXT NOT NULL)')
    c.commit()

def quality_signature(cfg,text):
    from narration_quality import QUALITY_REVISION,quality_options,verification_passes
    settings={k:cfg.get(k) for k in ('engine','piper_voice','model','lang','speaker','duration','chunk','target','language_mode','g2p_hint','lexicon','lexicon_sha256','espeak_backup')}
    if cfg.get('engine')=='espeak' or cfg.get('espeak_backup'):
        from espeak_enhance import REVISION,options
        settings['espeak_enhancement']=(REVISION,options(cfg))
    if cfg.get('engine')=='espeak' and '-' in (cfg.get('lang') or ''):
        from wide_languages import same_language
        if same_language(cfg['lang'], cfg.get('target')):
            settings['regional_voice']=cfg['lang']
    settings.update(revision=QUALITY_REVISION,quality=quality_options(cfg),passes=verification_passes(cfg),text=text)
    return hashlib.sha256(json.dumps(settings,sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()

def file_digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(131072),b''):h.update(block)
    return h.hexdigest()

def quality_proven(c,i,path,text,cfg):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='quality_proof'").fetchone():return False
    row=c.execute('SELECT signature,sha256 FROM quality_proof WHERE id=?',(i,)).fetchone()
    if not row or row[0]!=quality_signature(cfg,text):return False
    try:return row[1]==file_digest(path)
    except OSError:return False

def saved_audio_issue(c, row, path, cfg, require_proof):
    from narration_quality import file_issue, quality_options
    issue = file_issue(path, row['text'], quality_options(cfg)[0], check_artifacts=require_proof)
    if not issue and require_proof and not quality_proven(c, row['id'], path, row['text'], cfg):
        return 'Duplicate verification missing or stale'
    return issue

def render(folder,synthesize,stop_after=0,pause_file=None,min_free=0,verify_audio=False,consensus_verified=False):
    """Validate every existing and new WAV, regenerate only failed segments.
    Production worker enables verify_audio. Tests and external PCM generators can opt in.
    """
    from narration_quality import file_issue,quality_options,SpeechQualityError
    folder=Path(folder)
    with contextlib.closing(connect(folder)) as c:
        cfg=config_for(c);limit,attempts=quality_options(cfg)
        total=c.execute('SELECT count(*) FROM chunks').fetchone()[0];done=0;fresh=0
        if verify_audio:
            from production import ensure
            ensure(c)
        if consensus_verified:ensure_quality_proof(c)
        def paused():
            if pause_file and Path(pause_file).exists():print('Paused at segment boundary. Resume to continue.',flush=True);return True
            if stop_after and fresh>=stop_after:print('Session segment limit reached. Resume to continue.',flush=True);return True
            if min_free and shutil.disk_usage(folder).free<min_free:print('Paused: low disk space. Free space and resume.',flush=True);return True
            return False
        def discard(i,part,path):
            path.unlink(missing_ok=True)
            c.execute('UPDATE chunks SET frames=NULL WHERE id=?',(i,))
            if verify_audio:c.execute('DELETE FROM review WHERE id=?',(i,))
            if consensus_verified:c.execute('DELETE FROM quality_proof WHERE id=?',(i,))
            _invalidate_part(c,folder,part);c.commit()
        def repair(row,part):
            nonlocal fresh
            i=row['id'];path=segment_path(folder,i);n=wav_frames(path)
            issue=None
            if not n:issue='Missing or invalid WAV'
            elif row['frames'] is not None and n!=row['frames']:issue='Frame count mismatch'
            elif verify_audio or consensus_verified:
                issue=saved_audio_issue(c,row,path,cfg,consensus_verified)
            if issue:
                if paused():return False
                if path.exists() or row['frames'] is not None:
                    print(f'Auto-repair segment {i}: {issue}',flush=True)
                    discard(i,part,path)
                print(f'Synthesizing segment {i}/{total} (part {part})',flush=True)
                # Phrase-level retry occurs in the engine. Repeat the whole segment
                # if the saved waveform still fails, including quantization damage.
                for attempt in range(min(3,attempts) if verify_audio else 1):
                    if pause_file and Path(pause_file).exists():print('Paused before retry; segment pending.',flush=True);return False
                    try:
                        n=write_segment(path,synthesize(row['text'],i))
                        issue=file_issue(path,row['text'],limit,check_artifacts=consensus_verified) if verify_audio else None
                        if issue:raise SpeechQualityError(issue)
                    except SpeechQualityError as exc:
                        discard(i,part,path)
                        print(f'Segment {i} failed quality attempt {attempt+1}: {exc}',flush=True)
                        last=exc
                        continue
                    except BaseException:
                        discard(i,part,path);raise
                    fresh+=1
                    break
                else:raise SpeechQualityError(f'Segment {i} remains pending after quality retries. Resume to retry; no incomplete audio exported.') from last
                _invalidate_part(c,folder,part)
                c.execute('UPDATE chunks SET frames=? WHERE id=?',(n,i))
                if consensus_verified:c.execute('INSERT OR REPLACE INTO quality_proof VALUES(?,?,?)',(i,quality_signature(cfg,row['text']),file_digest(path)))
                c.commit()
            elif n!=row['frames']:
                _invalidate_part(c,folder,part)
                c.execute('UPDATE chunks SET frames=? WHERE id=?',(n,i));c.commit()
            return True
        for part, in c.execute('SELECT DISTINCT part FROM chunks ORDER BY part').fetchall():
            for row in c.execute('SELECT id,text,frames FROM chunks WHERE part=? ORDER BY id',(part,)).fetchall():
                if pause_file and Path(pause_file).exists():
                    print('Paused at segment boundary. Resume to continue.',flush=True)
                    return False
                if not repair(row,part):return False
                done+=1
                print(f'BOOK_PROGRESS {done}/{total}',flush=True)
            if verify_audio:
                print(f'Final silence scan for part {part}',flush=True)
                for row in c.execute('SELECT id,text,frames FROM chunks WHERE part=? ORDER BY id',(part,)).fetchall():
                    if pause_file and Path(pause_file).exists():
                        print('Paused before export. Resume to continue.',flush=True)
                        return False
                    if not repair(row,part):return False
            if min_free:
                needed=expected_part(c,part,cfg)*2+min_free
                if shutil.disk_usage(folder).free<needed:
                    print('Paused: not enough space to export this part. Resume after freeing disk space.',flush=True);return False
            export_part(c,folder,part,cfg)
        print('Audiobook complete:',folder/'audio',flush=True)
        return True

def merge_book(folder):
    """Encode original ordered PCM once, avoiding per-part codec padding and missing audio."""
    from production import part_title
    folder=Path(folder);out=folder/'audio';out.mkdir(exist_ok=True)
    with contextlib.closing(connect(folder)) as c:
        cfg=config_for(c);rows=c.execute('SELECT DISTINCT part FROM chunks ORDER BY part').fetchall()
        if not rows:raise ValueError('No audiobook parts')
        parts=[r[0] for r in rows];lengths=[expected_part(c,part,cfg) for part in parts]
        gap=b'\0\0'*int(float(cfg['gap'])*RATE);meta=out/'.chapters.ffmeta';tmp=out/'.audiobook.tmp.m4b'
        def esc(s):return str(s).replace('\\','\\\\').replace('\n',' ').replace('=','\\=').replace(';','\\;').replace('#','\\#')
        try:
            with meta.open('w',encoding='utf-8') as f:
                f.write(f";FFMETADATA1\ntitle={esc(cfg['title'])}\nartist={esc(cfg['author'])}\n")
                cursor=0
                for part,frames in zip(parts,lengths):
                    end=cursor+frames;f.write(f"[CHAPTER]\nTIMEBASE=1/{RATE}\nSTART={cursor}\nEND={end}\ntitle={esc(part_title(c,part))}\n");cursor=end
            def blocks():
                for part in parts:yield from pcm_blocks(c,folder,part,gap)
            for attempt in range(3):
                try:
                    encode_pcm(blocks(),['-f','ffmetadata','-i',meta,'-map','0:a','-map_metadata','1','-map_chapters','1','-c:a','aac','-b:a',f"{cfg['bitrate']}k",'-f','mp4',tmp])
                    if not export_valid(tmp,sum(lengths),blocks):raise OSError('Merged audio failed duration/decode/silence validation')
                    dest=out/'Audiobook.m4b';os.replace(tmp,dest);print('Merged:',dest,flush=True)
                    break
                except OSError as exc:
                    print(f'Merged export retry {attempt+1}/3: {exc}',flush=True)
                    tmp.unlink(missing_ok=True)
                    if attempt==2:raise
        finally:meta.unlink(missing_ok=True);tmp.unlink(missing_ok=True)
