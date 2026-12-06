# SPDX-License-Identifier: GPL-3.0-only
"""CPU-only Piper/eSpeak audiobook worker. No PyTorch or GPU runtime."""
import os, sys, json, re, shutil, subprocess, tempfile, wave, contextlib, traceback, urllib.request
from pathlib import Path
from functools import lru_cache
from urllib.parse import quote
import wide_languages as wide
import narration_quality as nq
import espeak_enhance as ee
ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get('TOUCAN_DATA',str(Path.home()/'ToucanDesktopData'))).resolve()
DEFAULT_VOICE='en_US-ljspeech-medium'
VOICE_RE=re.compile(r'^[a-z]{2,3}_[A-Z]{2}-\w+-(?:x_low|low|medium|high)$')
REPO='https://huggingface.co/rhasspy/piper-voices/resolve/'
BOOK_PAUSED = 3
# Old project language code mappings, used only during explicit migration.
ISO={'eng':'en','ben':'bn','hin':'hi','tam':'ta','tel':'te','mal':'ml','kan':'kn','mar':'mr','guj':'gu','pan':'pa','urd':'ur','spa':'es','fra':'fr','deu':'de','ita':'it','por':'pt','rus':'ru','jpn':'ja','kor':'ko','zho':'cmn','cmn':'cmn','ara':'ar','nld':'nl','pol':'pl','ukr':'uk','vie':'vi','tha':'th'}
def chunks(text,size):
    from audiobook import split_text
    yield from split_text(text,size)
def espeak_exe():
    for d in (ROOT/'espeak',):
        if d.is_dir():
            for p in d.rglob('espeak-ng.exe'):
                return str(p)
    for name in ('espeak-ng','espeak'):
        found=shutil.which(name)
        if found:return found
    raise RuntimeError('eSpeak NG not found. Reinstall the Windows edition or install espeak-ng through your Linux package manager.')
def espeak_env(exe):
    env=os.environ.copy();parent=Path(exe).parent
    env['PATH']=str(parent)+os.pathsep+env.get('PATH','')
    for d in (parent,parent.parent,Path('/app/share')):
        if (d/'espeak-ng-data').is_dir():env['ESPEAK_DATA_PATH']=str(d);break
    return env
