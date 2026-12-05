# SPDX-License-Identifier: GPL-3.0-only
"""Production tools for 7KL Audiobook TTS; works without the speech model."""
import contextlib, csv, json, os, re, sqlite3, zipfile, hashlib, shutil, datetime, unicodedata
from pathlib import Path
import audiobook as a

FORMATS = ('mp3','wav','m4b','flac','ogg','opus')

def rows(folder, query='', state='All', offset=0, limit=100):
    filters=['instr(lower(text), lower(?)) > 0' if query else '1']; args=[query] if query else []
    if state=='Pending': filters.append('frames IS NULL')
    if state=='Rendered': filters.append('frames IS NOT NULL')
    where=' AND '.join(filters)
    with contextlib.closing(a.connect(folder)) as c:
        total=c.execute('SELECT count(*) FROM chunks WHERE '+where,args).fetchone()[0]
        result=[dict(r) for r in c.execute('SELECT * FROM chunks WHERE '+where+' ORDER BY id LIMIT ? OFFSET ?',(*args,limit,offset))]
        return total,result

def ensure(c):
    c.execute('CREATE TABLE IF NOT EXISTS review (id INTEGER PRIMARY KEY, state TEXT NOT NULL, note TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS part_titles (part INTEGER PRIMARY KEY, title TEXT NOT NULL)')
    c.commit()

def review(folder,i,state=None,note=''):
    with a.project_lock(folder), contextlib.closing(a.connect(folder)) as c:
        ensure(c)
        if not c.execute('SELECT 1 FROM chunks WHERE id=?',(i,)).fetchone(): raise ValueError('Unknown segment')
        if state is not None:
            if state not in ('Unreviewed','Approved','Needs correction'):raise ValueError('Invalid review state')
            c.execute('INSERT OR REPLACE INTO review VALUES(?,?,?)',(i,state,note));c.commit()
        row=c.execute('SELECT state,note FROM review WHERE id=?',(i,)).fetchone()
        return tuple(row) if row else ('Unreviewed','')

def invalidate(c,folder,ids):
    # Remove old audio before committing a text change: interrupted edits can only force regeneration, never reuse stale narration.
    out=Path(folder)/'audio';parts=set()
    for i in ids:
        r=c.execute('SELECT part FROM chunks WHERE id=?',(i,)).fetchone()
        if not r:raise ValueError('Unknown segment')
        parts.add(r[0]);a.segment_path(folder,i).unlink(missing_ok=True)
        c.execute('UPDATE chunks SET frames=NULL WHERE id=?',(i,));c.execute('DELETE FROM review WHERE id=?',(i,))
    invalidate_exports(c,folder,parts)

def invalidate_exports(c,folder,parts=None):
    out=Path(folder)/'audio'
    records=c.execute('SELECT * FROM exports').fetchall()
    for r in records:
        if parts is None or r['part'] in parts:
            (out/r['filename']).unlink(missing_ok=True);c.execute('DELETE FROM exports WHERE part=?',(r['part'],))
    for name in ('Audiobook.m4b','playlist.m3u8'):(out/name).unlink(missing_ok=True)

def edit(folder,i,text):
    text=text.strip()
    if not text or len(text)>1000:raise ValueError('Enter 1–1000 characters. Use search/replace or re-import for larger changes.')
    with a.project_lock(folder), contextlib.closing(a.connect(folder)) as c:
        ensure(c);r=c.execute('SELECT text FROM chunks WHERE id=?',(i,)).fetchone()
        if not r:raise ValueError('Unknown segment')
        if r[0]==text:return False
        invalidate(c,folder,[i]);c.execute('UPDATE chunks SET text=? WHERE id=?',(text,i));c.commit();return True

def reset(folder,i):
    with a.project_lock(folder), contextlib.closing(a.connect(folder)) as c:
        ensure(c);invalidate(c,folder,[i]);c.commit()

def replace(folder,old,new,regex=False,dry=False):
    if not old:raise ValueError('Enter text to find')
    pat=re.compile(old if regex else re.escape(old));changes=[]
    with a.project_lock(folder), contextlib.closing(a.connect(folder)) as c:
        ensure(c)
        for r in c.execute('SELECT id,text FROM chunks ORDER BY id'):
            text,n=pat.subn(new if regex else lambda _:new,r['text']);text=text.strip()
            if n and text!=r['text']:
                if not text or len(text)>1000:raise ValueError(f'Replacement would make segment {r["id"]} empty or too long')
                changes.append((text,r['id'],n))
        if not dry and changes:
            invalidate(c,folder,[i for _,i,_ in changes]);c.executemany('UPDATE chunks SET text=? WHERE id=?',[(t,i) for t,i,_ in changes]);c.commit()
    return len(changes),sum(n for _,_,n in changes)

