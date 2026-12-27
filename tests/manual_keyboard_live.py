import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QPlainTextEdit,QPushButton
from ekran_klavyesi import Keyboard
app=QApplication([])
w=QWidget();w.setWindowTitle('MFY Klavye - Test Alani');w.setGeometry(60,50,1050,330)
l=QVBoxLayout(w);e=QPlainTextEdit();e.setPlaceholderText('Yalniz test metni');l.addWidget(e)
k=Keyboard();k.setWindowTitle('MFY Klavye - Canli Test');k.setGeometry(60,420,1100,430)
b=QPushButton('Test klavyesini ac');l.addWidget(b)
def show():
    e.setFocus();k.show()
b.clicked.connect(show)
w.show();app.aboutToQuit.connect(k.close)
sys.exit(app.exec())
