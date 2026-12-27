"""Qt arayüzünün model/donanım olmadan offscreen akış kontrolleri."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import tempfile
import json
import sys
from datetime import datetime, timedelta
from types import SimpleNamespace
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QFontDatabase, QFont
import arayuz
import depolama
import gorev
import hafiza
import olcumler
from hafiza_yasam import HafizaYasam
from uretim_panelleri import ZamanlamaPanel


class ArayuzTestleri(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "segoeui.ttf"
        if font.exists():
            QFontDatabase.addApplicationFont(str(font))
        cls.app.setFont(QFont("Segoe UI", 10))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.profil = hafiza.ProfilDeposu(str(root / "profil.json"))
        self.yasam = HafizaYasam(str(root / "silinen.json"))
        patches = [patch.object(arayuz.AIServisi, "yukle"),
                   patch.object(arayuz, "ZamanlamaPanel", lambda ai: ZamanlamaPanel(ai, root / 'plan.json')),
                   patch.object(olcumler, "YOL", root / "olcumler.jsonl"),
                   patch.object(arayuz.AnaPencere, "_mikrofonlari_doldur"),
                   patch.object(arayuz, "OturumDeposu", lambda: depolama.OturumDeposu(str(root / "oturum.json"))),
                   patch.object(arayuz, "AyarDeposu", lambda: depolama.AyarDeposu(str(root / "ayar.json"))),
                   patch.object(arayuz, "profil", self.profil), patch.object(arayuz, "yasam", self.yasam),
                   patch.object(hafiza, "yasam", self.yasam)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.w = arayuz.AnaPencere()
        self.addCleanup(self.w.close)
        self.w.ai.hazir = True
        self.w.ai.sor = Mock(return_value=True)

    def test_gonderme_oturum_kimligi_ve_durdurma(self):
        self.w._gonder("Dosya oluştur")
        sid = self.w.aktif_oturum
        self.assertEqual(self.w.ai.sor.call_args.kwargs["oturum_id"], sid)
        self.assertEqual(self.w.gonder_dugmesi.text(), "■")
        self.w.ai._istek = gorev.Gorev(oturum_id=sid)
        self.w._gonder("dur")
        self.assertTrue(self.w.ai.iptal_istendi)
        self.assertTrue(self.w._iptal_ediliyor)
        self.w._token_geldi("Eski cevabın geç gelen parçası")
        self.assertEqual(self.w._token_tamponu, [])
        self.w.ai._istek = None
        self.w._cevap_geldi("Görev durduruldu.", sid)
        self.assertFalse(self.w.dusunuyor)
        self.assertTrue(self.w.gonder_dugmesi.isEnabled())

    def test_hafiza_silindikten_sonra_oturum_kaldirilir(self):
        self.w._gonder("Merhaba")
        sid = self.w.aktif_oturum
        self.w._cevap_geldi("Merhaba", sid)
        self.w._silinen_bekleyen.add(sid)
        self.w._hafiza_silindi(sid)
        self.assertFalse(self.w.oturumlar.var_mi(sid))
        self.assertIsNone(self.w.aktif_oturum)
        self.assertNotIn(sid, self.w._silinen_bekleyen)

    def test_silme_hatasi_tekrar_denemeyi_engellemez(self):
        self.w._silinen_bekleyen.add("a")
        self.w._hafiza_silme_hatasi("a", "Disk yazılamadı")
        self.assertNotIn("a", self.w._silinen_bekleyen)

    def test_model_yukleme_yeniden_denenebilir(self):
        self.w.ai.hazir = False
        self.w._ai_yukleme_hatasi("Bağlantı yok")
        self.w.ai.yukle.reset_mock()
        self.w._gonder_veya_durdur()
        self.w.ai.yukle.assert_called_once()

    def test_hafiza_ayar_sekmesinde(self):
        self.w._hafiza_dugmesi_tiklandi()
        self.assertEqual(self.w.sayfalar.count(), 10)
        self.assertEqual(self.w.sayfalar.currentIndex(), 1)
        self.assertEqual(self.w.ayar_sekmeleri.tabText(self.w.ayar_sekmeleri.currentIndex()), "Hafıza")
        self.assertFalse(hasattr(self.w, "hafiza_dugmesi"))

    def test_arama_kayitlari_degistirmez(self):
        sid = self.w.oturumlar.yeni_oturum("Python öğrenelim")
        self.w.oturumlar.yeni_oturum("Müzik listesi")
        self.w.sohbet_arama.setText("python")
        gorunen = [self.w.gecmis.item(i).data(Qt.ItemDataRole.UserRole)
                   for i in range(self.w.gecmis.count())]
        self.assertEqual([s for s in gorunen if s], [sid])
        self.assertEqual(len(self.w.oturumlar.liste()), 2)

    def test_gec_ilerleme_ve_sohbet_degistirme(self):
        self.w._gonder("Merhaba")
        sid = self.w.aktif_oturum
        self.w._yeni_sohbet()
        self.w._ilerleme_geldi(sid, "İşlem", "Araç")
        self.assertTrue(self.w.gorev_karti.isHidden())
        self.w._cevap_geldi("Merhaba", sid)
        self.w._ilerleme_geldi(sid, "Geç olay", "")
        self.assertNotEqual(self.w.gorev_karti.baslik.text(), "Geç olay")

    def test_uzun_mesaj_kopyasi_tamdir(self):
        metin = "Uzun yanıt\n" * 250
        satir = arayuz.MesajSatiri(metin, True)
        self.addCleanup(satir.close)
        self.assertFalse(satir.genislet.isHidden())
        self.assertEqual(satir.etiket.maximumHeight(), 280)
        satir._kopyala()
        self.assertEqual(self.app.clipboard().text(), metin)
        satir.genislet.setChecked(True)
        self.assertGreater(satir.etiket.maximumHeight(), 280)

    def test_hata_sonrasi_taslak_korunur_otomatik_gonderilmez(self):
        self.w._gonder("Dosyaları listele")
        self.w._hata_geldi("Bağlantı kesildi", self.w.aktif_oturum)
        self.w.giris.setPlainText("Yeni taslak")
        self.w._hatali_mesaji_duzenle()
        self.assertEqual(self.w.giris.toPlainText(), "Yeni taslak")
        self.w.giris.clear()
        self.w._hatali_mesaji_duzenle()
        self.assertEqual(self.w.giris.toPlainText(), "Dosyaları listele")
        self.assertEqual(self.w.ai.sor.call_count, 1)

    def test_kod_kopyalama(self):
        satir = arayuz.MesajSatiri("Örnek:\n```python\nprint('merhaba')\n```", True)
        self.addCleanup(satir.close)
        satir.kod_duzeni.itemAt(0).widget().click()
        self.assertEqual(self.app.clipboard().text(), "print('merhaba')\n")

    def test_otonom_sonuc_sonraki_tura_tasinir(self):
        panel = self.w.is_akisi
        panel.komut.setPlainText("Dosyaları incele")
        panel.ekle()
        panel.komut.setPlainText('Raporu doğrula')
        panel.ekle()
        panel.gorevler[1]['bagli'] = ['1']
        panel.baslat()
        panel._bitti("Bir sonraki adım: raporu doğrula", True)
        QTest.qWait(750)
        self.assertEqual(self.w.ai.sor.call_count, 2)
        self.assertIn("raporu doğrula", self.w.ai.sor.call_args.args[0])
        panel.durdur()

    def test_otonom_hata_sonrasi_dongu_surmez(self):
        panel = self.w.is_akisi
        panel.komut.setPlainText("İncele")
        panel.ekle()
        panel.baslat()
        panel._bitti("İzin reddedildi", False)
        QTest.qWait(750)
        self.assertEqual(self.w.ai.sor.call_count, 1)
        self.assertFalse(panel.calisiyor)

    def test_otonom_calismaya_sohbet_karismaz(self):
        panel = self.w.is_akisi
        panel.komut.setPlainText("İncele")
        panel.ekle()
        panel.baslat()
        self.w._gonder("Başka bir iş yap")
        self.assertEqual(self.w.ai.sor.call_count, 1)
        self.assertIsNone(self.w.aktif_oturum)
        panel.durdur()

    def test_gec_sonuc_yeni_calismaya_karismaz(self):
        p = self.w.hatirlaticilar_sayfasi
        p.komut.setPlainText('İncele')
        p.baslat()
        eski = self.w.ai.sor.call_args.kwargs['on_sonuc']
        p.durdur()
        p.baslat()
        eski('Eski sonuç', True)
        self.app.processEvents()
        self.assertTrue(p.calisiyor)
        self.assertNotIn('Eski sonuç', p.gunluk.toPlainText())
        p._bitti('Yeni sonuç', True)
        self.assertFalse(p.calisiyor)
        self.assertTrue(p.limit.isHidden())

    def test_muhendis_test_hatasi_sonraki_tura_girdi_olur(self):
        p = self.w.gelistirme_sayfasi
        with patch('kontrol_merkezi.QFileDialog.getExistingDirectory', return_value=self.tmp.name):
            self.w.projeler_sayfasi.ekle()
        p.komut.setPlainText('Hataları düzelt')
        p.test_komutu.setText(json.dumps([sys.executable,'-c','print("regresyon-hatasi"); raise SystemExit(1)']))
        p.otomatik_test.setChecked(True)
        p.baslat()
        p._bitti('Bitti [HEDEF TAMAM]', True)
        for _ in range(100):
            QTest.qWait(50)
            if self.w.ai.sor.call_count >= 2: break
        self.assertEqual(self.w.ai.sor.call_count,2)
        self.assertIn('regresyon-hatasi',self.w.ai.sor.call_args.args[0])
        self.assertIn('TEST BAŞARISIZ',self.w.ai.sor.call_args.args[0])
        self.assertEqual(p.komut.toPlainText(),'Hataları düzelt')
        p.durdur()

    def test_muhendis_manuel_test_iptali(self):
        p = self.w.gelistirme_sayfasi
        with patch('kontrol_merkezi.QFileDialog.getExistingDirectory', return_value=self.tmp.name):
            self.w.projeler_sayfasi.ekle()
        p.test_komutu.setText(json.dumps([sys.executable,'-c','import time; time.sleep(20)']))
        p.test_et()
        self.assertIs(self.w.ai.otonom_sahibi,p)
        p.durdur()
        for _ in range(80):
            QTest.qWait(50)
            if not p._test_aktif: break
        self.assertFalse(p._test_aktif)
        self.assertIsNone(self.w.ai.otonom_sahibi)

    def test_zamanlama_mesguliyet_ve_kacirilmis_gorev(self):
        p = self.w.zamanlama_sayfasi
        p.timer.stop()
        now = datetime.now()
        p.acilis = now - timedelta(minutes=1)
        def kayit(i,z):
            return dict(id=i,hedef='Görev',zaman=z.isoformat(),tekrar='Bir kez',durum='Bekliyor')
        p.depo.kayitlar=[kayit('eski',now-timedelta(days=1)),kayit('yeni',now-timedelta(seconds=1))]
        self.w.ai.otonom_sahibi=object()
        p.kontrol()
        self.assertEqual(p.depo.kayitlar[0]['durum'],'Kaçırıldı')
        self.w.ai.sor.assert_not_called()
        self.w.ai.otonom_sahibi=None
        p.kontrol()
        self.assertEqual(self.w.ai.sor.call_count,1)
        p._sonuc('Tamam',True)
        p.kontrol()
        self.assertEqual(self.w.ai.sor.call_count,1)

    def test_proje_secimi_gelistirmeye_baglanir(self):
        yol = self.tmp.name
        with patch("kontrol_merkezi.QFileDialog.getExistingDirectory", return_value=yol):
            self.w.projeler_sayfasi.ekle()
        self.assertEqual(self.w.projeler_sayfasi.secili(), str(Path(yol).resolve()))
        self.w.gelistirme_sayfasi.komut.setPlainText("Projeyi incele")
        self.w.gelistirme_sayfasi.baslat()
        self.assertIn(os.path.normcase(str(Path(yol).resolve())), os.path.normcase(self.w.ai.sor.call_args.args[0]))
        self.w.gelistirme_sayfasi._bitti("İnceleme bitti. [HEDEF TAMAM]", True)
        self.w.projeler_sayfasi.kaldir()
        self.assertTrue(Path(yol).exists())
        self.assertEqual(self.w.ayarlar.al("projeler"), [])

    def test_ses_kuyrugundaki_iptal_komutu_yurutulmez(self):
        from ses_yoneticisi import SesYoneticisi
        self.w.ses = SesYoneticisi()
        self.w.ses.on_komut = Mock()
        self.w.ses._metin_isle("MFY dosyayı sil", .99, 1, False)
        metin, kimlik = self.w.ses.on_komut.call_args.args
        self.w.ses.dinlemeyi_iptal()
        self.w._ses_metin_geldi(metin, kimlik)
        self.w.ai.sor.assert_not_called()

    def test_calisma_alani_sekmeleri_ve_gorunum(self):
        self.w._tema_sec("dark")
        self.w._durum("hazir", "Hazır")
        self.w.hareket_anahtari.setChecked(True)
        self.w.ai.backend = SimpleNamespace(BILESEN_DURUMLARI={"model": "hazir", "araclar": "hazir", "hafiza": "hazir"})
        # Önizlemede kullanılan sentetik test ölçümleri; kişisel kayıtlar okunmaz.
        olcumler.YOL.write_text("\n".join(json.dumps({"tur": "gorev", "sure_ms": v*1000, "basarili": i != 9})
            for i,v in enumerate([2, 3, 2.5, 4, 3.6, 5.1, 3.8, 2.6, 3.1, 6.2, 4.2, 3.4, 2.7, 3.1, 2.4, 2.8])), encoding="utf-8")
        hedef = os.environ.get("MFY_UI_PREVIEW")
        self.w.show()
        for genislik in (920, 1440):
            self.w.resize(genislik, 900 if genislik > 1000 else 740)
            for i, ad in enumerate(("sohbet", "ayarlar", "genel-bakis", "is-akisi", "masaustu", "gelistirme", "projeler", "zamanlama", "gorsel")):
                with patch.object(self.w.hatirlaticilar_sayfasi, "yenile"):
                    self.w._sayfa_goster(i)
                self.assertEqual(self.w._sekme_indeksleri[self.w.gezinme.currentIndex()], i)
                QTest.qWait(30)
                # Kamera sayfasının mevcut minimum genişliği + sabit 230 px kenar çubuğu korunur.
                self.assertLessEqual(self.w.minimumSizeHint().width(), max(920,self.w.kamera_panel.minimumSizeHint().width()+230))
                if hedef:
                    self.w.grab().save(str(Path(hedef) / f"premium-{ad}-{genislik}.png"))
        self.assertEqual(self.w.genel_bakis.ozet["gorev"].text(), "16")
        self.assertEqual(len(self.w.genel_bakis.grafik.veri), 16)

    def test_tema_ve_dar_pencere(self):
        self.w.hareket_anahtari.setChecked(True)
        self.assertTrue(self.w.ayarlar.al("az_hareket"))
        self.w.show()
        hedef = os.environ.get("MFY_UI_PREVIEW")
        for tema in ("dark", "light"):
            self.w._tema_sec(tema)
            for sayfa in ("sohbet", "hafiza", "ses"):
                if sayfa == "sohbet":
                    self.w._sayfa_goster(0)
                else:
                    self.w._sayfa_goster(1)
                    self.w.ayar_sekmeleri.setCurrentIndex(2 if sayfa == "hafiza" else 1)
                self.w.resize(920, 740)
                QTest.qWait(50)
                # Kamera sayfasının mevcut minimum genişliği + sabit 230 px kenar çubuğu korunur.
                self.assertLessEqual(self.w.minimumSizeHint().width(), max(920,self.w.kamera_panel.minimumSizeHint().width()+230))
                if hedef:
                    self.w.grab().save(str(Path(hedef) / f"mfy-{tema}-{sayfa}.png"))
        self.w._tema_sec("dark")
        self.w._gonder("Masaüstündeki dosyaları listele")
        self.w._ilerleme_geldi(self.w.aktif_oturum, "İşlem yürütülüyor", "dosya_listele")
        self.w.gorev_karti.ayrinti_dugme.setChecked(True)
        QTest.qWait(50)
        if hedef:
            self.w.grab().save(str(Path(hedef) / "mfy-gorev.png"))
        self.w._cevap_geldi("Liste hazır.", self.w.aktif_oturum)


if __name__ == "__main__":
    unittest.main()
