# SPDX-License-Identifier: GPL-3.0-only
import contextlib, tempfile, unittest, zipfile, json
from pathlib import Path
import numpy as np
import audiobook as a

class BookTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.folder=self.root/'book';self.folder.mkdir();self.src=self.root/'text.txt'
        self.text=('বাংলা ভাষায় লেখা। 日本語の文章。 Hello world. தமிழில் எழுதலாம்.\n'*60)
        self.src.write_text(self.text,encoding='utf-8')
        self.cfg=dict(chunk=100,part_chars=1000,encoding='utf-8-sig',format='wav',gap=.01,bitrate=64,title='Test Book',author='Test Author')
    def tearDown(self):self.tmp.cleanup()
    def init(self):a.create_project(self.folder,self.src,self.cfg)
    def fake(self,text,i):return np.sin(np.arange(480)*.05)*.1
    def test_split(self):
        pieces=list(a.split_text(self.text,100));self.assertTrue(all(0<len(p)<=100 for p in pieces));self.assertEqual(''.join(''.join(pieces).split()),''.join(self.text.split()))
    def test_resume_after_failure_and_session_limit(self):
        self.init();seen=[]
        def fail(text,i):
            if i==4:raise RuntimeError('simulated interruption')
            seen.append(i);return self.fake(text,i)
        with self.assertRaises(RuntimeError):a.render(self.folder,fail)
        self.assertEqual(a.status(self.folder)['done'],3)
        # source is no longer needed after import
        self.src.unlink()
        a.render(self.folder,lambda t,i:(seen.append(i),self.fake(t,i))[1],stop_after=2)
        self.assertEqual(a.status(self.folder)['done'],5)
        a.render(self.folder,lambda t,i:(seen.append(i),self.fake(t,i))[1]);s=a.status(self.folder)
        self.assertEqual(seen,list(range(1,s['total']+1)));self.assertEqual(s['done'],s['total']);self.assertEqual(s['exports'],s['parts'])
        self.assertTrue((self.folder/'audio'/'playlist.m3u8').is_file())
        a.render(self.folder,lambda t,i:self.fail('completed segment synthesized again'))
    def test_orphan_and_missing(self):
        self.init();a.write_segment(a.segment_path(self.folder,1),self.fake('',1))
        seen=[];a.render(self.folder,lambda t,i:(seen.append(i),self.fake(t,i))[1]);self.assertNotIn(1,seen)
        a.segment_path(self.folder,2).unlink();seen=[];a.render(self.folder,lambda t,i:(seen.append(i),self.fake(t,i))[1]);self.assertEqual(seen,[2])
    def test_lock(self):
        with a.project_lock(self.folder):
            with self.assertRaises(RuntimeError):
                with a.project_lock(self.folder):pass
    def test_mp3_m4b(self):
        self.cfg['format']='mp3';self.init();a.render(self.folder,self.fake);a.merge_book(self.folder)
        self.assertGreater((self.folder/'audio'/'Audiobook.m4b').stat().st_size,0)
    def test_m4b_parts(self):
        self.cfg['format']='m4b';self.init();a.render(self.folder,self.fake);a.merge_book(self.folder)
        self.assertGreater((self.folder/'audio'/'Audiobook.m4b').stat().st_size,0)
    def test_docx(self):
        p=self.root/'book.docx'
        with zipfile.ZipFile(p,'w') as z:z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Hello</w:t></w:r></w:p><w:p><w:r><w:t>World</w:t></w:r></w:p></w:body></w:document>')
        self.assertEqual(list(a.sections(p))[0][1],'Hello\nWorld')
    def test_epub_order(self):
        p=self.root/'book.epub'
        with zipfile.ZipFile(p,'w') as z:
            z.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles></container>')
            z.writestr('OEBPS/book.opf','<package><manifest><item id="one" href="one.xhtml" media-type="application/xhtml+xml"/><item id="two" href="two.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="two"/><itemref idref="one"/></spine></package>')
            z.writestr('OEBPS/one.xhtml','<html><head><title>ignore</title></head><body><p>One</p></body></html>');z.writestr('OEBPS/two.xhtml','<p>Two</p>')
        self.assertEqual([t for _,t in a.sections(p)],['Two','One'])
    def test_large_import(self):
        self.src.write_text('Long book paragraph. '*200000,encoding='utf-8');self.cfg.update(chunk=350,part_chars=12000);self.init();self.assertGreater(a.status(self.folder)['total'],10000)
if __name__=='__main__':unittest.main()
