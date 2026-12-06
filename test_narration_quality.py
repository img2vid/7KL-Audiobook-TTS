# SPDX-License-Identifier: GPL-3.0-only
import contextlib, tempfile, unittest, os
from pathlib import Path
import numpy as np
import narration_quality as q
import audiobook as a, production as p
MOBY="Call me Ishmael. Some years ago—never mind how long precisely—having little or no money in my purse, and nothing particular to interest me on shore, I thought I would sail about a little and see the watery part of the world. It is a way I have of driving off the spleen and regulating the circulation. Whenever I find myself growing grim about the mouth; whenever it is a damp, drizzly November in my soul; whenever I find myself involuntarily pausing before coffin warehouses, and bringing up the rear of every funeral I meet; and especially whenever my hypos get such an upper hand of me, that it requires a strong moral principle to prevent me from deliberately stepping into the street, and methodically knocking people’s hats off—then, I account it high time to get to sea as soon as I can. This is my substitute for pistol and ball. With a philosophical flourish Cato throws himself upon his sword; I quietly take to the ship. There is nothing surprising in this. If they but knew it, almost all men in their degree, some time or other, cherish very nearly the same feelings towards the ocean with me."
def tone(seconds=.9):
    return (np.sin(np.arange(round(seconds*24000),dtype=np.float32)*.13)*.2).astype(np.float32)
def syllables(freqs=(160,540,1550,360,2200,750),length=.32):
    # Different spectral regions, with short natural gaps and gentle ramps.
    parts=[]
    for hz in freqs:
        t=np.arange(round(length*24000))/24000
        env=np.sin(np.pi*np.arange(len(t))/len(t))**.6
        parts.append((.18*env*(np.sin(2*np.pi*hz*t)+.25*np.sin(4*np.pi*hz*t))).astype(np.float32))
        parts.append(np.zeros(960,dtype=np.float32))
    return np.concatenate(parts)

