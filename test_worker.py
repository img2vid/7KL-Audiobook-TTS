# SPDX-License-Identifier: GPL-3.0-only
import unittest, tempfile, os
from pathlib import Path
from unittest.mock import patch
from worker import chunks, copy_file_on_privilege_error, enable_windows_file_links, cpu_only_install
class ChunkTests(unittest.TestCase):
    def test_ascii(self):
        self.assertEqual(list(chunks('Hello world. Again!',100)),['Hello world. Again!'])
    def test_multilingual(self):
        for text in ('বাংলা ভাষায় লেখা। '*100,'日本語の文章。'*100,'தமிழ் மொழி '*100):
            parts=list(chunks(text,50));self.assertTrue(all(0<len(p)<=50 for p in parts));self.assertEqual(''.join(''.join(parts).split()),''.join(text.split()))
    def test_empty(self):self.assertEqual(list(chunks('  ',50)),[])
    def test_unbroken(self):self.assertEqual(list(chunks('a'*101,50)),['a'*50,'a'*50,'a'])
class WindowsCompatibilityTests(unittest.TestCase):
    @staticmethod
    def denied(*a,**kw):
        e=OSError('no symbolic-link privilege');e.winerror=1314;raise e
    def test_file_copy_fallback(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'weights';src.write_bytes(b'model')
            dest=root/'cache';copy_file_on_privilege_error(self.denied,'weights',dest)
            self.assertEqual(dest.read_bytes(),b'model');self.assertFalse(dest.is_symlink())
    def test_pathlib_direct_accessor_fallback(self):
        with tempfile.TemporaryDirectory() as t:
            src=Path(t)/'source';dest=Path(t)/'dest';src.write_bytes(b'config')
            with patch.object(Path,'symlink_to',self.denied),patch.object(os,'symlink',self.denied):
                enable_windows_file_links();dest.symlink_to(src)
            self.assertEqual(dest.read_bytes(),b'config')
    def test_no_overwrite_or_directory_fallback(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'src';src.write_text('new');dst=root/'dst';dst.write_text('existing')
            with self.assertRaises(OSError):copy_file_on_privilege_error(self.denied,src,dst)
            self.assertEqual(dst.read_text(),'existing')
            with self.assertRaises(OSError):copy_file_on_privilege_error(self.denied,root,root/'link')
    def test_cpu_marker(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'compute.txt').write_text('CPU')
            self.assertTrue(cpu_only_install(root))
            (root/'compute.txt').write_text('CUDA')
            self.assertFalse(cpu_only_install(root))
if __name__=='__main__':unittest.main()
