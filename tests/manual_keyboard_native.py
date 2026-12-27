import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QPlainTextEdit,QPushButton
from PySide6.QtCore import QTimer,Qt
from PySide6.QtTest import QTest
import win32gui
from ekran_klavyesi import Keyboard
app=QApplication([]); w=QWidget();w.setWindowTitle('MFY Native Input Verification');w.setGeometry(20,20,1000,300)
l=QVBoxLayout(w);e=QPlainTextEdit();l.addWidget(e);k=Keyboard();k.setGeometry(20,400,1100,430)
def run():
    try:
        w.activateWindow();e.setFocus();QTest.qWait(200);k.show();QTest.qWait(200)
        assert win32gui.GetForegroundWindow()==int(w.winId()),'Target not foreground'
        def click(label,expected,suggestion=False):
            buttons=k.suggestions if suggestion else k.keys.findChildren(QPushButton)
            b=next(b for b in buttons if b.text()==label)
            pos=b.mapToGlobal(b.rect().center()); k.camera_click(pos.x(),pos.y());QTest.qWait(150)
            actual=e.toPlainText();print(repr(label),repr(actual),repr(expected),flush=True)
            assert actual==expected,(label,actual,expected)
        click('m','m');click('e','me');click('merhaba','merhaba ',True)
        click('n','merhaba n');click('a','merhaba na');click('Enter','merhaba na\n')
        click('i','merhaba na\ni');click('Boşluk','merhaba na\ni ')
        click('ğ','merhaba na\ni ğ');click('Sil','merhaba na\ni ')
        click('m','merhaba na\ni m');click('e','merhaba na\ni me')
        click('merhaba','merhaba na\ni merhaba ',True)
        click('Enter','merhaba na\ni merhaba \n')
        click('Shift','merhaba na\ni merhaba \n')
        click('İ','merhaba na\ni merhaba \nİ')
        click('a','merhaba na\ni merhaba \nİa')
        print('LIVE CAMERA-CLICK PASS',flush=True)
    except Exception:
        import traceback;traceback.print_exc()
    finally:
        k.hide();w.close();app.quit()
w.show();QTimer.singleShot(25000,run);app.exec()

