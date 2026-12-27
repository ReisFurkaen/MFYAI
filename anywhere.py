"""Windows genel kısayolları, seçime duyarlı yardımcı menü ve sistem tepsisi."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import sys

import psutil
import win32api
import win32gui
import win32process
from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtGui import QCursor, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFormLayout, QKeySequenceEdit, QLabel, QLineEdit,
    QMenu, QPushButton, QScrollArea, QStyle, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from anywhere_panel import Bolge, ISLEMLER, Panel, SOR, konumla
from anywhere_kopya import secimi_kopyala
from anywhere_web import Kopru
from anywhere_masaustu import uygulama
from ui_bilesenleri import CamYuzey

TUSLAR = {"Hızlı sohbet": "Alt+Space", SOR: "Alt+Q", "Cevap hazırla": "Alt+C",
          "Ekran bölgesi": "Alt+S", "Agent paneli": "Alt+A", "Sohbeti devral": "Ctrl+Alt+D",
          "Durdur": "Ctrl+Alt+F12"}
SECENEKLER = {
    "sag": ("Sağ tıkta MFYAI menüsü", True),
    "simge": ("Proaktif · metin sürükleyerek seçilince simge göster", False),
    "tepsi": ("Kapatınca sistem tepsisinde çalışmayı sürdür (ses ve görevler dahil)", False),
    "web": ("Tarayıcı ve Gezgin köprüsüne izin ver", False),
}
user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]


class Anywhere(QWidget):
    def __init__(self, ana):
        super().__init__(None, Qt.Tool)
        self.ana = ana
        self.cikis = False
        self.panel = Panel()
        self.bolge = None
        self.kopru = Kopru(self.panel)
        self.kayit = {}
        self.sira = 0
        python = Path(sys.executable).with_name("python.exe")
        self.yorumlayici = str(python) if python.is_file() else sys.executable
        self.ayar = ana.ayarlar.al("anywhere")
        if not isinstance(self.ayar, dict):
            self.ayar = {}
        self.ayar_kur()
        self.tepsi_kur()
        self.kopru.yerel.bilgi = self.devralma_bilgisi
        self.menu = CamYuzey(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                           Qt.WindowDoesNotAcceptFocus)
        self.menu.setAttribute(Qt.WA_ShowWithoutActivating)
        kutu = QVBoxLayout(self.menu)
        kutu.setContentsMargins(15, 14, 15, 17)
        kutu.setSpacing(2)
        for ad in list(ISLEMLER)[:-1] + ["Sohbeti devral…"]:
            b = QPushButton(ad)
            b.setObjectName("secimIslemi")
            b.setMinimumHeight(29)
            b.clicked.connect(lambda _, a=ad: self.sec(a))
            kutu.addWidget(b)
        self.kapan = QTimer(self, singleShot=True)
        self.kapan.timeout.connect(self.gizle)
        self.sol = self.sag = False
        self.bas = self.hedef = self.sorgu = None
        self.metin = ""
        self.fare = QTimer(self)
        self.fare.timeout.connect(self.izle)
        self.uygula()

    def ayar_kur(self):
        self.sayfa = QScrollArea()
        self.sayfa.setWidgetResizable(True)
        govde = QWidget()
        self.sayfa.setWidget(govde)
        form = QFormLayout(govde)
        form.setContentsMargins(20, 18, 20, 18)
        self.kutular = {}
        for key, (ad, varsayilan) in SECENEKLER.items():
            w = QCheckBox(ad)
            w.setChecked(self.ayar.get(key, varsayilan) is True)
            form.addRow(w)
            self.kutular[key] = w
        self.engel = QLineEdit(str(self.ayar.get("engel", "")))
        self.engel.setPlaceholderText("örn. chrome.exe, keepass.exe")
        form.addRow("Seçimden hariç tut", self.engel)
        self.tuslar = {}
        for ad, deger in TUSLAR.items():
            edit = QKeySequenceEdit()
            edit.setMaximumSequenceLength(1)
            edit.setClearButtonEnabled(True)
            edit.setKeySequence(QKeySequence(str(self.ayar.get(ad, deger))))
            self.tuslar[ad] = edit
            form.addRow(ad, edit)
        kaydet = QPushButton("Kaydet ve uygula")
        kaydet.clicked.connect(self.kaydet)
        form.addRow(kaydet)
        self.durum = QLabel()
        self.durum.setWordWrap(True)
        form.addRow(self.durum)
        aciklama = QLabel("Kısayolu silerek kapatabilirsin. Seçimi sor ve Cevap hazırla, metni doğrudan modele yollar. "
                          "Seçim okunamıyorsa Ctrl+C denenir. Cevap hazırla boş mesaj alanına taslak yazar. "
                          "Engeller yalnızca otomatik seçim ve "
                          "seçim kısayolları için geçerlidir. Ekran bölgesi elle seçilir.\n\n"
                          "Masaüstünde Sohbeti devral, son gelen mesajdan itibaren otomatik gönderir. "
                          "Son 6 mesaj Groq GPT-OSS 120B’ye iletilebilir. Gemini’de yazma kutusundaki "
                          "taslağı değiştirir. Başlamadan önce süreyi ve üslubu belirle. "
                          "Kurulum için README’deki Anywhere bölümüne bak.")
        aciklama.setWordWrap(True)
        form.addRow(aciklama)
        self.ajan = QLabel("Devralınan sohbet yok.")
        self.ajan.setTextFormat(Qt.PlainText)
        self.ajan.setWordWrap(True)
        self.kopru.durum.connect(self.ajan.setText)
        form.addRow(self.ajan)
        dur = QPushButton("Devralmayı ve etkin AI görevini durdur")
        dur.clicked.connect(self.durdur)
        form.addRow(dur)
        self.ana.ayar_sekmeleri.addTab(self.sayfa, "Anywhere")

    def kaydet(self):
        yeni = {k: w.isChecked() for k, w in self.kutular.items()}
        yeni["engel"] = self.engel.text()
        for ad, w in self.tuslar.items():
            seq = w.keySequence()
            if not seq.isEmpty() and self.kod(seq) is None:
                self.durum.setText(ad + " için Ctrl, Alt veya Win ile harf, sayı, boşluk ya da F1–F24 seç.")
                return
            yeni[ad] = seq.toString()
        if not self.ana.ayarlar.toplu_kaydet({"anywhere": yeni}):
            self.durum.setText("Ayarlar kaydedilemedi.")
            return
        self.ayar = yeni
        self.uygula()

    @staticmethod
    def kod(seq):
        tus = seq[0]
        k = tus.key().value
        m = tus.keyboardModifiers()
        mod = sum(i for flag, i in ((Qt.AltModifier, 1), (Qt.ControlModifier, 2),
                                     (Qt.ShiftModifier, 4), (Qt.MetaModifier, 8)) if m & flag)
        if Qt.Key_F1.value <= k <= Qt.Key_F24.value:
            k = 112 + k - Qt.Key_F1.value
        elif not (65 <= k <= 90 or 48 <= k <= 57 or k == 32):
            return None
        return (mod | 0x4000, k) if mod & 11 else None

    def birak(self):
        for i in self.kayit:
            user32.UnregisterHotKey(int(self.winId()), i)
        self.kayit.clear()

    def uygula(self):
        self.birak()
        self.gizle()
        sorun = []
        for i, (ad, edit) in enumerate(self.tuslar.items(), 1):
            seq = edit.keySequence()
            if seq.isEmpty():
                continue
            kod = self.kod(seq)
            if kod and user32.RegisterHotKey(int(self.winId()), i, *kod):
                self.kayit[i] = ad
            else:
                sorun.append(seq.toString() + " kullanılamıyor")
        self.engelli = {s.strip().casefold() for s in str(self.ayar.get("engel", "")).split(",")}
        self.sag_acik = self.ayar.get("sag", True) is True
        self.simge = self.ayar.get("simge") is True
        if self.sag_acik or self.simge:
            self.fare.start(20)
        else:
            self.fare.stop()
        if not self.kopru.ayarla(self.ayar.get("web") is True):
            sorun.append("Köprü açılamadı. Diğer MFYAI örneğini kapat.")
        self.durum.setText(" · ".join(sorun) or "Ayarlar etkin.")
        if sorun and self.tray.isVisible():
            self.tray.showMessage("MFYAI Anywhere", self.durum.text())

    def nativeEvent(self, eventType, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == 0x0312 and msg.wParam in self.kayit:
            ad = self.kayit[msg.wParam]
            QTimer.singleShot(0, lambda: self.komut(ad))
            return True, 0
        return super().nativeEvent(eventType, message)

    def tepsi_kur(self):
        self.tray = QSystemTrayIcon(self.ana.style().standardIcon(QStyle.SP_ComputerIcon), self)
        self.tray.setToolTip("MFYAI Anywhere")
        self.tray_menu = QMenu()
        for ad in ("MFYAI aç", "Hızlı sohbet", "Ekran bölgesi", "Agent paneli", "Durdur", "Çıkış"):
            self.tray_menu.addAction(ad).triggered.connect(lambda _, a=ad: self.komut(a))
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(lambda neden: self.komut("MFYAI aç")
                                    if neden == QSystemTrayIcon.Trigger else None)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def devralma_bilgisi(self, metin):
        self.ajan.setText(metin)
        if self.tray.isVisible():
            self.tray.showMessage("MFYAI · Sohbeti devral", metin)

    def komut(self, ad):
        hwnd = self.hedef if self.menu.isVisible() else win32gui.GetForegroundWindow()
        self.gizle()
        if self.bolge is not None and ad not in ("Durdur", "Çıkış"):
            self.bolge.close()
            return
        if ad == "Durdur":
            self.durdur()
        elif ad == "Sohbeti devral":
            self.kopru.yerel.basla(hwnd, self.engelli)
        elif ad == "Çıkış":
            self.cikis = True
            self.ana.close()
            QApplication.quit()
        elif ad in ("MFYAI aç", "Agent paneli"):
            self.ana.showNormal()
            if ad == "Agent paneli":
                self.ana._sayfa_goster(1)
                self.ana.ayar_sekmeleri.setCurrentWidget(self.sayfa)
            self.ana.raise_()
            self.ana.activateWindow()
        elif ad == "Ekran bölgesi":
            if self.bolge is None:
                self.panel.close()
                self.bolge = Bolge(QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen())
                self.bolge.destroyed.connect(self.bolge_bitti)
                self.bolge.secildi.connect(lambda foto: self.panel.ac(foto=foto))
                self.bolge.show()
                self.bolge.activateWindow()
        elif ad == "Hızlı sohbet":
            self.panel.ac()
        else:
            self.oku(ad)

    def bolge_bitti(self):
        self.bolge = None

    def izle(self):
        sol, sag = (bool(win32api.GetAsyncKeyState(i) & 0x8000) for i in (1, 2))
        once_sol, once_sag = self.sol, self.sag
        self.sol, self.sag = sol, sag
        if self.bolge is not None:
            return
        if not (sol != once_sol or sag != once_sag or self.hedef):
            return
        p = QCursor.pos()
        hwnd = win32gui.GetForegroundWindow()
        if self.hedef and (hwnd != self.hedef or win32api.GetAsyncKeyState(27) & 0x8000):
            self.gizle()
        if self.menu.isVisible() and self.menu.geometry().contains(p):
            self.bas = None
            return
        if (sol and not once_sol) or (sag and not once_sag):
            self.gizle()
            self.bas = (p, hwnd) if sol and self.simge else None
        if once_sag and not sag and self.sag_acik:
            self.oku("menu")
        elif once_sol and not sol and self.bas:
            bas, eski = self.bas
            self.bas = None
            if hwnd == eski and (p-bas).manhattanLength() > 6:
                self.oku("simge")

    def oku(self, ad):
        self.gizle()
        hwnd = win32gui.GetForegroundWindow()
        otomatik = ad in ("menu", "simge")
        try:
            pid = win32process.GetWindowThreadProcessId(hwnd)[1]
            exe = psutil.Process(pid).name().casefold()
            if not hwnd or exe in self.engelli:
                return
            if pid == os.getpid():
                if not otomatik:
                    alan = QApplication.focusWidget()
                    if hasattr(alan, "textCursor"):
                        self.panel.dogrudan(alan.textCursor().selectedText().replace("\u2029", "\n"), ad)
                    elif isinstance(alan, QLineEdit) and alan.echoMode() == QLineEdit.Normal:
                        self.panel.dogrudan(alan.selectedText(), ad)
                return
        except (OSError, psutil.Error, win32api.error):
            return
        p = QCursor.pos()
        self.hedef = hwnd
        proc = QProcess(self)
        self.sorgu = proc

        def tamam(*_):
            if self.sorgu is not proc:
                return
            self.sorgu = None
            proc.deleteLater()
            if hwnd != win32gui.GetForegroundWindow():
                self.gizle()
                return
            try:
                metin = json.loads(bytes(proc.readAllStandardOutput()))
            except ValueError:
                metin = ""
            if metin is None:
                self.gizle()
                if not otomatik:
                    self.panel.dogrudan("", ad)
            elif not otomatik:
                self.isle(hwnd, exe, metin, ad)
            elif metin or ad == "menu":
                self.exe = exe
                self.metin = metin
                devral = ad == "menu" and bool(uygulama(hwnd))
                for i, b in enumerate(self.menu.findChildren(QPushButton)):
                    b.setVisible(devral if b.text() == "Sohbeti devral…" else
                                 i == 0 or (ad == "menu" and bool(metin or devral)))
                self.menu.adjustSize()
                konumla(self.menu, p, ad == "menu")
                self.kapan.start(10000 if ad == "menu" else 5000)
            else:
                self.gizle()

        proc.finished.connect(tamam)
        proc.errorOccurred.connect(lambda e: tamam() if e == QProcess.FailedToStart else None)
        x, y = win32api.GetCursorPos()
        proc.start(self.yorumlayici, [str(Path(__file__).with_name("anywhere_secim.py")), str(hwnd), str(x), str(y)])
        QTimer.singleShot(2500, proc, proc.kill)

    def sec(self, ad):
        if ad == "Sohbeti devral…":
            self.komut("Sohbeti devral")
        elif self.hedef:
            self.isle(self.hedef, self.exe, self.metin, ad)

    def isle(self, hwnd, exe, metin, ad):
        self.gizle()
        no = self.sira

        def guncel():
            return no == self.sira and win32gui.GetForegroundWindow() == hwnd

        def tamam(secim):
            if guncel():
                self.panel.dogrudan(secim, ad, exe, hwnd)

        if metin.strip():
            tamam(metin)
        elif guncel():
            secimi_kopyala(hwnd, exe, guncel, tamam)

    def gizle(self):
        self.sira += 1
        self.menu.hide()
        self.kapan.stop()
        self.metin = ""
        self.hedef = None
        if self.sorgu:
            proc, self.sorgu = self.sorgu, None
            proc.finished.connect(proc.deleteLater)
            proc.kill()

    def durdur(self):
        self.gizle()
        self.kopru.durdur()
        self.panel.close()
        if self.bolge is not None:
            self.bolge.close()
        sahip = getattr(self.ana.ai, "otonom_sahibi", None)
        if sahip:
            sahip.durdur()
        self.ana._gorevi_durdur()

    def tepsiye_al(self):
        if not self.cikis and self.ayar.get("tepsi") is True and self.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable():
            self.ana.hide()
            self.tray.showMessage("MFYAI", "Arka planda çalışıyor. Kapatmak için tepsiden Çıkış’ı seç.")
            return True
        return False

    def kapat(self):
        self.fare.stop()
        self.birak()
        self.durdur()
        self.kopru.ayarla(False)
        self.tray.hide()
