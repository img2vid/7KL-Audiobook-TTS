# SPDX-License-Identifier: GPL-3.0-only
import os, tempfile, unittest, json, pickle, zipfile
from pathlib import Path
import numpy as np
import wide_languages as w
class WideTests(unittest.TestCase):
    def test_catalog(self):
        self.assertGreaterEqual(len(w.CATALOG),7225)
        self.assertGreater(len(w.nearest('ben',{'hin','eng','tam'})),0)
        self.assertEqual(w.native_espeak('eng',{'en-us','en','hi'}),'en')
    def test_routes(self):
        cfg={'target':'ben','engine':'piper','lang':'en','language_mode':'native'}
        with self.assertRaises(ValueError):w.route(cfg,'eng',{'en','bn'})
        cfg['language_mode']='hybrid';self.assertEqual(w.route(cfg,'eng',{'en','bn'}),('hybrid','bn'))
        cfg['language_mode']='transphone';self.assertEqual(w.route(cfg,'eng',{'en'}),('transphone',None))
        cfg.update(engine='espeak',language_mode='native');self.assertEqual(w.route(cfg,'eng',{'en','bn'}),('native','bn'))
    def test_wide_surrogate(self):
        self.assertEqual(w.broad_tag('ben',{'ben','eng'},'বাংলা')[0],'ben')
        self.assertEqual(w.broad_tag('aaa',{'eng','swh'},'hello')[0],'swh')
        self.assertEqual(w.route({'target':'aaa','engine':'piper','language_mode':'transphone-wide'},'eng',{}),('transphone-wide',None))
    def test_lexicon(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'rules.json';p.write_text(json.dumps({'words':{'hi':'haɪ'},'rules':{'sh':'ʃ','a':'a'}}),encoding='utf-8')
            lex=w.Lexicon(p);self.assertEqual(lex.phonemize('hi sha'),'haɪ ʃa')
            with self.assertRaises(ValueError):lex.word('unknown')
    def test_phones(self):
        self.assertEqual(w.compatible_phones('haɪ',{'h':1,'a':2,'ɪ':3}),list('haɪ'))
        with self.assertRaises(ValueError):w.compatible_phones('Ж',{'a':1})
    def test_pickle_rejects_globals(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'model.pt'
            with zipfile.ZipFile(p,'w') as z:z.writestr('data/data.pkl',pickle.dumps(os.system))
            with self.assertRaises(pickle.UnpicklingError):w.read_checkpoint(p)
    def test_real_model_when_enabled(self):
        if os.environ.get('SEVENKL_TEST_G2P')!='1':self.skipTest('Network model test not enabled')
        with tempfile.TemporaryDirectory() as t:
            w.download_model(t);m=w.G2P(w.model_folder(t))
            self.assertEqual(len(m.tags),239)
            tag=m.select_tag('eng');self.assertEqual(tag,'eng')
            word=m.word('hello',tag);self.assertGreater(len(word),1);print('G2P hello:',word,flush=True)
            related=m.select_tag('ben');self.assertIn(related,m.tags)
            print('G2P Bengali tag:',related,flush=True)
            print('G2P Bengali:',m.word('বাংলা',related),flush=True)
            reachable=sum(bool(w.nearest(code,m.tags,1)) for code in w.CATALOG)
            print('Related or trained G2P coverage:',reachable,'/',len(w.CATALOG),flush=True)
            self.assertGreater(reachable,1000)
if __name__=='__main__':unittest.main()
