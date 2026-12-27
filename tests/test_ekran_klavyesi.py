import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from ekran_klavyesi import Keyboard

class KeyboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.k=Keyboard();self.k.target=123;self.events=[]
        self.k.send=lambda text=None,vk=None:self.events.append((text,vk)) or True
        self.mock=patch.object(Keyboard,'foreground',return_value=123);self.mock.start()
    def tearDown(self): self.mock.stop();self.k.deleteLater();self.app.processEvents()
    def test_space_is_virtual_key(self):
        self.k.type(' ');self.assertEqual(self.events[-1],(None,32))
    def test_completion_and_next_word(self):
        for c in 'merh':self.k.type(c)
        self.assertEqual(self.k.suggestions[0].text(),'merhaba')
        self.k.complete(0)
        self.assertEqual(self.events[-1],(None,32))
        self.assertEqual(self.k.suggestions[0].text(),'nasılsın')
    def test_correction_waits_for_space_and_can_undo(self):
        for c in 'merhba':self.k.type(c)
        self.assertIsNone(self.k.undo)
        self.k.type(' ')
        self.assertEqual(self.k.undo,('merhba','merhaba'))
        self.k.type('back');self.assertEqual(self.k.word,'merhba')
    def test_target_change_cancels_old_completion(self):
        self.k.word='merh';self.k.refresh()
        with patch.object(Keyboard,'foreground',return_value=456):self.k.complete(0)
        self.assertEqual(self.events,[])

    def test_failed_space_keeps_word_for_retry(self):
        self.k.word='merhaba'
        self.k.send=lambda **kwargs:False
        self.k.type(' ')
        self.assertEqual(self.k.word,'merhaba')
        self.assertIsNone(self.k.undo)
    def test_failed_enter_does_not_discard_word(self):
        self.k.word='merhaba'
        self.k.send=lambda **kwargs:False
        self.k.type('enter')
        self.assertEqual(self.k.word,'merhaba')
    def test_failed_completion_stops_input(self):
        self.k.word='me';self.k.refresh()
        calls=[]
        self.k.send=lambda **kwargs:calls.append(kwargs) or False
        self.k.complete(0)
        self.assertEqual(calls,[{'vk':8}])
