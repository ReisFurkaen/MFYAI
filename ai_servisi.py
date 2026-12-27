"""
MFY AI - Yapay Zeka Servisi
Arayüz ile beyin.py arasındaki köprü. Hiçbir arayüz kütüphanesine (Qt, tkinter) bağımlı
DEĞİLDİR; bu yüzden ileride ses arayüzü, Telegram botu vb. aynı servisi kullanabilir.

Arayüzün bilmesi gereken tek şey:
    servis = AIServisi()
    servis.onay_fonksiyonu_ayarla(fonksiyon)        # onay penceresi (True/False döndürür)
    servis.yukle(on_hazir, on_hata)                 # arka planda yükler
    servis.sor(mesaj, gecmis, on_token, on_cevap, on_hata)

Dikkat: on_hazir / on_hata / on_token / on_cevap fonksiyonları ARKA PLAN thread'inden çağrılır.
Arayüz bunları kendi ana thread'ine aktarmaktan sorumludur.
"""
import re
import threading
import traceback
import gorev
import time
import olcumler

from langchain_core.callbacks import BaseCallbackHandler

# Qwen3 gibi modellerin ürettiği <think>...</think> blokları kullanıcıya gösterilmez
_THINK_TAMAM = re.compile(r"<think>.*?</think>", re.DOTALL)
_THINK_ACIK = re.compile(r"<think>.*$", re.DOTALL)
# Modelin düz metin olarak yazdığı araç çağrıları da kullanıcıya gösterilmez
_ARAC_TAMAM = re.compile(r"<tool_call>.*?</tool_call>", re.DOTALL)
_ARAC_ACIK = re.compile(r"<tool_call>.*$", re.DOTALL)
# Sesli konuşma için kullanılan duygu etiketleri ekranda görünmez: [mutlu], [üzgün] ...
_DUYGU_ETIKETI = re.compile(r"^[ \t]*\[(mutlu|üzgün|kızgın|şaşkın|sakin)\][ \t]*", re.IGNORECASE | re.MULTILINE)


def dusunceyi_temizle(metin: str) -> str:
    """Modelin 'düşünme' ve ham araç çağrısı bloklarını (tamamlanmış ya da yarım) metinden çıkarır."""
    if not metin:
        return ""
    if "</think>" in metin and "<think>" not in metin:
        metin = metin.split("</think>", 1)[1]
    metin = _THINK_TAMAM.sub("", metin)
    metin = _THINK_ACIK.sub("", metin)
    metin = _ARAC_TAMAM.sub("", metin)
    metin = _ARAC_ACIK.sub("", metin)
    metin = _DUYGU_ETIKETI.sub("", metin)
    return metin.strip()


class _AkisCallback(BaseCallbackHandler):
    """Modelden gelen her token'ı, o an aktif olan isteğin akış fonksiyonuna iletir."""

    raise_error = True

    def __init__(self, istek, akis):
        self.istek = istek
        self.akis = akis
        self.baslangic = time.monotonic()
        self.ilk_token = False

    def on_chat_model_start(self, *args, **kwargs):
        self.istek.kontrol()

    def on_llm_start(self, *args, **kwargs):
        self.istek.kontrol()

    def on_tool_start(self, *args, **kwargs):
        self.istek.kontrol()
        ad = (args[0] or {}).get("name", "") if args and isinstance(args[0], dict) else ""
        self.istek.bildir("İşlem yürütülüyor", ad)
        self.akis = None  # Araçlı yanıtın nihai sonucu doğrulanmadan başarı metni yayınlanmaz.

    def on_tool_end(self, *args, **kwargs):
        self.istek.bildir("Sonuç değerlendiriliyor", "Araç yanıtı alındı; sonuç hazırlanıyor.")

    def on_llm_new_token(self, token: str, **kwargs):
        self.istek.kontrol()
        if token:
            if not self.ilk_token:
                self.ilk_token = True
                olcumler.kaydet("ilk_token", (time.monotonic() - self.baslangic) * 1000)
            if self.akis:
                self.akis(token)


