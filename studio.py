# SPDX-License-Identifier: GPL-3.0-only
"""Book production workspace, using the existing worker and project format."""
import json
from pathlib import Path
from PyQt5.QtCore import Qt,QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import *
import production as p
import audiobook as a

class Studio:
    def build_studio(self):
        self.loaded_segment=None
        f=self.tab('Library');self.library=QListWidget();f.addRow('Recent project folders',self.library)
        self.button(f,'Open selected project',self.library_open);self.button(f,'Remember current project',self.library_add);self.button(f,'Remove selected from library (does not delete files)',self.library_remove)
        self.button(f,'Choose existing project',self.library_choose);self.button(f,'New book setup',lambda:self.tabs.setCurrentIndex(self.tab_ids['Audiobook studio']))
        self.library_file=self.data_dir/'library.json';self.library_load()
        f=self.tab('Script editor');self.search=QLineEdit();f.addRow('Search text',self.search);self.filter=self.combo(f,'Render status',['All','Pending','Rendered']);self.offset=0
        self.button(f,'Search / refresh',lambda:self.editor_load(0));self.page_info=QLabel();f.addRow(self.page_info)
        self.segment_table=QTableWidget(0,5);self.segment_table.setHorizontalHeaderLabels(['ID','Part','Section','Audio','Text']);self.segment_table.setSelectionBehavior(QAbstractItemView.SelectRows);self.segment_table.setEditTriggers(QAbstractItemView.NoEditTriggers);self.segment_table.horizontalHeader().setStretchLastSection(True);self.segment_table.setMinimumHeight(245);f.addRow(self.segment_table)
        self.segment_table.itemSelectionChanged.connect(lambda:self.safe(self.editor_select));bar=QHBoxLayout();self.button(bar,'Previous 100',lambda:self.editor_load(max(0,self.offset-100)));self.button(bar,'Next 100',lambda:self.editor_load(self.offset+100));f.addRow(bar)
        self.ed_id=self.num(f,'Segment ID',1,1,2147483647);self.button(f,'Load segment by ID',self.editor_by_id);self.ed_text=self.text(f,'Narration script');self.ed_state=self.combo(f,'Review',['Unreviewed','Approved','Needs correction']);self.ed_note=self.text(f,'Proofreading note');self.button(f,'Save text edit (invalidates affected audio)',self.editor_save);self.button(f,'Save review status and note',self.editor_review);self.button(f,'Listen to segment WAV',self.editor_play);self.button(f,'Regenerate this segment on next resume',self.editor_reset)
        self.find=self.line(f,'Find / pronunciation');self.repl=self.line(f,'Replace with');self.regex=self.check(f,'Use regular expression');self.button(f,'Preview replacement count',lambda:self.replace_text(True));self.button(f,'Apply replacement across book',lambda:self.replace_text(False))
        f=self.tab('Publishing');self.pub={};d=self.pub
        for key,label in [('title','Book title'),('author','Author'),('album','Album'),('narrator','Narrator'),('description','Description'),('genre','Genre'),('year','Publication year')]:d[key]=self.line(f,label,'Audiobook' if key=='genre' else '')
        d['format']=self.combo(f,'Audio format',list(p.FORMATS),'mp3');d['bitrate']=self.num(f,'Bitrate kbps',64,32,320,16);d['gap']=self.num(f,'Silence between segments (seconds)',.25,0.,10.,.05)
        self.button(f,'Load project metadata and output settings',self.pub_load);self.button(f,'Save output settings (keeps segment audio)',self.pub_save);self.button(f,'Re-export finished parts without TTS',lambda:self.book_task('reexport'));self.button(f,'Merge into chapter-marked M4B',self.book_merge)
        self.part_id=self.num(f,'Part number',1,1,2147483647);self.part_name=self.line(f,'Custom chapter / part name');self.button(f,'Save part title',self.part_save)
        self.button(f,'Open exported audio folder',self.book_open);self.button(f,'Open project folder',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.book_folder()))))
        f=self.tab('Quality & backup');self.health=QLabel('Select a project and refresh.');self.health.setWordWrap(True);f.addRow(self.health);self.button(f,'Refresh project statistics and disk usage',self.health_refresh)
        self.button(f,'Generate integrity / text quality report (CSV)',lambda:self.file_task('audit','csv'))
        self.button(f,'Verify imported script against original book',self.verify_original)
        self.button(f,'Repair suspicious audio (then Resume)',self.repair_suspect)
        for fmt,label in [('txt','Plain text script'),('csv','Segment spreadsheet CSV'),('srt','SRT timed transcript'),('vtt','WebVTT timed transcript')]:self.button(f,'Export '+label,lambda fmt=fmt:self.file_task('transcript',fmt))
        self.button(f,'Backup complete project ZIP (includes audio)',lambda:self.file_task('backup','zip',True));self.button(f,'Backup database only (text and settings)',lambda:self.file_task('backup','zip',False))
        self.button(f,'Restore backup instructions',lambda:QMessageBox.information(self,'Restore','Extract a trusted backup into a new folder and open that folder in Library. A database-only backup will regenerate missing audio. Custom checkpoints and reference recordings must be restored separately.'))
    def no_job(self):
        if self.process:raise RuntimeError('Finish or pause the active job before editing this project.')
    def library_load(self):
        self.library.clear()
        self.library_error=''
        try:
            paths=json.loads(self.library_file.read_text(encoding='utf-8'))
            if not isinstance(paths,list) or not all(isinstance(p,str) for p in paths):
                raise ValueError('Expected a list of project folders')
            self.library.addItems(paths)
        except FileNotFoundError:pass
        except (OSError,ValueError) as exc:
            self.library_error=f'Could not load recent projects: {exc}. Use Choose existing project to reopen a book.'
    def library_store(self):
        with a.atomic_output(self.library_file) as tmp:
            tmp.write_text(json.dumps([self.library.item(i).text() for i in range(self.library.count())],ensure_ascii=False),encoding='utf-8')
    def library_add(self,folder=None):
        path=str(folder or self.book_folder())
        if not (Path(path)/'book.sqlite3').is_file():raise ValueError('Import a book first')
        if not self.library.findItems(path,Qt.MatchExactly):self.library.addItem(path);self.library_store()
    def library_remove(self):
        i=self.library.currentRow()
        if i>=0:self.library.takeItem(i);self.library_store()
    def library_choose(self):
        self.no_job();path=QFileDialog.getExistingDirectory(self,'Choose project folder',str(self.data_dir))
        if path:self.select_project(path);self.library_add()
    def library_open(self):
        self.no_job();item=self.library.currentItem()
        if item:self.select_project(item.text())
    def select_project(self,path):
        if not (Path(path)/'book.sqlite3').exists():raise ValueError('No audiobook database in this folder')
        self.book['folder'].setText(path);self.book_status();self.tabs.setCurrentIndex(self.tab_ids['Audiobook studio'])
        self.loaded_segment=None
        self.segment_table.setRowCount(0);self.ed_text.clear();self.ed_note.clear();self.page_info.clear()
        self.pub_load()
    def editor_load(self,offset):
        total,rows=p.rows(self.book_folder(),self.search.text(),self.filter.currentText(),offset)
        if offset>=total and offset: return
        self.offset=offset;self.segment_table.setRowCount(len(rows))
        for n,r in enumerate(rows):
            for col,val in enumerate((r['id'],r['part'],r['section'],'Rendered' if r['frames'] else 'Pending',r['text'])):self.segment_table.setItem(n,col,QTableWidgetItem(str(val)))
        self.page_info.setText(f'{offset+1 if total else 0}–{offset+len(rows)} of {total:,} matching segments')
    def editor_select(self):
        row=self.segment_table.currentRow()
        if row>=0 and self.segment_table.item(row,0):self.ed_id.setValue(int(self.segment_table.item(row,0).text()));self.editor_by_id()
    def editor_by_id(self):
        self.no_job();import contextlib
        folder=self.book_folder();segment=self.ed_id.value()
        with contextlib.closing(a.connect(folder)) as c:r=c.execute('SELECT text FROM chunks WHERE id=?',(segment,)).fetchone()
        if not r:raise ValueError('Unknown segment ID')
        state,note=p.review(folder,segment)
        self.ed_text.setPlainText(r[0]);self.ed_state.setCurrentText(state);self.ed_note.setPlainText(note)
        self.loaded_segment=(folder,segment)
    def require_loaded_segment(self):
        self.no_job()
        if self.loaded_segment!=(self.book_folder(),self.ed_id.value()):
            raise ValueError('Load the selected segment before saving its text or review.')
    def editor_save(self):
        self.require_loaded_segment()
        if QMessageBox.question(self,'Edit segment','Discard affected rendered audio and save this text?')==QMessageBox.Yes:p.edit(self.book_folder(),self.ed_id.value(),self.ed_text.toPlainText());self.editor_load(self.offset);self.book_status()
    def editor_review(self):
        self.require_loaded_segment();p.review(self.book_folder(),self.ed_id.value(),self.ed_state.currentText(),self.ed_note.toPlainText())
    def editor_reset(self):
        self.no_job()
        if QMessageBox.question(self,'Regenerate segment','Discard this segment and its affected export?')==QMessageBox.Yes:p.reset(self.book_folder(),self.ed_id.value());self.editor_load(self.offset);self.book_status()
    def editor_play(self):
        path=a.segment_path(self.book_folder(),self.ed_id.value())
        if not a.wav_frames(path):raise ValueError('Segment is not rendered')
        self.last=str(path);self.play()
    def replace_text(self,dry):
        self.no_job();args=(self.book_folder(),self.find.text(),self.repl.text(),self.regex.isChecked());count,n=p.replace(*args,dry=True)
        if dry:QMessageBox.information(self,'Replacement preview',f'{n} matches across {count} segments');return
        if QMessageBox.question(self,'Replace',f'Change {count} segments and discard affected audio?')==QMessageBox.Yes:p.replace(*args);self.editor_load(0);self.book_status()
    def pub_load(self):
        s=a.status(self.book_folder())
        if not s:raise ValueError('Select a project')
        defaults={'genre':'Audiobook','format':'mp3','bitrate':64,'gap':.25}
        for k,w in self.pub.items():
            val=s['config'].get(k,defaults.get(k,''))
            if isinstance(w,QComboBox):w.setCurrentText(str(val))
            elif isinstance(w,QLineEdit):w.setText(str(val))
            else:w.setValue(val)
    def pub_save(self):
        self.no_job()
        if QMessageBox.question(self,'Export settings','Replace existing exports on next re-export? Raw segments are retained.')==QMessageBox.Yes:p.update_export(self.book_folder(),self.values(self.pub));self.book_status()
    def part_save(self):
        self.no_job();p.rename_part(self.book_folder(),self.part_id.value(),self.part_name.text());self.book_status()
    def health_refresh(self):
        self.no_job();s=p.summary(self.book_folder());self.health.setText(f"{s['characters']:,} characters · {s['segments']:,} segments · {s['reviewed']:,} approved\n{s['seconds']/3600:.2f} hours rendered · {s['disk_bytes']/1e9:.2f} GB project size · {s['free_bytes']/1e9:.2f} GB free")
    def book_task(self,action,**kw):self.start('book_'+action,dict(folder=str(self.book_folder()),**kw))
    def file_task(self,action,fmt,include=True):
        path=QFileDialog.getSaveFileName(self,'Save '+action,str(self.data_dir/(action+'.'+fmt)))[0]
        if path:self.book_task(action,output=str(Path(path).with_suffix('.'+fmt)),fmt=fmt,include_audio=include)

    def verify_original(self):
        self.no_job()
        state=a.status(self.book_folder())
        if not state:raise ValueError('Select an imported project')
        source=state['config'].get('source','')
        if not Path(source).is_file():
            source=QFileDialog.getOpenFileName(self,'Select original book')[0]
            if not source:return
        self.book_task('verify_source',source=source)

    def repair_suspect(self):
        self.no_job()
        if QMessageBox.question(self,'Repair audio','Scan all rendered segments for silence, unusually short audio or damage. Suspect audio and affected exports will be discarded; the script and healthy segments are retained. Back up first if needed. Continue?')==QMessageBox.Yes:
            self.book_task('repair')