class QualityTests(unittest.TestCase):
    def test_duplicate_comparison_and_vote(self):
        good=syllables();good2=syllables(length=.33)
        missing=syllables((160,540,360,750))
        self.assertTrue(q.compare_takes(good,good2)[0])
        self.assertFalse(q.compare_takes(good,missing)[0])
        takes=iter([missing,good,good2])
        picked=q.consensus('A longer sentence contains several distinct sounds.',lambda _:next(takes),2,1.)
        self.assertGreater(len(picked),len(missing))
    def test_default_native_coverage_detects_identical_missing_words(self):
        text='Mary had never really wanted to read books.'
        parts=q.coverage_pieces(text)
        self.assertEqual(parts,['Mary had never really','wanted to read books.'])
        self.assertEqual(q.canonical(''.join(parts)),q.canonical(text))
        missing=syllables((160,540))
        calls=[]
        def engine(piece):
            calls.append(piece)
            if piece==text:return missing.copy()
            if piece==parts[0]:return syllables((160,540,1550))
            if piece==parts[1]:return syllables((360,2200,750))
            self.fail('Unexpected input: '+piece)
        fixed=q.render_checked(text,engine,passes=2,word_coverage=True)
        self.assertGreater(len(fixed),len(missing)*2)
        self.assertEqual(calls,[text]*2+[parts[0]]*2+[parts[1]]*2)

    def test_word_groups_preserve_original_text(self):
        for text in (MOBY,'Mary had books.','বাংলা ভাষায় লেখা একটি সুন্দর গল্প।','one — two ! three','日本語の文章。','! hello world'):
            parts=q.coverage_pieces(text)
            self.assertEqual(q.canonical(''.join(parts)),q.canonical(text))
            self.assertTrue(all(q.has_speech(piece) for piece in parts))
            self.assertTrue(all(len(piece.split())<=4 for piece in parts if len(text.split())>=2))

    def test_whole_sentences_and_punctuation(self):
        text='Dr. Smith paid 3.50 dollars. "Wait!" she cried. '+('A long clause, with no stop; '*15)+'ends here. 次の文。続き。'
        pieces=list(q.split_sentences(text))
        self.assertEqual(pieces[:2],['Dr. Smith paid 3.50 dollars.','"Wait!" she cried.'])
        self.assertGreater(len(pieces[2]),250)
        self.assertEqual(pieces[3:],['次の文。','続き。'])
        self.assertEqual(q.canonical(''.join(pieces)),q.canonical(text))

    def test_whole_sentence_never_uses_fragment_as_output(self):
        from unittest.mock import patch
        text='Mary had never really wanted to read books.'
        calls=[]
        def engine(piece):
            calls.append(piece)
            if piece==text:return syllables((160,540))
            return syllables()
        with patch.object(q,'compare_takes',side_effect=lambda a,b,**kw:(len(a)==len(b),0.,'test mismatch')):
            with self.assertRaisesRegex(q.SpeechQualityError,'retry entire sentence'):
                q.render_checked(text,engine,passes=2,attempts=2,word_coverage=True,whole_sentence=True)
        self.assertEqual(calls.count(text),4)

    def test_long_sentence_comparison(self):
        x=np.tile(syllables(),10)
        self.assertTrue(q.compare_takes(x,x.copy())[0])

    def test_alternate_split_detects_shared_omission(self):
        text='A complete phrase contains enough distinct words.'
        whole=syllables((160,540))
        pieces=q.retry_pieces(text)
        calls=[]
        def engine(piece):
            calls.append(piece)
            self.assertIn(piece,pieces)
            return syllables((160,540,1550)) if piece==pieces[0] else syllables((360,2200,750))
        fixed=q.verify_alternate_split(text,whole,engine,1.)
        self.assertGreater(len(fixed),len(whole)*2)
        self.assertEqual(calls,[pieces[0]]*2+[pieces[1]]*2)
    def test_isolated_impulse_repair(self):
        x=np.zeros(24000,dtype=np.float32);x[1000]=.95
        fixed=q.clean_signal(x)
        self.assertAlmostEqual(float(fixed[1000]),0.,places=5)
        clean=syllables()
        self.assertTrue(np.allclose(q.clean_signal(clean),clean,atol=.002))
    def test_artifacts(self):
        with self.assertRaises(q.SpeechQualityError):q.artifact_check(tone(2))
        with self.assertRaises(q.SpeechQualityError):q.artifact_check(np.ones(24000)*.3)
        with self.assertRaises(q.SpeechQualityError):q.artifact_check(np.tile(np.r_[np.ones(100),-np.ones(100)],120))
        q.artifact_check(syllables())
    def test_proof_reuse_and_tamper(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);folder=root/'book';folder.mkdir();src=root/'text.txt'
            src.write_text('Hello world. '*30,encoding='utf-8')
            cfg=dict(chunk=100,part_chars=400,encoding='utf-8-sig',format='wav',gap=.15,bitrate=64,title='Book',author='Author',verification_passes=2)
            a.create_project(folder,src,cfg)
            a.render(folder,lambda text,i:syllables(),verify_audio=True,consensus_verified=True)
            a.render(folder,lambda text,i:self.fail('verified segment should be reused'),verify_audio=True,consensus_verified=True)
            a.write_segment(a.segment_path(folder,2),syllables((180,540,1550,360,2200,750)))
            calls=[]
            a.render(folder,lambda text,i:(calls.append(i),syllables())[1],verify_audio=True,consensus_verified=True)
            self.assertEqual(calls,[2])
            p.reset(folder,2)
            with contextlib.closing(a.connect(folder)) as c:
                self.assertIsNone(c.execute('SELECT * FROM quality_proof WHERE id=2').fetchone())

    def test_exact_text(self):
        for original in (MOBY,'বাংলা ভাষায় লেখা। '*80,'日本語の文章。'*100,'one '+'x'*300+' two', 'A short sentence. '+ 'word '*250):
            for limit in (50,100,120,150):
                for clauses in (True,False):
                    parts=list(q.split_preserving(original,limit,clauses))
                    self.assertEqual(q.canonical(''.join(parts)),q.canonical(original))
                    self.assertTrue(all(0<len(x)<=limit for x in parts))
        self.assertNotIn('precisely—having', [x for x in q.split_preserving(MOBY,120,True) if len(x)>120])
    def test_silence_and_retry(self):
        bad=np.concatenate([tone(),np.zeros(24000*4,dtype=np.float32),tone()])
        with self.assertRaises(q.SpeechQualityError):q.checked_speech(bad,'Hello world')
        trimmed=q.checked_speech(np.concatenate([np.zeros(24000*4),tone(),np.zeros(24000*4)]),'Hello world')
        self.assertLess(len(trimmed),24000*1.2)
        seen=[]
        def engine(t):
            seen.append(t)
            return bad if ' ' in t else tone()
        result=q.render_checked('Hello world',engine)
        self.assertEqual(seen,['Hello world','Hello world','Hello','world'])
        self.assertGreater(len(result),24000)
        with self.assertRaises(q.SpeechQualityError):q.render_checked('hello',lambda t:np.zeros(24000))
    def test_retry_same_phrase_and_boundary(self):
        bad=np.concatenate([tone(),np.zeros(4*24000,dtype=np.float32)])
        seen=[]
        def flaky(text):
            seen.append(text);return bad if len(seen)<3 else tone()
        x=q.render_checked('Hello',flaky,attempts=5)
        self.assertEqual(seen,['Hello']*3);self.assertGreater(len(x),10000)
    def test_automatic_resume_and_fresh_retry(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);folder=root/'book';folder.mkdir();src=root/'text.txt'
            src.write_text('Hello world. '*30,encoding='utf-8')
            cfg=dict(chunk=100,part_chars=400,encoding='utf-8-sig',format='wav',gap=.15,bitrate=64,title='Book',author='Author')
            a.create_project(folder,src,cfg)
            a.render(folder,lambda text,i:tone(),verify_audio=True)
            a.write_segment(a.segment_path(folder,2),np.zeros(21600,dtype=np.float32))
            calls=[]
            def flaky(text,i):
                calls.append(i);return np.zeros(21600,dtype=np.float32) if len(calls)==1 else tone()
            a.render(folder,flaky,verify_audio=True)
            self.assertEqual(calls,[2,2]);self.assertEqual(a.status(folder)['done'],a.status(folder)['total'])
            a.write_segment(a.segment_path(folder,2),np.zeros(21600,dtype=np.float32))
            with self.assertRaises(q.SpeechQualityError):a.render(folder,lambda text,i:np.zeros(21600),verify_audio=True)
            self.assertFalse(a.segment_path(folder,2).exists())
            self.assertEqual(a.status(folder)['done'],a.status(folder)['total']-1)
            self.assertEqual(a.status(folder)['exports'],a.status(folder)['parts']-1)
    def test_encoded_silence_same_duration(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'source.wav';mp3=root/'silent.mp3'
            signal=tone(3);a.write_segment(src,np.zeros(len(signal),dtype=np.float32))
            a.ffmpeg(['-i',src,'-c:a','libmp3lame',mp3])
            self.assertTrue(a.export_valid(mp3,len(signal)))
            self.assertFalse(a.export_valid(mp3,len(signal),lambda:iter([(signal*32767).astype('<i2').tobytes()])))
    def test_export_silence_comparison(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'test.wav';signal=tone(3)
            raw=(signal*32767).astype('<i2').tobytes()
            a.write_segment(path,np.zeros(len(signal),dtype=np.float32))
            self.assertTrue(a.export_valid(path,len(signal)))
            self.assertFalse(a.export_valid(path,len(signal),lambda:iter([raw])))
            a.write_segment(path,signal)
            self.assertTrue(a.export_valid(path,len(signal),lambda:iter([raw])))
            # Inverted speech has exactly the same energy envelope but different samples.
            a.write_segment(path,-signal)
            self.assertFalse(a.export_valid(path,len(signal),lambda:iter([raw])))
            planned=np.concatenate([tone(1),np.zeros(4*24000,dtype=np.float32),tone(1)])
            a.write_segment(path,planned)
            self.assertTrue(a.export_valid(path,len(planned),lambda:iter([(planned*32767).astype('<i2').tobytes()])))
    def test_repair_and_integrity(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);folder=root/'book';folder.mkdir();src=root/'text.txt';src.write_text(MOBY,encoding='utf-8')
            cfg=dict(chunk=150,part_chars=400,encoding='utf-8-sig',format='mp3',gap=.15,bitrate=64,title='Moby-Dick',author='Herman Melville')
            a.create_project(folder,src,cfg);self.assertTrue(p.verify_source(folder))
            a.render(folder,lambda t,i:tone())
            with contextlib.closing(a.connect(folder)) as c:
                first=c.execute('SELECT id,part,frames FROM chunks ORDER BY id LIMIT 1').fetchone()
                export=c.execute('SELECT filename FROM exports WHERE part=?',(first['part'],)).fetchone()[0]
            # A valid-sized but silent WAV used to be accepted.
            a.write_segment(a.segment_path(folder,first['id']),np.zeros(first['frames']))
            self.assertEqual(p.repair_audio(folder),1)
            self.assertFalse((folder/'audio'/export).exists())
            a.render(folder,lambda t,i:tone())
            # Nonempty corrupt output used to be treated as complete.
            dest=folder/'audio'/export;dest.write_bytes(b'not an mp3')
            a.render(folder,lambda t,i:self.fail('should reuse valid segments'))
            with contextlib.closing(a.connect(folder)) as c:
                expected=c.execute('SELECT frames FROM exports WHERE part=?',(first['part'],)).fetchone()[0]
            self.assertTrue(a.export_valid(dest,expected))
            self.assertGreater(dest.stat().st_size,100)
            p.edit(folder,first['id'],'Intentional edit');self.assertFalse(p.verify_source(folder))
    def test_real_moby_dick_if_bundled(self):
        import worker
        try:worker.voice_path(worker.DEFAULT_VOICE)
        except FileNotFoundError:self.skipTest('Starter voice not staged')
        cfg={'engine':'piper','piper_voice':worker.DEFAULT_VOICE,'target':'eng','language_mode':'native','duration':1,'chunk':150,'gap':.15}
        synth=worker.make_synth(cfg,1)
        parts=list(a.split_text(MOBY,150))
        audio=[]
        for piece in parts:
            x=synth(piece);stats=q.sound_stats(x)
            self.assertLess(stats['internal_gap'],1.35)
            self.assertLess(stats['leading'],.4);self.assertLess(stats['trailing'],.4)
            audio.append(x)
        self.assertEqual(q.canonical(''.join(parts)),q.canonical(MOBY))
        print('Moby-Dick regression:',len(parts),'segments;',sum(len(x) for x in audio)/24000,'seconds of checked audio',flush=True)
        self.assertGreater(sum(len(x) for x in audio)/24000,30)
if __name__=='__main__':unittest.main()
