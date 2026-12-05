# SPDX-License-Identifier: GPL-3.0-only
"""Isolated jobs for the upstream IMS-Toucan toolkit."""
import os, sys, json, re, shutil, csv, pathlib, traceback, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parent
UP = ROOT / 'upstream'
DATA = Path(os.environ.get('TOUCAN_DATA', str(Path.home() / 'ToucanDesktopData'))).resolve()

def copy_file_on_privilege_error(create_link, source, destination, *args, **kwargs):
    """Copy only a regular file if Windows denies symbolic-link creation."""
    try:
        return create_link(*args, **kwargs)
    except OSError as exc:
        if getattr(exc, 'winerror', None) != 1314:
            raise
        dest = Path(destination)
        src = Path(source)
        if not src.is_absolute():
            src = dest.parent / src
        if not src.is_file() or os.path.lexists(dest):
            raise
        import tempfile
        fd, name = tempfile.mkstemp(prefix=dest.name+'.', suffix='.copy', dir=str(dest.parent))
        os.close(fd)
        try:
            shutil.copy2(src, name)
            if os.path.lexists(dest):
                raise FileExistsError(str(dest))
            os.rename(name, dest)
        finally:
            Path(name).unlink(missing_ok=True)


def enable_windows_file_links():
    """SpeechBrain's pathlib accessor can bypass os.symlink on Python 3.10."""
    if getattr(Path.symlink_to, '_sevenkl_file_copy', False):
        return
    original_os = os.symlink
    original_path = Path.symlink_to
    def safe_os(source, destination, *args, **kwargs):
        if kwargs.get('dir_fd') is not None or kwargs.get('target_is_directory', False) or (args and args[0]):
            return original_os(source, destination, *args, **kwargs)
        return copy_file_on_privilege_error(original_os, source, destination, source, destination, *args, **kwargs)
    def safe_path(self, target, target_is_directory=False):
        if target_is_directory:
            return original_path(self, target, target_is_directory=target_is_directory)
        return copy_file_on_privilege_error(original_path, target, self, self, target, target_is_directory=target_is_directory)
    safe_path._sevenkl_file_copy = True
    os.symlink = safe_os
    Path.symlink_to = safe_path


def cpu_only_install(root=ROOT):
    marker = root / 'compute.txt'
    if marker.is_file():
        return marker.read_text(encoding='ascii').strip().lower() == 'cpu'
    return os.name == 'nt' and root.name.lower() == '7kl-audiobook-tts-cpu'


def setup():
    DATA.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('HF_HOME', str(DATA/'hf'))
    os.environ.setdefault('TORCH_HOME', str(DATA/'torch'))
    os.environ.setdefault('MPLBACKEND', 'Agg')
    os.environ.setdefault('PYTHONUTF8', '1')
    if os.name == 'nt':
        for dll in (ROOT/'espeak').rglob('*espeak*.dll'):
            if dll.name.lower() in ('libespeak-ng.dll','espeak-ng.dll','libespeak.dll'):
                os.environ.setdefault('PHONEMIZER_ESPEAK_LIBRARY', str(dll))
                os.environ['PATH'] = str(dll.parent)+os.pathsep+os.environ['PATH']
                if (dll.parent/'espeak-ng-data').exists(): os.environ.setdefault('ESPEAK_DATA_PATH',str(dll.parent))
                break
        enable_windows_file_links()
    # Optional release model pack, installed by the user under DATA/ModelPack.
    # Only the allowlisted first-party files are used; other upstream downloads retain their behavior.
    import huggingface_hub
    original_download = huggingface_hub.hf_hub_download
    allowed = {'ToucanTTS.pt','Vocoder.pt','embedding_gan.pt','iso_to_fullname.json','iso_lookup.json','supervised_languages.json'}
    def bundled_download(repo_id, filename, *args, **kwargs):
        if repo_id=='Flux9665/ToucanTTS' and filename in allowed and not kwargs.get('force_download') and not kwargs.get('revision'):
            for folder in (ROOT/'ModelPack', DATA/'ModelPack'):
                local=folder/filename
                if local.is_file(): return str(local)
        return original_download(repo_id,filename,*args,**kwargs)
    huggingface_hub.hf_hub_download=bundled_download
    sys.path.insert(0,str(UP)); os.chdir(UP)
    from Utility import storage_config
    storage_config.MODEL_DIR = str(DATA/'Models')
    storage_config.PREPROCESSING_DIR = str(DATA/'Corpora')
    for p in ('Models','Corpora'): (DATA/p).mkdir(exist_ok=True)
    # Avoid hard-coded Linux shared-memory strategy on Windows.
    import torch
    if os.name=='nt':
        old=torch.multiprocessing.set_sharing_strategy
        def share(strategy):
            if strategy in torch.multiprocessing.get_all_sharing_strategies(): old(strategy)
        torch.multiprocessing.set_sharing_strategy=share
    return torch