class AIServisi:
    def __init__(self):
        self.backend = None          # beyin modülü
        self.hazir = False
        self.yukleme_hatasi = None
        self._onay_fonksiyonu = None
        self._bildirim_fonksiyonu = None
        self._kilit = threading.RLock()
        self._istek = None
        self._yukleniyor = False

    @property
    def mesgul(self):
        with self._kilit:
            return self._istek is not None

    @property
    def iptal_istendi(self):
        with self._kilit:
            return bool(self._istek and self._istek.iptal.is_set())

    def iptal_et(self):
        with self._kilit:
            if self._istek is None:
                return False
            self._istek.iptal.set()
            return True

    def hafizayi_yeniden_yukle(self):
        if self.backend:
            threading.Thread(target=self.backend.hafiza_baslat, daemon=True).start()

    def hafiza_islemi(self, sid, on_bitti, on_hata, eski=False):
        def isci():
            try:
                import beyin
                if eski:
                    beyin.eski_hafizayi_temizle()
                else:
                    beyin.sohbet_hafizasini_sil(sid)
                on_bitti(sid)
            except Exception as e:
                on_hata(f"Hafıza silinemedi; işlem yeniden denenebilir: {e}")
        threading.Thread(target=isci, daemon=True).start()

    # ------------------------------------------------------------
    # Bildirim (asistanın kendiliğinden verdiği haberler: "Öğrendim: ...", ileride hatırlatmalar vb.)
    # ------------------------------------------------------------
    def bildirim_fonksiyonu_ayarla(self, fonksiyon):
        """fonksiyon(metin: str)  (arka plan thread'inden çağrılır)"""
        self._bildirim_fonksiyonu = fonksiyon
        if self.backend is not None:
            self.backend.bildirim_fonksiyonu = fonksiyon

    # ------------------------------------------------------------
    # Onay (kod çalıştırma, dosya taşıma vb. için kullanıcıya sorma)
    # ------------------------------------------------------------
    def onay_fonksiyonu_ayarla(self, fonksiyon):
        """fonksiyon(aciklama: str) -> bool  (arka plan thread'inden çağrılır, bekleyebilir)"""
        self._onay_fonksiyonu = fonksiyon
        if self.backend is not None:
            self.backend.onay_fonksiyonu = fonksiyon

    # ------------------------------------------------------------
    # Yükleme
    # ------------------------------------------------------------
    def yukle(self, on_hazir, on_hata):
        with self._kilit:
            if self._yukleniyor:
                return
            self._yukleniyor = True
        threading.Thread(target=self._yukle_is, args=(on_hazir, on_hata), daemon=True).start()

    def _yukle_is(self, on_hazir, on_hata):
        try:
            import beyin
            self.backend = beyin

            if self._onay_fonksiyonu is not None:
                beyin.onay_fonksiyonu = self._onay_fonksiyonu
            if self._bildirim_fonksiyonu is not None:
                beyin.bildirim_fonksiyonu = self._bildirim_fonksiyonu

            beyin.baslat()
            self.yukleme_hatasi = None
            self.hazir = True
            on_hazir()
            self.hafizayi_yeniden_yukle()
        except Exception as e:
            self.yukleme_hatasi = str(e)
            print(traceback.format_exc())
            on_hata(str(e))
        finally:
            with self._kilit:
                self._yukleniyor = False

    # ------------------------------------------------------------
    # Soru sorma
    # ------------------------------------------------------------
    def sor(self, mesaj, gecmis, on_token, on_cevap, on_hata, ses_modu=False, oturum_id="", on_ilerleme=None, on_sonuc=None, on_rapor=None):
        """
        mesaj  : kullanıcının yeni mesajı
        gecmis : bu sohbetteki önceki mesajlar [{"sender","text","is_ai"}, ...]
        on_token(token), on_cevap(metin), on_hata(hata_metni)
        ses_modu : True ise model kısa, doğal, sesli okunmaya uygun konuşur
        """
        if not self.hazir:
            on_hata("Yapay zeka henüz hazır değil.")
            return False
        with self._kilit:
            if self._istek is not None:
                on_hata("Önceki görev hâlâ çalışıyor veya durduruluyor.")
                return False
            istek = gorev.Gorev(oturum_id=oturum_id, on_ilerleme=on_ilerleme)
            istek.on_sonuc = on_sonuc
            istek.on_rapor = on_rapor
            from gorev_kaydi import kaydet
            istek.checkpoint = kaydet
            self._istek = istek
        threading.Thread(target=self._sor_is,
                         args=(mesaj, gecmis, on_token, on_cevap, on_hata, ses_modu, istek),
                         daemon=True).start()
        return True

    def _sor_is(self, mesaj, gecmis, on_token, on_cevap, on_hata, ses_modu, istek):
        hata, cevap = None, None
        baslangic = time.monotonic()
        try:
            cevap = self.backend.yapay_zekaya_sor(
                mesaj, gecmis, ses_modu=ses_modu, oturum_id=istek.oturum_id, istek=istek,
                callbacks=[_AkisCallback(istek, None)])
            istek.kontrol()
        except gorev.GorevIptal:
            cevap = istek.ozet()
        except Exception as e:
            if istek.iptal.is_set():
                cevap = istek.ozet()
            else:
                print(traceback.format_exc())
                hata = str(e)
        finally:
            if istek.ajan_durumu:
                if istek.iptal.is_set():istek.ajan_durumu['sonuc']='iptal'
                elif hata:istek.ajan_durumu['sonuc']='hata'
                try:istek.kaydet()
                except OSError as exc:
                    hata = (hata+'; ' if hata else '')+str(exc)
            with self._kilit:
                self._istek = None
            olcumler.kaydet("gorev", (time.monotonic() - baslangic) * 1000,
                            basarili=hata is None and not istek.iptal.is_set())
        if getattr(istek,'on_rapor',None):
            from copy import deepcopy
            rapor=deepcopy(istek.ajan_durumu)
            rapor['sonuc']='iptal' if istek.iptal.is_set() else ('hata' if hata else istek.ajan_sonuc or 'engelli')
            istek.on_rapor(rapor)
        if hata is not None:
            on_hata(hata)
        else:
            if getattr(istek, "on_sonuc", None):
                durum = getattr(istek, 'ajan_sonuc', None)
                devam = not istek.iptal.is_set() and (durum in ('tamam','yanit') if durum else all(s.durum in {"basarili", "bilgi"} for _, s in istek.sonuclar))
                istek.on_sonuc(dusunceyi_temizle(cevap), devam)
            on_cevap(dusunceyi_temizle(cevap))
