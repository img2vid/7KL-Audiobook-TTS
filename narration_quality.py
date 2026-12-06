# SPDX-License-Identifier: GPL-3.0-only
"""Bounded, loss-aware text segmentation and conservative speech checks.
Quality heuristics catch silence/truncation, not linguistic correctness.
"""
import re, unicodedata, math
from bisect import bisect_right

class SpeechQualityError(ValueError):
    pass

def has_speech(text):
    return any(unicodedata.category(c)[0] in 'LN' for c in text)

def canonical(text):
    # Ignore only whitespace. Do not drop punctuation, letters or combining marks.
    return ''.join(c for c in text if not c.isspace())

def split_preserving(text,limit,clauses=False):
    """Retain every non-whitespace character, prefer word/phrase boundaries.
    Long whitespace-free words cannot be split at a word boundary.
    """
    if not isinstance(limit,int) or limit<1:raise ValueError('Invalid text limit')
    text=text.strip()
    # Sentence / clause split is an additional pronunciation boundary, not deletion.
    # Don't split at an internal decimal point or apostrophe.
    if clauses:
        pattern=r'(?:[!?。！？।؟;；…]+|(?<!\d)\.(?=\s|$)|[—–]+|[,，:：](?=\s))["”’»)]*(?=\s|$|[^\x00-\x7f])'
        # Em dashes may join two words with no spaces (as in Moby-Dick).
        ends={m.end() for m in re.finditer(pattern,text)}
        ends.update(m.end() for m in re.finditer(r'[—–]+',text))
    else:ends={m.end() for m in re.finditer(r'[.!?。！？।؟…]["”’»)]*(?=\s|$)',text)}
    ends=sorted(ends)
    words=[m.start() for m in re.finditer(r'\s+',text)]
    start=0
    while start<len(text):
        maximum=min(start+limit,len(text))
        first=bisect_right(ends,start)
        after=bisect_right(ends,maximum,lo=first)
        if clauses and first<after:
            # Separate each clause so one silent sentence cannot hide in another.
            end=ends[first]
        elif maximum==len(text):end=maximum
        elif first<after and ends[after-1]-start>=limit//3:
            end=ends[after-1]
        else:
            boundary=bisect_right(words,maximum)-1
            if boundary>=0 and words[boundary]>start:
                end=words[boundary]
            else:
                # If inside a very long unbroken word/script, keep marks/joiners with base where possible.
                end=maximum
                while end>start+1 and end<len(text) and (unicodedata.category(text[end]).startswith('M') or text[end] in '\u200c\u200d' or text[end-1] in '\u200c\u200d'):end-=1
        part=text[start:end].strip()
        if part:yield part
        start=end
        while start<len(text) and text[start].isspace():start+=1

_SENTENCE_END=re.compile(r'[.!?。！？।॥؟…]+["”’»」』）)\]]*')
_NEXT_NONSPACE=re.compile(r'\S')
_TITLE_ABBREVIATIONS={'mr','mrs','ms','dr','prof','rev','fr','sr','jr','st','mt','gen','capt','lt','col','sgt','hon'}
_OTHER_ABBREVIATIONS={'etc','vs','cf','approx','fig','vol','no','pp','dept','inc','ltd'}