def chunks(text, size):
    # Preserve text; split at whitespace/punctuation or hard boundary for unspaced scripts.
    text=text.strip()
    while len(text)>size:
        cut=max(text.rfind(c,0,size+1) for c in (' ','\n','。','！','？','।','.','!','?',';','،'))
        cut=cut+1 if cut>=size//3 else size
        yield text[:cut].strip(); text=text[cut:].strip()
    if text: yield text

def run(j):
    if j.get('offline'):
        os.environ['HF_HUB_OFFLINE']='1'; os.environ['TRANSFORMERS_OFFLINE']='1'
    kind=j['kind']; device=j.get('device','cpu')
    if cpu_only_install() and device.startswith('cuda'):
        print('CPU edition: using CPU instead of requested CUDA.',flush=True)
        j['device']=device='cpu'
    if kind.startswith('book_'):
        from audiobook import project_lock, create_project, connect, config_for, render, merge_book
        import contextlib
        folder=Path(j['folder']).resolve()
        with project_lock(folder):
            if kind=='book_create':
                cfg=j['config'];create_project(folder,j['source'],cfg)
            if kind=='book_merge':merge_book(folder);return
            if kind in ('book_reexport','book_audit','book_transcript','book_backup'):
                import production as p
                if kind=='book_reexport':p.reexport(folder)
                elif kind=='book_audit':p.inspect(folder,j['output'])
                elif kind=='book_transcript':p.transcript(folder,j['output'],j['fmt'])
                else:p.backup(folder,j['output'],j['include_audio'])
                print('Completed:',j.get('output',folder),flush=True);return
            if kind not in ('book_create','book_resume'):raise ValueError('Unknown book task')
            if j.get('import_only'):return
            with contextlib.closing(connect(folder)) as c:cfg=config_for(c)
            torch=setup()
            if device.startswith('cuda') and not torch.cuda.is_available():raise RuntimeError('CUDA unavailable; select CPU')
            if j.get('threads'):torch.set_num_threads(int(j['threads']))
            from InferenceInterfaces.ToucanTTSInterface import ToucanTTSInterface
            from Modules.ControllabilityGAN.GAN import GanWrapper
            from huggingface_hub import hf_hub_download
            import numpy as np
            import random
            torch.manual_seed(cfg['seed']);random.seed(cfg['seed']);np.random.seed(cfg['seed'])
            model=ToucanTTSInterface(device=device,tts_model_path=cfg['model'] or None,vocoder_model_path=cfg['vocoder'] or None,language=cfg['lang'])
            model.set_phonemizer_language(cfg['lang']);model.set_accent_language(cfg['accent'])
            if cfg['voice']=='Reference audio':model.set_utterance_embedding(path_to_reference_audio=cfg['reference'])
            elif cfg['voice']=='Artificial voice':
                gan=GanWrapper(cfg['gan'] or hf_hub_download(cache_dir=str(DATA/'Models'),repo_id='Flux9665/ToucanTTS',filename='embedding_gan.pt'),num_cached_voices=max(10,cfg['seed']+1),device=device)
                gan.set_latent(cfg['seed']);model.set_utterance_embedding(embedding=gan.modify_embed(torch.tensor(cfg['sliders'],dtype=torch.float32)));del gan
            opts=dict(duration_scaling_factor=cfg['duration'],pitch_variance_scale=cfg['pitch'],energy_variance_scale=cfg['energy'],pause_duration_scaling_factor=cfg['pause'],prosody_creativity=cfg['creativity'],loudness_in_db=cfg['loudness'])
            def synth(text,i):
                torch.manual_seed(cfg['seed']+i);random.seed(cfg['seed']+i);np.random.seed((cfg['seed']+i)%2**32)
                wav,sr=model(text,**opts)
                if sr!=24000:raise ValueError(f'Unexpected sample rate {sr}')
                return np.asarray(wav)
            render(folder,synth,int(j.get('session_limit',0)),j.get('pause_file'));return
    torch=setup()
    if kind not in ('training','script','models') and device.startswith('cuda') and not torch.cuda.is_available(): raise RuntimeError('CUDA unavailable; use CPU or a CUDA build with a supported GPU.')
    if j.get('threads'): torch.set_num_threads(int(j['threads']))
    if kind=='diagnostics':
        import importlib.metadata as md
        print('Python:',sys.version,'\nTorch:',torch.__version__,'\nCUDA:',torch.cuda.is_available(),'\nData:',DATA)
        for n in ('phonemizer','speechbrain','transphone','gradio','soundfile','numpy','pyarrow','PyQt5'):
            print(n,md.version(n))
        from phonemizer.backend import EspeakBackend
        print('eSpeak available:',EspeakBackend.is_available()); return
    if kind=='models':
        from huggingface_hub import hf_hub_download, snapshot_download
        choice=j.get('selection','All optional assets')
        def announce(name): print('Preparing '+name,flush=True)
        if choice=='Core weights / check availability':
            for name in ('ToucanTTS.pt','Vocoder.pt','embedding_gan.pt','iso_to_fullname.json','iso_lookup.json','supervised_languages.json'):
                print(name,hf_hub_download(repo_id='Flux9665/ToucanTTS',filename=name,cache_dir=str(DATA/'Models')),flush=True)
        if choice in ('Speaker encoder (required for standard engine initialization)','All optional assets'):
            announce('SpeechBrain speaker encoder')
            from speechbrain.pretrained import EncoderClassifier
            EncoderClassifier.from_hparams(source='speechbrain/spkrec-ecapa-voxceleb',run_opts={'device':'cpu'},savedir=str(DATA/'Models'/'Embedding'/'speechbrain_speaker_embedding_ecapa'))
        if choice in ('Prosody aligner','All optional assets'):
            announce('prosody aligner')
            print(hf_hub_download(repo_id='Flux9665/ToucanTTS',filename='Aligner.pt',cache_dir=str(DATA/'Models')),flush=True)
        if choice in ('Transphone phonemizer','All optional assets'):
            announce('Transphone phonemizer')
            from transphone.g2p import read_g2p
            read_g2p(device='cpu')
        if choice in ('Silero voice activity detector','All optional assets'):
            announce('Silero VAD')
            if j.get('offline'): raise RuntimeError('Disable offline mode for Silero download')
            torch.hub.load('snakers4/silero-vad',model='silero_vad',force_reload=False,onnx=False,trust_repo=True)
        if choice in ('Research assets (may be large)','All optional assets'):
            announce('remaining Toucan research assets (may be large)')
            skip=[name for name in ('ToucanTTS.pt','Vocoder.pt','embedding_gan.pt','iso_to_fullname.json','iso_lookup.json','supervised_languages.json') if any((d/name).is_file() for d in (ROOT/'ModelPack',DATA/'ModelPack'))]
            print(snapshot_download(repo_id='Flux9665/ToucanTTS',cache_dir=str(DATA/'Models'),ignore_patterns=skip),flush=True)
        print('Selected model preparation complete.',flush=True)
        return
    if kind=='synth':
        import numpy as np, soundfile as sf
        from InferenceInterfaces.ToucanTTSInterface import ToucanTTSInterface
        from huggingface_hub import hf_hub_download
        from Modules.ControllabilityGAN.GAN import GanWrapper
        torch.manual_seed(j['seed'])
        model=ToucanTTSInterface(device=device,tts_model_path=j['model'] or None,vocoder_model_path=j['vocoder'] or None,language=j['lang'])
        model.set_phonemizer_language(j['lang']); model.set_accent_language(j['accent'])
        if j['voice']=='Reference audio': model.set_utterance_embedding(path_to_reference_audio=j['reference'])
        elif j['voice']=='Artificial voice':
            gan=GanWrapper(j['gan'] or hf_hub_download(cache_dir=str(DATA/'Models'),repo_id='Flux9665/ToucanTTS',filename='embedding_gan.pt'),num_cached_voices=max(10,j['seed']+1),device=device)
            gan.set_latent(j['seed']); model.set_utterance_embedding(embedding=gan.modify_embed(torch.tensor(j['sliders'],dtype=torch.float32)))
        options=dict(duration_scaling_factor=j['duration'],pitch_variance_scale=j['pitch'],energy_variance_scale=j['energy'],pause_duration_scaling_factor=j['pause'],prosody_creativity=j['creativity'],loudness_in_db=j['loudness'],input_is_phones=j['phones'])
        if j['override']:
            spec=json.loads(Path(j['override']).read_text(encoding='utf-8'))
            for key in ('durations','pitch','energy'):
                if key in spec: options[key]=torch.as_tensor(spec[key],dtype=torch.long if key=='durations' else torch.float32,device=device)
        jobs=j['jobs']; silence=np.zeros(int(j['gap']*24000),dtype=np.float32)
        for item in jobs:
            text=item['text']; out=Path(item['output']); out.parent.mkdir(parents=True,exist_ok=True)
            pieces=[text.strip()] if j['override'] or j['phones'] else list(chunks(text,j['chunk']))
            if not pieces: raise ValueError('Empty text')
            # Write incrementally to keep memory low. Replace final file only on success.
            tmp=out.with_name(out.name+'.partial')
            try:
                with sf.SoundFile(str(tmp),mode='w',samplerate=24000,channels=1,format='WAV',subtype='PCM_16') as f:
                    for i,piece in enumerate(pieces):
                        print(f'{out.name}: segment {i+1}/{len(pieces)}',flush=True)
                        result=model(piece,return_plot_as_filepath=j['plot'] and i==0,**options)
                        wave,sr=result[:2]
                        if sr!=24000: raise RuntimeError(f'Unexpected sample rate {sr}')
                        if i: f.write(silence)
                        f.write(np.clip(wave,-1,1))
                        if len(result)==3: shutil.copy2(result[2],out.with_suffix('.png'))
                os.replace(tmp,out)
            finally:
                if tmp.exists(): tmp.unlink()
            print('Saved:',out,flush=True)
        return
    if kind=='phonemes':
        from Preprocessing.TextFrontend import ArticulatoryCombinedTextFrontend
        f=ArticulatoryCombinedTextFrontend(language=j['lang'],device=device)
        print(f.get_phone_string(j['text'])); return
    if kind=='clone':
        from InferenceInterfaces.UtteranceCloner import UtteranceCloner
        cl=UtteranceCloner(model_id=j['model'] or None,device=device,language=j['lang'])
        cl.clone_utterance(path_to_reference_audio_for_intonation=j['intonation'],path_to_reference_audio_for_voice=j['voice'],transcription_of_intonation_reference=j['text'],filename_of_result=j['output'],lang=j['lang']);print('Saved:',j['output']); return
    if kind=='score':
        from Utility.Scorer import TTSScorer
        if not (Path(j['cache'])/'tts_train_cache.pt').is_file(): raise ValueError('Select an existing TTS cache directory containing tts_train_cache.pt')
        s=TTSScorer(path_to_model=j['model'] or None,device=device);s.score(j['cache'],j['lang']);s.show_samples_with_highest_loss(j['count'])
        if j['report']:
            with open(j['report'],'w',newline='',encoding='utf-8-sig') as f:
                w=csv.writer(f);w.writerow(['path','loss']);w.writerows(s.path_to_score.items())
        if j['action']!='Report only':
            # Backup the cache directory before upstream mutation.
            import datetime
            cache=Path(j['cache']); backup=cache.with_name(cache.name+'-backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'));shutil.copytree(cache,backup);print('Backup:',backup)
            if j['action']=='Remove highest loss': s.remove_samples_with_highest_loss(j['count'])
            elif j['action']=='Remove >3 standard deviations': s.remove_samples_with_loss_three_std_devs_higher_than_avg()
            elif j['action']=='Remove NaNs': s.remove_nans()
        return
    if kind=='zero':
        # Run the actual upstream entry point with its verified CLI flags.
        import runpy
        sys.argv=['run_zero_shot_lang_emb_injection.py','--distance_type',j['distance'],'--n_closest',str(j['count'])]+(['--model_path',j['model']] if j['model'] else [])
        runpy.run_path(str(UP/sys.argv[0]),run_name='__main__');return
    if kind=='training':
        import runpy
        gpu=j['gpu']; args=['run_training_pipeline.py',j['recipe'],'--gpu_id',gpu]
        for field,flag in [('checkpoint','--resume_checkpoint'),('output','--model_save_dir'),('wandb_id','--wandb_resume_id')]:
            if j[field]: args += [flag,j[field]]
        for field,flag in [('resume','--resume'),('finetune','--finetune'),('wandb','--wandb')]:
            if j[field]: args.append(flag)
        if ',' in gpu:
            # Native Windows PyTorch does not provide NCCL; upstream distributed recipes may fail.
            cmd=[sys.executable,'-m','torch.distributed.run','--standalone','--nproc_per_node='+str(len(gpu.split(',')))]+args
            subprocess.run(cmd,check=True);return
        sys.argv=args;runpy.run_path(str(UP/args[0]),run_name='__main__');return
    if kind=='custom':
        from Utility.corpus_preparation import prepare_tts_corpus
        from Modules.ToucanTTS.ToucanTTS import ToucanTTS
        from Modules.ToucanTTS.toucantts_train_loop_arbiter import train_loop
        from huggingface_hub import hf_hub_download
        if not torch.cuda.is_available(): raise RuntimeError('Upstream corpus preparation requires CUDA.')
        manifest=Path(j['manifest']); data={}
        with manifest.open(encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f):
                p=Path(row['audio']);p=(manifest.parent/p).resolve() if not p.is_absolute() else p
                if not p.is_file(): raise FileNotFoundError(p)
                if not row['text'].strip(): raise ValueError(f'Empty transcript: {p}')
                data[str(p)]=row['text']
        if not data: raise ValueError('Empty CSV')
        d=prepare_tts_corpus(transcript_dict=data,corpus_dir=j['cache'],lang=j['lang'],fine_tune_aligner=j['aligner'])
        if j['prepare_only']: return
        ck=j['checkpoint'] or hf_hub_download(cache_dir=str(DATA/'Models'),repo_id='Flux9665/ToucanTTS',filename='ToucanTTS.pt')
        Path(j['output']).mkdir(parents=True,exist_ok=True)
        train_loop(net=ToucanTTS(),datasets=[d],device=torch.device(device),save_directory=j['output'],batch_size=j['batch'],eval_lang=j['lang'],warmup_steps=j['warmup'],lr=j['lr'],path_to_checkpoint=ck,fine_tune=not j['resume'],resume=j['resume'],steps=j['steps'],use_wandb=False,train_samplers=[torch.utils.data.RandomSampler(d)],gpu_count=1);return
    if kind=='script':
        import runpy
        script=(UP/j['script']).resolve()
        if UP.resolve() not in script.parents or not script.is_file() or script.suffix!='.py': raise ValueError('Invalid upstream script')
        if script.name=='run_advanced_GUI_demo.py': os.environ['MPLBACKEND']='Qt5Agg'
        if device=='cpu': os.environ['CUDA_VISIBLE_DEVICES']=''
        sys.argv=[str(script)]+j.get('args',[]);runpy.run_path(str(script),run_name='__main__');return
    raise ValueError('Unknown job '+kind)

if __name__=='__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    try:
        with open(sys.argv[1],encoding='utf-8') as f: job=json.load(f)
        run(job)
    except Exception:
        traceback.print_exc();sys.exit(1)
