"""Gerçek klavye, ağ veya masaüstü uygulaması kullanmadan çok turlu devralma."""
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from PySide6.QtCore import QObject

import anywhere_gonder as g
from anywhere_masaustu import Masaustu


class Gemini(g.Sohbet):
    def __init__(self):
        self.ad = "Gemini"
        self.alan = SimpleNamespace(CurrentIsPassword=False)
        self.api = SimpleNamespace(GetFocusedElement=lambda: self.alan)
        self.odakta = lambda: True
        self.ayni = lambda a, b: a is b
        self.pencere = lambda: None
        self.gonder_dugmesi = SimpleNamespace(CurrentIsEnabled=True)
        self.mesajlar = [("gelen", "İlk yanıt")]
        self.tur = 0
        self.son_giden = self.yazilan = self.kutu = ""
        self.uretim_goruldu = False
        self.gidenler = []
        self.anahtar = "ilk"
        self.yazma = 0

    def tara(self):
        return {"key": self.anahtar}

    def icerik(self, element):
        return self.kutu

    def desen(self, e, tur):
        if e is self.gonder_dugmesi and tur == "Invoke":
            return SimpleNamespace(Invoke=self.tikla)
        if e is self.alan and tur == "Value":
            return SimpleNamespace(CurrentIsReadOnly=False, SetValue=self.yaz)
        return None

    def yaz(self, text, **kwargs):
        self.yazma += 1
        self.kutu = text
        return True

    def tikla(self):
        self.gidenler.append(self.kutu)
        self.kutu = ""

    def enter(self):
        self.tikla()
        return True

    def iste(self, metin="Devam edelim"):
        return self.gonder({"key": self.anahtar, "text": metin, "deadline": time.monotonic()+60})


