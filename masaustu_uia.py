"""UIA sağlayıcısının takılması ana ajanı kilitlemesin: kısa ömürlü okuma süreci."""
import json
import sys
import time


def oku(hwnd):
    from pywinauto import Desktop
    root = Desktop(backend='uia').window(handle=hwnd).wrapper_object()
    bas = time.monotonic()
    sonuc = []
    for e in root.iter_descendants():
        if time.monotonic()-bas > .8 or len(sonuc) >= 70:
            break
        try:
            tur = e.element_info.control_type
            if tur not in {'Button','Hyperlink','Edit','ComboBox','MenuItem','TabItem','CheckBox','RadioButton','ListItem','TreeItem'}:
                continue
            if not e.is_visible() or not e.is_enabled() or e.element_info.element.CurrentIsPassword:
                continue
            r = e.rectangle()
            if r.width() <= 0 or r.height() <= 0:
                continue
            ad = e.window_text().strip()
            if ad:
                sonuc.append({'ad':ad[:90], 'tur':tur, 'rect':[r.left,r.top,r.right,r.bottom]})
        except Exception:
            continue
    return sonuc


if __name__ == '__main__':
    try:
        print(json.dumps(oku(int(sys.argv[1])),ensure_ascii=True))
    except Exception:
        print('[]')
