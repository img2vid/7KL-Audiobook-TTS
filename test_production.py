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
    def test_playlist_retains_finished_parts(self):
        a.render(self.folder,self.fake)
        p.reset(self.folder,1)
        playlist=(self.folder/'audio'/'playlist.m3u8').read_text(encoding='utf-8')
        self.assertNotIn('Part-00001.wav',playlist)
        self.assertIn('Part-00002.wav',playlist)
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
    def test_originals_and_failed_exports_survive(self):
        from unittest.mock import patch
        source=self.root/'book.txt'
        original=source.read_bytes()
        for action in (lambda:p.transcript(self.folder,source,'txt'),
                       lambda:p.inspect(self.folder,source), lambda:p.backup(self.folder,source)):
            with self.assertRaisesRegex(ValueError,'original book'):action()
            self.assertEqual(source.read_bytes(),original)
        out=self.root/'previous.srt'
        out.write_text('Previous export')
        with self.assertRaisesRegex(ValueError,'Finish rendering'):
            p.transcript(self.folder,out,'srt')
        self.assertEqual(out.read_text(),'Previous export')
        a.render(self.folder,self.fake)
        with patch('production.timestamp',side_effect=OSError('disk full')),self.assertRaises(OSError):
            p.transcript(self.folder,out,'srt')
        self.assertEqual(out.read_text(),'Previous export')

    def test_failed_voice_change_and_unchanged_settings_keep_audio(self):
        import worker
        from unittest.mock import Mock, patch
        a.render(self.folder,self.fake)
        state=a.status(self.folder)
        original=a.segment_path(self.folder,1).read_bytes()
        p.review(self.folder,1,'Approved','Reviewed')
        with patch.object(worker,'make_synth',return_value=Mock(side_effect=ValueError('voice failed'))):
            with self.assertRaisesRegex(ValueError,'voice failed'):
                worker.run(dict(kind='book_change_voice',folder=self.folder,config={'engine':'espeak'}))
        p.update_export(self.folder,{'title':state['config']['title']})
        p.rename_part(self.folder,1,'Part 1')
        self.assertEqual(a.status(self.folder),state)
        self.assertEqual(a.segment_path(self.folder,1).read_bytes(),original)
        self.assertEqual(p.review(self.folder,1),('Approved','Reviewed'))

    def test_audit_and_repair_use_project_silence_limit(self):
        from narration_quality import DEFAULT_GAP
        from test_narration_quality import tone
        folder=self.root/'quiet-book'
        src=self.root/'line.txt';src.write_text('One passage with a pause.',encoding='utf-8')
        cfg=dict(a.status(self.folder)['config'],engine='piper',silence_limit=1.8,verification_passes=2)
        a.create_project(folder,src,cfg)
        samples=np.concatenate([tone(),np.zeros(round((DEFAULT_GAP+.4)*a.RATE)),tone()])
        a.render(folder,lambda t,i:samples,verify_audio=True,consensus_verified=True)
        report=self.root/'quality.csv'
        self.assertEqual(p.inspect(folder,report),0)
        self.assertEqual(p.repair_audio(folder),0)
        # A different plausible waveform with the same length has lost its verification.
        a.write_segment(a.segment_path(folder,1),-samples)
        self.assertEqual(p.inspect(folder,report),1)
        self.assertIn('verification',report.read_text(encoding='utf-8-sig'))
        self.assertEqual(p.repair_audio(folder),1)
        self.assertEqual(a.status(folder)['done'],0)

    def test_audit_and_repair_find_silent_export(self):
        a.render(self.folder,self.fake)
        dest=self.folder/'audio'/'Part-00001.wav'
        frames=a.wav_frames(dest)
        a.write_segment(dest,np.zeros(frames))
        self.assertEqual(p.inspect(self.folder,self.root/'audit.csv'),1)
        self.assertEqual(p.repair_audio(self.folder),0)
        self.assertFalse(dest.exists())
        p.reexport(self.folder)
        self.assertEqual(a.wav_frames(dest),frames)

    def test_wal_backup_includes_committed_edits(self):
        import zipfile
        with contextlib.closing(a.connect(self.folder)) as writer:
            writer.execute('PRAGMA journal_mode=WAL')
            writer.execute("UPDATE chunks SET text='Saved edit' WHERE id=1")
            writer.commit()
            target=self.root/'backup.zip'
            p.backup(self.folder,target,False)
            with zipfile.ZipFile(target) as archive:
                archive.extract('book.sqlite3',self.root/'restored')
            with contextlib.closing(a.connect(self.root/'restored')) as restored:
                self.assertEqual(restored.execute('SELECT text FROM chunks WHERE id=1').fetchone()[0],'Saved edit')
if __name__=='__main__':unittest.main()
