"""Windows sohbetini erişilebilirlik üzerinden izleyen, tek oturumluk denetleyici."""
import json
import os
from pathlib import Path
import sys
import time

import psutil
import win32api
import win32gui
import win32process
from PySide6.QtCore import QObject, QProcess, QTimer


def uygulama(hwnd):
    if not hwnd:
        return None
    try:
        pid = win32process.GetWindowThreadProcessId(hwnd)[1]
        exe = psutil.Process(pid).name().lower()
        baslik = win32gui.GetWindowText(hwnd).casefold()
    except (psutil.Error, win32api.error):
        return None
    adlar = {"whatsapp": "WhatsApp", "instagram": "Instagram", "gemini": "Gemini"}
    for kod, ad in adlar.items():
        if exe in (kod + ".exe", kod + ".root.exe", kod + "desktop.exe"):
            return ad, exe, pid
        if kod in baslik and exe in {"applicationframehost.exe", "wwahost.exe", "msedge.exe",
                                      "chrome.exe", "msedgewebview2.exe", "instagram.windows.exe"}:
            return ad, exe, pid
    return None


class Masaustu(QObject):
    def __init__(self, kopru):
        super().__init__(kopru)
        self.k = kopru
        self.isci = None
        self.asama = ""
        self.bilgi = lambda metin: None
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.sorgula)
        self.sinir = QTimer(self, singleShot=True)
        self.sinir.timeout.connect(lambda: self.bitir("Uygulama yanıt vermedi. Devralma durdu."))

    def basla(self, hwnd, engelli):
        if self.k.socket is not None or self.asama:
            self.bilgi("Önce etkin devralmayı durdur.")
            return
        app = uygulama(hwnd)
        if not app or app[1] in engelli:
            self.bilgi("WhatsApp, Instagram veya Gemini sohbetini öne getir. Uygulama engel listesini kontrol et.")
            return
        self.ad, _, pid = app
        self.hwnd = hwnd
        self.k.panel.close()
        self.asama = "bul"
        self.bitis = time.monotonic()+30
        self.uyari = self.aday = self.islenen = self.yanit = ""
        self.tur = 0
        self.kimlik = self.baslik = ""
        p = self.isci = QProcess(self)
        p.readyReadStandardOutput.connect(lambda: self.oku(p))
        p.finished.connect(lambda *_: self.bitti(p))
        p.errorOccurred.connect(lambda e: self.bitti(p) if e == QProcess.FailedToStart else None)
        py = Path(sys.executable).with_name("python.exe")
        p.start(str(py), [str(Path(__file__).with_name("anywhere_gonder.py")), str(hwnd), str(pid), self.ad])
        self.sorgula()

    def bitti(self, p):
        p.deleteLater()
        if self.isci is p:
            self.isci = None
            self.bitir("Windows sohbet okuyucusu kapandı.")

    def hazir(self):
        # Başlatma penceresinden çıkarken yalnızca MFYAI'daki odağı geri ver.
        try:
            on = win32gui.GetForegroundWindow()
            if not on or win32process.GetWindowThreadProcessId(on)[1] == os.getpid():
                win32gui.SetForegroundWindow(self.hwnd)
        except win32api.error:
            pass
        self.asama = "izle"
        self.bilgi(f"{self.ad} · Otomatik devralma açık. Durdurmak için Ctrl+Alt+F12.")
        self.sorgula()

    def sorgula(self):
        if self.asama not in ("bul", "izle", "yaz") or not self.isci:
            return
        veri = {}
        if self.asama != "bul" and not self.k.gecerli():
            self.bitir("Süre doldu.")
            return
        if self.asama == "yaz":
            veri = {"key": self.islenen, "text": self.yanit, "deadline": self.k.son}
        self.isci.write(json.dumps(veri).encode("ascii")+b"\n")
        self.sinir.start(15000)

    def oku(self, p):
        if p is not self.isci or not p.canReadLine():
            return
        self.sinir.stop()
        try:
            veri = json.loads(bytes(p.readLine()))
            self.isle(veri)
        except (KeyError, ValueError, TypeError, IndexError):
            self.bitir("Sohbet verisi doğrulanamadı.")

    def isle(self, v):
        if "error" in v:
            self.bitir(v["error"])
            return
        if "wait" in v:
            self.aday = ""
            if self.asama == "bul" and time.monotonic() > self.bitis:
                self.bitir(v["wait"])
                return
            if self.uyari != v["wait"]:
                self.uyari = v["wait"]
                self.bilgi(self.uyari)
            self.timer.start(2200)
            return
        if self.uyari:
            self.uyari = ""
            self.k.durum.emit(f"{self.ad} · Devralma etkin")
        if self.asama == "bul":
            self.kimlik, self.baslik = v["id"], v["title"]
            self.asama = "baslat"
            self.k.baslat(self, {})
            return
        if not self.k.gecerli():
            self.bitir("Süre doldu.")
            return
        if self.asama == "yaz":
            if v.get("changed"):
                self.yanit = ""
                self.asama = "izle"
                self.timer.start(600)
                return
            if not v.get("sent"):
                self.bitir("Gönderim doğrulanamadı.")
                return
            self.yanit = ""
            self.aday = ""
            self.tur += 1
            self.asama = "izle"
            if self.ad == "Gemini":
                self.k.durum.emit(f"Gemini · {self.tur}. tur · Yeni yanıt bekleniyor…")
            self.timer.start(1400)
            return
        if v["id"] != self.kimlik:
            self.bitir("Sohbet değişti.")
            return
        key = v["key"]
        if key != self.aday:
            self.aday = key
            self.sabit = time.monotonic() + (4 if self.ad == "Gemini" else 1.3)
        elif key != self.islenen and v["direction"] == "gelen" and time.monotonic() >= self.sabit:
            self.islenen = key
            self.asama = "yanit"
            self.k.durum.emit(f"{self.ad} · Groq yanıt hazırlıyor…")
            baglam = "\n".join(("Ben" if rol == "ben" else "Karşı taraf" if rol == "gelen" else "Belirsiz")
                               + ": " + t for rol, t in v["messages"])
            self.k.mesaj({"jid":self.kimlik, "text":self.ad + "\n" + baglam[-5800:]})
            return
        self.timer.start(1100)

    def ilet(self, metin):
        self.yanit = " ".join(metin.split())
        self.asama = "yaz" if self.yanit else "izle"
        self.sorgula()

    def bitir(self, neden):
        if self.k.socket is self:
            self.k.durdur(neden)
        else:
            self.abort()
        self.bilgi(neden)

    def abort(self):
        self.timer.stop()
        self.sinir.stop()
        self.asama = self.baslik = self.kimlik = self.yanit = ""
        if self.isci:
            p, self.isci = self.isci, None
            p.kill()