def split_sentences(text):
    """Whole sentences without character or clause caps; retain final fragments."""
    start=0
    for match in _SENTENCE_END.finditer(text):
        end=match.end()
        token=match.group()
        terminal=token.rstrip('"”’»」』）)]')
        if end<len(text) and not text[end].isspace() and not any(c in terminal for c in '。！？।॥؟'):
            continue
        following=_NEXT_NONSPACE.search(text,end)
        next_char=following.group() if following else ''
        if terminal=='.' and next_char:
            previous=re.search(r'([A-Za-z]+), never modify saved narration script.
_PUNCT=str.maketrans({'—':', ','–':', ','…':'...','“':'"','”':'"','‘':"'",'’':"'",'\u00a0':' ','\u202f':' '})
def spoken_text(text):
    return re.sub(r'\s+',' ',unicodedata.normalize('NFC',text).translate(_PUNCT)).strip()

def sound_stats(samples,rate=24000):
    import numpy as np
    a=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not a.size or not np.isfinite(a).all():raise SpeechQualityError('Empty or non-finite waveform')
    step=max(1,round(rate*.02))
    pad=(-len(a))%step
    blocks=np.pad(a,(0,pad)).reshape(-1,step)
    rms=np.sqrt(np.mean(blocks*blocks,axis=1))
    # Absolute -48dBFS floor with a conservative relative noise threshold.
    threshold=max(10**(-48/20),float(rms.max())*.012)
    active=np.flatnonzero(rms>=threshold)
    if not active.size:raise SpeechQualityError('Speech engine returned silent audio')
    first,last=int(active[0]),int(active[-1])
    longest=0;run=0
    for v in rms[first:last+1]:
        if v<threshold:run+=1;longest=max(longest,run)
        else:run=0
    return {'first':first*step,'last':min(len(a),(last+1)*step),'active_seconds':len(active)*step/rate,'internal_gap':longest*step/rate,'seconds':len(a)/rate,'leading':first*step/rate,'trailing':max(0,len(a)-(last+1)*step)/rate,'peak':float(np.max(np.abs(a)))}

DEFAULT_GAP=1.0
DEFAULT_RETRIES=5
QUALITY_REVISION=6

def verification_passes(cfg):
    return max(2,min(4,int(cfg.get('verification_passes',2))))

def quality_options(cfg):
    return max(.6,min(2.,float(cfg.get('silence_limit',DEFAULT_GAP)))),max(1,min(20,int(cfg.get('quality_retries',DEFAULT_RETRIES))))

def checked_speech(samples,text,rate=24000,trim=True,max_gap=1.35,strict_edges=False):
    import numpy as np
    a=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not has_speech(text):
        # Explicit short punctuation-only pause, never accidentally invoke an empty model.
        return np.zeros(round(.10*rate),dtype=np.float32)
    stats=sound_stats(a,rate)
    # A short, conservative floor catches gross truncation, not individual missing words.
    letters=sum(unicodedata.category(c)[0] in 'LN' for c in text)
    if stats['active_seconds']<max(.035,min(.75,letters*.012)):
        raise SpeechQualityError(f"Suspiciously little speech ({stats['active_seconds']:.2f}s, {letters} letters/digits)")
    if stats['internal_gap']>max_gap:
        raise SpeechQualityError(f"Suspicious internal silence ({stats['internal_gap']:.2f}s)")
    if strict_edges and max(stats['leading'],stats['trailing'])>max_gap:
        raise SpeechQualityError(f"Excessive boundary silence ({stats['leading']:.2f}s leading, {stats['trailing']:.2f}s trailing)")
    if trim:
        # Retain small padding and all audible samples; only trim leading/trailing silence.
        first=max(0,stats['first']-round(.07*rate));last=min(len(a),stats['last']+round(.12*rate))
        a=a[first:last]
    return a

def retry_pieces(text):
    """Split only at a genuine word boundary; never drop letters."""
    candidates=[m.start() for m in re.finditer(r'\s+',text) if has_speech(text[:m.start()]) and has_speech(text[m.end():])]
    if not candidates:return []
    pos=min(candidates,key=lambda i:abs(i-len(text)/2))
    return [text[:pos].strip(),text[pos:].strip()]


def artifact_check(samples,rate=24000):
    """Reject gross signal faults, not ordinary voiced vowels or expressive speech."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not x.size or not np.isfinite(x).all():raise SpeechQualityError('Non-finite or empty audio')
    peak=float(np.max(np.abs(x)))
    if peak<1e-6:raise SpeechQualityError('Silent audio')
    if abs(float(x.mean()))>max(.025,peak*.22):raise SpeechQualityError('Excessive DC offset')
    # Detect a sustained flat-top waveform rather than isolated high samples.
    if len(x)>rate//5:
        near=(np.abs(x)>.90)&(np.abs(x)>=peak*.995)
        flat=near[1:]&near[:-1]&(np.abs(np.diff(x))<.00005)
        if float(flat.mean())>.025:raise SpeechQualityError('Sustained clipping / flat-top distortion')
    # A buzz has a sustained nearly invariant dominant spectrum; allow vowels
    # and sibilants unless a narrow-band signal persists for >1.4 seconds.
    step=rate//10
    if len(x)>=step*15:
        frames=x[:len(x)//step*step].reshape(-1,step)
        power=np.abs(np.fft.rfft(frames*np.hanning(step),axis=1))**2
        total=power.sum(axis=1)+1e-12
        bins=power.argmax(axis=1)
            # Hann-window tones spread to neighboring bins, so also check 3 bins.
        center=np.arange(len(bins))
        concentration=(power[center,np.maximum(0,bins-1)]+power[center,bins]+power[center,np.minimum(power.shape[1]-1,bins+1)])/total
        run=0;previous=-100
        for bin_id,ratio,energy in zip(bins,concentration,total):
            if ratio>.985 and energy>1e-3 and abs(int(bin_id)-previous)<=1:run+=1
            else:run=1 if ratio>.985 and energy>1e-3 else 0
            previous=int(bin_id)
            if run>=15:raise SpeechQualityError('Sustained narrow-band buzz / stuck tone')

def acoustic_features(samples,rate=24000,frame_scale=1):
    """Compact 40 ms log spectral/energy features; no ASR or model downloads."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32).reshape(-1)
    # 40 ms hop, 40 ms frame. Cap comparison to 400 frames (16 s) per phrase.
    step=max(1,rate//25)*max(1,frame_scale)
    x=np.pad(x,(0,(-len(x))%step))
    frames=x.reshape(-1,step)
    if len(frames)>400:raise SpeechQualityError('Phrase too long for bounded duplicate comparison; split and retry')
    rms=np.sqrt(np.mean(frames*frames,axis=1))
    power=np.abs(np.fft.rfft(frames*np.hanning(step),axis=1))**2
    edges=np.unique(np.clip(np.round(np.geomspace(1,power.shape[1],17)).astype(int),1,power.shape[1]))
    bands=np.stack([power[:,a:b].sum(axis=1) for a,b in zip(edges[:-1],edges[1:])],axis=1)
    bands=np.log1p(100*bands/(bands.sum(axis=1,keepdims=True)+1e-9))
    bands/=np.maximum(np.linalg.norm(bands,axis=1,keepdims=True),1e-6)
    active=rms>=max(.004,float(rms.max())*.012)
    return bands.astype(np.float32),active

def compare_takes(a,b,rate=24000,strict=False):
    """Time-warped acoustic comparison. Report suspicious unmatched intervals.
    Allows natural timing/pitch changes; it cannot establish word identity.
    """
    import numpy as np
    sa,sb=sound_stats(a,rate),sound_stats(b,rate)
    ratio=min(sa['active_seconds'],sb['active_seconds'])/max(sa['active_seconds'],sb['active_seconds'])
    duration=min(sa['seconds'],sb['seconds'])/max(sa['seconds'],sb['seconds'])
    if min(ratio,duration)<.69:
        return False,1-min(ratio,duration),f'duration/activity disagreement ({sa["seconds"]:.2f}s vs {sb["seconds"]:.2f}s)'
    scale=max(1,math.ceil(max(len(a),len(b))/(400*max(1,rate//25))))
    hop=max(1,rate//25)*scale/rate
    fa,va=acoustic_features(a,rate,scale);fb,vb=acoustic_features(b,rate,scale)
    n,m=len(fa),len(fb)
    # Identical waveforms still undergo absolute quality checks. eSpeak can be deterministic.
    if n==m and np.array_equal(a,b):return True,0.,'identical waveform'
    cost=np.clip(1-fa@fb.T,0,1)
    cost=np.where(va[:,None]!=vb[None,:],.72,cost)
    cost=np.where(~va[:,None]&~vb[None,:],.02,cost)
    dp=np.full((n+1,m+1),np.inf,dtype=np.float32);dp[0,0]=0
    move=np.zeros((n+1,m+1),dtype=np.uint8)
    band=max(8,round(max(n,m)*.28))
    for i in range(1,n+1):
        center=round(i*m/n)
        for j in range(max(1,center-band),min(m,center+band)+1):
            choices=(dp[i-1,j-1],dp[i-1,j]+.10,dp[i,j-1]+.10)
            k=min(range(3),key=choices.__getitem__)
            dp[i,j]=choices[k]+cost[i-1,j-1];move[i,j]=k
    if not np.isfinite(dp[n,m]):return False,1.,'no alignment'
    i,j=n,m;path=[]
    while i and j:
        k=int(move[i,j]);path.append((i-1,j-1,k))
        if k!=2:i-=1
        if k!=1:j-=1
    path.reverse()
    if i or j or not path:return False,1.,'unmatched start or end'
    mean=float(np.mean([cost[i,j] for i,j,_ in path]))
    bad=run=0;run_start=None;worst=(0,0);horizontal=vertical=0;stretch=0
    for i,j,k in path:
        horizontal=horizontal+1 if k==2 else 0;vertical=vertical+1 if k==1 else 0
        stretch=max(stretch,horizontal,vertical)
        if (va[i] or vb[j]) and cost[i,j]>.48:
            if not run:run_start=(i,j)
            run+=1
            if run>bad:bad=run;worst=run_start
        else:run=0
    # Conservative thresholds avoid flagging normal stochastic Piper prosody.
    agreed=mean<(.28 if strict else .32) and bad<(9 if strict else 12) and stretch<(12 if strict else 16)
    score=mean+max(0,bad-5)*.02+max(0,stretch-7)*.01+(1-ratio)*.3
    detail=f'acoustic error {mean:.3f}; mismatch {bad*hop:.2f}s near {worst[0]*hop:.2f}s/{worst[1]*hop:.2f}s; timing stretch {stretch*hop:.2f}s'
    return agreed,score,detail

def consensus(text,render,passes,max_gap,extra=2):
    """Generate independent takes sequentially; accept only a mutually agreeing group.
    Keep a single complete candidate; do not splice unaligned phonemes.
    """
    import itertools
    takes=[];pairs={};last=None
    target=max(2,min(4,int(passes)))
    quorum=max(2,target//2+1)
    for attempt in range(target+max(0,min(3,extra))):
        try:
            x=checked_speech(render(text),text,max_gap=max_gap,strict_edges=True)
            artifact_check(x)
            for i,y in enumerate(takes):
                result=compare_takes(y,x,strict=target>=3);pairs[i,len(takes)]=result
                if not result[0]:print('Duplicate disagreement:',result[2],';',repr(text[:80]),flush=True)
            takes.append(x)
            if len(takes)<target:continue
            groups=[]
            for group in itertools.combinations(range(len(takes)),quorum):
                edges=[pairs[min(i,j),max(i,j)] for i,j in itertools.combinations(group,2)]
                if all(e[0] for e in edges):groups.append((sum(e[1] for e in edges),group))
            if groups:
                _,group=min(groups,key=lambda g:g[0])
                best=min(group,key=lambda i:sum(pairs[min(i,j),max(i,j)][1] for j in group if i!=j))
                print(f'Duplicate verification: {len(takes)} valid takes; {len(group)} agree.',flush=True)
                return takes[best]
            last=SpeechQualityError('Independent takes disagree; possible missing speech')
        except (ValueError,RuntimeError) as exc:
            last=exc
            print(f'Rejected duplicate take {attempt+1}: {exc}',flush=True)
    raise SpeechQualityError('Duplicate comparison failed: '+str(last)) from last

def join_checked(pieces,rate=24000,gap=.06):
    """Use short controlled pauses, and gentle fades to avoid boundary clicks."""
    import numpy as np
    out=[]
    for x in pieces:
        x=np.asarray(x,dtype=np.float32).reshape(-1).copy()
        n=min(round(rate*.004),len(x)//2)
        if n:
            ramp=np.linspace(0,1,n,dtype=np.float32);x[:n]*=ramp;x[-n:]*=ramp[::-1]
        if out:out.append(np.zeros(round(rate*gap),dtype=np.float32))
        out.append(x)
    return np.concatenate(out) if out else np.zeros(0,dtype=np.float32)

def clean_signal(samples):
    """Repair only isolated sample impulses and small DC bias; don't erase quiet speech."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32).reshape(-1).copy()
    if not x.size or not np.isfinite(x).all():raise SpeechQualityError('Invalid waveform')
    mean=float(x.mean())
    if .001<abs(mean)<=.02:x-=mean
    if len(x)>4:
        # A single near-full-scale sample with two quiet neighbors on either side
        # is a digital impulse, not a normal multi-sample phoneme.
        core=x[2:-2]
        mask=(np.abs(core)>.8)&(np.abs(x[1:-3])<.025)&(np.abs(x[3:-1])<.025)&(np.abs(x[:-4])<.025)&(np.abs(x[4:])<.025)
        if mask.any():
            core[mask]=(x[1:-3][mask]+x[3:-1][mask])*.5
            print(f'Repaired {int(mask.sum())} isolated digital impulse(s)',flush=True)
    return x

def verify_alternate_split(text,whole,render,max_gap):
    """Higher-quality modes: use differently segmented speech as an extra witness.
    If the whole phrase disagrees with independently verified subphrases, use
    the complete verified subphrase sequence, not an arbitrary waveform splice.
    """
    pieces=retry_pieces(text)
    if not pieces or len(text)<32:return whole
    if canonical(''.join(pieces))!=canonical(text):raise SpeechQualityError('Alternate split lost text')
    split=join_checked([consensus(piece,render,2,max_gap,extra=2) for piece in pieces])
    split=checked_speech(split,text,max_gap=max_gap,strict_edges=True)
    artifact_check(split)
    same,score,detail=compare_takes(whole,split)
    if same:return whole
    print('Alternate segmentation disagrees; keeping complete verified smaller phrases:',detail,flush=True)
    return split

def coverage_pieces(text,max_words=4):
    """Short independent word groups; never split a whitespace-delimited word.
    Keep punctuation, Unicode marks and original word order.
    """
    words=list(re.finditer(r'\S+',text))
    if len(words)<2:return [text]
    # Balance the groups so the last group is not an isolated word unless
    # the source itself is very short.
    groups=max(2,math.ceil(len(words)/max_words))
    cuts=[words[(i*len(words))//groups].start() for i in range(1,groups)]
    bounds=[0,*cuts,len(text)]
    pieces=[text[a:b].strip() for a,b in zip(bounds,bounds[1:])]
    # Never pass punctuation-only pieces to the speech consensus.
    merged=[];pending=''
    for piece in pieces:
        if not has_speech(piece):
            if merged:merged[-1]+=' '+piece
            else:pending+=' '+piece
        else:
            merged.append((pending+' '+piece).strip());pending=''
    if not merged:return [text]
    if canonical(''.join(merged))!=canonical(text):
        raise SpeechQualityError('Independent word-group split lost text')
    return merged

def verify_word_coverage(text,whole,render,max_gap,attempts,whole_sentence=False):
    """Use different, short input contexts to catch shared omissions.
    This is acoustic evidence, not a transcript or a claim of exact recognition.
    """
    pieces=coverage_pieces(text)
    if len(pieces)<2:return whole
    references=[consensus(piece,render,2,max_gap,extra=min(2,attempts-1)) for piece in pieces]
    if whole_sentence:
        references=[x[sound_stats(x)['first']:sound_stats(x)['last']] for x in references]
    reference=join_checked(references,gap=0 if whole_sentence else .06)
    reference=checked_speech(reference,text,max_gap=max_gap,strict_edges=True)
    artifact_check(reference)
    same,score,detail=compare_takes(whole,reference,strict=not whole_sentence)
    if same:return whole
    if whole_sentence:raise SpeechQualityError('Word-group reference disagrees; retry entire sentence without splicing: '+detail)
    print('Independent word-group reference disagrees; retaining the verified complete group sequence:',detail,flush=True)
    return reference

def render_checked(text,render,fallback=None,depth=0,*,attempts=DEFAULT_RETRIES,max_gap=DEFAULT_GAP,passes=1,word_coverage=False,whole_sentence=False):
    """Retry the same phrase, then split at word boundaries; validate every result.
    Bounded retries prevent an endless loop on an unsupported language or broken voice.
    """
    import numpy as np
    if not has_speech(text):return np.zeros(2400,dtype=np.float32)
    def verified(engine):
        if passes>=2:
            chosen=consensus(text,engine,passes,max_gap,extra=min(2,attempts-1))
            if word_coverage:return verify_word_coverage(text,chosen,engine,max_gap,attempts,whole_sentence)
            if passes>=3 and depth==0 and not whole_sentence:return verify_alternate_split(text,chosen,engine,max_gap)
            return chosen
        return checked_speech(engine(text),text,max_gap=max_gap,strict_edges=True)
    last=None
    for attempt in range(max(1,attempts) if passes==1 or whole_sentence else min(2,attempts)):
        try:
            audio=verified(render)
            if attempt:print(f'Speech quality recovered on attempt {attempt+1}: {text[:80]!r}',flush=True)
            return audio
        except (SpeechQualityError,ValueError,RuntimeError) as exc:
            last=exc
            print(f'Speech quality retry {attempt+1}/{attempts}: {exc}; text: {text[:100]!r}',flush=True)
            # Try whole phrase twice, then isolate smaller phrases to save CPU time.
            if not whole_sentence and attempt>=1 and depth<3 and retry_pieces(text):break
    pieces=retry_pieces(text) if depth<3 and not whole_sentence else []
    if pieces:
        if canonical(''.join(pieces))!=canonical(text):raise SpeechQualityError('Retry split lost text')
        try:
            result=join_checked([render_checked(piece,render,fallback,depth+1,attempts=attempts,max_gap=max_gap,passes=passes,word_coverage=word_coverage) for piece in pieces])
            return checked_speech(result,text,max_gap=max_gap,strict_edges=True)
        except SpeechQualityError as exc:
            last=exc
            # If a partial repair failed, try the entire phrase again, not a partial result.
            for attempt in range(max(0,attempts-2) if passes==1 else 1):
                try:return verified(render)
                except (SpeechQualityError,ValueError,RuntimeError) as exc:last=exc
    if fallback is not None:
        for attempt in range(min(3,attempts)):
            try:
                print('Trying explicitly enabled native eSpeak backup:',repr(text[:100]),flush=True)
                return verified(fallback)
            except (SpeechQualityError,ValueError,RuntimeError) as exc:last=exc
    raise SpeechQualityError('Speech quality retries exhausted; passage not saved. '+str(last)) from last

def file_issue(path,text,max_gap=DEFAULT_GAP,check_artifacts=False):
    """Validate saved PCM after quantization, including valid-sized silent files."""
    import wave,numpy as np
    try:
        with wave.open(str(path),'rb') as f:
            if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(1,2,24000):return 'Unexpected WAV format'
            count=f.getnframes()
            if not 0<count<=24000*180:return 'Empty or oversized segment'
            data=f.readframes(count)
            if len(data)!=2*count:return 'Truncated segment'
        samples=np.frombuffer(data,dtype='<i2').astype(np.float32)/32768
        if not has_speech(text):
            if len(samples)>24000*.5:return 'Excessive punctuation-only pause'
            return None
        checked_speech(samples,text,trim=False,max_gap=max_gap,strict_edges=True)
        if check_artifacts:artifact_check(samples)
    except (OSError,ValueError,wave.Error,EOFError) as exc:return 'Suspicious audio: '+str(exc)
    return None
,text[max(start,match.start()-32):match.start()])
            word=previous.group(1) if previous else ''
            if word.lower() in _TITLE_ABBREVIATIONS:continue
            if len(word)==1 and word.isupper() and next_char.isupper():continue
            if re.search(r'(?:[A-Za-z]\.){2,}, never modify saved narration script.
_PUNCT=str.maketrans({'—':', ','–':', ','…':'...','“':'"','”':'"','‘':"'",'’':"'",'\u00a0':' ','\u202f':' '})
def spoken_text(text):
    return re.sub(r'\s+',' ',unicodedata.normalize('NFC',text).translate(_PUNCT)).strip()

def sound_stats(samples,rate=24000):
    import numpy as np
    a=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not a.size or not np.isfinite(a).all():raise SpeechQualityError('Empty or non-finite waveform')
    step=max(1,round(rate*.02))
    pad=(-len(a))%step
    blocks=np.pad(a,(0,pad)).reshape(-1,step)
    rms=np.sqrt(np.mean(blocks*blocks,axis=1))
    # Absolute -48dBFS floor with a conservative relative noise threshold.
    threshold=max(10**(-48/20),float(rms.max())*.012)
    active=np.flatnonzero(rms>=threshold)
    if not active.size:raise SpeechQualityError('Speech engine returned silent audio')
    first,last=int(active[0]),int(active[-1])
    longest=0;run=0
    for v in rms[first:last+1]:
        if v<threshold:run+=1;longest=max(longest,run)
        else:run=0
    return {'first':first*step,'last':min(len(a),(last+1)*step),'active_seconds':len(active)*step/rate,'internal_gap':longest*step/rate,'seconds':len(a)/rate,'leading':first*step/rate,'trailing':max(0,len(a)-(last+1)*step)/rate,'peak':float(np.max(np.abs(a)))}

DEFAULT_GAP=1.0
DEFAULT_RETRIES=5
QUALITY_REVISION=5

def verification_passes(cfg):
    return max(2,min(4,int(cfg.get('verification_passes',2))))

def quality_options(cfg):
    return max(.6,min(2.,float(cfg.get('silence_limit',DEFAULT_GAP)))),max(1,min(20,int(cfg.get('quality_retries',DEFAULT_RETRIES))))

def checked_speech(samples,text,rate=24000,trim=True,max_gap=1.35,strict_edges=False):
    import numpy as np
    a=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not has_speech(text):
        # Explicit short punctuation-only pause, never accidentally invoke an empty model.
        return np.zeros(round(.10*rate),dtype=np.float32)
    stats=sound_stats(a,rate)
    # A short, conservative floor catches gross truncation, not individual missing words.
    letters=sum(unicodedata.category(c)[0] in 'LN' for c in text)
    if stats['active_seconds']<max(.035,min(.75,letters*.012)):
        raise SpeechQualityError(f"Suspiciously little speech ({stats['active_seconds']:.2f}s, {letters} letters/digits)")
    if stats['internal_gap']>max_gap:
        raise SpeechQualityError(f"Suspicious internal silence ({stats['internal_gap']:.2f}s)")
    if strict_edges and max(stats['leading'],stats['trailing'])>max_gap:
        raise SpeechQualityError(f"Excessive boundary silence ({stats['leading']:.2f}s leading, {stats['trailing']:.2f}s trailing)")
    if trim:
        # Retain small padding and all audible samples; only trim leading/trailing silence.
        first=max(0,stats['first']-round(.07*rate));last=min(len(a),stats['last']+round(.12*rate))
        a=a[first:last]
    return a

def retry_pieces(text):
    """Split only at a genuine word boundary; never drop letters."""
    candidates=[m.start() for m in re.finditer(r'\s+',text) if has_speech(text[:m.start()]) and has_speech(text[m.end():])]
    if not candidates:return []
    pos=min(candidates,key=lambda i:abs(i-len(text)/2))
    return [text[:pos].strip(),text[pos:].strip()]


def artifact_check(samples,rate=24000):
    """Reject gross signal faults, not ordinary voiced vowels or expressive speech."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not x.size or not np.isfinite(x).all():raise SpeechQualityError('Non-finite or empty audio')
    peak=float(np.max(np.abs(x)))
    if peak<1e-6:raise SpeechQualityError('Silent audio')
    if abs(float(x.mean()))>max(.025,peak*.22):raise SpeechQualityError('Excessive DC offset')
    # Detect a sustained flat-top waveform rather than isolated high samples.
    if len(x)>rate//5:
        near=(np.abs(x)>.90)&(np.abs(x)>=peak*.995)
        flat=near[1:]&near[:-1]&(np.abs(np.diff(x))<.00005)
        if float(flat.mean())>.025:raise SpeechQualityError('Sustained clipping / flat-top distortion')
    # A buzz has a sustained nearly invariant dominant spectrum; allow vowels
    # and sibilants unless a narrow-band signal persists for >1.4 seconds.
    step=rate//10
    if len(x)>=step*15:
        frames=x[:len(x)//step*step].reshape(-1,step)
        power=np.abs(np.fft.rfft(frames*np.hanning(step),axis=1))**2
        total=power.sum(axis=1)+1e-12
        bins=power.argmax(axis=1)
            # Hann-window tones spread to neighboring bins, so also check 3 bins.
        center=np.arange(len(bins))
        concentration=(power[center,np.maximum(0,bins-1)]+power[center,bins]+power[center,np.minimum(power.shape[1]-1,bins+1)])/total
        run=0;previous=-100
        for bin_id,ratio,energy in zip(bins,concentration,total):
            if ratio>.985 and energy>1e-3 and abs(int(bin_id)-previous)<=1:run+=1
            else:run=1 if ratio>.985 and energy>1e-3 else 0
            previous=int(bin_id)
            if run>=15:raise SpeechQualityError('Sustained narrow-band buzz / stuck tone')

def acoustic_features(samples,rate=24000):
    """Compact 40 ms log spectral/energy features; no ASR or model downloads."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32).reshape(-1)
    # 40 ms hop, 40 ms frame. Cap comparison to 400 frames (16 s) per phrase.
    step=max(1,rate//25)
    x=np.pad(x,(0,(-len(x))%step))
    frames=x.reshape(-1,step)
    if len(frames)>400:raise SpeechQualityError('Phrase too long for bounded duplicate comparison; split and retry')
    rms=np.sqrt(np.mean(frames*frames,axis=1))
    power=np.abs(np.fft.rfft(frames*np.hanning(step),axis=1))**2
    edges=np.unique(np.clip(np.round(np.geomspace(1,power.shape[1],17)).astype(int),1,power.shape[1]))
    bands=np.stack([power[:,a:b].sum(axis=1) for a,b in zip(edges[:-1],edges[1:])],axis=1)
    bands=np.log1p(100*bands/(bands.sum(axis=1,keepdims=True)+1e-9))
    bands/=np.maximum(np.linalg.norm(bands,axis=1,keepdims=True),1e-6)
    active=rms>=max(.004,float(rms.max())*.012)
    return bands.astype(np.float32),active

def compare_takes(a,b,rate=24000,strict=False):
    """Time-warped acoustic comparison. Report suspicious unmatched intervals.
    Allows natural timing/pitch changes; it cannot establish word identity.
    """
    import numpy as np
    sa,sb=sound_stats(a,rate),sound_stats(b,rate)
    ratio=min(sa['active_seconds'],sb['active_seconds'])/max(sa['active_seconds'],sb['active_seconds'])
    duration=min(sa['seconds'],sb['seconds'])/max(sa['seconds'],sb['seconds'])
    if min(ratio,duration)<.69:
        return False,1-min(ratio,duration),f'duration/activity disagreement ({sa["seconds"]:.2f}s vs {sb["seconds"]:.2f}s)'
    fa,va=acoustic_features(a,rate);fb,vb=acoustic_features(b,rate)
    n,m=len(fa),len(fb)
    # Identical waveforms still undergo absolute quality checks. eSpeak can be deterministic.
    if n==m and np.array_equal(a,b):return True,0.,'identical waveform'
    cost=np.clip(1-fa@fb.T,0,1)
    cost=np.where(va[:,None]!=vb[None,:],.72,cost)
    cost=np.where(~va[:,None]&~vb[None,:],.02,cost)
    dp=np.full((n+1,m+1),np.inf,dtype=np.float32);dp[0,0]=0
    move=np.zeros((n+1,m+1),dtype=np.uint8)
    band=max(8,round(max(n,m)*.28))
    for i in range(1,n+1):
        center=round(i*m/n)
        for j in range(max(1,center-band),min(m,center+band)+1):
            choices=(dp[i-1,j-1],dp[i-1,j]+.10,dp[i,j-1]+.10)
            k=min(range(3),key=choices.__getitem__)
            dp[i,j]=choices[k]+cost[i-1,j-1];move[i,j]=k
    if not np.isfinite(dp[n,m]):return False,1.,'no alignment'
    i,j=n,m;path=[]
    while i and j:
        k=int(move[i,j]);path.append((i-1,j-1,k))
        if k!=2:i-=1
        if k!=1:j-=1
    path.reverse()
    if i or j or not path:return False,1.,'unmatched start or end'
    mean=float(np.mean([cost[i,j] for i,j,_ in path]))
    bad=run=0;run_start=None;worst=(0,0);horizontal=vertical=0;stretch=0
    for i,j,k in path:
        horizontal=horizontal+1 if k==2 else 0;vertical=vertical+1 if k==1 else 0
        stretch=max(stretch,horizontal,vertical)
        if (va[i] or vb[j]) and cost[i,j]>.48:
            if not run:run_start=(i,j)
            run+=1
            if run>bad:bad=run;worst=run_start
        else:run=0
    # Conservative thresholds avoid flagging normal stochastic Piper prosody.
    agreed=mean<(.28 if strict else .32) and bad<(9 if strict else 12) and stretch<(12 if strict else 16)
    score=mean+max(0,bad-5)*.02+max(0,stretch-7)*.01+(1-ratio)*.3
    detail=f'acoustic error {mean:.3f}; mismatch {bad*hop:.2f}s near {worst[0]*hop:.2f}s/{worst[1]*hop:.2f}s; timing stretch {stretch*hop:.2f}s'
    return agreed,score,detail

def consensus(text,render,passes,max_gap,extra=2):
    """Generate independent takes sequentially; accept only a mutually agreeing group.
    Keep a single complete candidate; do not splice unaligned phonemes.
    """
    import itertools
    takes=[];pairs={};last=None
    target=max(2,min(4,int(passes)))
    quorum=max(2,target//2+1)
    for attempt in range(target+max(0,min(3,extra))):
        try:
            x=checked_speech(render(text),text,max_gap=max_gap,strict_edges=True)
            artifact_check(x)
            for i,y in enumerate(takes):
                result=compare_takes(y,x,strict=target>=3);pairs[i,len(takes)]=result
                if not result[0]:print('Duplicate disagreement:',result[2],';',repr(text[:80]),flush=True)
            takes.append(x)
            if len(takes)<target:continue
            groups=[]
            for group in itertools.combinations(range(len(takes)),quorum):
                edges=[pairs[min(i,j),max(i,j)] for i,j in itertools.combinations(group,2)]
                if all(e[0] for e in edges):groups.append((sum(e[1] for e in edges),group))
            if groups:
                _,group=min(groups,key=lambda g:g[0])
                best=min(group,key=lambda i:sum(pairs[min(i,j),max(i,j)][1] for j in group if i!=j))
                print(f'Duplicate verification: {len(takes)} valid takes; {len(group)} agree.',flush=True)
                return takes[best]
            last=SpeechQualityError('Independent takes disagree; possible missing speech')
        except (ValueError,RuntimeError) as exc:
            last=exc
            print(f'Rejected duplicate take {attempt+1}: {exc}',flush=True)
    raise SpeechQualityError('Duplicate comparison failed: '+str(last)) from last

def join_checked(pieces,rate=24000,gap=.06):
    """Use short controlled pauses, and gentle fades to avoid boundary clicks."""
    import numpy as np
    out=[]
    for x in pieces:
        x=np.asarray(x,dtype=np.float32).reshape(-1).copy()
        n=min(round(rate*.004),len(x)//2)
        if n:
            ramp=np.linspace(0,1,n,dtype=np.float32);x[:n]*=ramp;x[-n:]*=ramp[::-1]
        if out:out.append(np.zeros(round(rate*gap),dtype=np.float32))
        out.append(x)
    return np.concatenate(out) if out else np.zeros(0,dtype=np.float32)

def clean_signal(samples):
    """Repair only isolated sample impulses and small DC bias; don't erase quiet speech."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32).reshape(-1).copy()
    if not x.size or not np.isfinite(x).all():raise SpeechQualityError('Invalid waveform')
    mean=float(x.mean())
    if .001<abs(mean)<=.02:x-=mean
    if len(x)>4:
        # A single near-full-scale sample with two quiet neighbors on either side
        # is a digital impulse, not a normal multi-sample phoneme.
        core=x[2:-2]
        mask=(np.abs(core)>.8)&(np.abs(x[1:-3])<.025)&(np.abs(x[3:-1])<.025)&(np.abs(x[:-4])<.025)&(np.abs(x[4:])<.025)
        if mask.any():
            core[mask]=(x[1:-3][mask]+x[3:-1][mask])*.5
            print(f'Repaired {int(mask.sum())} isolated digital impulse(s)',flush=True)
    return x

def verify_alternate_split(text,whole,render,max_gap):
    """Higher-quality modes: use differently segmented speech as an extra witness.
    If the whole phrase disagrees with independently verified subphrases, use
    the complete verified subphrase sequence, not an arbitrary waveform splice.
    """
    pieces=retry_pieces(text)
    if not pieces or len(text)<32:return whole
    if canonical(''.join(pieces))!=canonical(text):raise SpeechQualityError('Alternate split lost text')
    split=join_checked([consensus(piece,render,2,max_gap,extra=2) for piece in pieces])
    split=checked_speech(split,text,max_gap=max_gap,strict_edges=True)
    artifact_check(split)
    same,score,detail=compare_takes(whole,split)
    if same:return whole
    print('Alternate segmentation disagrees; keeping complete verified smaller phrases:',detail,flush=True)
    return split

def coverage_pieces(text,max_words=4):
    """Short independent word groups; never split a whitespace-delimited word.
    Keep punctuation, Unicode marks and original word order.
    """
    words=list(re.finditer(r'\S+',text))
    if len(words)<2:return [text]
    # Balance the groups so the last group is not an isolated word unless
    # the source itself is very short.
    groups=max(2,math.ceil(len(words)/max_words))
    cuts=[words[(i*len(words))//groups].start() for i in range(1,groups)]
    bounds=[0,*cuts,len(text)]
    pieces=[text[a:b].strip() for a,b in zip(bounds,bounds[1:])]
    # Never pass punctuation-only pieces to the speech consensus.
    merged=[];pending=''
    for piece in pieces:
        if not has_speech(piece):
            if merged:merged[-1]+=' '+piece
            else:pending+=' '+piece
        else:
            merged.append((pending+' '+piece).strip());pending=''
    if not merged:return [text]
    if canonical(''.join(merged))!=canonical(text):
        raise SpeechQualityError('Independent word-group split lost text')
    return merged

def verify_word_coverage(text,whole,render,max_gap,attempts):
    """Use different, short input contexts to catch shared omissions.
    This is acoustic evidence, not a transcript or a claim of exact recognition.
    """
    pieces=coverage_pieces(text)
    if len(pieces)<2:return whole
    reference=join_checked([consensus(piece,render,2,max_gap,extra=min(2,attempts-1)) for piece in pieces])
    reference=checked_speech(reference,text,max_gap=max_gap,strict_edges=True)
    artifact_check(reference)
    same,score,detail=compare_takes(whole,reference,strict=True)
    if same:return whole
    print('Independent word-group reference disagrees; retaining the verified complete group sequence:',detail,flush=True)
    return reference

def render_checked(text,render,fallback=None,depth=0,*,attempts=DEFAULT_RETRIES,max_gap=DEFAULT_GAP,passes=1,word_coverage=False):
    """Retry the same phrase, then split at word boundaries; validate every result.
    Bounded retries prevent an endless loop on an unsupported language or broken voice.
    """
    import numpy as np
    if not has_speech(text):return np.zeros(2400,dtype=np.float32)
    def verified(engine):
        if passes>=2:
            chosen=consensus(text,engine,passes,max_gap,extra=min(2,attempts-1))
            if word_coverage:return verify_word_coverage(text,chosen,engine,max_gap,attempts)
            if passes>=3 and depth==0:return verify_alternate_split(text,chosen,engine,max_gap)
            return chosen
        return checked_speech(engine(text),text,max_gap=max_gap,strict_edges=True)
    last=None
    for attempt in range(max(1,attempts) if passes==1 else min(2,attempts)):
        try:
            audio=verified(render)
            if attempt:print(f'Speech quality recovered on attempt {attempt+1}: {text[:80]!r}',flush=True)
            return audio
        except (SpeechQualityError,ValueError,RuntimeError) as exc:
            last=exc
            print(f'Speech quality retry {attempt+1}/{attempts}: {exc}; text: {text[:100]!r}',flush=True)
            # Try whole phrase twice, then isolate smaller phrases to save CPU time.
            if attempt>=1 and depth<3 and retry_pieces(text):break
    pieces=retry_pieces(text) if depth<3 else []
    if pieces:
        if canonical(''.join(pieces))!=canonical(text):raise SpeechQualityError('Retry split lost text')
        try:
            result=join_checked([render_checked(piece,render,fallback,depth+1,attempts=attempts,max_gap=max_gap,passes=passes,word_coverage=word_coverage) for piece in pieces])
            return checked_speech(result,text,max_gap=max_gap,strict_edges=True)
        except SpeechQualityError as exc:
            last=exc
            # If a partial repair failed, try the entire phrase again, not a partial result.
            for attempt in range(max(0,attempts-2) if passes==1 else 1):
                try:return verified(render)
                except (SpeechQualityError,ValueError,RuntimeError) as exc:last=exc
    if fallback is not None:
        for attempt in range(min(3,attempts)):
            try:
                print('Trying explicitly enabled native eSpeak backup:',repr(text[:100]),flush=True)
                return verified(fallback)
            except (SpeechQualityError,ValueError,RuntimeError) as exc:last=exc
    raise SpeechQualityError('Speech quality retries exhausted; passage not saved. '+str(last)) from last

def file_issue(path,text,max_gap=DEFAULT_GAP,check_artifacts=False):
    """Validate saved PCM after quantization, including valid-sized silent files."""
    import wave,numpy as np
    try:
        with wave.open(str(path),'rb') as f:
            if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(1,2,24000):return 'Unexpected WAV format'
            count=f.getnframes()
            if not 0<count<=24000*180:return 'Empty or oversized segment'
            data=f.readframes(count)
            if len(data)!=2*count:return 'Truncated segment'
        samples=np.frombuffer(data,dtype='<i2').astype(np.float32)/32768
        if not has_speech(text):
            if len(samples)>24000*.5:return 'Excessive punctuation-only pause'
            return None
        checked_speech(samples,text,trim=False,max_gap=max_gap,strict_edges=True)
        if check_artifacts:artifact_check(samples)
    except (OSError,ValueError,wave.Error,EOFError) as exc:return 'Suspicious audio: '+str(exc)
    return None
,text[max(start,end-16):end]) and next_char.islower():continue
            if word.lower() in _OTHER_ABBREVIATIONS and (next_char.islower() or next_char.isdigit()):continue
        if next_char.islower() and (len(terminal)<len(token) or terminal in ('...','…')):
            continue
        piece=text[start:end].strip()
        if piece:yield piece
        start=end
    tail=text[start:].strip()
    if tail:yield tail

# Normalize typography only for synthesis, never modify saved narration script.
_PUNCT=str.maketrans({'—':', ','–':', ','…':'...','“':'"','”':'"','‘':"'",'’':"'",'\u00a0':' ','\u202f':' '})
def spoken_text(text):
    return re.sub(r'\s+',' ',unicodedata.normalize('NFC',text).translate(_PUNCT)).strip()

def sound_stats(samples,rate=24000):
    import numpy as np
    a=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not a.size or not np.isfinite(a).all():raise SpeechQualityError('Empty or non-finite waveform')
    step=max(1,round(rate*.02))
    pad=(-len(a))%step
    blocks=np.pad(a,(0,pad)).reshape(-1,step)
    rms=np.sqrt(np.mean(blocks*blocks,axis=1))
    # Absolute -48dBFS floor with a conservative relative noise threshold.
    threshold=max(10**(-48/20),float(rms.max())*.012)
    active=np.flatnonzero(rms>=threshold)
    if not active.size:raise SpeechQualityError('Speech engine returned silent audio')
    first,last=int(active[0]),int(active[-1])
    longest=0;run=0
    for v in rms[first:last+1]:
        if v<threshold:run+=1;longest=max(longest,run)
        else:run=0
    return {'first':first*step,'last':min(len(a),(last+1)*step),'active_seconds':len(active)*step/rate,'internal_gap':longest*step/rate,'seconds':len(a)/rate,'leading':first*step/rate,'trailing':max(0,len(a)-(last+1)*step)/rate,'peak':float(np.max(np.abs(a)))}

DEFAULT_GAP=1.0
DEFAULT_RETRIES=5
QUALITY_REVISION=5

def verification_passes(cfg):
    return max(2,min(4,int(cfg.get('verification_passes',2))))

def quality_options(cfg):
    return max(.6,min(2.,float(cfg.get('silence_limit',DEFAULT_GAP)))),max(1,min(20,int(cfg.get('quality_retries',DEFAULT_RETRIES))))

def checked_speech(samples,text,rate=24000,trim=True,max_gap=1.35,strict_edges=False):
    import numpy as np
    a=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not has_speech(text):
        # Explicit short punctuation-only pause, never accidentally invoke an empty model.
        return np.zeros(round(.10*rate),dtype=np.float32)
    stats=sound_stats(a,rate)
    # A short, conservative floor catches gross truncation, not individual missing words.
    letters=sum(unicodedata.category(c)[0] in 'LN' for c in text)
    if stats['active_seconds']<max(.035,min(.75,letters*.012)):
        raise SpeechQualityError(f"Suspiciously little speech ({stats['active_seconds']:.2f}s, {letters} letters/digits)")
    if stats['internal_gap']>max_gap:
        raise SpeechQualityError(f"Suspicious internal silence ({stats['internal_gap']:.2f}s)")
    if strict_edges and max(stats['leading'],stats['trailing'])>max_gap:
        raise SpeechQualityError(f"Excessive boundary silence ({stats['leading']:.2f}s leading, {stats['trailing']:.2f}s trailing)")
    if trim:
        # Retain small padding and all audible samples; only trim leading/trailing silence.
        first=max(0,stats['first']-round(.07*rate));last=min(len(a),stats['last']+round(.12*rate))
        a=a[first:last]
    return a

def retry_pieces(text):
    """Split only at a genuine word boundary; never drop letters."""
    candidates=[m.start() for m in re.finditer(r'\s+',text) if has_speech(text[:m.start()]) and has_speech(text[m.end():])]
    if not candidates:return []
    pos=min(candidates,key=lambda i:abs(i-len(text)/2))
    return [text[:pos].strip(),text[pos:].strip()]


def artifact_check(samples,rate=24000):
    """Reject gross signal faults, not ordinary voiced vowels or expressive speech."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not x.size or not np.isfinite(x).all():raise SpeechQualityError('Non-finite or empty audio')
    peak=float(np.max(np.abs(x)))
    if peak<1e-6:raise SpeechQualityError('Silent audio')
    if abs(float(x.mean()))>max(.025,peak*.22):raise SpeechQualityError('Excessive DC offset')
    # Detect a sustained flat-top waveform rather than isolated high samples.
    if len(x)>rate//5:
        near=(np.abs(x)>.90)&(np.abs(x)>=peak*.995)
        flat=near[1:]&near[:-1]&(np.abs(np.diff(x))<.00005)
        if float(flat.mean())>.025:raise SpeechQualityError('Sustained clipping / flat-top distortion')
    # A buzz has a sustained nearly invariant dominant spectrum; allow vowels
    # and sibilants unless a narrow-band signal persists for >1.4 seconds.
    step=rate//10
    if len(x)>=step*15:
        frames=x[:len(x)//step*step].reshape(-1,step)
        power=np.abs(np.fft.rfft(frames*np.hanning(step),axis=1))**2
        total=power.sum(axis=1)+1e-12
        bins=power.argmax(axis=1)
            # Hann-window tones spread to neighboring bins, so also check 3 bins.
        center=np.arange(len(bins))
        concentration=(power[center,np.maximum(0,bins-1)]+power[center,bins]+power[center,np.minimum(power.shape[1]-1,bins+1)])/total
        run=0;previous=-100
        for bin_id,ratio,energy in zip(bins,concentration,total):
            if ratio>.985 and energy>1e-3 and abs(int(bin_id)-previous)<=1:run+=1
            else:run=1 if ratio>.985 and energy>1e-3 else 0
            previous=int(bin_id)
            if run>=15:raise SpeechQualityError('Sustained narrow-band buzz / stuck tone')

def acoustic_features(samples,rate=24000):
    """Compact 40 ms log spectral/energy features; no ASR or model downloads."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32).reshape(-1)
    # 40 ms hop, 40 ms frame. Cap comparison to 400 frames (16 s) per phrase.
    step=max(1,rate//25)
    x=np.pad(x,(0,(-len(x))%step))
    frames=x.reshape(-1,step)
    if len(frames)>400:raise SpeechQualityError('Phrase too long for bounded duplicate comparison; split and retry')
    rms=np.sqrt(np.mean(frames*frames,axis=1))
    power=np.abs(np.fft.rfft(frames*np.hanning(step),axis=1))**2
    edges=np.unique(np.clip(np.round(np.geomspace(1,power.shape[1],17)).astype(int),1,power.shape[1]))
    bands=np.stack([power[:,a:b].sum(axis=1) for a,b in zip(edges[:-1],edges[1:])],axis=1)
    bands=np.log1p(100*bands/(bands.sum(axis=1,keepdims=True)+1e-9))
    bands/=np.maximum(np.linalg.norm(bands,axis=1,keepdims=True),1e-6)
    active=rms>=max(.004,float(rms.max())*.012)
    return bands.astype(np.float32),active

def compare_takes(a,b,rate=24000,strict=False):
    """Time-warped acoustic comparison. Report suspicious unmatched intervals.
    Allows natural timing/pitch changes; it cannot establish word identity.
    """
    import numpy as np
    sa,sb=sound_stats(a,rate),sound_stats(b,rate)
    ratio=min(sa['active_seconds'],sb['active_seconds'])/max(sa['active_seconds'],sb['active_seconds'])
    duration=min(sa['seconds'],sb['seconds'])/max(sa['seconds'],sb['seconds'])
    if min(ratio,duration)<.69:
        return False,1-min(ratio,duration),f'duration/activity disagreement ({sa["seconds"]:.2f}s vs {sb["seconds"]:.2f}s)'
    fa,va=acoustic_features(a,rate);fb,vb=acoustic_features(b,rate)
    n,m=len(fa),len(fb)
    # Identical waveforms still undergo absolute quality checks. eSpeak can be deterministic.
    if n==m and np.array_equal(a,b):return True,0.,'identical waveform'
    cost=np.clip(1-fa@fb.T,0,1)
    cost=np.where(va[:,None]!=vb[None,:],.72,cost)
    cost=np.where(~va[:,None]&~vb[None,:],.02,cost)
    dp=np.full((n+1,m+1),np.inf,dtype=np.float32);dp[0,0]=0
    move=np.zeros((n+1,m+1),dtype=np.uint8)
    band=max(8,round(max(n,m)*.28))
    for i in range(1,n+1):
        center=round(i*m/n)
        for j in range(max(1,center-band),min(m,center+band)+1):
            choices=(dp[i-1,j-1],dp[i-1,j]+.10,dp[i,j-1]+.10)
            k=min(range(3),key=choices.__getitem__)
            dp[i,j]=choices[k]+cost[i-1,j-1];move[i,j]=k
    if not np.isfinite(dp[n,m]):return False,1.,'no alignment'
    i,j=n,m;path=[]
    while i and j:
        k=int(move[i,j]);path.append((i-1,j-1,k))
        if k!=2:i-=1
        if k!=1:j-=1
    path.reverse()
    if i or j or not path:return False,1.,'unmatched start or end'
    mean=float(np.mean([cost[i,j] for i,j,_ in path]))
    bad=run=0;run_start=None;worst=(0,0);horizontal=vertical=0;stretch=0
    for i,j,k in path:
        horizontal=horizontal+1 if k==2 else 0;vertical=vertical+1 if k==1 else 0
        stretch=max(stretch,horizontal,vertical)
        if (va[i] or vb[j]) and cost[i,j]>.48:
            if not run:run_start=(i,j)
            run+=1
            if run>bad:bad=run;worst=run_start
        else:run=0
    # Conservative thresholds avoid flagging normal stochastic Piper prosody.
    agreed=mean<(.28 if strict else .32) and bad<(9 if strict else 12) and stretch<(12 if strict else 16)
    score=mean+max(0,bad-5)*.02+max(0,stretch-7)*.01+(1-ratio)*.3
    detail=f'acoustic error {mean:.3f}; mismatch {bad*hop:.2f}s near {worst[0]*hop:.2f}s/{worst[1]*hop:.2f}s; timing stretch {stretch*hop:.2f}s'
    return agreed,score,detail

def consensus(text,render,passes,max_gap,extra=2):
    """Generate independent takes sequentially; accept only a mutually agreeing group.
    Keep a single complete candidate; do not splice unaligned phonemes.
    """
    import itertools
    takes=[];pairs={};last=None
    target=max(2,min(4,int(passes)))
    quorum=max(2,target//2+1)
    for attempt in range(target+max(0,min(3,extra))):
        try:
            x=checked_speech(render(text),text,max_gap=max_gap,strict_edges=True)
            artifact_check(x)
            for i,y in enumerate(takes):
                result=compare_takes(y,x,strict=target>=3);pairs[i,len(takes)]=result
                if not result[0]:print('Duplicate disagreement:',result[2],';',repr(text[:80]),flush=True)
            takes.append(x)
            if len(takes)<target:continue
            groups=[]
            for group in itertools.combinations(range(len(takes)),quorum):
                edges=[pairs[min(i,j),max(i,j)] for i,j in itertools.combinations(group,2)]
                if all(e[0] for e in edges):groups.append((sum(e[1] for e in edges),group))
            if groups:
                _,group=min(groups,key=lambda g:g[0])
                best=min(group,key=lambda i:sum(pairs[min(i,j),max(i,j)][1] for j in group if i!=j))
                print(f'Duplicate verification: {len(takes)} valid takes; {len(group)} agree.',flush=True)
                return takes[best]
            last=SpeechQualityError('Independent takes disagree; possible missing speech')
        except (ValueError,RuntimeError) as exc:
            last=exc
            print(f'Rejected duplicate take {attempt+1}: {exc}',flush=True)
    raise SpeechQualityError('Duplicate comparison failed: '+str(last)) from last

def join_checked(pieces,rate=24000,gap=.06):
    """Use short controlled pauses, and gentle fades to avoid boundary clicks."""
    import numpy as np
    out=[]
    for x in pieces:
        x=np.asarray(x,dtype=np.float32).reshape(-1).copy()
        n=min(round(rate*.004),len(x)//2)
        if n:
            ramp=np.linspace(0,1,n,dtype=np.float32);x[:n]*=ramp;x[-n:]*=ramp[::-1]
        if out:out.append(np.zeros(round(rate*gap),dtype=np.float32))
        out.append(x)
    return np.concatenate(out) if out else np.zeros(0,dtype=np.float32)

def clean_signal(samples):
    """Repair only isolated sample impulses and small DC bias; don't erase quiet speech."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32).reshape(-1).copy()
    if not x.size or not np.isfinite(x).all():raise SpeechQualityError('Invalid waveform')
    mean=float(x.mean())
    if .001<abs(mean)<=.02:x-=mean
    if len(x)>4:
        # A single near-full-scale sample with two quiet neighbors on either side
        # is a digital impulse, not a normal multi-sample phoneme.
        core=x[2:-2]
        mask=(np.abs(core)>.8)&(np.abs(x[1:-3])<.025)&(np.abs(x[3:-1])<.025)&(np.abs(x[:-4])<.025)&(np.abs(x[4:])<.025)
        if mask.any():
            core[mask]=(x[1:-3][mask]+x[3:-1][mask])*.5
            print(f'Repaired {int(mask.sum())} isolated digital impulse(s)',flush=True)
    return x

def verify_alternate_split(text,whole,render,max_gap):
    """Higher-quality modes: use differently segmented speech as an extra witness.
    If the whole phrase disagrees with independently verified subphrases, use
    the complete verified subphrase sequence, not an arbitrary waveform splice.
    """
    pieces=retry_pieces(text)
    if not pieces or len(text)<32:return whole
    if canonical(''.join(pieces))!=canonical(text):raise SpeechQualityError('Alternate split lost text')
    split=join_checked([consensus(piece,render,2,max_gap,extra=2) for piece in pieces])
    split=checked_speech(split,text,max_gap=max_gap,strict_edges=True)
    artifact_check(split)
    same,score,detail=compare_takes(whole,split)
    if same:return whole
    print('Alternate segmentation disagrees; keeping complete verified smaller phrases:',detail,flush=True)
    return split

def coverage_pieces(text,max_words=4):
    """Short independent word groups; never split a whitespace-delimited word.
    Keep punctuation, Unicode marks and original word order.
    """
    words=list(re.finditer(r'\S+',text))
    if len(words)<2:return [text]
    # Balance the groups so the last group is not an isolated word unless
    # the source itself is very short.
    groups=max(2,math.ceil(len(words)/max_words))
    cuts=[words[(i*len(words))//groups].start() for i in range(1,groups)]
    bounds=[0,*cuts,len(text)]
    pieces=[text[a:b].strip() for a,b in zip(bounds,bounds[1:])]
    # Never pass punctuation-only pieces to the speech consensus.
    merged=[];pending=''
    for piece in pieces:
        if not has_speech(piece):
            if merged:merged[-1]+=' '+piece
            else:pending+=' '+piece
        else:
            merged.append((pending+' '+piece).strip());pending=''
    if not merged:return [text]
    if canonical(''.join(merged))!=canonical(text):
        raise SpeechQualityError('Independent word-group split lost text')
    return merged

def verify_word_coverage(text,whole,render,max_gap,attempts):
    """Use different, short input contexts to catch shared omissions.
    This is acoustic evidence, not a transcript or a claim of exact recognition.
    """
    pieces=coverage_pieces(text)
    if len(pieces)<2:return whole
    reference=join_checked([consensus(piece,render,2,max_gap,extra=min(2,attempts-1)) for piece in pieces])
    reference=checked_speech(reference,text,max_gap=max_gap,strict_edges=True)
    artifact_check(reference)
    same,score,detail=compare_takes(whole,reference,strict=True)
    if same:return whole
    print('Independent word-group reference disagrees; retaining the verified complete group sequence:',detail,flush=True)
    return reference

def render_checked(text,render,fallback=None,depth=0,*,attempts=DEFAULT_RETRIES,max_gap=DEFAULT_GAP,passes=1,word_coverage=False):
    """Retry the same phrase, then split at word boundaries; validate every result.
    Bounded retries prevent an endless loop on an unsupported language or broken voice.
    """
    import numpy as np
    if not has_speech(text):return np.zeros(2400,dtype=np.float32)
    def verified(engine):
        if passes>=2:
            chosen=consensus(text,engine,passes,max_gap,extra=min(2,attempts-1))
            if word_coverage:return verify_word_coverage(text,chosen,engine,max_gap,attempts)
            if passes>=3 and depth==0:return verify_alternate_split(text,chosen,engine,max_gap)
            return chosen
        return checked_speech(engine(text),text,max_gap=max_gap,strict_edges=True)
    last=None
    for attempt in range(max(1,attempts) if passes==1 else min(2,attempts)):
        try:
            audio=verified(render)
            if attempt:print(f'Speech quality recovered on attempt {attempt+1}: {text[:80]!r}',flush=True)
            return audio
        except (SpeechQualityError,ValueError,RuntimeError) as exc:
            last=exc
            print(f'Speech quality retry {attempt+1}/{attempts}: {exc}; text: {text[:100]!r}',flush=True)
            # Try whole phrase twice, then isolate smaller phrases to save CPU time.
            if attempt>=1 and depth<3 and retry_pieces(text):break
    pieces=retry_pieces(text) if depth<3 else []
    if pieces:
        if canonical(''.join(pieces))!=canonical(text):raise SpeechQualityError('Retry split lost text')
        try:
            result=join_checked([render_checked(piece,render,fallback,depth+1,attempts=attempts,max_gap=max_gap,passes=passes,word_coverage=word_coverage) for piece in pieces])
            return checked_speech(result,text,max_gap=max_gap,strict_edges=True)
        except SpeechQualityError as exc:
            last=exc
            # If a partial repair failed, try the entire phrase again, not a partial result.
            for attempt in range(max(0,attempts-2) if passes==1 else 1):
                try:return verified(render)
                except (SpeechQualityError,ValueError,RuntimeError) as exc:last=exc
    if fallback is not None:
        for attempt in range(min(3,attempts)):
            try:
                print('Trying explicitly enabled native eSpeak backup:',repr(text[:100]),flush=True)
                return verified(fallback)
            except (SpeechQualityError,ValueError,RuntimeError) as exc:last=exc
    raise SpeechQualityError('Speech quality retries exhausted; passage not saved. '+str(last)) from last

def file_issue(path,text,max_gap=DEFAULT_GAP,check_artifacts=False):
    """Validate saved PCM after quantization, including valid-sized silent files."""
    import wave,numpy as np
    try:
        with wave.open(str(path),'rb') as f:
            if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(1,2,24000):return 'Unexpected WAV format'
            count=f.getnframes()
            if not 0<count<=24000*180:return 'Empty or oversized segment'
            data=f.readframes(count)
            if len(data)!=2*count:return 'Truncated segment'
        samples=np.frombuffer(data,dtype='<i2').astype(np.float32)/32768
        if not has_speech(text):
            if len(samples)>24000*.5:return 'Excessive punctuation-only pause'
            return None
        checked_speech(samples,text,trim=False,max_gap=max_gap,strict_edges=True)
        if check_artifacts:artifact_check(samples)
    except (OSError,ValueError,wave.Error,EOFError) as exc:return 'Suspicious audio: '+str(exc)
    return None
