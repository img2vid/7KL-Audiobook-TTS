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

def checked_speech(samples,text,rate=24000,trim=True):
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
    if stats['internal_gap']>1.35:
        raise SpeechQualityError(f"Suspicious internal silence ({stats['internal_gap']:.2f}s)")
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

def render_checked(text,render,fallback=None,depth=0):
    """Render and validate each phrase; retry smaller phrases, then explicit fallback.
    Every returned piece corresponds to all its original non-whitespace text.
    """
    import numpy as np
    if not has_speech(text):return np.zeros(2400,dtype=np.float32)
    try:return checked_speech(render(text),text)
    except (SpeechQualityError,ValueError,RuntimeError) as exc:
        print('Speech quality retry:',str(exc),'; text:',repr(text[:100]),flush=True)
        pieces=retry_pieces(text) if depth<3 else []
        if pieces:
            return np.concatenate([render_checked(piece,render,fallback,depth+1) for piece in pieces])
        if fallback is not None:
            print('Using explicitly enabled native eSpeak backup for:',repr(text[:100]),flush=True)
            return checked_speech(fallback(text),text)
        raise SpeechQualityError('Speech could not be safely rendered; segment not saved. '+str(exc)) from exc
