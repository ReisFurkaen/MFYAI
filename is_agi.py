"""İş akışı tanımları: döngüsüz bağımlılık grafiği ve kalıcı dosya biçimi."""
import json
from pathlib import Path


def sirala(dugumler):
    if not isinstance(dugumler, list) or not 1 <= len(dugumler) <= 100:
        raise ValueError("Akış 1–100 görev içermeli.")
    for d in dugumler:
        if not isinstance(d, dict) or not isinstance(d.get('id'), str) or not d['id'].strip():
            raise ValueError('Her görev boş olmayan bir metin kimliği taşımalı.')
        if not isinstance(d.get('bagli'), list) or not all(isinstance(i, str) for i in d['bagli']):
            raise ValueError('Bağımlılıklar görev kimliklerinden oluşan bir liste olmalı.')
        if not isinstance(d.get('hedef'), str) or not d['hedef'].strip():
            raise ValueError('Her görevin bir hedefi olmalı.')
    idler = [d['id'] for d in dugumler]
    if len(set(idler)) != len(idler):
        raise ValueError("Görev kimlikleri benzersiz olmalı.")
    kalan = {str(d['id']): set(map(str, d.get('bagli', []))) for d in dugumler}
    if any(not b.issubset(set(idler)) for b in kalan.values()):
        raise ValueError("Bulunamayan bir göreve bağımlılık var.")
    sonuc = []
    while kalan:
        hazir = [i for i, b in kalan.items() if not b]
        if not hazir:
            raise ValueError("Döngüsel bağımlılık var; bağlantıları düzelt.")
        for i in hazir:
            sonuc.append(i)
            kalan.pop(i)
        for b in kalan.values():
            b.difference_update(hazir)
    return sonuc


def yukle(yol):
    p = Path(yol)
    if p.stat().st_size > 1024*1024:
        raise ValueError("Akış dosyası çok büyük.")
    v = json.loads(p.read_text(encoding='utf-8'))
    d = v['gorevler']
    sirala(d)
    for g in d:
        if not isinstance(g.get('hedef'), str) or not g['hedef'].strip():
            raise ValueError("Her görevin bir hedefi olmalı.")
    return d
