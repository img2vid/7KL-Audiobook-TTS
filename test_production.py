# SPDX-License-Identifier: GPL-3.0-only
import unittest,tempfile,contextlib
from pathlib import Path
import numpy as np
import audiobook as a
import production as p

class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.folder=self.root/'book';self.folder.mkdir();src=self.root/'book.txt';src.write_text('Hello world. '*100,encoding='utf-8');a.create_project(self.folder,src,dict(chunk=100,part_chars=300,encoding='utf-8-sig',format='wav',gap=.01,bitrate=64,title='Book',author='Author'))
    def tearDown(self):self.tmp.cleanup()
    def fake(self,t,i):return (np.sin(np.arange(24000,dtype=np.float32)*.05)*.1).astype(np.float32)
    def test_edit_invalidate(self):
        a.render(self.folder,self.fake);self.assertTrue(a.segment_path(self.folder,1).exists());p.review(self.folder,1,'Approved','ok');p.edit(self.folder,1,'Corrected text');self.assertFalse(a.segment_path(self.folder,1).exists());self.assertEqual(p.review(self.folder,1),('Unreviewed',''));seen=[];a.render(self.folder,lambda t,i:(seen.append(i),self.fake(t,i))[1]);self.assertEqual(seen,[1]);self.assertEqual(p.rows(self.folder,'Corrected')[0],1)
    def test_bulk_preview(self):
        n,m=p.replace(self.folder,'Hello','Hi',dry=True);self.assertGreater(n,0);self.assertGreater(m,0);self.assertEqual(p.rows(self.folder,'Hi')[0],0);p.replace(self.folder,'Hello','Hi');self.assertEqual(p.rows(self.folder,'Hi')[0],n)
    def test_pause(self):
        pause=self.root/'pause';pause.touch();a.render(self.folder,self.fake,pause_file=pause);self.assertEqual(a.status(self.folder)['done'],0);pause.unlink();a.render(self.folder,self.fake,stop_after=1);self.assertEqual(a.status(self.folder)['done'],1)
    def test_export_formats(self):
        a.render(self.folder,self.fake)
        for fmt in ('flac','ogg','opus','mp3','m4b'):
            p.update_export(self.folder,dict(format=fmt,title='New book',bitrate=64,gap=.01));p.reexport(self.folder);self.assertTrue((self.folder/'audio'/f'Part-00001.{fmt}').is_file());self.assertEqual(a.status(self.folder)['done'],a.status(self.folder)['total'])
        p.rename_part(self.folder,1,'First chapter');p.reexport(self.folder);a.merge_book(self.folder)
    def test_transcript_and_backup(self):
        a.render(self.folder,self.fake)
        for fmt in ('txt','csv','srt','vtt'):
            dest=self.root/('script.'+fmt);p.transcript(self.folder,dest,fmt);self.assertIn('Hello',dest.read_text(encoding='utf-8-sig'))
        p.backup(self.folder,self.root/'backup.zip');import zipfile
        with zipfile.ZipFile(self.root/'backup.zip') as z:self.assertIn('book.sqlite3',z.namelist());self.assertIsNone(z.testzip())
        self.assertEqual(p.inspect(self.folder,self.root/'audit.csv'),0);a.segment_path(self.folder,1).unlink();self.assertEqual(p.inspect(self.folder,self.root/'audit.csv'),1)
    def test_import_formats(self):
        s=self.root/'test.srt';s.write_text('1\n00:00:00,000 --> 00:00:01,000\n<i>Hello</i>\n');self.assertEqual(list(a.sections(s))[0][1],'Hello');s=self.root/'test.fb2';s.write_text('<FictionBook><body><section><p>Hello</p></section></body></FictionBook>');self.assertEqual(list(a.sections(s))[0][1],'Hello')
if __name__=='__main__':unittest.main()
