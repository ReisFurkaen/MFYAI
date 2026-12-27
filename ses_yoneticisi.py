"""
MFY AI - Ses Yöneticisi
Mikrofon -> konuşma tanıma -> (arayüz mesajı AI'a gönderir) -> cümle cümle sesli cevap.
Arayüzden BAĞIMSIZDIR (Qt gerekmez): arayüz sadece geri çağırmaları (callback) bağlar.

Geri çağırmalar (arka plan iş parçacıklarından çağrılır; arayüz kendi iş parçacığına aktarmalıdır):
    on_hazir()                  ses sistemi (en az bir yarısı) hazır
    on_durum(kod, metin)        kod: 'hazir' | 'dinliyor' | 'cozumluyor' | 'konusuyor'
    on_metin(metin)             kullanıcının söylediği (yazıya çevrilmiş) cümle -> arayüz bunu AI'a göndermeli
    on_bilgi(metin) / on_hata(metin)
    on_asistan(acik)           sesli asistan açıldı / kapandı

Arayüzün çağırdıkları:
    yukle(), dinle(), dinlemeyi_iptal(), asistan_ayarla(bool),
    yanit_basladi(eylem, sesli_cevap), token_ver(token), yanit_bitti(metin), yanit_iptal(),
    sustur(), dolgu_cal(kategori), konus_dogrudan(metin), ornek_cal(metin), ayarla(...), kapat()
"""
import re
import time
import olcumler
import threading
import uuid

import konusma_stili as KS
from ses_kapisi import SesKapisi

GUVEN_ESIGI = 0.40          # Altındaki duymalarda "tam duyamadım" der, tahminle işlem yapmaz
MAKS_CUMLE = 4              # Sesli cevapta en fazla bu kadar cümle okunur, gerisi "ekrana yazdım"
MAKS_KARAKTER = 420



def _ayar(ad, varsayilan):
    try:
        import config
        return getattr(config, ad, varsayilan)
    except Exception:
        return varsayilan


