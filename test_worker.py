# SPDX-License-Identifier: GPL-3.0-only
import unittest
from worker import chunks
class ChunkTests(unittest.TestCase):
    def test_ascii(self):
        self.assertEqual(list(chunks('Hello world. Again!',100)),['Hello world. Again!'])
    def test_multilingual(self):
        for text in ('বাংলা ভাষায় লেখা। '*100,'日本語の文章。'*100,'தமிழ் மொழி '*100):
            parts=list(chunks(text,50));self.assertTrue(all(0<len(p)<=50 for p in parts));self.assertEqual(''.join(''.join(parts).split()),''.join(text.split()))
    def test_empty(self):self.assertEqual(list(chunks('  ',50)),[])
    def test_unbroken(self):self.assertEqual(list(chunks('a'*101,50)),['a'*50,'a'*50,'a'])
if __name__=='__main__':unittest.main()
