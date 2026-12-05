# SPDX-License-Identifier: GPL-3.0-only
import unittest,tempfile,shutil,os,contextlib
from pathlib import Path
import numpy as np
from worker import chunks,safe_audio,espeak_audio,make_synth,voice_path,DEFAULT_VOICE
import audiobook as a,production as p
class Tests(unittest.TestCase):
    def test_chunks(self):
        for text in ('বাংলা ভাষায় লেখা। '*100,'日本語の文章。'*100,'Hello world. '*100):
            parts=list(chunks(text,100));self.assertTrue(all(0<len(x)<=100 for x in parts));self.assertEqual(''.join(''.join(parts).split()),''.join(text.split()))
    def test_normalize_resample(self):
        x=safe_audio(np.array([.1,2.,-.5]*1000),22050);self.assertEqual(len(x),round(3000*24000/22050));self.assertLessEqual(np.max(np.abs(x)),.971)
        with self.assertRaises(ValueError):safe_audio([0,0],24000)
    @unittest.skipUnless(shutil.which('espeak-ng') or shutil.which('espeak') or os.name=='nt','eSpeak unavailable')
    def test_espeak_real(self):
        x=espeak_audio('This is a test of audiobook narration.',{'lang':'en','duration':1});self.assertGreater(len(x),24000);self.assertGreater(np.std(x),.001)
    def test_piper_real_if_bundled(self):
        try:voice_path(DEFAULT_VOICE)
        except FileNotFoundError:self.skipTest('Voice not staged')
        x=make_synth({'engine':'piper','piper_voice':DEFAULT_VOICE,'duration':1,'chunk':150},1)('This is a test of audiobook narration.')
        self.assertGreater(len(x),24000);self.assertGreater(np.std(x),.001)
    def test_migrate(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'book.txt';src.write_text('Hello world. '*30);folder=root/'book';folder.mkdir()
            a.create_project(folder,src,dict(chunk=100,part_chars=1000,encoding='utf-8',format='wav',gap=.1,bitrate=64,title='Test',author='Test'))
            a.render(folder,lambda t,i:np.ones(480)*.1)
            p.change_voice(folder,{'engine':'espeak','lang':'en'})
            self.assertEqual(a.status(folder)['done'],0);self.assertEqual(a.status(folder)['config']['engine'],'espeak')
            self.assertGreater(a.status(folder)['total'],0)
if __name__=='__main__':unittest.main()