def espeak_codes():
    exe=espeak_exe()
    res=subprocess.run([exe,'--voices'],env=espeak_env(exe),capture_output=True,timeout=20,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    result={}
    for line in res.stdout.decode('utf-8','replace').splitlines()[1:]:
        fields=line.split()
        if len(fields)>=4 and fields[0].isdigit():result.setdefault(fields[1],fields[3].replace('_',' '))
    return result
def optional_espeak_codes():
    try:
        return espeak_codes()
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return {}

def languages(codes=None):
    if codes is None:
        codes = optional_espeak_codes()
    return sorted((f'{v} ({k})' for k,v in codes.items()), key=str.casefold)

@lru_cache(maxsize=4)
def espeak_supports_pitch_range(exe):
    try:
        help_text=subprocess.run([exe,'--help'],env=espeak_env(exe),stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT,timeout=10,check=True,
                                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout
    except (OSError,subprocess.SubprocessError):
        return False
    return bool(re.search(rb'^\s*-P\s',help_text,re.MULTILINE))
def safe_audio(samples,rate):
    import numpy as np
    a=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not a.size or not np.isfinite(a).all():raise ValueError('Invalid or empty speech waveform')
    peak=float(np.max(np.abs(a)))
    if peak<1e-6:raise ValueError('Speech engine returned silence')
    if peak>.97:a=a*(.97/peak)
    a=nq.clean_signal(a)
    if rate!=24000:
        # Resample short segments, retaining the project's original 24 kHz format.
        a=np.interp(np.arange(round(len(a)*24000/rate))*rate/24000,np.arange(len(a)),a).astype(np.float32)
    return a
def voice_path(name):
    if not VOICE_RE.fullmatch(name):raise ValueError('Invalid Piper voice ID; use language-region name and quality from the voice catalog')
    for folder in (ROOT/'voices',DATA/'voices'):
        path=folder/(name+'.onnx')
        if (folder/('.'+name+'.installing')).is_dir():
            with voice_install_lock(path):
                pass  # Finishes publishing a download interrupted between file replacements.
        if path.is_file() and path.with_suffix('.onnx.json').is_file():return path
    raise FileNotFoundError('Piper voice not installed: '+name+'. Open Models & tools to download it.')

VOICE_FILES=('.MODEL_CARD','.onnx.json','.onnx')

def finish_voice_install(path):
    """Roll a fully downloaded bundle forward, including after worker termination."""
    journal=path.parent/('.'+path.stem+'.installing')
    if journal.is_dir():
        for suffix in VOICE_FILES:
            pending=journal/(path.stem+suffix)
            if pending.exists():
                pending.replace(path.parent/pending.name)
        journal.rmdir()

@contextlib.contextmanager
def voice_install_lock(path):
    from audiobook import project_lock
    with project_lock(path.parent,filename='.'+path.stem+'.lock',
                      busy_message='This voice is being loaded or updated. Retry in a moment.'):
        finish_voice_install(path)
        yield
def get_url(url,path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.partial')
    try:
        with urllib.request.urlopen(url,timeout=90) as src,tmp.open('wb') as dst:
            size=int(src.headers.get('Content-Length','0'));done=0
            while True:
                block=src.read(1024*1024)
                if not block:break
                if shutil.disk_usage(path.parent).free<128*1024**2:raise OSError('Less than 128 MB free; download paused')
                dst.write(block);done+=len(block)
                if done%(8*1024**2)==0:print(f'Downloaded {done/1024**2:.0f} MiB',flush=True)
            if not done or (size and done!=size):raise OSError('Incomplete download')
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)
def download_voice(name,destination=None,revision='v1.0.0'):
    if not VOICE_RE.fullmatch(name):raise ValueError('Invalid voice ID')
    lang,person,quality=name.split('-')
    family=lang.split('_')[0];base=REPO+quote(revision,safe='')+'/'+family+'/'+lang+'/'+quote(person,safe='')+'/'+quality+'/'
    dest=Path(destination or DATA/'voices');dest.mkdir(parents=True,exist_ok=True)
    # Model card must be retained and displayed; individual voices have different terms.
    with tempfile.TemporaryDirectory(dir=dest, prefix='.voice-') as staging:
        stage=Path(staging)/'bundle'
        stage.mkdir()
        card=stage/(name+'.MODEL_CARD')
        get_url(base+'MODEL_CARD',card)
        print(card.read_text(encoding='utf-8',errors='replace'),flush=True)
        for suffix in ('.onnx.json','.onnx'):
            get_url(base+quote(name,safe='')+suffix,stage/(name+suffix))
        with (stage/(name+'.onnx.json')).open(encoding='utf-8') as f:
            config=json.load(f)
        if not config.get('phoneme_id_map') or not config.get('audio',{}).get('sample_rate'):
            raise ValueError('Downloaded Piper voice configuration is incomplete')
        path=dest/(name+'.onnx')
        with voice_install_lock(path):
            stage.rename(dest/('.'+name+'.installing'))
            finish_voice_install(path)
    print('Voice ready:',name,flush=True)
def espeak_audio(text,cfg):
    import numpy as np
    exe=espeak_exe()
    voice=ISO.get(cfg.get('lang','en'),cfg.get('lang','en'))
    speed=int(max(80,min(350,175/max(.5,float(cfg.get('duration',1))))))
    voice,prosody=ee.prosody(text,voice,cfg,supports_range=espeak_supports_pitch_range(exe))
    with tempfile.TemporaryDirectory(prefix='7kl-speech-') as t:
        source=Path(t)/'text.txt';out=Path(t)/'speech.wav'
        source.write_text(text,encoding='utf-8')
        res=subprocess.run([exe,'-b','1','-v',voice,'-s',str(speed),*prosody,'-f',str(source),'-w',str(out)],env=espeak_env(exe),capture_output=True,timeout=120,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if res.returncode or not out.is_file():raise RuntimeError(res.stderr.decode('utf-8','replace') or 'eSpeak could not synthesize this voice')
        with wave.open(str(out),'rb') as w:
            if w.getnchannels()!=1 or w.getsampwidth()!=2:raise ValueError('Unexpected eSpeak waveform format')
            rate=w.getframerate();data=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(np.float32)/32768
        # Validate before and after enhancement so processing cannot mask an engine failure.
        nq.artifact_check(data,rate)
        data=ee.enhance(data,rate,cfg)
        return safe_audio(data,rate)
def np_espeak_checked(text,cfg):
    import numpy as np
    pieces=list(nq.split_sentences(text))
    if not pieces:raise ValueError('Empty narration text')
    gap,attempts=nq.quality_options(cfg)
    result=nq.join_checked([nq.render_checked(piece,lambda s:espeak_audio(nq.spoken_text(s),cfg),attempts=attempts,max_gap=gap,passes=nq.verification_passes(cfg),whole_sentence=True) for piece in pieces])
    return nq.checked_speech(result,text,max_gap=gap,strict_edges=True)

THREAD_ENV=('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS')
def available_threads():
    """Respect Linux affinity and the OS logical CPU count elsewhere."""
    affinity=getattr(os,'sched_getaffinity',None)
    if affinity:
        try:return max(1,len(affinity(0)))
        except OSError:pass
    return max(1,os.cpu_count() or 1)
def default_threads():
    return min(2,available_threads())
def resolve_threads(requested=None):
    try:n=int(requested) if requested is not None else default_threads()
    except (TypeError,ValueError,OverflowError):raise ValueError('CPU thread count must be an integer')
    return max(1,min(available_threads(),n))
def configure_threads(requested=None):
    n=resolve_threads(requested)
    for key in THREAD_ENV:os.environ[key]=str(n)
    return n

def make_synth(cfg,threads=None):
    n=configure_threads(threads)
    silence_limit,quality_retries=nq.quality_options(cfg)
    passes=nq.verification_passes(cfg)
    print(f'Independent speech takes: {passes}; comparison enabled',flush=True)
    print(f'Continuous silence repair: {silence_limit:.2f}s limit, {quality_retries} retry budget per phrase',flush=True)
    if cfg.get('engine')=='espeak':
        print('eSpeak renders one phrase at a time; CPU thread budget applies mainly to Piper and NumPy.',flush=True)
        mode,code=wide.route(cfg,'',espeak_codes())
        print('eSpeak route:',mode,code,'; enhancement:',ee.options(cfg),flush=True)
        return lambda text: np_espeak_checked(text,dict(cfg,lang=code))
    if cfg.get('engine')!='piper':raise ValueError('Old neural project. Use Change voice / regenerate project before resuming.')
    from piper.voice import PiperVoice
    from piper.config import PiperConfig,SynthesisConfig
    import onnxruntime as ort
    import numpy as np
    path=Path(cfg['model']) if cfg.get('model') else voice_path(cfg.get('piper_voice',DEFAULT_VOICE))
    # A publisher can replace the model after ONNX has opened it. Its configuration
    # and weights must come from the same transfer. Bundled read-only voices need no lock.
    managed=path.parent==DATA/'voices' or (path.parent/('.'+path.stem+'.lock')).exists()
    with voice_install_lock(path) if managed else contextlib.nullcontext():
        with path.with_suffix('.onnx.json').open(encoding='utf-8') as stream:raw=json.load(stream)
        config=PiperConfig.from_dict(raw)
        mode,code=wide.route(cfg,wide.voice_language(path.stem,raw),optional_espeak_codes() if cfg.get('target') and cfg.get('language_mode')=='hybrid' else {})
        speaker=int(cfg.get('speaker',0))
        if not 0 <= speaker < max(1,config.num_speakers):
            raise ValueError(f'Speaker {speaker} is unavailable for {path.stem} (choose 0–{max(0,config.num_speakers-1)})')
        print('Pronunciation route:',mode,code or cfg.get('target',''),flush=True)
        opts=ort.SessionOptions();opts.intra_op_num_threads=n;opts.inter_op_num_threads=1
        opts.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
        opts.enable_cpu_mem_arena=False;opts.enable_mem_pattern=False
        session=ort.InferenceSession(str(path),sess_options=opts,providers=['CPUExecutionProvider'])
    voice=PiperVoice(session=session,config=config,use_tashkeel=False)
    print(f'Piper CPU only: {path.name}; {n} thread(s); {config.sample_rate} Hz',flush=True)
    syn=SynthesisConfig(length_scale=float(cfg.get('duration',1)),speaker_id=speaker,volume=.85)
    phonemizer=None
    if mode in ('hybrid','hybrid-surrogate'):
        from piper.phonemize_espeak import EspeakPhonemizer
        phonemizer=EspeakPhonemizer(voice.espeak_data_dir)
        print('Experimental cross-language Piper rendering:',code,flush=True)
    lex=None
    if cfg.get('lexicon'):
        if cfg.get('lexicon_sha256'):
            import hashlib
            if hashlib.sha256(Path(cfg['lexicon']).read_bytes()).hexdigest()!=cfg['lexicon_sha256']:raise ValueError('Pronunciation file changed; use Change voice / regenerate project.')
        lex=wide.Lexicon(cfg['lexicon'])
    g2p=None;tag=None;broad_seen=set()
    if mode in ('transphone','transphone-wide'):
        if not wide.model_ready(DATA):raise FileNotFoundError('Download Extended pronunciation model in Models & tools first.')
        g2p=wide.G2P(wide.model_folder(DATA))
        try:tag=g2p.select_tag(cfg['target'],cfg.get('g2p_hint',''))
        except ValueError:
            if mode!='transphone-wide' or cfg.get('g2p_hint'):raise
            print('No related trained tag; explicitly enabled broad script/region approximation.',flush=True)
        print('Experimental Transphone G2P:',cfg['target'],'via trained tag',tag or 'script/region surrogate','; Piper voice',path.name,flush=True)
    backup=None
    if cfg.get('espeak_backup') and mode=='native':
        target=cfg.get('target') or wide.voice_language(path.stem,raw)
        direct=wide.native_espeak(target,optional_espeak_codes())
        if direct:
            print('eSpeak backup enhancement:',ee.options(cfg),flush=True)
            backup=lambda text:espeak_audio(nq.spoken_text(text),dict(cfg,lang=direct))
        else:print('No matching eSpeak backup for this target language.',flush=True)
    if mode=='native':print('Native Piper: independent short word-group coverage verification enabled',flush=True)
    def render_phrase(piece):
        if mode=='native':
            # Piper's default converter silently skips unknown phonemes. Validate them first.
            # Match the working Openmukti native Piper path: pass the text to
            # Piper's own WAV synthesis rather than manually assembling IDs.
            native_text=nq.spoken_text(piece)
            sentences=voice.phonemize(native_text)
            if not sentences or not any(nq.has_speech(''.join(phones)) for phones in sentences):
                raise nq.SpeechQualityError('Phonemizer returned no spoken sentences')
            # Retain the existing explicit phoneme bridge for unusual voice
            # inventories; never silently discard an unsupported base sound.
            unknown=[c for phones in sentences for c in phones if c not in config.phoneme_id_map and not c.isspace()]
            if not unknown:
                import io
                buffer=io.BytesIO()
                with wave.open(buffer,'wb') as output:
                    voice.synthesize_wav(native_text,output,syn_config=syn)
                buffer.seek(0)
                with wave.open(buffer,'rb') as output:
                    if output.getnchannels()!=1 or output.getsampwidth()!=2:
                        raise nq.SpeechQualityError('Unexpected native Piper WAV format')
                    rate=output.getframerate()
                    samples=np.frombuffer(output.readframes(output.getnframes()),dtype='<i2').astype(np.float32)/32768
                nq.artifact_check(samples,rate)
                return nq.checked_speech(safe_audio(samples,rate),piece,max_gap=silence_limit,strict_edges=True)
        elif phonemizer:
            sentences=phonemizer.phonemize(code,nq.spoken_text(piece))
        elif g2p:
            active=tag
            if not active:
                active,reason=wide.broad_tag(cfg['target'],g2p.tags,piece)
                if active not in broad_seen:
                    print('WARNING: unrelated pronunciation surrogate',active,'('+reason+'); results may be unintelligible.',flush=True);broad_seen.add(active)
            sentences=[list(g2p.phonemize(piece,active,lex))]
        elif lex:sentences=[list(lex.phonemize(piece))]
        else:sentences=[list(piece)]
        audio_parts=[]
        for phones in sentences:
            ipa=''.join(phones)
            if not nq.has_speech(ipa):continue
            if mode=='native':
                unknown=[c for c in phones if c not in config.phoneme_id_map and not c.isspace()]
                # Explicitly report punctuation/diacritic losses; don't drop base sounds.
                if unknown:
                    print('Voice phoneme inventory mismatch:',repr(''.join(sorted(set(unknown)))),flush=True)
                    phones=wide.compatible_phones(ipa,config.phoneme_id_map)
            else:phones=wide.compatible_phones(ipa,config.phoneme_id_map)
            if not phones:raise nq.SpeechQualityError('No renderable phonemes')
            ids=voice.phonemes_to_ids(phones)
            audio=voice.phoneme_ids_to_audio(ids,syn)
            nq.artifact_check(audio,config.sample_rate)
            peak=float(np.max(np.abs(audio))) if audio.size else 0
            if peak>1e-6:audio=audio/peak*.85
            # Check every returned spoken sentence, not only the combined segment.
            audio_parts.append(nq.checked_speech(safe_audio(audio,config.sample_rate),ipa,max_gap=silence_limit,strict_edges=True))
        if not audio_parts:raise nq.SpeechQualityError('Piper returned no spoken audio')
        return nq.join_checked(audio_parts)
    def synth(text):
        phrases=[text.strip()] if mode=='custom' else list(nq.split_sentences(text))
        if not phrases:raise ValueError('Empty narration text')
        if nq.canonical(''.join(phrases))!=nq.canonical(text):raise RuntimeError('Text coverage mismatch; segment not saved')
        audio=[]
        for piece in phrases:
            if not nq.has_speech(piece):continue
            audio.append(nq.render_checked(piece,render_phrase,backup,attempts=quality_retries,max_gap=silence_limit,passes=passes,word_coverage=mode=='native',whole_sentence=True))
        if not audio and not nq.has_speech(text):return np.zeros(2400,dtype=np.float32)
        return nq.checked_speech(nq.join_checked(audio),text,max_gap=silence_limit,strict_edges=True)
    return synth
def run(j):
    DATA.mkdir(parents=True,exist_ok=True)
    kind=j['kind']
    n=configure_threads(j.get('threads'))
    j['threads']=n
    if kind in ('synth','book_create','book_resume','diagnostics'):
        print(f'CPU thread budget: {n}/{available_threads()} logical processors',flush=True)
    if kind.startswith('book_'):
        from audiobook import project_lock,create_project,connect,config_for,render,merge_book
        folder=Path(j['folder']).resolve()
        if kind=='book_change_voice':
            import production
            def preview(cfg, text):
                synth=make_synth(cfg,n)
                if text:synth(text)
            production.change_voice(folder,j['config'],validate=preview)
            return
        with project_lock(folder):
            if kind=='book_create':create_project(folder,j['source'],j['config'])
            if kind=='book_merge':merge_book(folder);return
            if kind in ('book_reexport','book_audit','book_transcript','book_backup','book_repair','book_verify_source'):
                import production as p
                if kind=='book_repair':p.repair_audio(folder)
                elif kind=='book_verify_source':p.verify_source(folder,j.get('source'))
                elif kind=='book_reexport':p.reexport(folder)
                elif kind=='book_audit':p.inspect(folder,j['output'])
                elif kind=='book_transcript':p.transcript(folder,j['output'],j['fmt'])
                else:p.backup(folder,j['output'],j['include_audio'])
                return
            if j.get('import_only'):return
            if kind not in ('book_create','book_resume'):raise ValueError('Unknown job')
            with contextlib.closing(connect(folder)) as c:
                cfg=config_for(c)
                # Quality preferences may be changed on resume without changing the saved voice.
                for key in ('silence_limit','quality_retries','verification_passes'):
                    if key in j:cfg[key]=j[key]
                nq.quality_options(cfg)
                cfg['verification_passes']=nq.verification_passes(cfg)
                c.execute("UPDATE meta SET value=? WHERE key='config'",(json.dumps(cfg,ensure_ascii=False),));c.commit()
            synth=make_synth(cfg,j.get('threads',2))
            complete=render(folder,lambda t,i:synth(t),int(j.get('session_limit',0)),j.get('pause_file'),min_free=128*1024**2,verify_audio=True,consensus_verified=True)
            if not complete:return BOOK_PAUSED
        return
    if kind=='extended_model':
        if j.get('offline'):raise ValueError('Disable offline mode to download the extended pronunciation model')
        wide.download_model(DATA);return
    if kind=='models':
        if j.get('offline'):raise ValueError('Disable offline mode to download voices')
        download_voice(j['voice'],revision='main');return
    if kind=='catalog':
        if j.get('offline'):raise ValueError('Disable offline mode to refresh catalog')
        with urllib.request.urlopen(REPO+'main/voices.json',timeout=60) as stream:catalog=json.load(stream)
        from audiobook import atomic_output
        with atomic_output(DATA/'piper-voices.json') as path:
            path.write_text(json.dumps(catalog,indent=2),encoding='utf-8')
        for name in sorted(catalog):print(name,flush=True)
        return
    if kind=='diagnostics':
        import importlib.metadata as m
        for name in ('piper-tts','onnxruntime','numpy','PyQt5','pypdf','imageio-ffmpeg'):
            try:print(name,m.version(name))
            except m.PackageNotFoundError:print(name,'missing')
        try:
            import onnxruntime as ort
            print('CPU-only inference; available ONNX providers:',ort.get_available_providers())
        except (ImportError,OSError) as exc:print('ONNX Runtime unavailable:',exc)
        try:print('eSpeak:',espeak_exe())
        except RuntimeError as exc:print('Optional eSpeak unavailable:',exc)
        try:print('Default voice:',voice_path(DEFAULT_VOICE))
        except FileNotFoundError as exc:print(exc)
        print('Free disk:',shutil.disk_usage(DATA).free//1024**2,'MiB');print('Language catalog:',len(wide.CATALOG),'entries; extended model ready:',wide.model_ready(DATA))
        return
    if kind=='synth':
        import numpy as np
        from audiobook import atomic_output, sections, sentence_sections, wav_frames
        synth=make_synth(j,j.get('threads',2))
        limit,attempts=nq.quality_options(j)
        for item in j['jobs']:
            out=Path(item['output']);out.parent.mkdir(parents=True,exist_ok=True)
            if 'source' in item:
                texts=(text for _, text in sections(item['source'], 'utf-8-sig'))
            else:
                texts=(item['text'],)
            pieces=(piece for _,piece in sentence_sections(item['source'],'utf-8-sig')) if 'source' in item else (piece for text in texts for piece in chunks(text,int(j['chunk'])))
            expected=0
            with atomic_output(out) as tmp:
                with wave.open(str(tmp),'wb') as w:
                    w.setparams((1,2,24000,0,'NONE','not compressed'))
                    for i,text in enumerate(pieces):
                        if shutil.disk_usage(out.parent).free<128*1024**2:raise OSError('Low disk space')
                        if i:
                            gap=round(float(j['gap'])*24000);w.writeframes(b'\0\0'*gap);expected+=gap
                        # Check quantized PCM before appending. Never append an unsuccessful attempt.
                        for attempt in range(min(3,attempts)):
                            try:
                                samples=synth(text)
                                pcm=(np.clip(samples,-1,1)*32767).astype('<i2')
                                if nq.has_speech(text):
                                    nq.checked_speech(pcm.astype(np.float32)/32768,text,trim=False,max_gap=limit,strict_edges=True)
                                    nq.artifact_check(pcm.astype(np.float32)/32768)
                                break
                            except nq.SpeechQualityError as exc:
                                print(f'Batch chunk {i+1}: retry {attempt+1}: {exc}',flush=True)
                                if attempt+1==min(3,attempts):raise
                        w.writeframes(pcm.tobytes());expected+=len(pcm)
                if not expected:raise ValueError('No readable text for '+out.name)
                if wav_frames(tmp)!=expected:raise OSError('Batch WAV incomplete; output not replaced')
            print('Saved:',out,flush=True)
        return
    raise ValueError('Unknown job: '+kind)
if __name__=='__main__':
    try:sys.exit(run(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))))
    except Exception:traceback.print_exc();sys.exit(1)
