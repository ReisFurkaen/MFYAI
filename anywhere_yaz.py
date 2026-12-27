"""Taslağı yalnızca isteğin başında doğrulanan boş UIA alanına bırakır."""
import ctypes
import json
import re
import sys
import time

import win32gui
import win32process
import win32api


def duz_metin_yaz(metin, *, tumunu_degistir=False):
    """Tek SendInput çağrısı. Enter, Tab ve diğer kontrol tuşlarını üretme."""
    return _tuslar(metin.encode("utf-16-le"), tumunu_degistir=tumunu_degistir)


def enter_bas(*, fiziksel=False):
    # Chromium tabanlı editörler fiziksel Enter (scan 0x1C) ile
    # yalnızca VK_RETURN taşıyan olayı farklı işleyebilir.
    return _tuslar(b"\x1c\x00", 0 if fiziksel else 13, fiziksel=fiziksel)


def _tuslar(ham, vk=0, *, tumunu_degistir=False, fiziksel=False):
    class Klavye(ctypes.Structure):
        _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort),
                    ("flags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("extra", ctypes.c_size_t)]

    class Veri(ctypes.Union):
        _fields_ = [("key", Klavye), ("pad", ctypes.c_byte * (32 if ctypes.sizeof(ctypes.c_void_p) == 8 else 24))]

    class Girdi(ctypes.Structure):
        _fields_ = [("tip", ctypes.c_ulong), ("veri", Veri)]

    # Ctrl+A ve yeni metni tek seferde, ayrı silme tuşu göndermeden uygula.
    bas = 4 if tumunu_degistir else 0
    olaylar = (Girdi * (bas + len(ham)))()
    if tumunu_degistir:
        for i, (tus, bayrak) in enumerate(((17, 0), (65, 0), (65, 2), (17, 2))):
            olaylar[i] = Girdi(1, Veri(key=Klavye(tus, 0, bayrak, 0, 0)))
    bayrak = 8 if fiziksel else (0 if vk else 4)
    for i in range(0, len(ham), 2):
        kod = int.from_bytes(ham[i:i+2], "little")
        for j in (0, 1):
            olaylar[bas+i+j] = Girdi(1, Veri(key=Klavye(vk, kod, bayrak | (j*2), 0, 0)))
    return ctypes.windll.user32.SendInput(len(olaylar), olaylar, ctypes.sizeof(Girdi)) == len(olaylar)


def yaz(hwnd, pid):
    from comtypes.client import GetModule, CreateObject

    u = GetModule("UIAutomationCore.dll")
    api = CreateObject(u.CUIAutomation, interface=u.IUIAutomation)
    baslik = win32gui.GetWindowText(hwnd)
    root = api.ElementFromHandle(hwnd)

    def aktif():
        return (win32gui.GetForegroundWindow() == hwnd and win32gui.GetWindowText(hwnd) == baslik
                and win32process.GetWindowThreadProcessId(hwnd)[1] == pid)

    def desen(e, numara, arayuz):
        raw = e.GetCurrentPattern(numara)
        return raw.QueryInterface(arayuz) if raw else None

    def alan():
        if not aktif():
            return None
        kosul = api.CreateOrCondition(
            api.CreatePropertyCondition(u.UIA_ControlTypePropertyId, u.UIA_EditControlTypeId),
            api.CreatePropertyCondition(u.UIA_ControlTypePropertyId, u.UIA_DocumentControlTypeId))
        liste = root.FindAll(u.TreeScope_Descendants, kosul)
        adaylar = []
        for i in range(min(80, liste.Length)):
            try:
                e = liste.GetElement(i)
                if (e.CurrentIsPassword or e.CurrentIsOffscreen or not e.CurrentIsEnabled
                        or not e.CurrentIsKeyboardFocusable):
                    continue
                ad = " ".join((e.CurrentName or "", e.CurrentAutomationId or "", e.CurrentHelpText or "")).lower()
                if re.search(r"search|find|arama|ara\b|adres|address|url|password|şifre|command|terminal", ad):
                    continue
                mesaj = re.search(r"mesaj|message|composer|sohbet|reply|yanıt|chat.input|ileti yaz", ad)
                if not mesaj and not e.CurrentHasKeyboardFocus:
                    continue
                if not mesaj and e.CurrentControlType == u.UIA_DocumentControlTypeId:
                    continue
                value = desen(e, u.UIA_ValuePatternId, u.IUIAutomationValuePattern)
                text = None
                if value:
                    if value.CurrentIsReadOnly or value.CurrentValue:
                        continue
                elif mesaj:
                    text = desen(e, u.UIA_TextPatternId, u.IUIAutomationTextPattern)
                    if not text or text.DocumentRange.GetText(32).strip("\r\n\u200b"):
                        continue
                else:
                    continue
                adaylar.append((bool(mesaj), e, value, ad, text))
            except Exception:
                continue
        uygun = [a for a in adaylar if a[0]] or adaylar
        return uygun[0] if len(uygun) == 1 else None

    def baglam():
        # Görünür başlık ve seçili sohbet değişimlerini de yakala.
        durum = []
        for ozellik, deger in ((u.UIA_SelectionItemIsSelectedPropertyId, True),
                               (u.UIA_ControlTypePropertyId, u.UIA_HeaderControlTypeId),
                               (u.UIA_ControlTypePropertyId, u.UIA_ListItemControlTypeId)):
            liste = root.FindAll(u.TreeScope_Descendants, api.CreatePropertyCondition(ozellik, deger))
            for i in range(max(0, liste.Length-12), liste.Length):
                e = liste.GetElement(i)
                if not e.CurrentIsOffscreen and not e.CurrentIsPassword:
                    durum.append((tuple(e.GetRuntimeId()), e.CurrentName))
        return durum

    ilk = alan()
    if not ilk:
        return False
    once = baglam()
    metin = json.loads(sys.stdin.buffer.readline())
    if not isinstance(metin, str) or not 0 < len(metin.strip()) <= 5000 or not aktif():
        return False
    son = alan()
    if not son or ilk[3] != son[3] or not api.CompareElements(ilk[1], son[1]) or once != baglam():
        return False
    _, e, value, _, text = son
    if e.CurrentIsPassword or not aktif():
        return False
    if not value:
        metin = " ".join(metin.split())
        if not metin or not metin.isprintable():
            return False
        e.SetFocus()
        if (any(win32api.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92))
                or text.DocumentRange.GetText(32).strip("\r\n\u200b")
                or not api.CompareElements(api.GetFocusedElement(), e) or not aktif()):
            return False
        if not duz_metin_yaz(metin):
            return False
        for _ in range(5):
            time.sleep(.06)
            if text.DocumentRange.GetText(5001).strip() == metin:
                return True
        return False
    if value.CurrentValue or value.CurrentIsReadOnly or not aktif():
        return False
    value.SetValue(metin)
    return value.CurrentValue.replace("\r\n", "\n") == metin.replace("\r\n", "\n")


if __name__ == "__main__":
    try:
        ok = yaz(int(sys.argv[1]), int(sys.argv[2]))
    except Exception:
        ok = False
    print("1" if ok else "0")