def update_export(folder,settings):
    allowed={'title','author','album','narrator','description','genre','year','format','bitrate','gap'}
    if set(settings)-allowed:raise ValueError('Unknown export option')
    if settings.get('format','mp3') not in FORMATS:raise ValueError('Invalid audio format')
    if not 32<=int(settings.get('bitrate',64))<=320 or not 0<=float(settings.get('gap',0))<=10:raise ValueError('Invalid export settings')
    with a.project_lock(folder),contextlib.closing(a.connect(folder)) as c:
        cfg=a.config_for(c);cfg.update(settings);invalidate_exports(c,folder);c.execute("UPDATE meta SET value=? WHERE key='config'",(json.dumps(cfg,ensure_ascii=False),));c.commit()

def rename_part(folder,part,title):
    with a.project_lock(folder),contextlib.closing(a.connect(folder)) as c:
        ensure(c)
        if not c.execute('SELECT 1 FROM chunks WHERE part=?',(part,)).fetchone():raise ValueError('Unknown part')
        c.execute('INSERT OR REPLACE INTO part_titles VALUES(?,?)',(part,title.strip() or f'Part {part}'));invalidate_exports(c,folder,{part});c.commit()

def part_title(c,part):
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='part_titles'").fetchone():
        r=c.execute('SELECT title FROM part_titles WHERE part=?',(part,)).fetchone()
        if r:return r[0]
    return f'Part {part}'

def inspect(folder,output):
    """Read-only audit, including missing files, malformed WAVs and likely text extraction problems."""
    issues=0
    if Path(output).resolve().is_relative_to(Path(folder).resolve()):raise ValueError('Save audit outside the project folder')
    with contextlib.closing(a.connect(folder)) as c,Path(output).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['id','part','section','issue','text'])
        for r in c.execute('SELECT * FROM chunks ORDER BY id'):
            p=a.segment_path(folder,r['id']);flags=[];text=r['text']
            if r['frames'] is not None and a.wav_frames(p)!=r['frames']:flags.append('Missing or invalid segment WAV')
            if r['frames'] is None and p.exists():flags.append('Unrecorded WAV; resume reconciles')
            if r['frames'] is not None and a.wav_frames(p)==r['frames']:
                issue=audio_issue(p,text)
                if issue:flags.append(issue)
            if '\ufffd' in text:flags.append('Replacement character')
            if re.search(r'https?://|www\.',text):flags.append('URL in narration')
            if any(unicodedata.category(x)=='Cc' and x not in '\t\n\r' for x in text):flags.append('Control character')
            if len(text)>800:flags.append('Long segment')
            if not any(x.isalnum() for x in text):flags.append('No letters/digits')
            for flag in flags:w.writerow([r['id'],r['part'],r['section'],flag,text]);issues+=1
        for r in c.execute('SELECT * FROM exports'):
            if not a.export_valid(Path(folder)/'audio'/r['filename'],r['frames']):w.writerow(['',r['part'],'','Missing, corrupt or truncated export','']);issues+=1
    print(f'Audit: {issues} findings -> {output}',flush=True)
    return issues

def reexport(folder):
    with contextlib.closing(a.connect(folder)) as c:
        cfg=a.config_for(c)
        for r in c.execute('SELECT part FROM chunks GROUP BY part HAVING count(*)=count(frames) ORDER BY part').fetchall():
            for s in c.execute('SELECT id,frames FROM chunks WHERE part=?',(r[0],)):
                if a.wav_frames(a.segment_path(folder,s[0]))!=s[1]:raise ValueError('Missing or corrupt audio; resume synthesis first')
            a.export_part(c,folder,r[0],cfg)

def timestamp(frames, sep=','):
    ms=round(frames*1000/a.RATE);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f'{h:02}:{m:02}:{s:02}{sep}{ms:03}'

def transcript(folder,output,fmt):
    if fmt not in ('txt','csv','srt','vtt'):raise ValueError('Unknown transcript format')
    if Path(output).resolve().is_relative_to(Path(folder).resolve()):raise ValueError('Save transcript outside the project folder')
    with contextlib.closing(a.connect(folder)) as c, Path(output).open('w',encoding='utf-8-sig' if fmt=='csv' else 'utf-8',newline='') as f:
        cfg=a.config_for(c);gap=int(float(cfg['gap'])*a.RATE);cursor=0;last=None
        if fmt in ('srt','vtt') and c.execute('SELECT count(*) FROM chunks WHERE frames IS NULL').fetchone()[0]:raise ValueError('Finish rendering before exporting timed subtitles')
        if fmt=='csv': w=csv.writer(f);w.writerow(['id','part','section','text','frames'])
        if fmt=='vtt':f.write('WEBVTT\n\n')
        for r in c.execute('SELECT * FROM chunks ORDER BY id'):
            if fmt=='csv':w.writerow([r[x] for x in ('id','part','section','text','frames')]);continue
            if fmt=='txt':
                if last!=r['part']:f.write('\n'+part_title(c,r['part'])+'\n\n')
                f.write(r['text']+'\n');last=r['part'];continue
            if last==r['part']:cursor+=gap
            end=cursor+r['frames'];sep=',' if fmt=='srt' else '.'
            f.write(f'{r["id"]}\n{timestamp(cursor,sep)} --> {timestamp(end,sep)}\n{r["text"].replace(chr(10)," ")}\n\n');cursor=end;last=r['part']

