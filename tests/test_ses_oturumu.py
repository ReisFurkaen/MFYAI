"""Mikrofon/model gerektirmeden uyandırma, iptal ve ses oturumu sınırları."""
import threading
import unittest
from unittest.mock import Mock, patch
import numpy as np
from ses_kapisi import SesKapisi, uyandirma_ayir
from ses_yoneticisi import SesYoneticisi
from ses_giris import SesGirisi, CERCEVE


class SesKapiTestleri(unittest.TestCase):
    def test_isim_ve_harf_okunuslari(self):
        for metin in ("MFY, sesi kıs", "Hey mefeye sesi kıs", "em ef ye sesi kıs", "M F Y sesi kıs"):
            with self.subTest(metin=metin):
                self.assertEqual(uyandirma_ayir(metin), (True, "sesi kıs"))

    def test_ortam_konusmasi_ve_benzer_kelime_uyandirmaz(self):
        for metin in ("hey mafi sesi kıs", "bugün MFY çalışmıyor", "merhaba", "hey meyve al", "MFYAI hakkında konuşalım"):
            self.assertEqual(uyandirma_ayir(metin), (False, ""))

    def test_komut_penceresi_bir_defa_ve_sureli(self):
        saat = [1.0]
        k = SesKapisi(saat=lambda: saat[0])
        self.assertEqual(k.isle("MFY", .9)[0], "uyandi")
        self.assertEqual(k.isle("sesi kıs", .9), ("komut", "sesi kıs"))
        self.assertEqual(k.isle("dosyayı sil", .9)[0], "yoksay")
        k.isle("MFY", .9)
        saat[0] += 11
        self.assertEqual(k.isle("dosyayı sil", .9)[0], "yoksay")

    def test_yavas_stt_konusmaya_baslama_iznini_kaybetmez(self):
        saat = [1.0]
        k = SesKapisi(saat=lambda: saat[0])
        k.isle("MFY", .9)
        izin = k.komut_bekliyor
        saat[0] += 20
        self.assertEqual(k.isle("klasörü aç", .9, komut_izni=izin)[0], "komut")

    def test_dusuk_guven_kisa_seste_bile_komut_olmaz(self):
        ses = SesYoneticisi()
        ses.on_metin = Mock()
        ses._metin_isle("sil", .1, .2, True)
        ses.on_metin.assert_not_called()

    def test_kapatilmis_kuyruk_komutu_gecersiz(self):
        ses = SesYoneticisi()
        ses.on_komut = Mock()
        ses._metin_isle("MFY sesi kıs", .99, 1, False)
        kimlik = ses.on_komut.call_args.args[1]
        self.assertTrue(ses.komut_gecerli(kimlik))
        ses.dinlemeyi_iptal()
        self.assertFalse(ses.komut_gecerli(kimlik))

    def test_hoparlor_yankisi_engellenir(self):
        cikis = Mock(konusuyor=True)
        ses = SesYoneticisi(cikis=cikis)
        ses.cikis_hazir = True
        self.assertEqual(ses._engel(), "engel")
        ses.kulaklik = True
        self.assertEqual(ses._engel(), "soz_kesme")

    def test_sesli_onay_gecikse_de_komut_suresi_sonra_baslar(self):
        ses = SesYoneticisi()
        ses._sesli_asistan = True
        ses._uyandirma_onayi = True
        ses._kapi.son = 0
        with patch("ses_yoneticisi.time.monotonic", return_value=100):
            ses._tts_bitti()
        self.assertAlmostEqual(ses._kapi.son, 110.7)
        ses.dinlemeyi_iptal()
        ses._uyandirma_onayi = True
        ses._tts_bitti()
        self.assertEqual(ses._kapi.son, 0)

    def test_sessiz_ses_cerceveleri_zaman_asimini_engellemez(self):
        mik = Mock()
        mik.oku.return_value = np.zeros(CERCEVE)
        vad = Mock()
        vad.olasilik.return_value = 0.0
        giris = SesGirisi(mik=mik, vad=vad)
        with patch("ses_giris.time.monotonic", side_effect=[0., .2, .6, 1.2]):
            self.assertIsNone(giris.konusma_bekle(threading.Event(), ilk_zaman_asimi=1.0))

    def test_stt_sirasinda_kapat_gec_sonuc_gonderme(self):
        basladi, birak = threading.Event(), threading.Event()
        giris = Mock()
        giris.konusma_bekle.return_value = [0] * 16000
        def cozumle(_):
            basladi.set()
            birak.wait(3)
            return "MFY dosyayı sil", .99, .1
        giris.cozumle.side_effect = cozumle
        ses = SesYoneticisi(giris=giris)
        ses.giris_hazir = True
        ses.on_metin = Mock()
        try:
            self.assertTrue(ses.asistan_ayarla(True))
            self.assertTrue(basladi.wait(2))
            t = ses._dinleme_thread
            ses.asistan_ayarla(False)
            self.assertFalse(ses.asistan_ayarla(True))
            birak.set()
            t.join(2)
            self.assertFalse(t.is_alive())
            ses.on_metin.assert_not_called()
            self.assertFalse(ses.sesli_asistan)
            giris.mikrofonu_kapat.assert_called()
        finally:
            birak.set()
            ses.kapat()
