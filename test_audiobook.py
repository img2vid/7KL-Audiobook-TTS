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
    def test_sentence_import_ignores_character_limit_and_read_blocks(self):
        long_sentence='Mary '+('walked through the garden, ' * 1500)+'and came home.'
        self.src.write_text('Dr. Smith arrived. '+long_sentence+' She read a book.',encoding='utf-8')
        self.init()
        with contextlib.closing(a.connect(self.folder)) as c:
            rows=[r[0] for r in c.execute('SELECT text FROM chunks ORDER BY id')]
        self.assertEqual(rows,['Dr. Smith arrived.',long_sentence,'She read a book.'])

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
    def test_pause_on_reused_audio_and_resume(self):
        self.init()
        self.assertFalse(a.render(self.folder,self.fake,stop_after=1))
        pause=self.root/'pause';pause.touch()
        self.assertFalse(a.render(self.folder,lambda *_:self.fail('paused worker rendered a segment'),pause_file=pause))
        self.assertEqual(a.status(self.folder)['done'],1)
        self.assertTrue(a.render(self.folder,self.fake))
    def test_lock(self):
        with a.project_lock(self.folder):
            with self.assertRaises(RuntimeError):
                with a.project_lock(self.folder):pass
    def test_open_empty_folder_then_import(self):
        folder=self.root/'Unicode # বাংলা'
        folder.mkdir()
        with self.assertRaises(FileNotFoundError):
            a.connect(folder)
        self.assertFalse((folder/'book.sqlite3').exists())
        a.create_project(folder,self.src,self.cfg)
        self.assertGreater(a.status(folder)['total'],0)

    def test_subtitle_dialogue_and_metadata(self):
        vtt=self.root/'book.vtt'
        vtt.write_text('WEBVTT\nLanguage: en\n\nNOTE editor note\nprivate description\n\n'
                       'STYLE\n::cue { color: red; }\n\nopening title\n'
                       '00:01.000 --> 00:02.000 align:start\n1984\n<i>Salt &amp; water</i>\n\n'
                       'scene two\n00:02.000 --> 00:03.000\n42\n',encoding='utf-8')
        self.assertEqual(list(a.sections(vtt))[0][1],'1984\nSalt & water\n42')
        srt=self.root/'book.srt'
        srt.write_text('1\n00:00:00,000 --> 00:00:01,000\n2026\n\n'
                       '2\n00:00:01,000 --> 00:00:02,000\n2027\n',encoding='utf-8')
        self.assertEqual(list(a.sections(srt))[0][1],'2026\n2027')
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
            z.writestr('OEBPS/one.xhtml','<html><head><title>ignore</title></head><body><p>One</p></body></html>');z.writestr('OEBPS/two.xhtml','<p>Two</p>'.encode('utf-16'))
        self.assertEqual([t for _,t in a.sections(p)],['Two','One'])
    def test_fb2_narrates_poems_in_body_order(self):
        book=self.root/'poetry.fb2'
        book.write_text('<FictionBook><description><annotation><p>Catalog blurb</p></annotation></description>'
                        '<body><section><title><p>A poem</p></title><subtitle>Winter</subtitle>'
                        '<poem><stanza><v>First <emphasis>line</emphasis></v><v>Second line</v></stanza>'
                        '<text-author>Poet</text-author></poem><p>End.</p></section></body></FictionBook>',
                        encoding='utf-8')
        self.assertEqual(list(a.sections(book))[0][1],'A poem\nWinter\nFirst line\nSecond line\nPoet\nEnd.')
    def test_large_import(self):
        self.src.write_text('Long book paragraph. '*200000,encoding='utf-8');self.cfg.update(chunk=350,part_chars=12000);self.init();self.assertGreater(a.status(self.folder)['total'],10000)
if __name__=='__main__':unittest.main()
