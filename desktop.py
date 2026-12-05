# SPDX-License-Identifier: GPL-3.0-only
"""Windows and Linux desktop front end; no model is loaded on the UI thread."""
import os, sys, re, json, tempfile, shlex, subprocess
from pathlib import Path
from PyQt5.QtCore import QProcess, Qt, QUrl, QProcessEnvironment, QTimer
from PyQt5.QtGui import QDesktopServices, QFont, QTextCursor, QIcon
from PyQt5.QtWidgets import *
from studio import Studio
from worker import languages, DEFAULT_VOICE
ROOT=Path(__file__).resolve().parent; UP=ROOT/'upstream'
DATA=Path(os.environ.get('TOUCAN_DATA',str(Path.home()/'ToucanDesktopData'))).resolve()
DATA.mkdir(parents=True,exist_ok=True)

class Window(QMainWindow, Studio):
    def __init__(self):
        super().__init__();self.setWindowTitle('7KL Audiobook TTS');self.resize(1150,850)
        self.data_dir=DATA;self.tab_ids={};self.langs=languages();self.process=None;self.jobfile=None;self.last=None;self.batch=[]
        main=QWidget();self.setCentralWidget(main);v=QVBoxLayout(main)
        top=QHBoxLayout(); title=QLabel('7KL Audiobook TTS');title.setFont(QFont('Segoe UI',20,QFont.Bold));top.addWidget(title);top.addStretch();top.addWidget(QLabel(f'{len(self.langs):,} eSpeak voices · Piper CPU'))
        v.addLayout(top);bar=QHBoxLayout();bar.addWidget(QLabel('CPU-only · no graphics accelerator'));bar.addWidget(QLabel('CPU threads'));self.threads=QSpinBox();self.threads.setRange(1,2);self.threads.setValue(2);bar.addWidget(self.threads);self.offline=QCheckBox('Offline (disable voice downloads)');self.offline.setChecked(True);bar.addWidget(self.offline);bar.addStretch();v.addLayout(bar)
        workspace=QHBoxLayout();self.navigation=QListWidget();self.navigation.setMaximumWidth(205);self.navigation.setMinimumWidth(160);workspace.addWidget(self.navigation);self.tabs=QTabWidget();self.tabs.tabBar().hide();workspace.addWidget(self.tabs,1);v.addLayout(workspace,4)
        self.audiobooks();self.build_studio();self.synthesis();self.tools();self.tabs.setCurrentIndex(0);self.navigation.setCurrentRow(0);self.navigation.currentRowChanged.connect(self.tabs.setCurrentIndex);self.tabs.currentChanged.connect(self.navigation.setCurrentRow)
        row=QHBoxLayout();self.status=QLabel('Ready');row.addWidget(self.status,1);self.pause_btn=QPushButton('Pause after segment');self.pause_btn.setEnabled(False);self.pause_btn.clicked.connect(lambda:self.safe(self.pause_book));row.addWidget(self.pause_btn);self.stop=QPushButton('Cancel running job');self.stop.setEnabled(False);self.stop.clicked.connect(self.cancel);row.addWidget(self.stop);self.button(row,'Play last WAV',self.play);self.button(row,'Stop playback',self.stop_play);self.button(row,'Open last output',self.open_last);self.button(row,'Save log',self.save_log);v.addLayout(row)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumBlockCount(15000);self.log.setFont(QFont('Consolas',10));v.addWidget(self.log,1)
    def tab(self,name):
        scroll=QScrollArea();scroll.setWidgetResizable(True);w=QWidget();scroll.setWidget(w);f=QFormLayout(w);f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow);self.tab_ids[name]=self.tabs.addTab(scroll,name);self.navigation.addItem(name);return f
    def button(self,layout,text,cb):
        b=QPushButton(text);b.clicked.connect(lambda: self.safe(cb));
        if isinstance(layout,QFormLayout):layout.addRow(b)
        else:layout.addWidget(b)
        return b
    def safe(self,cb):
        try:cb()
        except Exception as e: QMessageBox.critical(self,'7KL Audiobook TTS',str(e))
    def line(self,f,label,default='',mode=None):
        e=QLineEdit(default)
        if not mode:f.addRow(label,e);return e
        w=QWidget();r=QHBoxLayout(w);r.setContentsMargins(0,0,0,0);r.addWidget(e,1)
        def browse():
            if mode=='dir': p=QFileDialog.getExistingDirectory(self,label,e.text() or str(DATA))
            elif mode=='save': p=QFileDialog.getSaveFileName(self,label,e.text() or str(DATA))[0]
            else:p=QFileDialog.getOpenFileName(self,label,e.text() or str(DATA))[0]
            if p:e.setText(p)
        self.button(r,'Browse…',browse);f.addRow(label,w);return e
    def combo(self,f,label,items,default=None,editable=False):
        e=QComboBox();e.addItems(items);e.setEditable(editable)
        if default:e.setCurrentText(default)
        if editable:e.setInsertPolicy(QComboBox.NoInsert);e.completer().setFilterMode(Qt.MatchContains);e.completer().setCaseSensitivity(Qt.CaseInsensitive)
        f.addRow(label,e);return e
    def lang(self,f,label):
        e=self.combo(f,label,self.langs,editable=True);e.setCurrentIndex(next((i for i,s in enumerate(self.langs) if s.endswith('(en)')),0));return e
    def num(self,f,label,default,lo,hi,step=1):
        e=QSpinBox() if isinstance(default,int) else QDoubleSpinBox();e.setRange(lo,hi);e.setSingleStep(step)
        if isinstance(e,QDoubleSpinBox):e.setDecimals(6 if step<0.001 else 2)
        e.setValue(default);f.addRow(label,e);return e
    def check(self,f,label,default=False):e=QCheckBox();e.setChecked(default);f.addRow(label,e);return e
    def text(self,f,label,value=''):
        e=QPlainTextEdit(value);e.setMinimumHeight(100);f.addRow(label,e);return e
    def values(self,d):
        ans={}
        for k,w in d.items():
            if isinstance(w,QComboBox):
                val=w.currentText()
                if k=='lang':
                    m=re.search(r'\(([^()]+)\),val);val=m[1] if m else val.strip().lower()
                    if not any(s.endswith('('+val+')') for s in self.langs):raise ValueError('Select a supported ISO 639-3 language: '+val)
            elif isinstance(w,QLineEdit):val=w.text().strip()
            elif isinstance(w,QPlainTextEdit):val=w.toPlainText()
            elif isinstance(w,QCheckBox):val=w.isChecked()
            else:val=w.value()
            ans[k]=val
        return ans
    def synthesis(self):
        f=self.tab('Speech & batch');s={};self.s=s
        s['text']=self.text(f,'Text','Hello! Welcome to 7KL Audiobook TTS.');self.button(f,'Load text',lambda:self.load_text(s['text']))
        s['engine']=self.combo(f,'Speech engine',['piper','espeak'])
        s['piper_voice']=self.combo(f,'Piper voice ID',[DEFAULT_VOICE],editable=True)
        s['model']=self.line(f,'Optional local Piper .onnx file (with .onnx.json)',mode='open')
        s['lang']=self.lang(f,'eSpeak language (backup engine)')
        s['speaker']=self.num(f,'Piper speaker number',0,0,1000)
        s['duration']=self.num(f,'Duration scale (higher = slower)',1.,.5,2.,.1)
        s['chunk']=self.num(f,'Max characters per segment',150,50,250,25)
        s['gap']=self.num(f,'Gap between chunks (s)',.25,0.,3.,.05)
        self.out=self.line(f,'Output WAV',str(DATA/'speech.wav'),mode='save')
        self.button(f,'Refresh local Piper voices',self.refresh_voices)
        self.button(f,'Generate speech',self.synth);self.button(f,'Play last WAV',self.play)
        self.button(f,'Choose text files and batch export WAVs',self.batch_synth)
        self.refresh_voices()
    def refresh_voices(self):
        old=self.s['piper_voice'].currentText();names={DEFAULT_VOICE}
        for folder in (ROOT/'voices',DATA/'voices'):
            names.update(p.stem for p in folder.glob('*.onnx') if p.with_suffix('.onnx.json').exists())
        self.s['piper_voice'].clear();self.s['piper_voice'].addItems(sorted(names));self.s['piper_voice'].setCurrentText(old or DEFAULT_VOICE)
    def audiobooks(self):
        f=self.tab('Audiobook studio');self.book={};b=self.book
        intro=QLabel('Create a persistent book project, then synthesize sequentially. Piper is the default. Voice and language settings come from Speech & batch and are saved at import. Stop safely and resume later; completed segments remain on disk.');intro.setWordWrap(True);f.addRow(intro)
        b['source']=self.line(f,'Book file (TXT, PDF, DOCX, EPUB, HTML, MD, FB2, SRT, VTT)',mode='open')
        b['folder']=self.line(f,'New / existing project folder',str(DATA/'Audiobooks'/'MyBook'),mode='dir')
        b['title']=self.line(f,'Book title');b['author']=self.line(f,'Author / artist')
        b['encoding']=self.combo(f,'TXT / HTML encoding',['utf-8-sig','utf-16','cp1252','latin-1'],editable=True)
        b['format']=self.combo(f,'Part export format',['mp3','wav','m4b','flac','ogg','opus']);b['bitrate']=self.num(f,'Compressed audio bitrate (kbps)',64,32,192,16)
        b['part_chars']=self.num(f,'Characters per part (approximate)',12000,1000,100000,1000)
        b['session_limit']=self.num(f,'New segments per run (0 = entire book)',0,0,100000,100)
        self.bookprogress=QProgressBar();self.bookprogress.setRange(0,100);f.addRow('Completed segments',self.bookprogress)
        self.bookinfo=QLabel('No project selected');self.bookinfo.setWordWrap(True);f.addRow(self.bookinfo)
        self.button(f,'Create project and start audiobook',lambda:self.book_create(False));self.button(f,'Import / prepare only',lambda:self.book_create(True));self.button(f,'Resume existing project',self.book_resume)
        self.button(f,'Change voice / regenerate project',self.change_book_voice);self.button(f,'Refresh progress',self.book_status);self.button(f,'Open project audio folder',self.book_open);self.button(f,'Merge finished parts into chapter-marked M4B',self.book_merge)
        self.bookparts=QComboBox();f.addRow('Finished part',self.bookparts);self.button(f,'Play selected part in media player',self.book_play)
        self.booktimer=QTimer(self);self.booktimer.setInterval(2500);self.booktimer.timeout.connect(self.book_status);self.booktimer.start();b['folder'].editingFinished.connect(self.book_status)
        f.addRow(QLabel('PDF extraction supports text PDFs only. Use OCR separately for scanned pages. Keep project files until the audiobook is complete.'))
    def book_folder(self):
        p=self.book['folder'].text().strip()
        if not p:raise ValueError('Choose a project folder')
        return Path(p).expanduser().resolve()
    def book_create(self,import_only):
        b=self.values(self.book);source=Path(b['source']).expanduser().resolve();folder=self.book_folder()
        if not source.is_file():raise ValueError('Choose a readable book file')
        if (folder/'book.sqlite3').exists():raise ValueError('Project exists; click Resume instead.')
        cfg=self.synth_params();cfg.pop('text',None)
        if cfg['model']:cfg['model']=str(Path(cfg['model']).expanduser().resolve())
        cfg.update(title=b['title'] or source.stem,author=b['author'],encoding=b['encoding'],format=b['format'],bitrate=b['bitrate'],part_chars=b['part_chars'])
        self.start('book_create',dict(folder=str(folder),source=str(source),config=cfg,session_limit=b['session_limit'],import_only=import_only))
    def book_resume(self):
        folder=self.book_folder()
        if not (folder/'book.sqlite3').exists():raise ValueError('Choose an existing audiobook project folder')
        self.start('book_resume',dict(folder=str(folder),session_limit=self.book['session_limit'].value()))
    def book_merge(self):
        folder=self.book_folder();self.start('book_merge',dict(folder=str(folder)),str(folder/'audio'/'Audiobook.m4b'))
    def book_open(self):
        folder=self.book_folder()/'audio'
        if not folder.is_dir():raise ValueError('No audio parts exported yet')
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
    def book_play(self):
        name=self.bookparts.currentText();p=self.book_folder()/'audio'/name
        if not name or not p.is_file():raise ValueError('Choose a finished part')
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
    def book_status(self):
        from audiobook import status
        try:
            folder=self.book_folder();s=status(folder)
            if not s:self.bookprogress.setValue(0);self.bookinfo.setText('No project selected / import pending');self.bookparts.clear();return
            self.bookprogress.setValue(int(s['done']*100/max(1,s['total'])))
            cfg=s['config'];self.bookinfo.setText(f"{cfg['title']} | {s['done']:,}/{s['total']:,} segments | {s['exports']}/{s['parts']} parts | {s['seconds']/3600:.2f} hours synthesized | {cfg.get('engine','old neural project')} / {cfg.get('piper_voice',cfg.get('lang',''))}")
            names=[n for n in s['files'] if (folder/'audio'/n).is_file()];old=self.bookparts.currentText()
            if names!=[self.bookparts.itemText(i) for i in range(self.bookparts.count())]:self.bookparts.clear();self.bookparts.addItems(names);self.bookparts.setCurrentText(old)
        except Exception as e:self.bookinfo.setText('Project status: '+str(e))
    def load_text(self,e):
        p=QFileDialog.getOpenFileName(self,'Open text',filter='Text (*.txt);;All files (*)')[0]
        if p:e.setPlainText(Path(p).read_text(encoding='utf-8-sig'))
    def outwav(self,p):
        if not p:raise ValueError('Select output WAV')
        return str(Path(p).expanduser().resolve().with_suffix('.wav'))
    def synth_params(self):
        return self.values(self.s)
    def change_book_voice(self):
        self.no_job()
        cfg=self.synth_params();cfg.pop('text',None)
        if QMessageBox.question(self,'Regenerate audiobook','Replace the narration settings and discard all previously rendered audio? The original text and segment IDs are kept. Back up first if you need the old audio.')!=QMessageBox.Yes:return
        import production
        production.change_voice(self.book_folder(),cfg)
        self.book_status()
    def synth(self):
        j=self.synth_params();out=self.outwav(self.out.text());j['jobs']=[{'text':j.pop('text'),'output':out}];self.start('synth',j,out)
    def batch_synth(self):
        files=QFileDialog.getOpenFileNames(self,'Choose text files',filter='Text (*.txt)')[0]
        if not files:return
        folder=QFileDialog.getExistingDirectory(self,'Output directory',str(DATA))
        if not folder:return
        j=self.synth_params();jobs=[];used=set()
        for n,p in enumerate(files):
            out=Path(folder)/(Path(p).stem+'.wav');
            if str(out).casefold() in used:out=out.with_name(out.stem+f'-{n+1}.wav')
            used.add(str(out).casefold());jobs.append({'text':Path(p).read_text(encoding='utf-8-sig'),'output':str(out)})
        j['jobs']=jobs;self.start('synth',j,jobs[-1]['output'])
    def tools(self):
        f=self.tab('Models & tools')
        f.addRow(QLabel('Piper and an English voice are included. More voices can be downloaded individually. Disable offline mode first. Check each voice model card before use.'))
        self.voice_download=self.line(f,'Piper voice ID',DEFAULT_VOICE)
        self.button(f,'Refresh online voice catalog (IDs in log)',lambda:self.start('catalog',{}))
        self.button(f,'Download selected voice',lambda:self.start('models',{'voice':self.voice_download.text().strip()}))
        self.button(f,'Refresh installed voice selector',self.refresh_voices)
        self.button(f,'Run CPU diagnostics',lambda:self.start('diagnostics',{}))
        self.button(f,'Open user data folder',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA))))
        self.button(f,'Read project documentation',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT/'README.md'))))
    def start(self,kind,j,output=None):
        if self.process:raise RuntimeError('A job is already running')
        j.update(kind=kind,device='cpu',threads=self.threads.value(),offline=self.offline.isChecked());self.pending=output
        outputs=[Path(x['output']) for x in j.get('jobs',[])] or ([Path(output)] if output else [])
        if any(p.exists() for p in outputs) and QMessageBox.question(self,'Overwrite files','One or more output files already exist. Overwrite?')!=QMessageBox.Yes:return
        fd,p=tempfile.mkstemp(suffix='.json',prefix='toucan-',dir=DATA);os.close(fd);self.jobfile=Path(p);self.active_kind=kind;self.pause_file=self.jobfile.with_suffix('.pause');j['pause_file']=str(self.pause_file);self.pause_btn.setEnabled(kind in ('book_create','book_resume') and not j.get('import_only'));self.jobfile.write_text(json.dumps(j,ensure_ascii=False),encoding='utf-8')
        self.process=QProcess(self);self.process.setProcessChannelMode(QProcess.MergedChannels);env=QProcessEnvironment.systemEnvironment();env.insert('PYTHONUTF8','1');env.insert('PYTHONUNBUFFERED','1');env.insert('TOUCAN_DATA',str(DATA));self.process.setProcessEnvironment(env);self.process.readyReadStandardOutput.connect(self.read_log);self.process.finished.connect(self.finished);self.process.errorOccurred.connect(self.process_error)
        exe=Path(sys.executable); console=exe.with_name('python.exe') if exe.name.lower()=='pythonw.exe' else exe
        self.log.appendPlainText('\n=== '+kind+' ===');self.status.setText('Running '+kind);self.stop.setEnabled(True);self.process.start(str(console),['-u',str(ROOT/'worker.py'),str(self.jobfile)])
    def read_log(self):
        if self.process:
            self.log.moveCursor(QTextCursor.End);self.log.insertPlainText(bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace'));self.log.ensureCursorVisible()
    def finished(self,code,status):
        self.read_log();self.log.appendPlainText(f'\nProcess exit: {code}');self.status.setText('Completed' if code==0 and status==QProcess.NormalExit else 'Stopped or failed — see log');
        if code==0 and status==QProcess.NormalExit and self.pending and Path(self.pending).is_file():self.last=self.pending
        if self.jobfile:self.jobfile.unlink(missing_ok=True)
        if getattr(self,'pause_file',None):self.pause_file.unlink(missing_ok=True)
        self.pause_btn.setEnabled(False)
        if self.process:self.process.deleteLater()
        self.process=None;self.stop.setEnabled(False);self.book_status()
        if code==0 and getattr(self,'active_kind','')=='models':self.refresh_voices()
        if code==0 and getattr(self,'active_kind','') in ('book_create','book_resume'):
            try:self.library_add()
            except Exception:pass
    def process_error(self,error):
        if error==QProcess.FailedToStart:self.log.appendPlainText(self.process.errorString());self.finished(1,QProcess.CrashExit)
    def pause_book(self):
        if self.process and self.active_kind in ('book_create','book_resume'):
            self.pause_file.touch();self.pause_btn.setEnabled(False);self.status.setText('Pause requested — finishing current segment')
    def cancel(self):
        if self.process:
            if os.name=='nt' and self.process.processId():subprocess.run(['taskkill','/PID',str(self.process.processId()),'/T','/F'],capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.process.kill()
    def play(self):
        if not self.last:raise ValueError('Generate a WAV first')
        if Path(self.last).suffix.lower()!='.wav':QDesktopServices.openUrl(QUrl.fromLocalFile(self.last));return
        if os.name=='nt':
            import winsound;winsound.PlaySound(self.last,winsound.SND_FILENAME|winsound.SND_ASYNC)
        else:QDesktopServices.openUrl(QUrl.fromLocalFile(self.last))
    def stop_play(self):
        if os.name=='nt':
            import winsound;winsound.PlaySound(None,0)
        elif getattr(self,'playback',None):
            self.playback.kill();self.playback.waitForFinished(1000);self.playback.deleteLater();self.playback=None
    def open_last(self):
        if not self.last:raise ValueError('No completed WAV yet')
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.last).parent)))
    def save_log(self):
        p=QFileDialog.getSaveFileName(self,'Save log',str(DATA/'job.log'))[0]
        if p:Path(p).write_text(self.log.toPlainText(),encoding='utf-8')
    def closeEvent(self,event):
        if self.process:
            if QMessageBox.question(self,'Exit','Cancel running job and exit?')!=QMessageBox.Yes:event.ignore();return
            self.cancel();self.process.waitForFinished(3000) if self.process else None
        self.stop_play();event.accept()

