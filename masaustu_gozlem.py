"""Ekran koordinat dönüşümü, kısa ömürlü öğe kimlikleri ve odak denetimi."""
import json
import subprocess
import sys
import time
from pathlib import Path
import win32gui
from PIL import ImageGrab
import gorev
from araclar import ekran_ajan as ekran


class MasaustuGozlem:
    def __init__(self):
        self.ogeler = {}
        self.hwnd = None
        self.boyut = None
        self.zaman = 0
        self.sira = 0

    def yakala(self):
        ret = ekran._bulut_onayi()
        if ret:
            raise PermissionError(ret)
        ekran._kendini_kucult()
        self.hwnd = win32gui.GetForegroundWindow()
        rect = win32gui.GetWindowRect(self.hwnd)
        # Tam sanal ekran: negatif koordinatlı ikincil monitörler de korunur.
        import win32api
        x, y = win32api.GetSystemMetrics(76), win32api.GetSystemMetrics(77)
        image = ImageGrab.grab(all_screens=True)
        self.origin = (x,y)
        self.boyut = image.size
        k, _ = ekran._kucult(image, 1280)
        self.image_size = k.size
        self.ogeler = {}
        try:
            r = gorev.sureci_calistir([sys.executable,str(Path(__file__).with_name('masaustu_uia.py')),str(self.hwnd)],
                timeout=2.5, capture_output=True, text=True, encoding='utf-8',
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            items = json.loads(r.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            items = []
        self.sira += 1
        for i, item in enumerate(items):
            l,t,r,b = item['rect']
            if not (rect[0] <= (l+r)/2 <= rect[2] and rect[1] <= (t+b)/2 <= rect[3]):
                continue
            item['id'] = f'{self.sira}.{i}'
            self.ogeler[item['id']] = item
        self.zaman = time.monotonic()
        return {'id':self.sira, 'pencere':win32gui.GetWindowText(self.hwnd),
                'goruntu_boyutu':list(k.size),
                'ogeler':[{'id':i['id'],'ad':i['ad'],'tur':i['tur'],
                          'xy':list(self.goruntu_noktasi((i['rect'][0]+i['rect'][2])/2,(i['rect'][1]+i['rect'][3])/2))}
                         for i in self.ogeler.values()],
                'image':ekran._b64(k)}

    def goruntu_noktasi(self, x, y):
        return (round((x-self.origin[0])*self.image_size[0]/self.boyut[0]),
                round((y-self.origin[1])*self.image_size[1]/self.boyut[1]))

    def nokta(self, oge_id='', x=None, y=None):
        if win32gui.GetForegroundWindow() != self.hwnd or time.monotonic()-self.zaman > 30:
            raise ValueError('Gözlem eskidi veya odak değişti. Yeni ekrandan hedef seç.')
        if oge_id:
            if oge_id not in self.ogeler:
                raise ValueError('Öğe kimliği güncel gözlemde yok.')
            l,t,r,b = self.ogeler[oge_id]['rect']
            return ((l+r)//2,(t+b)//2)
        if x is None or y is None or not (0 <= x < self.image_size[0] and 0 <= y < self.image_size[1]):
            raise ValueError('Koordinat görüntü sınırları dışında. Öğenin kimliğini kullan veya yeni görüntüyü incele.')
        return (self.origin[0]+round(x*self.boyut[0]/self.image_size[0]),
                self.origin[1]+round(y*self.boyut[1]/self.image_size[1]))
