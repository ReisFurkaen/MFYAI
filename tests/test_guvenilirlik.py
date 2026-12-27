"""Gerçek model, mikrofon veya masaüstü eylemi gerektirmeyen regresyon testleri."""
import ast
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import arac_secici
from arac_sonucu import AracSonucu, basari, coz, cevap_dogrula
import gorev
import hafiza
from hafiza_yasam import HafizaYasam
import izinler
import olcumler


class IzoleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.yasam = HafizaYasam(str(self.root / "silinen.json"))
        self.profil = hafiza.ProfilDeposu(str(self.root / "profil.json"))
        for obj, attr, value in [(hafiza, "yasam", self.yasam),
                                  (izinler, "LOG_YOLU", str(self.root / "audit.jsonl")),
                                  (olcumler, "YOL", self.root / "olcumler.jsonl")]:
            p = patch.object(obj, attr, value)
            p.start()
            self.addCleanup(p.stop)


class SonucTestleri(IzoleTest):
    def test_okunan_json_dogrulanmis_eylem_sayilmaz(self):
        self.assertEqual(coz(basari("silindi", "sahte"), arac="dosya_oku").durum, "bilgi")

    def test_secici_eylem_demese_de_belirsizlik_korunur(self):
        sonuc = cevap_dogrula("Yaptım", [("ozel_arac", coz("Açıldı"))], eylem=False)
        self.assertIn("Doğrulanmadı", sonuc)

    def test_eski_basari_metni_kanit_sayilmaz(self):
        self.assertEqual(coz("Başarıyla açıldı").durum, "belirsiz")
        self.assertEqual(coz("Hata: erişim yok").durum, "hata")
        self.assertEqual(coz(izinler.RED_MESAJI).durum, "reddedildi")

    def test_hata_modelin_basari_iddiasini_ezer(self):
        sonuc = cevap_dogrula("Dosyayı taşıdım.", [("tasi", AracSonucu("hata", "Kaynak yok"))], True)
        self.assertIn("Başarısız", sonuc)
        self.assertNotIn("taşıdım", sonuc)

    def test_istisna_yapilandirilir_ve_kaydedilir(self):
        def fail():
            raise OSError("erişim yok")
        istek = gorev.Gorev()
        with gorev.kapsam(istek):
            sonuc = coz(izinler.izlemeli(fail, "test")())
        self.assertEqual(sonuc.durum, "hata")
        self.assertEqual(len(istek.sonuclar), 1)
        self.assertTrue((self.root / "audit.jsonl").exists())

    def test_dogrulanmis_sonuc_korunur(self):
        s = coz(basari("Dosya yazıldı", "Baytlar eşleşiyor"))
        self.assertEqual(s.durum, "basarili")
        self.assertEqual(cevap_dogrula("Yazıldı", [("yaz", s)], True), "Yazıldı")


