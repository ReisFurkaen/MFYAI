"""
MFY AI - Depolama
Sohbet oturumlarını (chat_sessions.json) ve arayüz ayarlarını (ai_settings.json) yönetir.
Mevcut JSON dosyalarınla uyumludur, eski sohbetlerin kaybolmaz.
Arayüz kütüphanesine bağımlı değildir.
"""
from veri_yollari import veri_yolu
import os
import json
import datetime
import uuid
import tempfile
import shutil
import threading
from copy import deepcopy

_YAZMA_KILIDI = threading.RLock()

_DIZIN = os.path.dirname(os.path.abspath(__file__))


def _oku(yol, varsayilan):
    if os.path.exists(yol):
        try:
            with open(yol, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return varsayilan


def _yaz(yol, veri, yedek=False, **json_ayarlari):
    """Tek süreçte sıralı, benzersiz geçici dosya ve atomik yer değiştirme."""
    gecici = None
    try:
        with _YAZMA_KILIDI:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=os.path.dirname(os.path.abspath(yol)), delete=False, suffix='.tmp') as f:
                gecici = f.name
                json.dump(veri, f, ensure_ascii=False, **json_ayarlari)
                f.flush()
                os.fsync(f.fileno())
            if yedek and os.path.exists(yol):
                # Bozuk kaynak dosyayı doğrulanmış yedeğin üstüne kopyalama.
                with open(yol,encoding='utf-8') as f: json.load(f)
                for i in (2,1):
                    source = str(yol)+f'.bak{i}'
                    if os.path.exists(source): os.replace(source,str(yol)+f'.bak{i+1}')
                shutil.copy2(yol,str(yol)+'.bak1')
            os.replace(gecici,yol)
            gecici = None
        return True
    except (OSError,ValueError,TypeError):
        return False
    finally:
        if gecici and os.path.exists(gecici):
            try: os.unlink(gecici)
            except OSError: pass


def _depo_oku(yol):
    try:
        with open(yol,encoding='utf-8') as f: data=json.load(f)
        if not isinstance(data,dict): raise ValueError('Kayıt nesne biçiminde değil')
        return data, None
    except FileNotFoundError:
        return {}, None
    except (OSError,ValueError) as exc:
        return {}, f'Kayıt açılamadı; kaynak korunuyor ve yazma kapalı: {yol} ({exc})'


class OturumDeposu:
    """Sohbet geçmişi: {oturum_id: {"title": ..., "messages": [{"sender","text","is_ai"}]}}"""

    def __init__(self, yol=None):
        self.yol = yol or veri_yolu('chat_sessions.json')
        veri, self.yukleme_hatasi = _depo_oku(self.yol)
        if not self.yukleme_hatasi and any(not isinstance(v,dict) or not isinstance(v.get('messages'),list) or any(not isinstance(m,dict) for m in v['messages']) for v in veri.values()):
            self.yukleme_hatasi = 'Sohbet kayıtları geçersiz; kaynak dosya korunuyor, yazma kapalı.'
        self._oturumlar = veri if not self.yukleme_hatasi else {}
        self._kayitli = deepcopy(self._oturumlar)

    def _kaydet(self):
        if self.yukleme_hatasi or not _yaz(self.yol, self._oturumlar, yedek=True):
            self._oturumlar = deepcopy(self._kayitli)
            raise OSError(self.yukleme_hatasi or 'Sohbet kaydedilemedi. Disk ve klasör izinlerini kontrol edin.')
        self._kayitli = deepcopy(self._oturumlar)

    def var_mi(self, oturum_id) -> bool:
        return oturum_id in self._oturumlar

    def yeni_oturum(self, ilk_mesaj: str) -> str:
        oturum_id = datetime.datetime.now().strftime("%Y%m%d%H%M%S") + "_" + uuid.uuid4().hex[:12]
        while oturum_id in self._oturumlar:          # aynı saniyede çakışmayı önle
            oturum_id += "x"
        baslik = ilk_mesaj[:25] + "..." if len(ilk_mesaj) > 25 else ilk_mesaj
        self._oturumlar[oturum_id] = {"title": baslik, "messages": []}
        self._kaydet()
        return oturum_id

    def mesaj_ekle(self, oturum_id, gonderen: str, metin: str, ai_mi: bool):
        if oturum_id in self._oturumlar:
            self._oturumlar[oturum_id]["messages"].append(
                {"sender": gonderen, "text": metin, "is_ai": ai_mi})
            self._kaydet()

    def mesajlar(self, oturum_id) -> list:
        """Oturumun mesajlarının bir KOPYASINI döndürür."""
        return list(self._oturumlar.get(oturum_id, {}).get("messages", []))

    def baslik_al(self, oturum_id) -> str:
        return self._oturumlar.get(oturum_id, {}).get("title", "Yeni Sohbet")

    def yeniden_adlandir(self, oturum_id, yeni_baslik: str):
        if oturum_id in self._oturumlar and yeni_baslik.strip():
            self._oturumlar[oturum_id]["title"] = yeni_baslik.strip()
            self._kaydet()

    def sil(self, oturum_id):
        if oturum_id in self._oturumlar:
            yeni = dict(self._oturumlar)
            del yeni[oturum_id]
            if self.yukleme_hatasi or not _yaz(self.yol, yeni, yedek=True):
                raise OSError("Sohbet deposu yazılamadı; oturum korunuyor.")
            self._oturumlar = yeni
            self._kayitli = deepcopy(yeni)

    def liste(self) -> list:
        """[(oturum_id, baslik), ...]  en yeniden en eskiye."""
        return [(oid, veri.get("title", "Yeni Sohbet"))
                for oid, veri in reversed(list(self._oturumlar.items()))]


class AyarDeposu:
    VARSAYILAN = {
        "anywhere": {},
        "projeler": [],
        "az_hareket": False,
        "font_size": 14,
        "appearance_mode": "dark",
        "enter_gonderir": True,
        "ses_her_cevap": False,     # her cevabı sesli oku (kapalıyken yalnızca mikrofonla konuşunca okunur)
        "ses_kulaklik": False,      # kulaklık modu: asistan konuşurken araya girilebilir
        "ses_ses": "female_2",
        "ses_mikrofon": "",
        "ses_seviye": 90,
    }

    def __init__(self, yol=None):
        self.yol = yol or veri_yolu('ai_settings.json')
        kayitli, self.yukleme_hatasi = _depo_oku(self.yol)
        self.veri = dict(self.VARSAYILAN)
        if isinstance(kayitli, dict):
            for anahtar in self.VARSAYILAN:
                if anahtar in kayitli:
                    self.veri[anahtar] = kayitli[anahtar]

    def al(self, anahtar):
        return self.veri.get(anahtar, self.VARSAYILAN.get(anahtar))

    def toplu_kaydet(self, degerler: dict):
        yeni = dict(self.veri)
        for anahtar, deger in degerler.items():
            if anahtar in self.VARSAYILAN:
                yeni[anahtar] = deger
        if self.yukleme_hatasi or not _yaz(self.yol, yeni, yedek=True):
            return False
        self.veri = yeni
        return True