if __name__=='__main__':
    os.environ.setdefault('QT_OPENGL','software');os.environ.setdefault('QT_QUICK_BACKEND','software')
    app=QApplication(sys.argv);app.setWindowIcon(QIcon(str(ROOT/'7kl.svg')));app.setStyle('Fusion');app.setFont(QFont('Segoe UI',10));app.setStyleSheet('QMainWindow {background:#f2f5f9;} QTabWidget::pane {border:1px solid #c5d1df;background:white;} QTabBar::tab {padding:10px 12px;background:#dce5ef;color:#17304b;} QTabBar::tab:selected {background:#173f67;color:white;} QPushButton {padding:7px 12px;border:1px solid #adbed0;border-radius:5px;background:#e6f1fb;color:#12395c;} QPushButton:hover {background:#cde5ff;} QPushButton:disabled {color:#8b98a5;background:#ebedf0;} QLineEdit,QPlainTextEdit,QComboBox,QSpinBox,QDoubleSpinBox,QTableWidget,QListWidget {background:white;border:1px solid #bccbd9;padding:4px;} QProgressBar {border:1px solid #bacbdd;border-radius:5px;text-align:center;} QProgressBar::chunk {background:#28836f;}')
    try:w=Window();w.show();sys.exit(app.exec_())
    except Exception as e:QMessageBox.critical(None,'7KL Audiobook TTS',str(e));sys.exit(1)
