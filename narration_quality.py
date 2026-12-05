# SPDX-License-Identifier: GPL-3.0-only
"""Bounded, loss-aware text segmentation and conservative speech checks.
Quality heuristics catch silence/truncation, not linguistic correctness.
"""
import re, unicodedata, math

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
    words={m.start() for m in re.finditer(r'\s+',text)}
    start=0
    while start<len(text):
        maximum=min(start+limit,len(text))
        phrase=[i for i in ends if start<i<=maximum]
        if clauses and phrase:
            # Separate each clause so one silent sentence cannot hide in another.
            end=min(phrase)
        elif maximum==len(text):end=maximum
        else:
            candidates=[i for i in phrase if i-start>=limit//3]
            if candidates:end=max(candidates)
            else:
                boundaries=[i for i in words if start<i<=maximum]
                if boundaries:end=max(boundaries)
                else:
                    # If inside a very long unbroken word/script, keep marks/joiners with base where possible.
                    end=maximum
                    while end>start+1 and end<len(text) and (unicodedata.category(text[end]).startswith('M') or text[end] in '\u200c\u200d' or text[end-1] in '\u200c\u200d'):end-=1
        part=text[start:end].strip()
        if part:yield part
        start=end
        while start<len(text) and text[start].isspace():start+=1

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

def render_checked(text,render,fallback=None,depth=0,*,attempts=DEFAULT_RETRIES,max_gap=DEFAULT_GAP):
    """Retry the same phrase, then split at word boundaries; validate every result.
    Bounded retries prevent an endless loop on an unsupported language or broken voice.
    """
    import numpy as np
    if not has_speech(text):return np.zeros(2400,dtype=np.float32)
    last=None
    for attempt in range(max(1,attempts)):
        try:
            audio=checked_speech(render(text),text,max_gap=max_gap,strict_edges=True)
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
            result=np.concatenate([render_checked(piece,render,fallback,depth+1,attempts=attempts,max_gap=max_gap) for piece in pieces])
            return checked_speech(result,text,max_gap=max_gap,strict_edges=True)
        except SpeechQualityError as exc:
            last=exc
            # If a partial repair failed, try the entire phrase again, not a partial result.
            for attempt in range(max(0,attempts-2)):
                try:return checked_speech(render(text),text,max_gap=max_gap,strict_edges=True)
                except (SpeechQualityError,ValueError,RuntimeError) as exc:last=exc
    if fallback is not None:
        for attempt in range(min(3,attempts)):
            try:
                print('Trying explicitly enabled native eSpeak backup:',repr(text[:100]),flush=True)
                return checked_speech(fallback(text),text,max_gap=max_gap,strict_edges=True)
            except (SpeechQualityError,ValueError,RuntimeError) as exc:last=exc
    raise SpeechQualityError('Speech quality retries exhausted; passage not saved. '+str(last)) from last

def file_issue(path,text,max_gap=DEFAULT_GAP):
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
    except (OSError,ValueError,wave.Error,EOFError) as exc:return 'Suspicious audio: '+str(exc)
    return None
