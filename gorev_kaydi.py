"""Görev kontrol noktaları: otomatik eylem tekrarı yapmadan devam bağlamı."""
import json
import re
from pathlib import Path
from depolama import _yaz
from veri_yollari import veri_koku

ROOT = veri_koku()/'gorev_kayitlari'

def kaydet(kimlik, durum):
    if not re.fullmatch(r'[a-f0-9]{32}',kimlik): raise ValueError('Geçersiz görev kimliği')
    ROOT.mkdir(parents=True,exist_ok=True)
    if not _yaz(str(ROOT/(kimlik+'.json')),{'surum':1,'kimlik':kimlik,'durum':durum}):
        raise OSError('Görev kontrol noktası kaydedilemedi; yeni eylem durduruldu.')

def yukle(yol):
    p=Path(yol)
    if p.stat().st_size>10*1024*1024: raise ValueError('Görev kaydı çok büyük')
    data=json.loads(p.read_text(encoding='utf-8'))
    state=data.get('durum')
    if data.get('surum')!=1 or not isinstance(state,dict) or not isinstance(state.get('hedef'),str):
        raise ValueError('Geçerli görev kaydı değil')
    return state
