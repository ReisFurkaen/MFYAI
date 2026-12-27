import unittest
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from baglam_butcesi import BaglamButcesi, BaglamSigmiyor, tahmin, tasma_siniri


def arac():
    def ornek(yol: str) -> str:
        """Dosyadan bilgi al."""
        return yol
    return StructuredTool.from_function(ornek)


class ButceTestleri(unittest.TestCase):
    def test_semalar_ve_unicode_butceye_dahil(self):
        mesaj=[SystemMessage(content='Türkçe 日本語 🙂'),HumanMessage(content='Hedef')]
        self.assertGreater(tahmin(mesaj,[arac()]),tahmin(mesaj,[]))
        self.assertGreater(tahmin([HumanMessage(content='🙂'*100)],[]),tahmin([HumanMessage(content='a'*100)],[]))

    def test_uzun_gecmis_cikarilir_hedef_degismez(self):
        mesaj=[SystemMessage(content='Kurallar'),HumanMessage(content='eski '*10000),AIMessage(content='eski cevap'),HumanMessage(content='Şimdi bunu yap')]
        b=BaglamButcesi()
        sonuc=b.hazirla(mesaj,[arac()],3,{})
        self.assertLessEqual(tahmin(sonuc,[arac()]),b.limit)
        self.assertEqual(sonuc[-1].content,'Şimdi bunu yap')
        self.assertEqual(len(mesaj),4)

    def test_uzun_arac_yaniti_ozetlenir_ciftler_bolunmez(self):
        c=AIMessage(content='',tool_calls=[dict(name='oku',args={},id='a')])
        mesaj=[SystemMessage(content='Kurallar'),HumanMessage(content='Özgün hedef'),c,ToolMessage(content='veri '*50000,tool_call_id='a')]
        durum={'plan':['Hedefi uygula'],'kabul':['Dosya mevcut'],'sorunlar':{'g1':{'id':'g1','arac':'oku','durum':'hata'}},
               'gozlemler':[{'id':'g1','arac':'oku','durum':'hata','mesaj':'x'*20000,'dogrulama':''}]}
        b=BaglamButcesi()
        sonuc=b.hazirla(mesaj,[arac()],1,durum)
        self.assertLessEqual(tahmin(sonuc,[arac()]),b.limit)
        self.assertEqual(sonuc[1].content,'Özgün hedef')
        self.assertFalse(any(isinstance(m,ToolMessage) for m in sonuc))
        self.assertIn('g1',sonuc[2].content)
        self.assertIn('Hedefi uygula',sonuc[2].content)
        self.assertIn('kısaltıldı',sonuc[2].content)
        self.assertEqual(len(durum['gozlemler'][0]['mesaj']),20000)

    def test_sigamayan_hedef_kirpilmadan_yerelde_reddedilir(self):
        with self.assertRaises(BaglamSigmiyor):
            BaglamButcesi().hazirla([SystemMessage(content='Kural'),HumanMessage(content='Hedef '*10000)],[],1,{})

    def test_servis_hatasindaki_etkin_boyut_okunur(self):
        e=RuntimeError('request (8371 tokens) exceeds the available context size (8192 tokens) "n_ctx":8192')
        self.assertEqual(tasma_siniri(e),8192)
        self.assertIsNone(tasma_siniri(RuntimeError('connection refused')))
        self.assertEqual(tasma_siniri(RuntimeError('context_length_exceeded')),0)

    def test_daraltma_ayni_istegi_tekrar_gondermez(self):
        b=BaglamButcesi()
        b.daralt(8192,3000)
        self.assertLess(b.limit,3000)

    def test_dev_sema_da_butceden_kacmaz(self):
        t=arac()
        t.description='Açıklama '*10000
        with self.assertRaises(BaglamSigmiyor):
            BaglamButcesi().hazirla([SystemMessage(content='Kural'),HumanMessage(content='Hedef')],[t],1,{})
