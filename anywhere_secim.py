"""Tek UIA sorgusu. Yanıt vermeyen sağlayıcıyı ana uygulama sonlandırabilir."""
import ctypes
from ctypes.wintypes import POINT
import json
import sys


def secim(hwnd, x, y):
    import win32gui
    from comtypes.client import GetModule, CreateObject

    u = GetModule("UIAutomationCore.dll")
    api = CreateObject(u.CUIAutomation, interface=u.IUIAutomation)
    focus = api.GetFocusedElement()
    if focus and focus.CurrentIsPassword:
        return None
    root = api.ElementFromHandle(hwnd)
    walker = api.RawViewWalker

    def oku(element):
        # Aynı süreçteki farklı bir pencerenin seçimini kullanma.
        zincir = []
        for _ in range(96):
            if not element:
                return ""
            if element.CurrentIsPassword:
                return None
            zincir.append(element)
            if api.CompareElements(element, root) or element.CurrentNativeWindowHandle == hwnd:
                break
            element = walker.GetParentElement(element)
        else:
            return ""
        for item in zincir:
            try:
                pattern = item.GetCurrentPattern(u.UIA_TextPatternId)
                if not pattern:
                    continue
                ranges = pattern.QueryInterface(u.IUIAutomationTextPattern).GetSelection()
                if ranges and ranges.Length:
                    text = ranges.GetElement(0).GetText(12001)
                    if text and text.strip():
                        return text
            except Exception:
                continue
        return ""

    if win32gui.GetForegroundWindow() != hwnd:
        return None
    try:
        # Klavyeyle seçilen metin imleçten farklı bir alanda olabilir.
        text = oku(focus)
        if text is None or text:
            return text
    except Exception:
        pass
    try:
        point = POINT(x, y)
        text = oku(api.ElementFromPoint(point))
        if text is None or text:
            return text
    except Exception:
        pass
    return ""


if __name__ == "__main__":
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
        result = secim(*map(int, sys.argv[1:]))
    except Exception:
        result = ""
    print(json.dumps(result, ensure_ascii=True))