,val);val=m[1] if m else val.strip().lower()
                    if not any(s.endswith('('+val+')') for s in self.langs):raise ValueError('Select a supported ISO 639-3 language: '+val)
            elif isinstance(w,QLineEdit):val=w.text().strip()
            elif isinstance(w,QPlainTextEdit):val=w.toPlainText()
            elif isinstance(w,QCheckBox):val=w.isChecked()
            else:val=w.value()
            ans[k]=val
        return ans
    def synthesis(self):
        f=self.tab('Speech & batch');s={};self.s=s
        s['text']=self.text(f,'Text / IPA','Hello! Welcome to 7KL Audiobook TTS.');self.button(f,'Load UTF-8 text file',lambda:self.load_text(s['text']))
        s['lang']=self.lang(f,'Text language');s['accent']=self.lang(f,'Accent language');s['lang'].activated.connect(lambda _:s['accent'].setCurrentText(s['lang'].currentText()));self.button(f,'Match accent to text language',lambda:s['accent'].setCurrentText(s['lang'].currentText()))
        s['voice']=self.combo(f,'Voice mode',['Default model voice','Artificial voice','Reference audio']);s['reference']=self.line(f,'Reference audio (authorized voice only)',mode='open');s['seed']=self.num(f,'Artificial voice index / RNG seed',5,0,49)
        self.sliders=[self.num(f,'GAN control '+str(i+1),0.0,-10,10,.1) for i in range(6)]
        for k,label,d,lo,hi in [('duration','Duration scale',1.,.2,3.),('pitch','Pitch variance',1.,0.,3.),('energy','Energy variance',1.,0.,3.),('pause','Pause scale',1.,0.,3.),('creativity','Prosody creativity',.1,0.,1.),('loudness','Loudness (dB)',-24.,-60.,-5.),('gap','Gap between chunks (s)',.25,0.,5.)]:s[k]=self.num(f,label,d,lo,hi,.1)
        s['chunk']=self.num(f,'Max characters per chunk',200,50,1000,50);s['phones']=self.check(f,'Input already phonemes (single segment)');s['plot']=self.check(f,'Save first segment spectrogram PNG');s['override']=self.line(f,'Manual prosody JSON (single segment)',mode='open')
        for k,label in [('model','TTS checkpoint (.pt)'),('vocoder','Vocoder checkpoint'),('gan','GAN checkpoint')]:s[k]=self.line(f,label,mode='open')
        self.out=self.line(f,'Output WAV',str(DATA/'speech.wav'),mode='save');self.button(f,'Save voice preset JSON',self.save_voice_preset);self.button(f,'Load voice preset JSON',self.load_voice_preset);self.button(f,'Generate speech',self.synth);self.button(f,'Convert text to phonemes (in log)',lambda:self.start('phonemes',{'lang':self.values(s)['lang'],'text':s['text'].toPlainText()}));self.button(f,'Choose text files and batch export WAVs',self.batch_synth)
    def audiobooks(self):
        f=self.tab('Audiobook studio');self.book={};b=self.book
        intro=QLabel('Create a persistent book project, then synthesize sequentially. Voice and language come from Speech & batch and are saved at import. Stop safely and resume later; completed segments remain on disk.');intro.setWordWrap(True);f.addRow(intro)
        b['source']=self.line(f,'Book file (TXT, PDF, DOCX, EPUB, HTML, MD, FB2, SRT, VTT)',mode='open')
        b['folder']=self.line(f,'New / existing project folder',str(DATA/'Audiobooks'/'MyBook'),mode='dir')
        b['title']=self.line(f,'Book title');b['author']=self.line(f,'Author / artist')
        b['encoding']=self.combo(f,'TXT / HTML encoding',['utf-8-sig','utf-16','cp1252','latin-1'],editable=True)
        b['format']=self.combo(f,'Part export format',['mp3','wav','m4b','flac','ogg','opus']);b['bitrate']=self.num(f,'Compressed audio bitrate (kbps)',64,32,192,16)
        b['part_chars']=self.num(f,'Characters per part (approximate)',12000,1000,100000,1000)
        b['session_limit']=self.num(f,'New segments per run (0 = entire book)',0,0,100000,100)
        self.bookprogress=QProgressBar();self.bookprogress.setRange(0,100);f.addRow('Completed segments',self.bookprogress)
        self.bookinfo=QLabel('No project selected');self.bookinfo.setWordWrap(True);f.addRow(self.bookinfo)
        self.button(f,'Create project and start audiobook',lambda:self.book_create(False));self.button(f,'Import / prepare only',lambda:self.book_create(True));self.button(f,'Resume existing project',self.book_resume)
        self.button(f,'Refresh progress',self.book_status);self.button(f,'Open project audio folder',self.book_open);self.button(f,'Merge finished parts into chapter-marked M4B',self.book_merge)
        self.bookparts=QComboBox();f.addRow('Finished part',self.bookparts);self.button(f,'Play selected part in media player',self.book_play)
        self.booktimer=QTimer(self);self.booktimer.setInterval(2500);self.booktimer.timeout.connect(self.book_status);self.booktimer.start();b['folder'].editingFinished.connect(self.book_status)
        f.addRow(QLabel('PDF extraction supports text PDFs only. Use OCR separately for scanned pages. Keep project files until the audiobook is complete.'))
    def book_folder(self):
        p=self.book['folder'].text().strip()
        if not p:raise ValueError('Choose a project folder')
        return Path(p).expanduser().resolve()
    def book_create(self,import_only):
        b=self.values(self.book);source=Path(b['source']).expanduser().resolve();folder=self.book_folder()
        if not source.is_file():raise ValueError('Choose a readable book file')
        if (folder/'book.sqlite3').exists():raise ValueError('Project exists; click Resume instead.')
        cfg=self.synth_params();cfg.pop('text',None)
        if cfg['phones'] or cfg['override']:raise ValueError('Disable IPA mode and manual prosody override in Speech & batch for audiobooks.')
        for key in ('model','vocoder','gan','reference'):
            if cfg[key]:cfg[key]=str(Path(cfg[key]).expanduser().resolve())
        cfg.update(title=b['title'] or source.stem,author=b['author'],encoding=b['encoding'],format=b['format'],bitrate=b['bitrate'],part_chars=b['part_chars'])
        self.start('book_create',dict(folder=str(folder),source=str(source),config=cfg,session_limit=b['session_limit'],import_only=import_only))
    def book_resume(self):
        folder=self.book_folder()
        if not (folder/'book.sqlite3').exists():raise ValueError('Choose an existing audiobook project folder')
        self.start('book_resume',dict(folder=str(folder),session_limit=self.book['session_limit'].value()))
    def book_merge(self):
        folder=self.book_folder();self.start('book_merge',dict(folder=str(folder)),str(folder/'audio'/'Audiobook.m4b'))
    def book_open(self):
        folder=self.book_folder()/'audio'
        if not folder.is_dir():raise ValueError('No audio parts exported yet')
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
    def book_play(self):
        name=self.bookparts.currentText();p=self.book_folder()/'audio'/name
        if not name or not p.is_file():raise ValueError('Choose a finished part')
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
    def book_status(self):
        from audiobook import status
        try:
            folder=self.book_folder();s=status(folder)
            if not s:self.bookprogress.setValue(0);self.bookinfo.setText('No project selected / import pending');self.bookparts.clear();return
            self.bookprogress.setValue(int(s['done']*100/max(1,s['total'])))
            cfg=s['config'];self.bookinfo.setText(f"{cfg['title']} | {s['done']:,}/{s['total']:,} segments | {s['exports']}/{s['parts']} parts | {s['seconds']/3600:.2f} hours synthesized | {cfg['lang']} / {cfg['voice']}")
            names=[n for n in s['files'] if (folder/'audio'/n).is_file()];old=self.bookparts.currentText()
            if names!=[self.bookparts.itemText(i) for i in range(self.bookparts.count())]:self.bookparts.clear();self.bookparts.addItems(names);self.bookparts.setCurrentText(old)
        except Exception as e:self.bookinfo.setText('Project status: '+str(e))
    def load_text(self,e):
        p=QFileDialog.getOpenFileName(self,'Open text',filter='Text (*.txt);;All files (*)')[0]
        if p:e.setPlainText(Path(p).read_text(encoding='utf-8-sig'))
    def outwav(self,p):
        if not p:raise ValueError('Select output WAV')
        return str(Path(p).expanduser().resolve().with_suffix('.wav'))
    def synth_params(self):
        j=self.values(self.s);j['sliders']=[w.value() for w in self.sliders]
        if j['voice']=='Reference audio' and not Path(j['reference']).is_file():raise ValueError('Choose a reference audio file')
        return j
    def save_voice_preset(self):
        params=self.synth_params();params.pop('text',None);path=QFileDialog.getSaveFileName(self,'Save voice preset',str(DATA/'voice-preset.json'))[0]
        if path:Path(path).write_text(json.dumps(params,ensure_ascii=False,indent=2),encoding='utf-8')
    def load_voice_preset(self):
        path=QFileDialog.getOpenFileName(self,'Load voice preset',str(DATA),filter='JSON (*.json)')[0]
        if not path:return
        params=json.loads(Path(path).read_text(encoding='utf-8'))
        for k,w in self.s.items():
            if k not in params or k=='text':continue
            val=params[k]
            if isinstance(w,QComboBox):
                if k in ('lang','accent'):val=next((name for name in self.langs if name.endswith('('+str(val)+')')),str(val))
                w.setCurrentText(str(val))
            elif isinstance(w,QCheckBox):w.setChecked(bool(val))
            elif isinstance(w,QLineEdit):w.setText(str(val))
            else:w.setValue(val)
        for w,val in zip(self.sliders,params.get('sliders',[])):w.setValue(val)
    def synth(self):
        j=self.synth_params();out=self.outwav(self.out.text());j['jobs']=[{'text':j.pop('text'),'output':out}];self.start('synth',j,out)
    def batch_synth(self):
        files=QFileDialog.getOpenFileNames(self,'Choose text files',filter='Text (*.txt)')[0]
        if not files:return
        folder=QFileDialog.getExistingDirectory(self,'Output directory',str(DATA))
        if not folder:return
        j=self.synth_params();jobs=[];used=set()
        for n,p in enumerate(files):
            out=Path(folder)/(Path(p).stem+'.wav');
            if str(out).casefold() in used:out=out.with_name(out.stem+f'-{n+1}.wav')
            used.add(str(out).casefold());jobs.append({'text':Path(p).read_text(encoding='utf-8-sig'),'output':str(out)})
        j['jobs']=jobs;self.start('synth',j,jobs[-1]['output'])
    def clone(self):
        f=self.tab('Exact prosody cloning');d={'lang':self.lang(f,'Language'),'text':self.text(f,'Exact transcript of intonation recording'),'intonation':self.line(f,'Intonation recording',mode='open'),'voice':self.line(f,'Authorized speaker recording',mode='open'),'model':self.line(f,'Optional TTS model',mode='open'),'output':self.line(f,'Output WAV',str(DATA/'cloned.wav'),mode='save')}
        def go():
            j=self.values(d);j['output']=self.outwav(j['output']);self.start('clone',j,j['output'])
        self.button(f,'Clone utterance',go)
    def training(self):
        f=self.tab('Training recipes');d={'recipe':self.combo(f,'Upstream recipe',['finetuning_example_simple','finetuning_example_multilingual','tt_it','nancy','eng1','eng2','deu','asian','stage1','stage2','stage3','aligner','hifigan','e2e','be2e']),'gpu':self.line(f,'GPU ID(s) or cpu','0'),'checkpoint':self.line(f,'Resume checkpoint',mode='open'),'output':self.line(f,'Model save directory',mode='dir'),'resume':self.check(f,'Resume'),'finetune':self.check(f,'Fine-tune'),'wandb':self.check(f,'Weights & Biases logging'),'wandb_id':self.line(f,'W&B resume ID')}
        f.addRow(QLabel('Research recipes require their original datasets and paths. For your own CSV use Custom corpus. Multi-GPU Windows support is upstream-limited.'));self.button(f,'Run recipe',lambda:self.start('training',self.values(d)))
    def custom(self):
        f=self.tab('Custom corpus');d={'manifest':self.line(f,'CSV with audio,text headers',mode='open'),'lang':self.lang(f,'Dataset language'),'cache':self.line(f,'Corpus cache',str(DATA/'Corpora'/'custom'),mode='dir'),'output':self.line(f,'Model directory',str(DATA/'Models'/'custom'),mode='dir'),'checkpoint':self.line(f,'Checkpoint (blank: official)',mode='open'),'aligner':self.check(f,'Fine-tune aligner',False),'prepare_only':self.check(f,'Prepare cache only'),'resume':self.check(f,'Resume training'),'batch':self.num(f,'Batch size',4,1,128),'warmup':self.num(f,'Warmup steps',500,0,100000),'steps':self.num(f,'Steps',5000,1,10000000),'lr':self.num(f,'Learning rate',0.00001,0.000001,.01,.000001)}
        f.addRow(QLabel('Requires CUDA; relative audio paths are relative to the CSV.'));self.button(f,'Prepare / fine-tune',lambda:self.start('custom',self.values(d)))
    def score(self):
        f=self.tab('Dataset scoring');d={'cache':self.line(f,'Existing cache directory',mode='dir'),'lang':self.lang(f,'Language'),'model':self.line(f,'Optional checkpoint',mode='open'),'count':self.num(f,'Worst samples to display/remove',20,1,100000),'report':self.line(f,'CSV report',str(DATA/'scores.csv'),mode='save'),'action':self.combo(f,'Action',['Report only','Remove highest loss','Remove >3 standard deviations','Remove NaNs'])}
        def go():
            j=self.values(d)
            if j['action']!='Report only' and QMessageBox.question(self,'Confirm cache modification','Modify dataset cache? A backup will be made first.')!=QMessageBox.Yes:return
            self.start('score',j)
        self.button(f,'Run scoring',go)
    def zero(self):
        f=self.tab('Zero-shot embeddings');d={'model':self.line(f,'Checkpoint (blank: official)',mode='open'),'distance':self.combo(f,'Distance type',['learned','map','tree','asp','combined']),'count':self.num(f,'Nearest languages',50,1,1000)};self.button(f,'Generate language embeddings',lambda:self.start('zero',self.values(d)))
    def tools(self):
        f=self.tab('Models & tools')
        core_files=('ToucanTTS.pt','Vocoder.pt','embedding_gan.pt')
        bundled=sum(any((d/n).is_file() for d in (ROOT/'ModelPack',DATA/'ModelPack')) for n in core_files)
        f.addRow(QLabel(f'Core model files available locally: {bundled}/3. Optional downloads are stored in the data directory.'))
        self.model_selection=self.combo(f,'Model download',['Speaker encoder (required for standard engine initialization)','Core weights / check availability','Prosody aligner','Transphone phonemizer','Silero voice activity detector','Research assets (may be large)','All optional assets'])
        self.button(f,'Download / check selected model',lambda:self.start('models',{'selection':self.model_selection.currentText()}))
        self.button(f,'Download all optional assets',lambda:self.start('models',{'selection':'All optional assets'}));self.button(f,'Run dependency and device diagnostics',lambda:self.start('diagnostics',{}));self.button(f,'Open data folder',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA))));self.button(f,'Open upstream source folder',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(UP))))
        self.button(f,'Open interactive pitch/duration editor',lambda:self.start('script',{'script':'run_advanced_GUI_demo.py'}));self.button(f,'Open upstream simple browser GUI',lambda:self.start('script',{'script':'run_simple_GUI_demo.py'}));self.button(f,'Open project documentation',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT/'README.md'))));self.button(f,'License and attribution',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT/'NOTICE.md'))));self.button(f,'Original IMS-Toucan documentation',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(UP/'README.md'))))
        scripts=sorted(str(p.relative_to(UP)).replace('\\','/') for p in UP.rglob('*.py') if p.name.startswith('run_'));self.script=self.combo(f,'Other upstream entry points',scripts);self.args=self.line(f,'Arguments as JSON array','[]')
        def go():
            args=json.loads(self.args.text())
            if not isinstance(args,list) or not all(isinstance(x,str) for x in args):raise ValueError('Arguments must be a JSON array of strings')
            if QMessageBox.question(self,'Run upstream tool','Some research scripts have hard-coded paths or modify data. Inspect their source first. Continue?')==QMessageBox.Yes:self.start('script',{'script':self.script.currentText(),'args':args})
        self.button(f,'Run selected upstream script',go)
    def start(self,kind,j,output=None):
        if self.process:raise RuntimeError('A job is already running')
        j.update(kind=kind,device=self.device.currentText(),threads=self.threads.value(),offline=self.offline.isChecked());self.pending=output
        outputs=[Path(x['output']) for x in j.get('jobs',[])] or ([Path(output)] if output else [])
        if any(p.exists() for p in outputs) and QMessageBox.question(self,'Overwrite files','One or more output files already exist. Overwrite?')!=QMessageBox.Yes:return
        fd,p=tempfile.mkstemp(suffix='.json',prefix='toucan-',dir=DATA);os.close(fd);self.jobfile=Path(p);self.active_kind=kind;self.pause_file=self.jobfile.with_suffix('.pause');j['pause_file']=str(self.pause_file);self.pause_btn.setEnabled(kind in ('book_create','book_resume') and not j.get('import_only'));self.jobfile.write_text(json.dumps(j,ensure_ascii=False),encoding='utf-8')
        self.process=QProcess(self);self.process.setProcessChannelMode(QProcess.MergedChannels);env=QProcessEnvironment.systemEnvironment();env.insert('PYTHONUTF8','1');env.insert('PYTHONUNBUFFERED','1');env.insert('TOUCAN_DATA',str(DATA));self.process.setProcessEnvironment(env);self.process.readyReadStandardOutput.connect(self.read_log);self.process.finished.connect(self.finished);self.process.errorOccurred.connect(self.process_error)
        exe=Path(sys.executable); console=exe.with_name('python.exe') if exe.name.lower()=='pythonw.exe' else exe
        self.log.appendPlainText('\n=== '+kind+' ===');self.status.setText('Running '+kind);self.stop.setEnabled(True);self.process.start(str(console),['-u',str(ROOT/'worker.py'),str(self.jobfile)])
    def read_log(self):
        if self.process:
            self.log.moveCursor(QTextCursor.End);self.log.insertPlainText(bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace'));self.log.ensureCursorVisible()
    def finished(self,code,status):
        self.read_log();self.log.appendPlainText(f'\nProcess exit: {code}');self.status.setText('Completed' if code==0 and status==QProcess.NormalExit else 'Stopped or failed — see log');
        if code==0 and status==QProcess.NormalExit and self.pending and Path(self.pending).is_file():self.last=self.pending
        if self.jobfile:self.jobfile.unlink(missing_ok=True)
        if getattr(self,'pause_file',None):self.pause_file.unlink(missing_ok=True)
        self.pause_btn.setEnabled(False)
        if self.process:self.process.deleteLater()
        self.process=None;self.stop.setEnabled(False);self.book_status()
        if code==0 and getattr(self,'active_kind','') in ('book_create','book_resume'):
            try:self.library_add()
            except Exception:pass
    def process_error(self,error):
        if error==QProcess.FailedToStart:self.log.appendPlainText(self.process.errorString());self.finished(1,QProcess.CrashExit)
    def pause_book(self):
        if self.process and self.active_kind in ('book_create','book_resume'):
            self.pause_file.touch();self.pause_btn.setEnabled(False);self.status.setText('Pause requested — finishing current segment')
    def cancel(self):
        if self.process:
            if os.name=='nt' and self.process.processId():subprocess.run(['taskkill','/PID',str(self.process.processId()),'/T','/F'],capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.process.kill()
    def play(self):
        if not self.last:raise ValueError('Generate a WAV first')
        if Path(self.last).suffix.lower()!='.wav':QDesktopServices.openUrl(QUrl.fromLocalFile(self.last));return
        if os.name=='nt':
            import winsound;winsound.PlaySound(self.last,winsound.SND_FILENAME|winsound.SND_ASYNC)
        else:
            self.stop_play()
            self.playback=QProcess(self)
            self.playback.setProcessChannelMode(QProcess.MergedChannels)
            self.playback.readyReadStandardOutput.connect(lambda:self.log.appendPlainText(bytes(self.playback.readAllStandardOutput()).decode('utf-8','replace')) if self.playback else None)
            script='import sys,soundfile as sf,sounddevice as sd; f=sf.SoundFile(sys.argv[1]); s=sd.OutputStream(samplerate=f.samplerate,channels=f.channels,dtype="float32"); s.start(); __import__("collections").deque((s.write(b) for b in f.blocks(blocksize=4096,dtype="float32",always_2d=True)),maxlen=0); s.stop(); s.close(); f.close()'
            self.playback.start(sys.executable,['-c',script,self.last])
    def stop_play(self):
        if os.name=='nt':
            import winsound;winsound.PlaySound(None,0)
        elif getattr(self,'playback',None):
            self.playback.kill();self.playback.waitForFinished(1000);self.playback.deleteLater();self.playback=None
    def open_last(self):
        if not self.last:raise ValueError('No completed WAV yet')
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.last).parent)))
    def save_log(self):
        p=QFileDialog.getSaveFileName(self,'Save log',str(DATA/'job.log'))[0]
        if p:Path(p).write_text(self.log.toPlainText(),encoding='utf-8')
    def closeEvent(self,event):
        if self.process:
            if QMessageBox.question(self,'Exit','Cancel running job and exit?')!=QMessageBox.Yes:event.ignore();return
            self.cancel();self.process.waitForFinished(3000) if self.process else None
        self.stop_play();event.accept()

if __name__=='__main__':
    app=QApplication(sys.argv);app.setWindowIcon(QIcon(str(ROOT/'7kl.svg')));app.setStyle('Fusion');app.setFont(QFont('Segoe UI',10));app.setStyleSheet('QMainWindow {background:#f2f5f9;} QTabWidget::pane {border:1px solid #c5d1df;background:white;} QTabBar::tab {padding:10px 12px;background:#dce5ef;color:#17304b;} QTabBar::tab:selected {background:#173f67;color:white;} QPushButton {padding:7px 12px;border:1px solid #adbed0;border-radius:5px;background:#e6f1fb;color:#12395c;} QPushButton:hover {background:#cde5ff;} QPushButton:disabled {color:#8b98a5;background:#ebedf0;} QLineEdit,QPlainTextEdit,QComboBox,QSpinBox,QDoubleSpinBox,QTableWidget,QListWidget {background:white;border:1px solid #bccbd9;padding:4px;} QProgressBar {border:1px solid #bacbdd;border-radius:5px;text-align:center;} QProgressBar::chunk {background:#28836f;}')
    try:w=Window();w.show();sys.exit(app.exec_())
    except Exception as e:QMessageBox.critical(None,'7KL Audiobook TTS',str(e));sys.exit(1)
