"""Silinen oturumları kalıcı işaretler; gecikmiş yazımların geri getirmesini önler."""
from veri_yollari import veri_yolu
import json
import os
import threading
import config


class HafizaYasam:
    def __init__(self, yol):
        self.yol = yol
        self.kilit = threading.RLock()

    def silinenler(self):
        try:
            with open(self.yol, encoding="utf-8") as f:
                veri = json.load(f)
            if not isinstance(veri, list) or not all(isinstance(x, str) for x in veri):
                raise ValueError("Silinen oturum kaydı bozuk; hafıza kullanılmayacak.")
            return set(veri)
        except FileNotFoundError:
            return set()

    def silindi(self, sid):
        return bool(sid and sid in self.silinenler())

    def isaretle(self, sid):
        if not sid:
            raise ValueError("Sohbet kimliği gerekli.")
        with self.kilit:
            veri = self.silinenler() | {sid}
            with open(self.yol + ".tmp", "w", encoding="utf-8") as f:
                json.dump(sorted(veri), f)
            os.replace(self.yol + ".tmp", self.yol)

    def gorunur(self, metadata):
        silinen = self.silinenler()
        sid = metadata.get("oturum_id")
        # İlk silmeden sonra kimliksiz eski kayıtlar eşleştirilemediği için
        # geri getirilmez. Fiziksel temizlik ayrı ve kullanıcı tarafından başlatılır.
        return sid not in silinen and (bool(sid) or not silinen)


yasam = HafizaYasam(veri_yolu('silinen_oturumlar.json'))