class SesYoneticisi:
    def __init__(self, ses=None, seviye: float = 0.9, mikrofon: str = "", kulaklik: bool = False,
                 giris=None, cikis=None):
        self.ses = ses or _ayar("SES_TTS_SES", "female_2")
        self.seviye = seviye
        self.mikrofon = mikrofon
        self.kulaklik = kulaklik
        self.giris = giris
        self.cikis = cikis
        self.giris_hazir = False
        self.cikis_hazir = False

        self.on_hazir = lambda: None
        self.on_durum = lambda kod, metin="": None
        self.on_metin = lambda metin: None
        self.on_bilgi = lambda metin: None
        self.on_hata = lambda metin: None
        self.on_asistan = lambda acik: None
        self.on_komut = None

        self._kilit = threading.RLock()
        self._iptal = threading.Event()
        self._dinleme_thread = None
        self._sesli_asistan = False
        self._nesil = 0
        self._teslimler = {}
        self._kapi = SesKapisi()

        self._yanit_aktif = False
        self._sesli_cevap = False
        self._akis_modu = False
        self._susturuldu = False
        self._bolucu = KS.CumleBolucu()
        self._ham = ""
        self._onceki_temiz = ""
        self._okunan = 0
        self._konusulan_cumle = 0
        self._konusulan_kar = 0
        self._kesildi = False
        self._engel_bitis = 0.0
        self._son_durum = None
        self._kesme_yakalandi = False
        self._uyandirma_onayi = False

    # ============================================================
    # Durum
    # ============================================================
    @property
    def konusuyor(self) -> bool:
        return bool(self.cikis_hazir and self.cikis.konusuyor)

    @property
    def sesli_asistan(self) -> bool:
        return self._sesli_asistan

    def dinliyor_mu(self) -> bool:
        t = self._dinleme_thread
        return t is not None and t.is_alive()

    def _durum(self, kod: str, metin: str = ""):
        yeni = (kod, metin)
        if yeni != self._son_durum:
            self._son_durum = yeni
            try:
                self.on_durum(kod, metin)
            except Exception:
                pass

    def _bosta_durumu(self):
        if self.konusuyor:
            self._durum("konusuyor", "Konuşuyor…")
        elif self._yanit_aktif:
            self._durum("mesgul", "Görev sürüyor · yalnızca durdurma komutu")
        elif self._teslimler:
            self._durum("mesgul", "Komut iletiliyor…")
        elif self.dinliyor_mu() and not self._iptal.is_set():
            if not self._sesli_asistan or self._kapi.komut_bekliyor:
                self._durum("dinliyor", "Komutunu dinliyorum…")
            else:
                self._durum("bekliyor", "MFY demeni bekliyorum")
        else:
            self._durum("hazir", "Hazır")

    @staticmethod
    def _hata_metni(e: Exception) -> str:
        if isinstance(e, ImportError):
            return (f"gerekli paket kurulu değil ({e}). Terminalde şunu çalıştır: "
                    f"pip install pocket-tts-turkish faster-whisper sounddevice silero-vad")
        metin = str(e)
        kucuk = (type(e).__name__ + " " + metin).lower()
        if any(k in kucuk for k in ("localentrynotfound", "offline", "local_files_only", "local cache", "not found in cache",
                                    "cannot find the requested files", "connection", "max retries")):
            return (f"modeller henüz indirilmemiş olabilir ({metin[:120]}). "
                    f"Arayüz kapalıyken terminalde şunu çalıştır: python ses_kurulum.py")
        return metin

    # ============================================================
    # Yükleme
    # ============================================================
    def yukle(self):
        threading.Thread(target=self._yukle_is, daemon=True).start()

    def _yukle_is(self):
        hatalar = []

        def giris_yukle():
            try:
                if self.giris is None:
                    from ses_giris import SesGirisi
                    self.giris = SesGirisi(
                        model=_ayar("SES_STT_MODEL", "large-v3-turbo"),
                        cihaz=_ayar("SES_STT_CIHAZ", "cpu"),
                        hesap=_ayar("SES_STT_HESAP", "int8"),
                        mikrofon=self.mikrofon,
                        sessizlik_ms=_ayar("SES_SESSIZLIK_MS", 700))
                self.on_bilgi("Konuşma tanıma modeli yükleniyor…")
                self.giris.yukle()
                self.giris_hazir = True
            except Exception as e:
                hatalar.append(("Konuşma tanıma", e))

        def cikis_yukle():
            try:
                if self.cikis is None:
                    from ses_cikis import SesCikisi
                    self.cikis = SesCikisi(ses=self.ses, cihaz=_ayar("SES_TTS_CIHAZ", "cpu"), seviye=self.seviye,
                                       hiz=_ayar("SES_TTS_HIZ", 1.0))
                self.on_bilgi("Ses modeli yükleniyor…")
                self.cikis.yukle()
                self.cikis.on_basla = self._tts_basladi
                self.cikis.on_bitti = self._tts_bitti
                self.cikis.on_hata = self.on_hata
                self.cikis_hazir = True
            except Exception as e:
                hatalar.append(("Ses çıkışı", e))

        iskler = [threading.Thread(target=giris_yukle, daemon=True), threading.Thread(target=cikis_yukle, daemon=True)]
        for t in iskler:
            t.start()
        for t in iskler:
            t.join()
        for ad, e in hatalar:
            self.on_hata(f"{ad} yüklenemedi: {self._hata_metni(e)}")
        self.on_hazir()

    # ============================================================
    # Dinleme
    # ============================================================
    def dinle(self) -> bool:
        """F9: uyandırma gerektirmeden tek komut; sürekli oturumu değiştirmez."""
        return self._dinleme_baslat(surekli=False)

    def asistan_ayarla(self, acik: bool) -> bool:
        if not acik:
            self.dinlemeyi_iptal()
            return True
        return self._dinleme_baslat(surekli=True)

    def _dinleme_baslat(self, surekli):
        with self._kilit:
            if not self.giris_hazir:
                self.on_bilgi("Konuşma tanıma hazır değil.")
                return False
            if self.dinliyor_mu():
                self.on_bilgi("Dinleme hâlâ açık veya kapanıyor. Kapanınca yeniden açabilirsin.")
                return False
            self._nesil += 1
            self._teslimler.clear()
            self._kapi.sifirla()
            self._uyandirma_onayi = False
            self._iptal = threading.Event()  # Eski iş parçacığı bu olayı asla yeniden kullanmaz.
            self._sesli_asistan = surekli
            nesil, iptal = self._nesil, self._iptal
            self._dinleme_thread = threading.Thread(
                target=self._dinleme_dongusu, args=(not surekli, nesil, iptal), daemon=True)
            self._dinleme_thread.start()
        self.on_asistan(surekli)
        return True

    def dinlemeyi_iptal(self):
        with self._kilit:
            self._nesil += 1
            self._iptal.set()
            self._sesli_asistan = False
            self._teslimler.clear()
            self._kapi.sifirla()
        # STT sürse bile mikrofon ve kuyruk kapatılır; geç sonuçlar nesil denetiminde elenir.
        if self.giris is not None:
            try:
                self.giris.mikrofonu_kapat()
            except Exception:
                pass
        self.on_asistan(False)
        self._durum("hazir", "Mikrofon kapalı")

    def komut_penceresi_ac(self):
        with self._kilit:
            if not self._sesli_asistan or self._iptal.is_set() or self._yanit_aktif:
                return False
            self.sustur()
            self._kapi.son = time.monotonic() + self._kapi.bekleme_sn
            self._bosta_durumu()
            return True

    def komut_gecerli(self, kimlik):
        with self._kilit:
            return (kimlik in self._teslimler and self._teslimler[kimlik] == self._nesil
                    and not self._iptal.is_set())

    def komut_tamamlandi(self, kimlik):
        with self._kilit:
            self._teslimler.pop(kimlik, None)

    def _ilet(self, metin):
        with self._kilit:
            if self._iptal.is_set():
                return
            kimlik = uuid.uuid4().hex
            self._teslimler[kimlik] = self._nesil
        if self.on_komut:
            self.on_komut(metin, kimlik)
        else:
            try:
                self.on_metin(metin)
            finally:
                self.komut_tamamlandi(kimlik)

    def _dinleme_dongusu(self, tek, nesil, iptal):
        try:
            with self._kilit:
                if iptal.is_set():
                    return
                self.giris.mikrofon = self.mikrofon
                self.giris.mikrofonu_ac()
            while not iptal.is_set():
                self._bosta_durumu()
                izin = [False]
                yalniz_dur = [False]
                self._kesme_yakalandi = False

                def basladi():
                    # Süreyi STT bittiğinde değil, kullanıcı konuşmaya başladığında kontrol et.
                    izin[0] = self._kapi.komut_bekliyor
                    yalniz_dur[0] = self._yanit_aktif or ((self.konusuyor or self._kesme_yakalandi) and not izin[0])
                    if not iptal.is_set():
                        self._durum("dinliyor", "Ses alınıyor…")

                ses = self.giris.konusma_bekle(
                    iptal, engel_fn=self._engel, soz_kesme_cb=self._soz_kesildi,
                    ilk_zaman_asimi=8.0 if tek else 1.0, on_basladi=basladi)
                if iptal.is_set():
                    break
                if ses is None:
                    if tek:
                        self.on_bilgi("Konuşma algılanmadı. F9 ile tekrar deneyebilirsin.")
                        break
                    continue
                self._durum("cozumluyor", "Konuşma çözümleniyor…")
                metin, guven, _ = self.giris.cozumle(ses)
                with self._kilit:
                    if iptal.is_set() or nesil != self._nesil:
                        break
                    self._metin_isle(metin, guven, len(ses) / 16000.0, tek, izin[0], yalniz_dur[0])
                if tek:
                    break
        except Exception as e:
            if not iptal.is_set():
                self.on_hata(f"Sesli asistan durdu: {self._hata_metni(e)}")
        finally:
            with self._kilit:
                try:
                    self.giris.mikrofonu_kapat()
                except Exception:
                    pass
                finally:
                    self._dinleme_thread = None
                    self._sesli_asistan = False
                    self._kapi.sifirla()
            self.on_asistan(False)
            self._bosta_durumu()

    def _metin_isle(self, metin, guven, sure, tek, komut_izni=False, yalniz_dur=False):
        if self._iptal.is_set():
            return
        if self._yanit_aktif or self.konusuyor or yalniz_dur:
            if KS.sade(metin).strip(" .!?,") in {"dur", "durdur", "iptal", "vazgec"} and guven >= GUVEN_ESIGI:
                self._ilet("dur")
            return
        if self._teslimler:
            return
        eylem, komut = self._kapi.isle(metin, guven, tek, komut_izni)
        if eylem == "komut":
            self._ilet(komut)
        elif eylem == "uyandi":
            olcumler.kaydet("uyandirma")
            self._durum("dinliyor", "Seni duydum · komutunu söyle")
            self.on_bilgi("MFY seni duydu. Komutunu söyle (10 saniye).")
            if self.cikis_hazir:
                self._uyandirma_onayi = True
                self.cikis.dolgu_cal("uyandirma")
        elif eylem == "anlasilmadi":
            self.on_bilgi("Net anlayamadım; komut gönderilmedi. Tekrar söyle.")

    def _engel(self):
        # STT kuyruğu birikmez; hoparlör çalarken ses örnekleri atılır.
        if self.konusuyor:
            return "soz_kesme" if self.kulaklik else "engel"
        if time.monotonic() < self._engel_bitis or self._teslimler:
            return "engel"
        return None

    def _soz_kesildi(self):
        """Kulaklık modunda asistan konuşurken kullanıcı araya girdi."""
        with self._kilit:
            self._kesme_yakalandi = True
            self._susturuldu = True
            self._engel_bitis = 0.0
        if self.cikis_hazir:
            self.cikis.durdur()

    # ============================================================
    # Konuşma çıkışı callback'leri
    # ============================================================
    def _tts_basladi(self):
        self._durum("konusuyor", "Konuşuyor…")

    def _tts_bitti(self):
        self._engel_bitis = time.monotonic() + (0.25 if self.kulaklik else 0.7)
        if self._uyandirma_onayi and self._sesli_asistan and not self._iptal.is_set():
            self._kapi.son = self._engel_bitis + self._kapi.bekleme_sn
        self._uyandirma_onayi = False
        self._bosta_durumu()

    # ============================================================
    # Cevap akışı (arayüz çağırır)
    # ============================================================
    def yanit_basladi(self, eylem: bool = False, sesli_cevap: bool = True):
        """
        AI cevap üretmeye başladı.
        eylem=True  : bilgisayarda bir işlem yapılacak -> önce kısa tepki ("Hemen hallediyorum"), cevap bitince okunur
        eylem=False : sohbet -> cevap üretilirken cümle cümle okunur (daha hızlı hissettirir)
        """
        with self._kilit:
            self._kapi.sifirla()
            self._uyandirma_onayi = False
            self._yanit_aktif = True
            self._sesli_cevap = bool(sesli_cevap and self.cikis_hazir)
            self._akis_modu = self._sesli_cevap and not eylem
            self._susturuldu = False
            self._bolucu = KS.CumleBolucu()
            self._ham, self._onceki_temiz, self._okunan = "", "", 0
            self._konusulan_cumle, self._konusulan_kar, self._kesildi = 0, 0, False
        if self._sesli_cevap and eylem:
            self.cikis.dolgu_cal("eylem")

    def token_ver(self, token: str):
        if not (self._yanit_aktif and self._akis_modu and not self._susturuldu):
            return
        self._ham += token
        temiz = KS.etiket_temizle(self._ham)
        if not temiz.startswith(self._onceki_temiz):
            return                      # metin geriye dönük değişti (etiket kapandı vb.): son hâli bekle
        yeni = temiz[self._okunan:]
        self._onceki_temiz, self._okunan = temiz, len(temiz)
        for cumle in self._bolucu.ekle(yeni):
            self._cumle_konus(cumle)

    def yanit_bitti(self, metin: str):
        with self._kilit:
            sesli, akis, susturuldu = self._sesli_cevap, self._akis_modu, self._susturuldu
            self._yanit_aktif = False
        try:
            if sesli and not susturuldu:
                tam = KS.etiket_temizle(metin or "")
                if akis and tam.startswith(self._onceki_temiz):
                    cumleler = self._bolucu.ekle(tam[self._okunan:]) + self._bolucu.bitir()
                else:
                    if akis and self._konusulan_cumle:       # akışta okunan metin son cevaptan farklı çıktı
                        self.cikis.durdur()
                        self._konusulan_cumle, self._konusulan_kar, self._kesildi = 0, 0, False
                    self._bolucu = KS.CumleBolucu()
                    cumleler = self._bolucu.ekle(tam) + self._bolucu.bitir()
                for cumle in cumleler:
                    self._cumle_konus(cumle)
        finally:
            self._bosta_durumu()

    def yanit_iptal(self):
        """Cevap hata ile bitti."""
        with self._kilit:
            self._yanit_aktif = False
            sesli = self._sesli_cevap and not self._susturuldu
        if sesli:
            self.cikis.durdur()
        self._bosta_durumu()

    def _cumle_konus(self, cumle: str):
        if self._kesildi or not self.cikis_hazir:
            return
        duygu, govde = KS.etiketi_ayir(cumle)
        govde = KS.konusmaya_hazirla(govde)
        if not re.search(r"\w", govde):
            return
        if self._konusulan_cumle >= 1 and (self._konusulan_cumle >= MAKS_CUMLE
                                           or self._konusulan_kar + len(govde) > MAKS_KARAKTER):
            self._kesildi = True
            self.cikis.konus(KS.KESME_CUMLESI)
            return
        self.cikis.konus(govde, duygu or KS.duygu_sec(govde))
        self._konusulan_cumle += 1
        self._konusulan_kar += len(govde)

    # ============================================================
    # Diğer
    # ============================================================
    def sustur(self):
        """Konuşmayı hemen keser; geri kalan cevap okunmaz."""
        with self._kilit:
            self._susturuldu = True
        if self.cikis_hazir:
            self.cikis.durdur()

    def dolgu_cal(self, kategori: str):
        if self.cikis_hazir:
            self.cikis.dolgu_cal(kategori)

    def konus_dogrudan(self, metin: str, duygu=None):
        """Hatırlatma gibi, AI cevabı olmayan metinleri okur."""
        if not self.cikis_hazir:
            return
        govde = KS.konusmaya_hazirla(metin)
        if re.search(r"\w", govde):
            self.cikis.konus(govde, duygu)

    def ornek_cal(self, metin: str):
        if self.cikis_hazir:
            self.cikis.durdur()
            self.cikis.konus(KS.konusmaya_hazirla(metin))

    def ayarla(self, ses=None, seviye=None, mikrofon=None, kulaklik=None):
        if ses is not None:
            self.ses = ses
            if self.cikis_hazir:
                self.cikis.ses_ayarla(ses)
        if seviye is not None:
            self.seviye = seviye
            if self.cikis_hazir:
                self.cikis.seviye_ayarla(seviye)
        if mikrofon is not None:
            self.mikrofon = mikrofon          # bir sonraki dinlemede uygulanır
        if kulaklik is not None:
            self.kulaklik = kulaklik

    def kapat(self):
        self.dinlemeyi_iptal()
        try:
            if self.giris is not None:
                self.giris.kapat()
        except Exception:
            pass
        try:
            if self.cikis_hazir:
                self.cikis.kapat()
        except Exception:
            pass
