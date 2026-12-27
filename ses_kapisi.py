"""Sesli asistanın uyandırma ve tek komutluk dinleme kapısı.

Ses tanıma motorundan bağımsızdır. Benzerlik tahmini yerine açık MFY
okunuşları ve sözcük sınırları kullanır; ortam konuşması komuta dönüşmez.
"""
import re
import time
from konusma_stili import sade


def uyandirma_ayir(metin):
    parcalar = list(re.finditer(r"[^\W_]+", metin or "", re.UNICODE))
    if not parcalar:
        return False, ""
    norm = [sade(p.group()) for p in parcalar]
    bas = 1 if norm[0] in {"hey", "ey"} else 0
    # Türkçe harf okunuşları; komutun sözcüklerini tüketen bulanık eşleşme yok.
    adlar = {"mfy", "mefeye", "mefiye", "emefye", "emefeye"}
    for uzunluk in range(1, 5):
        aday = "".join(norm[bas:bas+uzunluk])
        if len(norm) >= bas+uzunluk and aday in adlar:
            son = parcalar[bas+uzunluk-1].end()
            return True, metin[son:].lstrip(" ,.;:!?—–-")
    return False, ""


class SesKapisi:
    def __init__(self, bekleme_sn=10.0, saat=time.monotonic):
        self.saat = saat
        self.bekleme_sn = bekleme_sn
        self.son = 0.0

    def sifirla(self):
        self.son = 0.0

    @property
    def komut_bekliyor(self):
        return self.saat() < self.son

    def isle(self, metin, guven, tek=False, komut_izni=False):
        if not metin.strip():
            return "yoksay", ""
        uyandi, kalan = uyandirma_ayir(metin)
        if tek or komut_izni or self.komut_bekliyor:
            if guven < 0.40:
                return "anlasilmadi", ""
            if uyandi and not kalan.strip():
                self.son = self.saat() + self.bekleme_sn
                return "uyandi", ""
            self.sifirla()
            return "komut", kalan if uyandi else metin
        if not uyandi or guven < 0.55:
            return "yoksay", ""
        if kalan.strip():
            self.sifirla()
            return "komut", kalan
        self.son = self.saat() + self.bekleme_sn
        return "uyandi", ""
