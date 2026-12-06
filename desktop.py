# SPDX-License-Identifier: GPL-3.0-only
"""Windows and Linux desktop front end; no model is loaded on the UI thread."""
import codecs, os, sys, re, json, tempfile, subprocess
from pathlib import Path
from PyQt5.QtCore import QProcess, Qt, QUrl, QProcessEnvironment, QTimer, QSettings
from PyQt5.QtGui import QDesktopServices, QFont, QTextCursor, QIcon
from PyQt5.QtWidgets import *
from studio import Studio
from worker import languages, DEFAULT_VOICE, voice_path, optional_espeak_codes, available_threads, default_threads, resolve_threads, THREAD_ENV, BOOK_PAUSED
import wide_languages as wide
import espeak_enhance as ee
ROOT=Path(__file__).resolve().parent; UP=ROOT/'upstream'
DATA=Path(os.environ.get('TOUCAN_DATA',str(Path.home()/'ToucanDesktopData'))).resolve()

class Window(QMainWindow, Studio):
    def __init__(self):
        super().__init__();self.setWindowTitle('7KL Audiobook TTS');self.resize(1150,850)
        DATA.mkdir(parents=True,exist_ok=True)
        self.espeak_codes=optional_espeak_codes()
        self.data_dir=DATA;self.tab_ids={};self.langs=languages(self.espeak_codes);self.process=None;self.jobfile=None;self.last=None
        main=QWidget();self.setCentralWidget(main);v=QVBoxLayout(main)
        top=QHBoxLayout(); title=QLabel('7KL Audiobook TTS');title.setFont(QFont('Segoe UI',20,QFont.Bold));top.addWidget(title);top.addStretch();top.addWidget(QLabel(f'{len(wide.CATALOG):,} language entries · Piper CPU'))
        v.addLayout(top);bar=QHBoxLayout();bar.addWidget(QLabel('CPU-only · no graphics accelerator'));bar.addWidget(QLabel('CPU threads'));self.threads=QSpinBox();self.thread_settings=QSettings('7KL','Audiobook TTS');self.threads.setRange(1,available_threads());
        try:chosen=resolve_threads(self.thread_settings.value('cpu_threads',default_threads()))
        except ValueError:chosen=default_threads()
        self.threads.setValue(chosen);self.threads.setToolTip('Logical CPU threads for the next Piper synthesis job. More threads can increase RAM use and may be slower. eSpeak remains sequential.');self.threads.valueChanged.connect(lambda n:self.thread_settings.setValue('cpu_threads',n));bar.addWidget(self.threads);self.button(bar,'All CPU threads',lambda:self.threads.setValue(available_threads()));self.offline=QCheckBox('Offline (disable voice downloads)');self.offline.setChecked(True);bar.addWidget(self.offline);bar.addStretch();v.addLayout(bar)
        workspace=QHBoxLayout();self.navigation=QListWidget();self.navigation.setMaximumWidth(205);self.navigation.setMinimumWidth(160);workspace.addWidget(self.navigation);self.tabs=QTabWidget();self.tabs.tabBar().hide();workspace.addWidget(self.tabs,1);v.addLayout(workspace,4)
        self.audiobooks();self.build_studio();self.synthesis();self.tools();self.tabs.setCurrentIndex(0);self.navigation.setCurrentRow(0);self.navigation.currentRowChanged.connect(self.tabs.setCurrentIndex);self.tabs.currentChanged.connect(self.navigation.setCurrentRow)
        row=QHBoxLayout();self.status=QLabel('Ready');row.addWidget(self.status,1);self.pause_btn=QPushButton('Pause after segment');self.pause_btn.setEnabled(False);self.pause_btn.clicked.connect(lambda:self.safe(self.pause_book));row.addWidget(self.pause_btn);self.stop=QPushButton('Cancel running job');self.stop.setEnabled(False);self.stop.clicked.connect(self.cancel);row.addWidget(self.stop);self.button(row,'Play last WAV',self.play);self.button(row,'Stop playback',self.stop_play);self.button(row,'Open last output',self.open_last);self.button(row,'Save log',self.save_log);v.addLayout(row)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumBlockCount(15000);self.log.setFont(QFont('Consolas',10));v.addWidget(self.log,1)
        if self.library_error:self.log.appendPlainText(self.library_error)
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
        e.view().setMouseTracking(True)
        e.view().setStyleSheet('QAbstractItemView {background:white;color:#17304b;selection-background-color:#0078d4;selection-color:white;} QAbstractItemView::item:hover:enabled, QAbstractItemView::item:selected:enabled {background:#0078d4;color:white;} QAbstractItemView::item:disabled {color:#9099a6;}')
        if default:e.setCurrentText(default)
        if editable:e.setInsertPolicy(QComboBox.NoInsert);e.completer().setFilterMode(Qt.MatchContains);e.completer().setCaseSensitivity(Qt.CaseInsensitive)
        f.addRow(label,e);return e
    def lang(self,f,label):
        code=wide.native_espeak('eng',self.espeak_codes)
        default=next((s for s in self.langs if s.endswith(f'({code})')),None)
        return self.combo(f,label,self.langs,default,editable=True)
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
                if k in ('lang','target'):
                    m=re.search(r'\(([^()]+)\)$',val);val=m[1] if m else val.strip().lower()
                    if k=='lang' and self.espeak_codes and val not in self.espeak_codes:raise ValueError('Select an available eSpeak voice code: '+val)
                    if k=='target' and val not in wide.CATALOG:raise ValueError('Select a catalog language: '+val)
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
        self.target_labels={}
        available={wide.iso3(x) for x in self.espeak_codes}
        for code,(name,_) in wide.CATALOG.items():
            self.target_labels[code]=f'{name} — '+('eSpeak available' if wide.iso3(code) in available else 'extended / check Piper')+f' ({code})'
        s['target']=self.combo(f,'Target language',sorted(self.target_labels.values(),key=str.casefold),self.target_labels['eng'],editable=True)
        s['language_mode']=self.combo(f,'Pronunciation mode',['native','hybrid','transphone','transphone-wide','custom'])
        explanation=QLabel('Native: matching Piper voice or eSpeak. Hybrid: eSpeak phonemes through Piper, or explicit surrogate. Transphone: experimental CPU pronunciation for related languages. Transphone-wide: additionally allow unrelated script/region surrogates. Custom: IPA text or your own JSON rules. Extended results are approximate, not native voices.');explanation.setWordWrap(True);f.addRow(explanation)
        s['g2p_hint']=self.line(f,'Optional trained ISO-639-3 pronunciation surrogate')
        s['lexicon']=self.line(f,'Optional custom IPA dictionary / rules (JSON)',mode='open')
        self.button(f,'Show language route / related voices',self.show_language_route)
        s['piper_voice']=self.combo(f,'Piper voice ID',[DEFAULT_VOICE],editable=True)
        s['model']=self.line(f,'Optional local Piper .onnx file (with .onnx.json)',mode='open')
        s['lang']=self.lang(f,'eSpeak language (backup engine)')
        s['espeak_style']=self.combo(f,'eSpeak voice enhancement',['natural','warm','clear','expressive','original'])
        s['espeak_strength']=self.num(f,'eSpeak enhancement strength (%)',65,0,100,5)
        s['espeak_variant']=self.combo(f,'eSpeak voice variant',list(ee.VARIANTS))
        tip=QLabel('Natural softens harshness and evens volume; Warm adds body; Clear preserves crisp consonants; Expressive adds modest intonation in selected non-tonal languages. Original bypasses processing. Applies to eSpeak and optional backup only.');tip.setWordWrap(True);f.addRow(tip)
        s['speaker']=self.num(f,'Piper speaker number',0,0,1000)
        s['duration']=self.num(f,'Duration scale (higher = slower)',1.,.5,2.,.1)
        s['chunk']=self.num(f,'Legacy segment length (unused in sentence mode)',150,50,250,25)
        s['chunk'].setEnabled(False)
        s['chunk'].setToolTip('New books are segmented by whole sentences, regardless of character count.')
        s['gap']=self.num(f,'Gap between sentences (s)',.15,0.,3.,.05)
        s['silence_limit']=self.num(f,'Unexpected silence limit (seconds)',1.,.6,2.,.1)
        s['quality_retries']=self.num(f,'Automatic retries per phrase',5,1,20)
        s['verification_passes']=self.num(f,'Independent speech takes per phrase',2,2,4)
        s['verification_passes'].setToolTip('Native Piper uses short word groups only for verification. Finished audio always uses whole-sentence takes. Extra CPU time; only accepted audio is saved.')
        note=QLabel('Always-on duplicate comparison aligns speech patterns and rejects suspicious disagreements, silence, or buzzing. Older unverified segments are regenerated on Resume. Only one accepted take is saved. Intentional pauses remain.');note.setWordWrap(True);f.addRow(note)
        s['espeak_backup']=self.check(f,'Use matching eSpeak if Piper cannot render a phrase',False)
        if not self.espeak_codes:
            s['engine'].model().item(1).setEnabled(False)
            for key in ('lang','espeak_style','espeak_strength','espeak_variant','espeak_backup'):
                s[key].setEnabled(False)
            f.addRow(QLabel('Install eSpeak NG and restart to enable the eSpeak engine and backup voice.'))
        self.out=self.line(f,'Output WAV',str(DATA/'speech.wav'),mode='save')
        self.button(f,'Refresh local Piper voices',self.refresh_voices)
        self.button(f,'Generate speech',self.synth);self.button(f,'Play last WAV',self.play)
        self.button(f,'Choose text files and batch export WAVs',self.batch_synth)
        self.refresh_voices()
    def show_language_route(self):
        cfg=self.values(self.s);target=cfg['target']
        direct=wide.native_espeak(target,self.espeak_codes)
        candidates=[wide.iso3(x) for x in self.espeak_codes]
        related=wide.nearest(target,candidates,5)
        text=f"{wide.CATALOG[target][0]} ({target})\nNative eSpeak voice: {direct or 'none'}\nRelated eSpeak language codes: {', '.join(related) or 'none'}\nExtended pronunciation model: {'installed' if wide.model_ready(DATA) else 'not installed'}\nA related language is not a native voice. Preview speech before rendering a book."
        QMessageBox.information(self,'Language availability',text)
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
        cfg=self.synth_params(require_voice=not import_only);cfg.pop('text',None)
        if cfg['model']:cfg['model']=str(Path(cfg['model']).expanduser().resolve())
        cfg.update(title=b['title'] or source.stem,author=b['author'],encoding=b['encoding'],format=b['format'],bitrate=b['bitrate'],part_chars=b['part_chars'])
        self.start('book_create',dict(folder=str(folder),source=str(source),config=cfg,session_limit=b['session_limit'],import_only=import_only))
    def book_resume(self):
        folder=self.book_folder()
        if not (folder/'book.sqlite3').exists():raise ValueError('Choose an existing audiobook project folder')
        self.start('book_resume',dict(folder=str(folder),session_limit=self.book['session_limit'].value(),silence_limit=self.s['silence_limit'].value(),quality_retries=self.s['quality_retries'].value(),verification_passes=self.s['verification_passes'].value()))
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
    def synth_params(self,require_voice=True):
        cfg=self.values(self.s)
        if cfg['engine']=='piper' and require_voice:
            if cfg['model']:
                path=Path(cfg['model']).expanduser().resolve()
                if path.suffix.lower()!='.onnx' or not path.is_file() or not path.with_suffix('.onnx.json').is_file():raise ValueError('Select a Piper .onnx model with its matching .onnx.json file')
                cfg['model']=str(path)
            else:voice_path(cfg['piper_voice'])
        if cfg['lexicon']:
            import hashlib
            lex=Path(cfg['lexicon']).expanduser().resolve();wide.Lexicon(lex)
            cfg['lexicon']=str(lex);cfg['lexicon_sha256']=hashlib.sha256(lex.read_bytes()).hexdigest()
        else:cfg['lexicon_sha256']=''
        if cfg['language_mode']!='native':
            if QMessageBox.question(self,'Experimental pronunciation','This mode may pronounce words incorrectly or substitute unsupported sounds. It is not native-language speech. Continue?')!=QMessageBox.Yes:raise ValueError('Experimental pronunciation cancelled')
        return cfg
    def change_book_voice(self):
        self.no_job()
        cfg=self.synth_params();cfg.pop('text',None)
        if QMessageBox.question(self,'Regenerate audiobook','Test the new voice on a project passage, then discard the old audio if the test succeeds? The script is kept.')!=QMessageBox.Yes:return
        self.book_task('change_voice',config=cfg)
    def synth(self):
        j=self.synth_params();out=self.outwav(self.out.text());j['jobs']=[{'text':j.pop('text'),'output':out}];self.start('synth',j,out)
    def batch_synth(self):
        files=QFileDialog.getOpenFileNames(self,'Choose text files',filter='Text (*.txt)')[0]
        if not files:return
        folder=QFileDialog.getExistingDirectory(self,'Output directory',str(DATA))
        if not folder:return
        j=self.synth_params();j.pop('text',None);jobs=[];used=set()
        for p in files:
            stem=Path(p).stem
            out=Path(folder)/(stem+'.wav')
            suffix=2
            while out.name.casefold() in used:
                out=Path(folder)/f'{stem}-{suffix}.wav'
                suffix+=1
            used.add(out.name.casefold());jobs.append({'source':p,'output':str(out)})
        j['jobs']=jobs;self.start('synth',j,jobs[-1]['output'])
    def tools(self):
        f=self.tab('Models & tools')
        f.addRow(QLabel('Piper and an English voice are included. More voices can be downloaded individually. Disable offline mode first. Check each voice model card before use.'))
        self.voice_download=self.line(f,'Piper voice ID',DEFAULT_VOICE)
        self.button(f,'Download extended pronunciation model (~80 MiB)',self.download_extended)
        self.button(f,'Save sample IPA rules file',self.save_ipa_rules)
        self.button(f,'Refresh online voice catalog (IDs in log)',lambda:self.start('catalog',{}))
        self.button(f,'Download selected voice',lambda:self.start('models',{'voice':self.voice_download.text().strip()}))
        self.button(f,'Refresh installed voice selector',self.refresh_voices)
        self.button(f,'Run CPU diagnostics',lambda:self.start('diagnostics',{}))
        self.button(f,'Open user data folder',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA))))
        self.button(f,'Read project documentation',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT/'README.md'))))
    def download_extended(self):
        if QMessageBox.question(self,'Extended pronunciation model','Download the original Transphone model directly from its author? This is experimental pronunciation, not native TTS. Review the upstream model terms before using it commercially: https://github.com/xinjli/transphone')==QMessageBox.Yes:self.start('extended_model',{})
    def save_ipa_rules(self):
        p=QFileDialog.getSaveFileName(self,'Save example IPA rules',str(DATA/'ipa-rules.json'),'JSON (*.json)')[0]
        if p:Path(p).write_text(json.dumps({'words':{'hello':'həloʊ'},'rules':{'sh':'ʃ','a':'a','b':'b','e':'e','i':'i','o':'o','u':'u'}},ensure_ascii=False,indent=2),encoding='utf-8')
    def start(self,kind,j,output=None):
        if self.process:raise RuntimeError('A job is already running')
        j.update(kind=kind,device='cpu',threads=self.threads.value(),offline=self.offline.isChecked())
        outputs=[Path(x['output']) for x in j.get('jobs',[])] or ([Path(output)] if output else [])
        if any(p.exists() for p in outputs) and QMessageBox.question(self,'Overwrite files','One or more output files already exist. Overwrite?')!=QMessageBox.Yes:return
        self.pending=output;self.active_folder=j.get('folder')
        self.log_decoder=codecs.getincrementaldecoder('utf-8')(errors='replace')
        fd,p=tempfile.mkstemp(suffix='.json',prefix='toucan-',dir=DATA);os.close(fd);self.jobfile=Path(p);self.active_kind=kind;self.pause_file=self.jobfile.with_suffix('.pause');j['pause_file']=str(self.pause_file);self.pause_btn.setEnabled(kind in ('book_create','book_resume') and not j.get('import_only'));self.jobfile.write_text(json.dumps(j,ensure_ascii=False),encoding='utf-8')
        self.process=QProcess(self);self.process.setProcessChannelMode(QProcess.MergedChannels);env=QProcessEnvironment.systemEnvironment();env.insert('PYTHONUTF8','1');env.insert('PYTHONUNBUFFERED','1');env.insert('TOUCAN_DATA',str(DATA));
        for key in THREAD_ENV:env.insert(key,str(j['threads']))
        self.process.setProcessEnvironment(env);self.process.readyReadStandardOutput.connect(self.read_log);self.process.finished.connect(self.finished);self.process.errorOccurred.connect(self.process_error)
        exe=Path(sys.executable); console=exe.with_name('python.exe') if exe.name.lower()=='pythonw.exe' else exe
        self.log.appendPlainText('\n=== '+kind+' ===');self.status.setText('Running '+kind);self.stop.setEnabled(True);self.process.start(str(console),['-u',str(ROOT/'worker.py'),str(self.jobfile)])
    def read_log(self,final=False):
        if self.process:
            message=self.log_decoder.decode(bytes(self.process.readAllStandardOutput()),final=final)
            self.log.moveCursor(QTextCursor.End);self.log.insertPlainText(message);self.log.ensureCursorVisible()
    def finished(self,code,status):
        self.read_log(final=True);self.log.appendPlainText(f'\nProcess exit: {code}')
        success=status==QProcess.NormalExit and code==0
        paused=status==QProcess.NormalExit and code==BOOK_PAUSED and self.active_kind in ('book_create','book_resume')
        self.status.setText('Paused — resume the audiobook to continue' if paused else 'Completed' if success else 'Stopped or failed — see log')
        if success and self.pending and Path(self.pending).is_file():self.last=self.pending
        if self.jobfile:self.jobfile.unlink(missing_ok=True)
        if getattr(self,'pause_file',None):self.pause_file.unlink(missing_ok=True)
        self.pause_btn.setEnabled(False)
        if self.process:self.process.deleteLater()
        self.process=None;self.stop.setEnabled(False);self.book_status()
        if success and self.active_kind=='models':self.refresh_voices()
        if (success or paused) and self.active_kind in ('book_create','book_resume'):
            try:self.library_add(self.active_folder)
            except (ValueError,OSError) as exc:self.log.appendPlainText(f'Could not remember project: {exc}')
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
