# SPDX-License-Identifier: GPL-3.0-only
"""CPU-only eSpeak enhancement. Original DSP; no models or third-party filters.
Does not time-stretch, synthesize invented breaths, add reverb, gate quiet speech,
or replace phonemes. Output retains the same sample count.
"""
import math, re

REVISION=1
PROFILES={
    'original':(0.,0.,0.,0.),
    # warm low mids, high-frequency smoothing, de-ess, compression
    'natural':(1.6,2.3,1.4,.22),
    'warm':(2.5,3.3,1.8,.27),
    'clear':(.8,1.4,1.0,.18),
    'expressive':(1.5,2.0,1.3,.24),
}
VARIANTS=('default','klatt','klatt2','klatt3','klatt4','klatt5','klatt6','m1','m2','m3','m4','m5','m6','m7','f1','f2','f3','f4','f5')
# Only modest extra sentence prosody in a deliberately small language allowlist.
# Unlisted and tonal languages retain the native eSpeak pitch/intonation defaults.
PROSODY_LANGS={'en','eng','de','deu','fr','fra','es','spa','it','ita','pt','por','nl','nld','ru','rus','sv','swe','da','dan','fi','fin','pl','pol','hi','hin','bn','ben','ta','tam'}
def options(cfg):
    profile=cfg.get('espeak_style','natural')
    variant=cfg.get('espeak_variant','default')
    if profile not in PROFILES:raise ValueError('Invalid eSpeak enhancement profile')
    if variant not in VARIANTS:raise ValueError('Invalid eSpeak voice variant')
    strength=float(cfg.get('espeak_strength',65))
    if not math.isfinite(strength):raise ValueError('Invalid enhancement strength')
    return profile,max(0.,min(100.,strength))/100.,variant

def prosody(text,voice,cfg,supports_range=True):
    """Native eSpeak prosody, not pitch shifting or artificial vibrato.
    No inserted SSML or text changes. Do not alter lexical-tone languages.
    """
    style,strength,variant=options(cfg)
    base=voice.split('+')[0].lower().split('-')[0]
    args=[]
    if variant!='default':voice=voice+'+'+variant
    if style=='original' or not strength or base not in PROSODY_LANGS:return voice,args
    express=1. if style=='expressive' else .55
    end=text.rstrip().rstrip('"\u201d\u2019)]')
    pitch=50
    if end.endswith(('?','？')):pitch+=round(4*strength*express)
    elif end.endswith(('!','！')):pitch+=round(3*strength*express)
    elif end.endswith(('.', '。')):pitch-=round(2*strength*express)
    if pitch!=50:args+=['-p',str(pitch)]
    if supports_range:args+=['-P',str(50+round((15 if style=='expressive' else 7)*strength))]
    return voice,args

def _lowpass(rate,cutoff,taps=129):
    import numpy as np
    cutoff=min(cutoff,rate*.45)
    n=np.arange(taps,dtype=np.float64)-(taps-1)/2
    h=2*cutoff/rate*np.sinc(2*cutoff/rate*n)*np.hamming(taps)
    return (h/h.sum()).astype(np.float32)

def _filter(x,rate,hz):
    import numpy as np
    h=_lowpass(rate,hz);half=len(h)//2
    # Edge replication avoids filter startup impulses; centered FIR has no delay.
    return np.convolve(np.pad(x,(half,half),mode='edge'),h,mode='valid').astype(np.float32)

def _envelope(x,rate,ms=30):
    import numpy as np
    step=max(1,round(rate*ms/1000))
    n=len(x);starts=np.arange(0,n,step)
    sums=np.add.reduceat(x.astype(np.float64)**2,starts)
    rms=np.sqrt(sums/np.minimum(step,n-starts))
    centers=np.minimum(starts+step//2,n-1)
    return np.interp(np.arange(n),centers,rms).astype(np.float32)

def enhance(samples,rate,cfg):
    """Gentle EQ + adaptive de-essing + envelope leveling + peak protection.
    No silence gate. Gains are bounded and never mute consonants.
    """
    import numpy as np
    style,strength,_=options(cfg)
    x=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not x.size or not np.isfinite(x).all():raise ValueError('Invalid eSpeak waveform')
    if rate<8000 or rate>96000:raise ValueError('Unsupported sample rate')
    if style=='original' or not strength:return x.copy()
    bass,soften,deess,compress=PROFILES[style]
    # Gently remove subsonic rumble and center overly sharp formant energy.
    low=_filter(x,rate,80)
    body=_filter(x,rate,650)-low
    high=x-_filter(x,rate,3500)
    # Warmth is a narrow relative boost, not synthesized bass.
    y=x-.65*strength*low+(10**(bass*strength/20)-1)*body
    y-=high*(1-10**(-soften*strength/20))
    # Reduce harsh sibilance only when upper-frequency energy dominates.
    high2=y-_filter(y,rate,4800)
    high_rms=_envelope(high2,rate);all_rms=_envelope(y,rate)
    ratio=high_rms/np.maximum(all_rms,1e-5)
    reduction=np.clip((ratio-.30)/.5,0,1)*(1-10**(-deess*strength/20))
    y-=high2*reduction
    # Continuous, bounded dynamic compression; quiet sounds receive no gate.
    env=_envelope(y,rate,45)
    active=env[env>.009]
    if active.size:
        target=float(np.percentile(active,60))
        gain=np.clip((max(target,.015)/np.maximum(env,.02))**(compress*strength),.76,1.18)
        y*=gain.astype(np.float32)
    # Match overall level conservatively. No hard clipping or normalization to noise.
    old=float(np.sqrt(np.mean(x*x)));new=float(np.sqrt(np.mean(y*y)))
    if old>1e-5 and new>1e-5:y*=min(1.12,max(.8,old/new))
    peak=float(np.max(np.abs(y)))
    if peak>.90:y*=.90/peak
    return y.astype(np.float32)