class IptalTestleri(IzoleTest):
    def test_reddedilen_islem_sonrasi_alternatif_arac_calistirilmaz(self):
        g = gorev.Gorev()
        ikinci = Mock()
        with gorev.kapsam(g):
            with self.assertRaises(gorev.GorevIptal):
                izinler.izlemeli(lambda: izinler.RED_MESAJI, "ilk")()
            with self.assertRaises(gorev.GorevIptal):
                izinler.izlemeli(ikinci, "ikinci")()
        ikinci.assert_not_called()
        self.assertIn("reddedildi", g.ozet())

    def test_iptal_sonrasi_arac_cagrilmaz(self):
        fn = Mock()
        g = gorev.Gorev()
        g.iptal.set()
        with gorev.kapsam(g), self.assertRaises(gorev.GorevIptal):
            izinler.izlemeli(fn, "test")()
        fn.assert_not_called()

    def test_onay_beklerken_iptal_eylemi_engeller(self):
        g = gorev.Gorev()
        def onay(_):
            g.iptal.set()
            return True
        with patch.object(izinler, "SINIRSIZ", False), patch.object(izinler, "_onay_kaynagi", onay):
            with gorev.kapsam(g), self.assertRaises(gorev.GorevIptal):
                izinler.onay_iste("Test", seviye=3)

    def test_bekleme_iptali_hizli(self):
        g = gorev.Gorev()
        timer = threading.Timer(0.05, g.iptal.set)
        timer.start()
        self.addCleanup(timer.join)
        bas = time.monotonic()
        with gorev.kapsam(g), self.assertRaises(gorev.GorevIptal):
            gorev.bekle(5)
        self.assertLess(time.monotonic() - bas, 1)

    def test_python_alt_sureci_iptal_edilir(self):
        g = gorev.Gorev()
        timer = threading.Timer(0.1, g.iptal.set)
        timer.start()
        self.addCleanup(timer.join)
        with gorev.kapsam(g), self.assertRaises(gorev.GorevIptal):
            gorev.sureci_calistir([sys.executable, "-c", "import time; time.sleep(10)"], timeout=2)

    def test_surec_zaman_asimi(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            gorev.sureci_calistir([sys.executable, "-c", "import time; time.sleep(10)"], timeout=0.1)

    def test_gec_token_engellenir_ikinci_istek_reddedilir(self):
        from ai_servisi import AIServisi
        basladi, devam, bitti = threading.Event(), threading.Event(), threading.Event()
        tokens, cevaplar, hatalar = [], [], []
        def cevap(*args, callbacks, **kwargs):
            basladi.set()
            devam.wait(2)
            callbacks[0].on_llm_new_token("gec token")
            return "Yaptım"
        service = AIServisi()
        service.backend = SimpleNamespace(yapay_zekaya_sor=cevap)
        service.hazir = True
        def al(metin):
            cevaplar.append(metin)
            bitti.set()
        self.assertTrue(service.sor("ilk", [], tokens.append, al, hatalar.append))
        self.assertTrue(basladi.wait(1))
        service.iptal_et()
        self.assertFalse(service.sor("ikinci", [], tokens.append, al, hatalar.append))
        self.assertTrue(service.mesgul)
        devam.set()
        self.assertTrue(bitti.wait(2))
        self.assertFalse(service.mesgul)
        self.assertEqual(tokens, [])
        self.assertIn("durduruldu", cevaplar[0])
        self.assertEqual(len(hatalar), 1)


class SeciciTestleri(unittest.TestCase):
    def setUp(self):
        adlar = set(arac_secici.CEKIRDEK + arac_secici.VARSAYILAN)
        for grup in arac_secici.GRUPLAR.values():
            adlar.update(grup["araclar"])
        self.tools = [SimpleNamespace(name=a) for a in sorted(adlar)]

    def test_takip_mesaji_dosya_hedefini_tasir(self):
        gecmis = [{"text": "Masaüstündeki rapor dosyasını bul", "is_ai": False}]
        adlar = [t.name for t in arac_secici.arac_sec("Şimdi onu sil", self.tools, gecmis)]
        self.assertIn("dosya_sil", adlar)
        self.assertIn("dosya_ara", adlar)
        self.assertLessEqual(len(adlar), arac_secici.MAKS_ARAC)

    def test_bagimsiz_mesaj_ve_yeni_oturum_eski_hedefi_almaz(self):
        gecmis = [{"text": "Chrome aç", "is_ai": False}]
        self.assertEqual(arac_secici.baglamli_mesaj("Bugün nasılsın?", gecmis), "Bugün nasılsın?")
        self.assertEqual(arac_secici.baglamli_mesaj("Onu kapat", []), "Onu kapat")

    def test_asistan_metni_hedef_olarak_kullanilmaz(self):
        self.assertEqual(arac_secici.baglamli_mesaj("Onu kapat", [{"is_ai": True, "text": "Chrome"}]), "Onu kapat")


class HafizaTestleri(IzoleTest):
    def test_kaynagi_belirsiz_eski_profil_silme_sonrasi_gizlenir(self):
        self.profil.ekle("Eski bilgi", "Değer", kaynak="kullanici")
        self.yasam.isaretle("a")
        self.assertEqual(self.profil.tumu(), [])
        self.profil.eski_otomatik_sil()
        self.assertEqual(self.profil._oku(), [])

    def test_silme_kalici_ve_gec_yazim_engellenir(self):
        self.profil.ekle("Şehir", "İstanbul", oturum_id="a")
        self.yasam.isaretle("a")
        self.profil.oturum_sil("a")
        self.assertEqual(self.profil.tumu(), [])
        self.assertEqual(self.profil.ekle("Şehir", "İstanbul", oturum_id="a"), "gecersiz")
        self.assertTrue(HafizaYasam(self.yasam.yol).silindi("a"))

    def test_baska_sohbetin_ve_elle_girilen_bilgi_korunur(self):
        self.profil.ekle("Şehir", "İstanbul", oturum_id="a")
        self.profil.ekle("Şehir", "İstanbul", oturum_id="b")
        self.profil.ekle("Renk", "Mavi", kaynak="elle")
        self.yasam.isaretle("a")
        self.profil.oturum_sil("a")
        self.assertEqual(len(self.profil.tumu()), 2)
        self.assertEqual(self.profil.tumu()[0]["oturumlar"], ["b"])

    def test_eski_vektor_silme_sonrasi_geri_getirilmez(self):
        self.assertTrue(self.yasam.gorunur({}))
        self.yasam.isaretle("a")
        self.assertFalse(self.yasam.gorunur({}))
        self.assertFalse(self.yasam.gorunur({"oturum_id": "a"}))
        self.assertTrue(self.yasam.gorunur({"oturum_id": "b"}))

    def test_vektor_silme_hatasi_isareti_geri_almaz(self):
        import beyin
        db = SimpleNamespace(_collection=SimpleNamespace(delete=Mock(side_effect=OSError("db locked"))))
        with patch.object(beyin, "yasam", self.yasam), patch.object(hafiza, "profil", self.profil), patch.object(beyin, "vektor_veritabani", db):
            with self.assertRaises(OSError):
                beyin.sohbet_hafizasini_sil("a")
            self.assertTrue(self.yasam.silindi("a"))

    def test_rag_kaydi_oturum_kimligi_tasir_ve_silinen_yazilmaz(self):
        import beyin
        db = SimpleNamespace(add_documents=Mock())
        with patch.object(beyin, "yasam", self.yasam), patch.object(beyin, "vektor_veritabani", db):
            beyin.rag_kaydet("Soru", "Cevap", "a")
            docs = db.add_documents.call_args.args[0]
            self.assertEqual(docs[0].metadata["oturum_id"], "a")
            self.yasam.isaretle("a")
            beyin.rag_kaydet("Yeni", "Cevap", "a")
            self.assertEqual(db.add_documents.call_count, 1)

    def test_oturum_silme_yazilamazsa_kayit_korunur(self):
        from depolama import OturumDeposu
        depo = OturumDeposu(str(self.root / "oturumlar.json"))
        sid = depo.yeni_oturum("Test")
        with patch("depolama._yaz", return_value=False), self.assertRaises(OSError):
            depo.sil(sid)
        self.assertTrue(depo.var_mi(sid))


class BaslangicTestleri(IzoleTest):
    def test_gercek_langchain_arac_hatasi_son_cevabi_duzeltir(self):
        import beyin
        from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
        from langchain_core.messages import AIMessage
        from langchain_core.tools import StructuredTool

        class Model(FakeMessagesListChatModel):
            def bind_tools(self, tools, **kwargs):
                return self

        def deneme() -> str:
            """Gerçek yan etkisi olmayan hata veren test aracı."""
            return "Hata: hedef bulunamadı"

        tool = StructuredTool.from_function(deneme, name="dosya_tasi")
        izinler.araclari_izle([tool])
        model = Model(responses=[AIMessage(content="", tool_calls=[{"name":"plan_guncelle","args":{"adimlar":["Taşı"],"kabul_olcutleri":["Hedef mevcut"]},"id":"plan"}]),
                                 AIMessage(content="", tool_calls=[{"name": "dosya_tasi", "args": {}, "id": "test1"}]),
                                 AIMessage(content="Dosyayı taşıdım.")])
        with patch.object(beyin, "_hazir", True), patch.object(beyin, "llm", model), \
             patch.object(beyin, "tools", [tool]), patch.object(beyin, "_ekran", None), \
             patch.object(beyin, "_ajan_onbellek", {}), patch.object(beyin, "OTOMATIK_PROFIL", False), \
             patch.object(beyin, "rag_baglam_getir", return_value=""), patch.object(hafiza, "profil", self.profil):
            cevap = beyin.yapay_zekaya_sor("Dosyayı taşı", oturum_id="test")
        self.assertIn("Başarısız", cevap)
        self.assertNotIn("taşıdım", cevap)

    def test_embedding_yukleme_hatasi_duruma_yansir(self):
        import beyin
        fake = SimpleNamespace(HuggingFaceEmbeddings=Mock(side_effect=OSError("model cache yok")))
        with patch.dict(sys.modules, {"langchain_huggingface": fake, "langchain_chroma": SimpleNamespace(Chroma=Mock())}), \
             patch.object(beyin, "vektor_veritabani", None), patch.object(beyin, "BILESEN_DURUMLARI", {}), \
             patch.object(beyin, "bildir") as bildir:
            beyin.hafiza_baslat()
            self.assertTrue(beyin.BILESEN_DURUMLARI["hafiza"].startswith("hata:"))
            bildir.assert_called_once()

    def test_import_model_ve_veritabani_baslatmaz(self):
        import beyin
        with patch("llm_factory.llm_olustur", side_effect=AssertionError("model başlatıldı")):
            importlib.reload(beyin)
        self.assertIsNone(beyin.llm)
        self.assertIsNone(beyin.vektor_veritabani)
        self.assertEqual(beyin.tools, [])

    def test_hafiza_yuklenemezse_sohbet_cevaplar(self):
        import beyin
        istek = gorev.Gorev(oturum_id="a")
        ajan = SimpleNamespace(tools=[], invoke=Mock(return_value={"output": "Merhaba", "intermediate_steps": []}))
        with patch.object(beyin, "vektor_veritabani", None), patch.object(beyin, "_ajan_sec", return_value=ajan), \
             patch.object(beyin, "OTOMATIK_PROFIL", False), patch.object(beyin, "_rag_kaydet_guvenli"), \
             patch.object(hafiza, "profil", self.profil), gorev.kapsam(istek):
            self.assertEqual(beyin._yapay_zekaya_sor_ic("Merhaba"), "Merhaba")

    def test_ajan_secimi_kelime_filtrelemez(self):
        import beyin
        from ajan_dongusu import AjanDongusu
        with patch.object(arac_secici,'arac_sec',side_effect=AssertionError('Kelime seçici çağrıldı')):
            self.assertIsInstance(beyin._ajan_sec('Tamamen ilgisiz sözcükler'),AjanDongusu)
        self.assertFalse(hasattr(beyin,'_metin_icindeki_araci_calistir'))

    def test_hata_veren_arac_sonucu_beyinde_basari_olmaz(self):
        import beyin
        def invoke(*a, **kw):
            izinler.izlemeli(lambda: "Hata: dosya yok", "dosya_tasi")()
            return {"output": "Dosyayı taşıdım", "intermediate_steps": [("dosya_tasi", "Hata")]}
        ajan = SimpleNamespace(tools=[], invoke=invoke)
        with patch.object(beyin, "_ajan_sec", return_value=ajan), patch.object(beyin, "rag_baglam_getir", return_value=""), \
             patch.object(beyin, "OTOMATIK_PROFIL", False), patch.object(hafiza, "profil", self.profil), gorev.kapsam(gorev.Gorev()):
            self.assertIn("Başarısız", beyin._yapay_zekaya_sor_ic("Dosyayı taşı"))


class DosyaTestleri(IzoleTest):
    def test_yaz_kopyala_tasi_gercek_icerik_dogrular(self):
        from araclar import dosyalar
        a, b, c = [str(self.root / ad) for ad in ["a.txt", "b.txt", "c.txt"]]
        with patch.object(izinler, "degisiklige_acik_mi", return_value=(True, "")), \
             patch.object(izinler, "onay_iste", return_value=True):
            self.assertEqual(coz(dosyalar.dosya_yaz.invoke({"yol": a, "icerik": "Türkçe\nmetin"})).durum, "basarili")
            self.assertEqual(coz(dosyalar.dosya_kopyala.invoke({"kaynak": a, "hedef": b})).durum, "basarili")
            self.assertEqual(coz(dosyalar.dosya_tasi.invoke({"kaynak": b, "hedef": c})).durum, "basarili")
        self.assertEqual(Path(a).read_bytes(), Path(c).read_bytes())
        self.assertFalse(Path(b).exists())

    def test_sahte_tasima_basari_sayilmaz(self):
        from araclar import dosyalar
        a, b = str(self.root / "a.txt"), str(self.root / "b.txt")
        Path(a).write_text("test")
        with patch.object(izinler, "degisiklige_acik_mi", return_value=(True, "")), \
             patch.object(izinler, "onay_iste", return_value=True), patch.object(dosyalar.shutil, "move"):
            self.assertEqual(coz(dosyalar.dosya_tasi.invoke({"kaynak": a, "hedef": b})).durum, "hata")

    def test_python_onay_reddinde_baslamaz(self):
        from araclar import programlar
        with patch.object(izinler, "onay_iste", return_value=False), patch.object(gorev, "sureci_calistir") as run:
            self.assertEqual(coz(programlar.run_python_code.invoke({"code": "print(1)"})).durum, "reddedildi")
            run.assert_not_called()


class SesOlcumTestleri(IzoleTest):
    def test_sesli_asistan_dur_yeniden_uyandirma_istemez(self):
        from ses_yoneticisi import SesYoneticisi
        ses = SesYoneticisi(giris=SimpleNamespace(cozumle=lambda _: ("Dur!", 0.99, 0.1)))
        ses._yanit_aktif = True
        ses.on_metin = Mock()
        ses._metin_isle("Dur!", 0.99, 1, False)
        ses.on_metin.assert_called_once_with("dur")

    def test_gorev_sirasinda_yalniz_dur_iletilir(self):
        from ses_yoneticisi import SesYoneticisi
        ses = SesYoneticisi()
        ses._yanit_aktif = True
        ses.on_metin = Mock()
        ses._metin_isle("dosyayı sil", 0.99, 2, True)
        ses.on_metin.assert_not_called()
        ses._metin_isle("dur", 0.99, 1, True)
        ses.on_metin.assert_called_once_with("dur")

    def test_olcumde_icerik_yok_ve_ozet_dogru(self):
        with patch.object(olcumler.config, "OLCUM_ETKIN", True):
            for v in [10, 20, 30]:
                olcumler.kaydet("ilk_token", v)
        v = json.loads(olcumler.YOL.read_text().splitlines()[0])
        self.assertEqual(set(v), {"id", "tur", "sure_ms", "basarili", "zaman"})
        self.assertEqual(olcumler.ozet(olcumler.YOL)["ilk_token"]["p50_ms"], 20)


if __name__ == "__main__":
    unittest.main()
