# SPDX-License-Identifier: GPL-3.0-only
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    import desktop
    from PyQt5.QtWidgets import QApplication, QFileDialog
except ModuleNotFoundError as exc:
    if exc.name != 'PyQt5':
        raise
    desktop = None


@unittest.skipIf(desktop is None, 'Desktop tests require PyQt5')
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / 'library.json').write_text('[', encoding='utf-8')
        for attribute, value in [('DATA', self.root), ('optional_espeak_codes', lambda: {})]:
            replacement = patch.object(desktop, attribute, value)
            replacement.start()
            self.addCleanup(replacement.stop)
        self.window = desktop.Window()
        self.addCleanup(self.window.close)

    def test_import_without_engines_recovers_recent_projects(self):
        window = self.window
        self.assertIn('recent projects', window.log.toPlainText())
        self.assertEqual(window.s['engine'].currentText(), 'piper')
        self.assertFalse(window.s['espeak_backup'].isEnabled())
        source = self.root / 'input.txt'
        source.write_text('An audiobook to prepare today.', encoding='utf-8')
        folder = self.root / 'book'
        window.book['source'].setText(str(source))
        window.book['folder'].setText(str(folder))
        with patch.object(desktop, 'voice_path', side_effect=FileNotFoundError):
            window.book_create(import_only=True)
        process = window.process
        self.assertTrue(process.waitForFinished(15000))
        self.assertEqual(window.status.text(), 'Completed')
        self.assertTrue((folder / 'book.sqlite3').exists())
        self.assertTrue(folder.samefile(window.library.item(0).text()))
        window.library_load()
        self.assertEqual(window.library.count(), 1)

    def test_batch_paths_are_distinct(self):
        paths = [str(self.root / folder / name) for folder, name in
                 [('a', 'take.txt'), ('b', 'take-3.txt'), ('c', 'take.txt'), ('d', 'TAKE.txt')]]
        with patch.object(QFileDialog, 'getOpenFileNames', return_value=(paths, '')), \
             patch.object(QFileDialog, 'getExistingDirectory', return_value=str(self.root)), \
             patch.object(self.window, 'synth_params', return_value={}), \
             patch.object(self.window, 'start') as start:
            self.window.batch_synth()
        jobs = start.call_args.args[1]['jobs']
        self.assertEqual([job['source'] for job in jobs], paths)
        self.assertEqual(len({job['output'].casefold() for job in jobs}), len(paths))

    def test_loaded_text_stays_bound_to_its_segment(self):
        import audiobook
        import production
        source = self.root / 'source.txt'
        source.write_text('First line. Another sentence for the next segment. ' * 4, encoding='utf-8')
        folder = self.root / 'project'
        audiobook.create_project(folder,source,dict(chunk=50,part_chars=500,encoding='utf-8',format='wav',
                                                  bitrate=64,title='Title',author='',gap=.1))
        self.window.select_project(str(folder))
        self.window.editor_by_id()
        self.window.ed_id.setValue(2)
        with self.assertRaisesRegex(ValueError, 'Load the selected segment'):
            self.window.editor_save()
        with self.assertRaisesRegex(ValueError, 'Load the selected segment'):
            self.window.editor_review()
        self.assertEqual(production.review(folder,2),('Unreviewed',''))