def backup(folder,output,include_audio=True):
    folder=Path(folder).resolve();output=Path(output).resolve()
    if output.is_relative_to(folder):raise ValueError('Save backup outside project folder')
    tmp=output.with_name(output.name+'.partial')
    try:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_STORED,allowZip64=True) as z:
            z.write(folder/'book.sqlite3','book.sqlite3')
            if include_audio:
                for sub in ('segments','audio'):
                    for p in sorted((folder/sub).glob('*')):
                        if p.is_file() and not p.name.startswith('.') and not p.is_symlink():z.write(p,p.relative_to(folder))
            z.writestr('BACKUP.txt','Restore by extracting into a new project folder. Custom models and voice references are not included.\n')
        os.replace(tmp,output)
    finally:tmp.unlink(missing_ok=True)

def summary(folder):
    s=a.status(folder)
    if not s:raise ValueError('Select an imported project')
    with contextlib.closing(a.connect(folder)) as c:
        count,chars=c.execute('SELECT count(*),sum(length(text)) FROM chunks').fetchone()
        reviewed=0
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='review'").fetchone():reviewed=c.execute("SELECT count(*) FROM review WHERE state='Approved'").fetchone()[0]
    size=sum(p.stat().st_size for p in Path(folder).rglob('*') if p.is_file())
    return dict(segments=count,characters=chars,reviewed=reviewed,disk_bytes=size,free_bytes=shutil.disk_usage(folder).free,**s)

def change_voice(folder,settings):
    """Explicit migration; never mix previous neural audio with new voice."""
    allowed={'engine','piper_voice','model','lang','speaker','duration','chunk','gap','target','language_mode','g2p_hint','lexicon','lexicon_sha256','espeak_backup'}
    if settings.get('engine') not in ('piper','espeak'):raise ValueError('Invalid engine')
    with a.project_lock(folder),contextlib.closing(a.connect(folder)) as c:
        ensure(c);cfg=a.config_for(c)
        cfg.update({k:v for k,v in settings.items() if k in allowed})
        for row in c.execute('SELECT id FROM chunks'):
            a.segment_path(folder,row[0]).unlink(missing_ok=True)
        c.execute('UPDATE chunks SET frames=NULL');c.execute('DELETE FROM review')
        invalidate_exports(c,folder)
        c.execute("UPDATE meta SET value=? WHERE key='config'",(json.dumps(cfg,ensure_ascii=False),));c.commit()

def audio_issue(path,text):
    import wave,numpy as np
    from narration_quality import has_speech,sound_stats,checked_speech,SpeechQualityError
    if not has_speech(text):return None
    try:
        with wave.open(str(path),'rb') as f:
            # Bound memory for corrupt or abnormally huge segments.
            if f.getnframes()>a.RATE*180:return 'Segment longer than three minutes; inspect or regenerate'
            samples=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(np.float32)/32768
        checked_speech(samples,text,trim=False)
        stats=sound_stats(samples)
        if max(stats['leading'],stats['trailing'])>1.25:return 'Excessive leading/trailing silence'
    except (OSError,ValueError,wave.Error,EOFError) as exc:return 'Suspicious audio: '+str(exc)
    return None

def repair_audio(folder):
    """Caller holds project lock. Mark suspect WAVs pending and invalidate corrupt exports."""
    flagged=0
    with contextlib.closing(a.connect(folder)) as c:
        ensure(c)
        for row in c.execute('SELECT id,part,text,frames FROM chunks ORDER BY id'):
            if row['frames'] is None:continue
            path=a.segment_path(folder,row['id'])
            issue='Missing/truncated WAV' if a.wav_frames(path)!=row['frames'] else audio_issue(path,row['text'])
            if issue:
                print('Marked for regeneration:',row['id'],issue,flush=True)
                invalidate(c,folder,[row['id']]);flagged+=1
        for row in c.execute('SELECT * FROM exports').fetchall():
            if not a.export_valid(Path(folder)/'audio'/row['filename'],row['frames']):
                invalidate_exports(c,folder,{row['part']})
        c.commit()
    print(f'Repair complete: {flagged} suspect segment(s) marked pending. Resume to regenerate.',flush=True)
    return flagged

def verify_source(folder,source=None):
    from narration_quality import canonical
    with contextlib.closing(a.connect(folder)) as c:
        cfg=a.config_for(c);source=Path(source or cfg['source'])
        if not source.is_file():raise ValueError('Original source unavailable; select the original file')
        left=hashlib.sha256();right=hashlib.sha256();nl=nr=empty=0
        for _,text in a.sections(source,cfg['encoding']):
            t=canonical(text);nl+=len(t);left.update(t.encode('utf-8'))
            if not t:empty+=1
        for row in c.execute('SELECT text FROM chunks ORDER BY id'):
            t=canonical(row[0]);nr+=len(t);right.update(t.encode('utf-8'))
        same=nl==nr and left.digest()==right.digest()
        print(f'Source: {nl} non-whitespace characters; script: {nr}; empty extracted sections: {empty}.',flush=True)
        print('Source and script match exactly (ignoring whitespace).' if same else 'Source and script differ (possibly intentional edits). Review the script before exporting.',flush=True)
        return same
