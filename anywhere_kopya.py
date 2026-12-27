"""Yalnızca açık kullanıcı komutunda Ctrl+C ile yeni, hedefe ait metni al."""
import ctypes
from ctypes import wintypes
import time

import win32api
import win32gui
import win32process
from PySide6.QtCore import QMimeData, QTimer
from PySide6.QtWidgets import QApplication

user = ctypes.WinDLL("user32")
user.GetClipboardOwner.restype = wintypes.HWND
user.GetClipboardSequenceNumber.restype = wintypes.DWORD
TERMINAL = {"cmd.exe", "windowsterminal.exe", "powershell.exe", "pwsh.exe", "conhost.exe",
            "mintty.exe", "wezterm-gui.exe", "alacritty.exe", "openconsole.exe"}


def pencere_pid(hwnd):
    try:
        return win32process.GetWindowThreadProcessId(hwnd)[1] if hwnd else None
    except win32api.error:
        return None


def yedekle(pano):
    veri = pano.mimeData()
    kopya = QMimeData()
    toplam = 0
    for tur in veri.formats() if veri else ():
        ham = veri.data(tur)
        toplam += ham.size()
        if toplam > 16 * 1024 * 1024:
            return None
        kopya.setData(tur, ham)
    return kopya


def secimi_kopyala(hwnd, exe, guncel, tamam):
    pid = pencere_pid(hwnd)
    if not pid or exe in TERMINAL or win32gui.GetClassName(hwnd) in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"):
        tamam("")
        return
    pano = QApplication.clipboard()
    son = time.monotonic() + 1.5

    def basla():
        if not guncel() or win32gui.GetForegroundWindow() != hwnd:
            return
        if any(win32api.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92, 67)):
            if time.monotonic() < son:
                QTimer.singleShot(35, basla)
            else:
                tamam("")
            return
        once = user.GetClipboardSequenceNumber()
        eski = yedekle(pano)
        if (eski is None or once != user.GetClipboardSequenceNumber() or not guncel()
                or win32gui.GetForegroundWindow() != hwnd or pencere_pid(hwnd) != pid):
            tamam("")
            return
        win32api.keybd_event(17, 0, 0, 0)
        try:
            win32api.keybd_event(67, 0, 0, 0)
            win32api.keybd_event(67, 0, 2, 0)
        finally:
            win32api.keybd_event(17, 0, 2, 0)
        bitis = time.monotonic() + .85

        def kontrol():
            no = user.GetClipboardSequenceNumber()
            if no == once:
                if time.monotonic() < bitis:
                    QTimer.singleShot(30, kontrol)
                else:
                    tamam("")
                return
            if pencere_pid(user.GetClipboardOwner()) != pid:
                tamam("")
                return
            metin = pano.text()
            if no != user.GetClipboardSequenceNumber() or pencere_pid(user.GetClipboardOwner()) != pid:
                tamam("")
                return
            if eski.formats():
                pano.setMimeData(eski)
            else:
                pano.clear()
            tamam(metin[:12001])

        QTimer.singleShot(65, kontrol)

    basla()
