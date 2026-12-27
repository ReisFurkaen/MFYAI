"""Kullanıcı kayıtlarını kaynak koddan ayırır; eski dosyaları silmeden taşır."""
import os
import shutil
import threading
from pathlib import Path

_LOCK=threading.RLock()
LEGACY=Path(__file__).resolve().parent

def veri_koku():
    return Path(os.environ.get('MFY_VERI_DIZINI') or Path(os.environ.get('LOCALAPPDATA',Path.home()))/'MFYAI')

def veri_yolu(ad):
    if Path(ad).name!=ad:raise ValueError('Yalnızca dosya adı bekleniyor')
    target=veri_koku()/ad
    with _LOCK:
        target.parent.mkdir(parents=True,exist_ok=True)
        old=LEGACY/ad
        if not target.exists() and old.is_file() and old.resolve()!=target.resolve():
            # JSON bozuk olsa da kopyala: depo katmanı yazmayı engelleyip hatayı gösterecek.
            temp=target.with_name(target.name+'.migration.tmp')
            shutil.copy2(old,temp)
            os.replace(temp,target)
    return str(target)