class Gonderim(unittest.TestCase):
    def setUp(self):
        self.s = Gemini()
        for p in (patch.object(g, "duz_metin_yaz", side_effect=self.s.yaz),
                  patch.object(g, "enter_bas", side_effect=self.s.enter),
                  patch.object(g.win32api, "GetAsyncKeyState", return_value=0),
                  patch.object(g.time, "sleep", return_value=None)):
            p.start()
            self.addCleanup(p.stop)

    def test_ikinci_enter_yutulursa_dugmeye_gec(self):
        for i in range(6):
            self.s.anahtar = str(i)
            self.s.mesajlar = [("gelen", f"Yanıt {i}")]
            g.enter_bas.side_effect = (lambda: True) if i == 1 else self.s.enter
            self.assertTrue(self.s.iste(f"Mesaj {i}")["sent"])
            self.assertEqual(self.s.kutu, "")
        self.assertEqual(self.s.gidenler, [f"Mesaj {i}" for i in range(6)])
        self.assertEqual(self.s.yazma, 6)

    def test_iki_yontem_de_basarisizsa_sahte_basari_yok(self):
        g.enter_bas.side_effect = lambda: True
        self.s.tikla = Mock()
        with self.assertRaises(g.Dur):
            self.s.iste()
        self.assertEqual(self.s.tur, 0)
        self.assertEqual(self.s.tikla.call_count, 1)

    def test_dugme_yoksa_dogrulanmis_kutuya_fiziksel_enter(self):
        self.s.gonder_dugmesi = None
        g.enter_bas.side_effect = lambda *, fiziksel=False: self.s.enter() if fiziksel else True
        self.assertTrue(self.s.iste()["sent"])
        g.enter_bas.assert_called_with(fiziksel=True)
        self.assertEqual(self.s.gidenler, ["Devam edelim"])

    def test_enter_sonrasi_odak_kaybolursa_tus_yollama(self):
        def odak_degistir():
            self.s.odakta = lambda: False
            return True
        self.s.gonder_dugmesi = None
        g.enter_bas.side_effect = odak_degistir
        with self.assertRaises(g.Dur):
            self.s.iste()
        g.enter_bas.assert_called_once_with()

    def test_gorunmez_karakter_ve_satir_kaymasi(self):
        self.s.icerik = lambda e: "\u200b" + self.s.kutu.replace(" ", "\u00a0") + "\r\n"
        self.assertTrue(self.s.iste()["sent"])
        self.assertEqual(self.s.gidenler, ["Devam edelim"])

    def test_gemini_ipucu_ve_geciken_value(self):
        self.s.icerik = lambda e: "Gemini'a sorun"
        once = self.s.desen
        self.s.desen = lambda e, t: (SimpleNamespace(DocumentRange=SimpleNamespace(
            GetText=lambda n: self.s.kutu)) if t == "Text" else once(e, t))
        self.s.gonder_dugmesi.CurrentName = "Mesaj gönder"
        self.assertTrue(self.s.iste()["sent"])
        g.enter_bas.assert_not_called()
        self.assertEqual(self.s.gidenler, ["Devam edelim"])

    def test_eksik_yazilan_taslagi_tek_sefer_duzelt(self):
        g.duz_metin_yaz.side_effect = lambda text, **kw: self.s.yaz(text[:-1])
        self.assertTrue(self.s.iste()["sent"])
        self.assertEqual(self.s.yazma, 2)
        self.assertEqual(self.s.gidenler, ["Devam edelim"])

    def test_yanlis_metin_asla_gonderilmez(self):
        self.s.icerik = lambda e: "Uyuşmayan metin"
        with self.assertRaises(g.Dur):
            self.s.iste()
        g.enter_bas.assert_not_called()
        self.assertFalse(self.s.gidenler)

    def test_degisen_mesaja_enter_yok(self):
        self.s.tara = Mock(side_effect=[{"key": "ilk"}, {"key": "başka"}])
        with self.assertRaises(g.Dur):
            self.s.iste()
        g.enter_bas.assert_not_called()
        self.assertFalse(self.s.gidenler)

    def test_arka_planda_klavye_yok(self):
        self.s.odakta = lambda: False
        self.assertTrue(self.s.iste()["sent"])
        g.enter_bas.assert_not_called()
        g.duz_metin_yaz.assert_not_called()
        self.assertEqual(self.s.gidenler, ["Devam edelim"])

    def test_sure_doldugunda_yazma_yok(self):
        with self.assertRaises(g.Dur):
            self.s.gonder({"key": "ilk", "text": "Taslak", "deadline": 0})
        self.assertEqual(self.s.yazma, 0)

    def test_gec_bosalan_kutuya_ikinci_kez_gonderme(self):
        def gecikme():
            if g.time.sleep.call_count == 13:
                self.s.tikla()
        g.enter_bas.side_effect = lambda: True
        g.time.sleep.side_effect = lambda _: gecikme()
        self.assertTrue(self.s.iste()["sent"])
        self.assertEqual(self.s.gidenler, ["Devam edelim"])
        self.assertEqual(g.enter_bas.call_count, 1)

    def test_gemini_uretime_basladiysa_tekrarlama(self):
        g.enter_bas.side_effect = lambda: True
        self.s.tara = Mock(side_effect=[{"key": "ilk"}, {"key": "ilk"}, g.Uretiyor()])
        self.s.tikla = Mock()
        self.assertTrue(self.s.iste()["sent"])
        self.s.tikla.assert_not_called()

    def test_ikinci_deneme_oncesi_mesaj_degisirse_dur(self):
        g.enter_bas.side_effect = lambda: True
        self.s.tara = Mock(side_effect=[{"key": "ilk"}, {"key": "ilk"}, {"key": "yeni"}])
        with self.assertRaises(g.Dur):
            self.s.iste()
        self.assertFalse(self.s.gidenler)

    def test_gercek_ayristirici_ve_denetleyici_ile_on_tur(self):
        s = self.s
        s.tara = g.Sohbet.tara.__get__(s)
        s.kimlik = s.alan_id = s.baslik = None
        s.hwnd, s.pid, s.cache = 1, 2, None
        s.son_satirlar = set()
        s.konu = lambda *_: "Gemini · Test"
        s.icinde = lambda *_: True
        s.u = SimpleNamespace(TreeScope_Descendants=4, UIA_EditControlTypeId=1,
                              UIA_DocumentControlTypeId=2, UIA_ListItemControlTypeId=3,
                              UIA_TabItemControlTypeId=4, UIA_ButtonControlTypeId=5,
                              UIA_HeaderControlTypeId=6, UIA_TextControlTypeId=7,
                              UIA_DataItemControlTypeId=8, UIA_HyperlinkControlTypeId=9)
        def oge(tur, text, y, meta=""):
            return SimpleNamespace(CachedControlType=tur, CachedName=text,
                CachedClassName=meta, CachedAutomationId="", CachedAriaRole="",
                CachedBoundingRectangle=SimpleNamespace(left=220, right=880, top=y, bottom=y+30),
                CachedIsPassword=False, CurrentIsPassword=False, CachedIsEnabled=True,
                CachedIsKeyboardFocusable=tur == 1, GetRuntimeId=lambda: (1, s.tur))

        gorunum = []
        def ekran():
            ogeler = gorunum + [s.alan, s.gonder_dugmesi]
            return SimpleNamespace(Length=len(ogeler), GetElement=ogeler.__getitem__)
        s.api.ElementFromHandle = lambda _: SimpleNamespace(FindAllBuildCache=lambda *_: ekran())
        s.api.CreateTrueCondition = lambda: None
        s.api.ElementFromPoint = lambda _: None
        k = QObject()
        k.mesaj, k.durum, k.gecerli = Mock(), Mock(), lambda: True
        m = Masaustu(k)
        m.timer = Mock()
        m.sorgula = Mock()
        m.tur = 0
        m.ad = "Gemini"
        m.asama = "izle"
        m.uyari = m.islenen = m.aday = ""
        with patch.object(g.win32api, "GetCursorPos", return_value=(0, 0)):
            for i in range(10):
                s.alan = oge(1, "Gemini için bir istem girin", 760)
                s.gonder_dugmesi = oge(5, "Mesaj gönder", 760)
                s.gonder_dugmesi.CurrentName = "Mesaj gönder"
                s.gonder_dugmesi.CurrentIsEnabled = True
                s.api.GetFocusedElement = lambda: belge
                belge = oge(2, "Google Gemini", 60, "RootWebArea")
                s.icerik = lambda e: s.kutu or "Gemini'a sorun"
                s.icinde = lambda e, root: root is not s.alan
                if i:
                    gorunum.append(oge(7, f"Şunu dediniz: Soru {i-1}", i*60))
                    gorunum.append(oge(7, f"Soru {i-1}", i*60, "user-query"))
                    gorunum.append(oge(5, "Yanıtı durdur", 760))
                    with self.assertRaises(g.Uretiyor):
                        s.tara()
                    gorunum.pop()
                    with self.assertRaises(g.Bekle):
                        s.tara()
                gorunum.append(oge(7, "Gemini şunu dedi:", i*60+30))
                gorunum.append(oge(7, f"Yanıt {i}", i*60+30))
                v = s.tara()
                if not i:
                    m.kimlik = v["id"]
                m.isle(v)
                m.sabit = 0
                m.isle(s.tara())
                self.assertEqual(m.asama, "yanit")
                self.assertEqual(k.mesaj.call_count, i+1)
                self.assertTrue(k.mesaj.call_args.args[0]["text"].endswith(f"Yanıt {i}"))
                m.ilet(f"Soru {i}")
                s.anahtar = m.islenen
                g.enter_bas.side_effect = (lambda: True) if i == 1 else s.enter
                m.isle(s.iste(m.yanit))
                self.assertEqual(m.asama, "izle")
                self.assertEqual(s.gidenler, [f"Soru {j}" for j in range(i+1)])
        g.enter_bas.assert_not_called()
