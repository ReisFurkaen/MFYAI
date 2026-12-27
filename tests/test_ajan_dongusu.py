"""Gerçek native çağrı mesajları ve geçici dosyalarla ajan davranış testleri."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from langchain_core.messages import AIMessage, ToolMessage, SystemMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import StructuredTool
from ajan_dongusu import AjanDongusu, baslangic_talimatlarini_birlestir
from arac_sonucu import basari, AracSonucu
import gorev


def cagir(ad, **args):
    return AIMessage(content='', tool_calls=[dict(name=ad,args=args,id='call_'+ad)])


def plan():
    return cagir('plan_guncelle',adimlar=['İncele','Düzelt','Doğrula'],kabul_olcutleri=['Dosya doğru içerikle var'])


def deger():
    return cagir('degerlendir',gozlem='Araç sonucu incelendi',sorun='',sonraki_adim='Kanıtla bitir')


def bitir(ids=None, sonuc='tamam'):
    return cagir('gorevi_bitir',sonuc=sonuc,ozet='Sonuç hazır',kanitlar=ids or [],eksikler='')


class Model:
    def __init__(self, cevaplar):
        self.cevaplar=iter(cevaplar)
        self.baglanan=[]
        self.mesajlar=[]

    def bind_tools(self, tools):
        self.baglanan.append([t.name for t in tools])
        return self

    def invoke(self, messages, config=None):
        self.mesajlar.append(list(messages))
        return next(self.cevaplar, AIMessage(content=''))


class DonguTestleri(unittest.TestCase):
    def test_tek_baslangic_system_mesaji_ile_native_yanit(self):
        class TekSistemModel(Model):
            def invoke(self, messages, config=None):
                if not isinstance(messages[0],SystemMessage) or any(isinstance(m,SystemMessage) for m in messages[1:]):
                    raise ValueError('System message must be at the beginning')
                return super().invoke(messages,config)
        m=TekSistemModel([bitir(sonuc='yanit')])
        p=ChatPromptTemplate.from_messages([('system','Kişilik talimatı'),('human','{input}')])
        result=AjanDongusu(m,[],p).invoke({'input':'selam naber'})
        self.assertEqual(result['ajan_durumu']['sonuc'],'yanit')
        self.assertEqual(len(m.mesajlar),1)
        self.assertIn('Kişilik talimatı',m.mesajlar[0][0].content)
        self.assertIn('ARAÇ KATALOĞU',m.mesajlar[0][0].content)
        self.assertEqual(m.mesajlar[0][1].content,'selam naber')

    def test_birlestirme_gecmis_rollerini_korur(self):
        gecmis=[HumanMessage(content='Önceki soru'),AIMessage(content='Önceki cevap'),HumanMessage(content='Yeni soru')]
        sonuc=baslangic_talimatlarini_birlestir([
            SystemMessage(content='İlk'),SystemMessage(content=[{'type':'text','text':'İkinci'}]),*gecmis],'Ek')
        self.assertEqual(sonuc[0].content,'İlk\n\nİkinci\n\nEk')
        self.assertEqual(sonuc[1:],gecmis)
        with self.assertRaises(ValueError):
            baslangic_talimatlarini_birlestir([*gecmis,SystemMessage(content='Yanlış konum')],'Ek')

    def calistir(self, cevaplar, tools=(), **kw):
        model=Model(cevaplar)
        istek=gorev.Gorev()
        p=ChatPromptTemplate.from_messages([('system','Deneme'),('human','{input}')])
        with gorev.kapsam(istek):
            result=AjanDongusu(model,list(tools),p,**kw).invoke({'input':'Hedefi gerçekleştir'})
        return result,istek,model

    def test_hata_arastirma_duzeltme_kanitla_tamamlama(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'rapor.txt'
            def oku() -> str:
                """Raporu oku."""
                return AracSonucu('bilgi',p.read_text()).json()
            def duzelt() -> str:
                """Eksik raporu oluştur ve yeniden okuyarak doğrula."""
                p.write_text('tamam',encoding='utf-8')
                return basari('Rapor oluşturuldu',p.read_text())
            tools=[StructuredTool.from_function(oku),StructuredTool.from_function(duzelt)]
            result,istek,m=self.calistir([plan(),cagir('oku'),
                cagir('degerlendir',gozlem='Dosya bulunamadı',sorun='Dosya eksik',sonraki_adim='Oluştur ve oku'),
                cagir('duzelt'),cagir('oku'),
                cagir('sorunu_coz',hata_id='g1',kanitlar=['g2','g3'],aciklama='Oluşturulan dosya okunabildi'),
                deger(),bitir(['g2','g3'])],tools)
            self.assertEqual(p.read_text(),'tamam')
            self.assertEqual(istek.ajan_sonuc,'tamam')
            self.assertEqual(istek.ajan_durumu['sorunlar'],{})
            self.assertEqual(istek.sonuclar[0][1].durum,'hata')
            self.assertIn('g1',json.dumps(istek.ajan_durumu))
            self.assertTrue(any(isinstance(x,ToolMessage) and 'FileNotFoundError' in x.content for x in m.mesajlar[2]))

    def test_sahte_kanit_ve_duzeltmeden_basari_reddedilir(self):
        def bozuk() -> str:
            """Hatalı işlem."""
            raise ValueError('Kaynak yok')
        result,istek,_=self.calistir([plan(),cagir('bozuk'),
            cagir('sorunu_coz',hata_id='g1',kanitlar=['uydurma'],aciklama='Düzeldi'),
            deger(),bitir(['g1'])],[StructuredTool.from_function(bozuk)])
        self.assertEqual(istek.ajan_sonuc,'engelli')
        self.assertIn('g1',istek.ajan_durumu['sorunlar'])
        self.assertIn('Başarısız',result['output'])

    def test_anahtar_kelime_olmadan_katalogdan_arac_secimi(self):
        def islev() -> str:
            """İstenen değeri hesaplar."""
            return AracSonucu('bilgi','42').json()
        tools=[StructuredTool.from_function(islev,name=f'yetenek_{i}') for i in range(30)]
        _,istek,m=self.calistir([cagir('araclari_sec',adlar=['yetenek_29']),plan(),cagir('yetenek_29'),deger(),bitir(['g1'])],tools)
        self.assertNotIn('yetenek_29',m.baglanan[0])
        self.assertIn('yetenek_29',m.baglanan[1])
        self.assertEqual(istek.ajan_sonuc,'tamam')

    def test_metne_yazilan_arac_calistirilmaz(self):
        calls=[]
        def eylem() -> str:
            """İşlem yap."""
            calls.append(True)
            return basari('tamam','kanıt')
        _,istek,_=self.calistir([AIMessage(content='<tool_call>{"name":"eylem","arguments":{}}</tool_call>')]*3,
                              [StructuredTool.from_function(eylem)])
        self.assertEqual(calls,[])
        self.assertEqual(istek.ajan_sonuc,'engelli')

    def test_ret_sonrasi_ikinci_arac_calistirilmaz(self):
        calls=[]
        def reddet() -> str:
            """Reddedilen işlem."""
            return AracSonucu('reddedildi','Kullanıcı reddetti').json()
        def diger() -> str:
            """Diğer işlem."""
            calls.append(True)
            return basari('tamam','kanıt')
        batch=AIMessage(content='',tool_calls=[dict(name='reddet',args={},id='a'),dict(name='diger',args={},id='b')])
        with self.assertRaises(gorev.GorevIptal):
            self.calistir([plan(),batch],[StructuredTool.from_function(reddet),StructuredTool.from_function(diger)])
        self.assertEqual(calls,[])

    def test_plan_ve_son_degerlendirme_zorunlu(self):
        def oku() -> str:
            """Veri getir."""
            return AracSonucu('bilgi','42').json()
        _,istek,m=self.calistir([cagir('oku'),plan(),cagir('oku'),bitir(['g1']),deger(),bitir(['g1'])],[StructuredTool.from_function(oku)])
        self.assertEqual(len(istek.sonuclar),1)
        self.assertEqual(istek.ajan_sonuc,'tamam')
        self.assertTrue(any('degerlendir' in x.content for x in m.mesajlar[4] if isinstance(x,ToolMessage)))

    def test_sohbet_icin_yan_etkisiz_sonlandirma(self):
        _,istek,_=self.calistir([bitir(sonuc='yanit')])
        self.assertEqual(istek.ajan_sonuc,'yanit')
        self.assertEqual(istek.sonuclar,[])

    def test_adim_butcesi_tamam_sayilmaz(self):
        _,istek,_=self.calistir([plan()],maks_adim=1)
        self.assertEqual(istek.ajan_sonuc,'engelli')

    def test_degisen_gozlem_tekrar_sayilip_durdurulmaz(self):
        sayac=[]
        def oku() -> str:
            """Değişen veriyi oku."""
            sayac.append(1)
            return AracSonucu('bilgi',str(len(sayac))).json()
        _,istek,_=self.calistir([plan()]+[cagir('oku')]*5+[deger(),bitir(['g5'])],
                              [StructuredTool.from_function(oku)])
        self.assertEqual(istek.ajan_sonuc,'tamam')
        self.assertEqual(len(sayac),5)

    def test_ayni_sonucta_takilan_dongu_durur(self):
        def oku() -> str:
            """Sabit veriyi oku."""
            return AracSonucu('bilgi','aynı').json()
        _,istek,_=self.calistir([plan()]+[cagir('oku')]*10,[StructuredTool.from_function(oku)])
        self.assertEqual(istek.ajan_sonuc,'engelli')
        self.assertEqual(len(istek.ajan_durumu['gozlemler']),4)

    def test_servis_duzeltilmis_hatayi_devama_engel_saymaz(self):
        from ai_servisi import AIServisi
        servis=AIServisi()
        istek=gorev.Gorev()
        sonuc=Mock()
        istek.on_sonuc=sonuc
        def cevap(*a,**kw):
            istek.sonuclar=[('arac',AracSonucu('hata','ilk deneme')),('arac',AracSonucu('basarili','düzeldi','yeniden okundu'))]
            istek.ajan_sonuc='tamam'
            return 'Düzeltildi'
        servis.backend=Mock(yapay_zekaya_sor=cevap)
        with patch('olcumler.kaydet'):
            servis._sor_is('hedef',[],Mock(),Mock(),Mock(),False,istek)
        sonuc.assert_called_once_with('Düzeltildi',True)

    def test_arac_arguman_hatasi_duzeltilir(self):
        def hesapla(sayi: int) -> str:
            """Sayıyı hesapla."""
            return AracSonucu('bilgi',str(sayi*2)).json()
        _,istek,_=self.calistir([plan(),cagir('hesapla',sayi='yanlış'),cagir('hesapla',sayi=4),
            cagir('sorunu_coz',hata_id='g1',kanitlar=['g2'],aciklama='Argüman tamsayıya düzeltildi'),
            deger(),bitir(['g2'])],[StructuredTool.from_function(hesapla)])
        self.assertEqual(istek.ajan_sonuc,'tamam')
        self.assertIn('ValidationError',istek.ajan_durumu['gozlemler'][0]['mesaj'])

    def test_sonucu_gormeden_ayni_pakette_degerlendirme_yapilamaz(self):
        def oku() -> str:
            """Veri oku."""
            return AracSonucu('bilgi','gerçek veri').json()
        paket=AIMessage(content='',tool_calls=cagir('oku').tool_calls+deger().tool_calls+bitir(['g1']).tool_calls)
        _,istek,m=self.calistir([plan(),paket,deger(),bitir(['g1'])],[StructuredTool.from_function(oku)])
        self.assertEqual(istek.ajan_sonuc,'tamam')
        self.assertEqual(len(istek.ajan_durumu['degerlendirmeler']),1)
        self.assertTrue(any('henüz görmedin' in x.content for x in m.mesajlar[2] if isinstance(x,ToolMessage)))

    def test_saglayici_baglam_hatasi_kucultulmus_istekle_toparlanir(self):
        from langchain_core.prompts import MessagesPlaceholder
        from baglam_butcesi import tahmin
        class DarModel(Model):
            def invoke(self,messages,config=None):
                self.mesajlar.append(list(messages))
                if len(self.mesajlar)==1:
                    raise RuntimeError('request (8371 tokens) exceeds the available context size (8192 tokens)')
                return bitir(sonuc='yanit')
        m=DarModel([])
        p=ChatPromptTemplate.from_messages([('system','Kural'),MessagesPlaceholder('chat_history'),('human','{input}')])
        r=AjanDongusu(m,[],p).invoke(dict(input='selam naber',chat_history=[HumanMessage(content='eski '*600),AIMessage(content='Yanıt')]))
        self.assertEqual(r['ajan_durumu']['sonuc'],'yanit')
        self.assertEqual(len(m.mesajlar),2)
        self.assertLess(tahmin(m.mesajlar[1],[]),tahmin(m.mesajlar[0],[]))
        self.assertEqual(m.mesajlar[1][-1].content,'selam naber')

    def test_buyuk_envanter_selamlasma_istegini_sisirmez(self):
        def islev() -> str:
            """Test aracı."""
            return 'bilgi'
        tools=[StructuredTool.from_function(islev,name=f'arac_{i}',description='Uzun açıklama '*1000) for i in range(180)]
        r,_,m=self.calistir([bitir(sonuc='yanit')],tools)
        self.assertEqual(r['ajan_durumu']['sonuc'],'yanit')
        self.assertLess(r['ajan_durumu']['baglam']['tahmini_token'],6656)
        self.assertNotIn('Uzun açıklama',m.mesajlar[0][0].content)
        self.assertNotIn('arac_179',m.baglanan[0])

    def test_katalog_model_isteyince_sayfalanir(self):
        def islev() -> str:
            """Örnek yetenek."""
            return 'bilgi'
        tools=[StructuredTool.from_function(islev,name=f'arac_{i}') for i in range(20)]
        _,_,m=self.calistir([cagir('arac_katalogu',sayfa=2),bitir(sonuc='yanit')],tools)
        y=next(x for x in m.mesajlar[1] if isinstance(x,ToolMessage))
        self.assertEqual(len(json.loads(y.content)['araclar']),8)
        self.assertEqual(json.loads(y.content)['araclar'][0]['ad'],'arac_8')

    def test_selamlasma_arac_cagrisina_zorlanmaz(self):
        r,istek,m=self.calistir([AIMessage(content='Selam! İyiyim, sen nasılsın?')])
        self.assertEqual(istek.ajan_sonuc,'yanit')
        self.assertEqual(len(m.mesajlar),1)
        self.assertEqual(r['output'],'Selam! İyiyim, sen nasılsın?')

    def test_planli_is_duz_metinle_tamamlanmis_sayilmaz(self):
        _,istek,_=self.calistir([plan()]+[AIMessage(content='Tamam yaptım')]*3)
        self.assertEqual(istek.ajan_sonuc,'engelli')

    def test_token_sinirinda_kesilen_metin_basari_sayilmaz(self):
        _,istek,_=self.calistir([AIMessage(content='Yarım cevap',response_metadata={'finish_reason':'length'})]*3)
        self.assertEqual(istek.ajan_sonuc,'engelli')

    def test_buyuk_arac_sonucuyla_dongu_butcede_devam_eder(self):
        from baglam_butcesi import tahmin
        def oku() -> str:
            """Büyük veri oku."""
            return AracSonucu('bilgi','Uzun veri '*10000).json()
        class OlcenModel(Model):
            def bind_tools(self,tools):
                self.aktif=tools
                return super().bind_tools(tools)
            def invoke(self,messages,config=None):
                if tahmin(messages,self.aktif)>6656: raise AssertionError('Bütçe aşıldı')
                return super().invoke(messages,config)
        m=OlcenModel([plan(),cagir('oku'),deger(),bitir(['g1'])])
        p=ChatPromptTemplate.from_messages([('system','Kural'),('human','{input}')])
        r=AjanDongusu(m,[StructuredTool.from_function(oku)],p).invoke({'input':'Veriyi incele'})
        self.assertEqual(r['ajan_durumu']['sonuc'],'tamam')
        self.assertTrue(any('kısaltılmış veri' in str(x.content) for x in m.mesajlar[2]))

    def test_sigamayan_kullanici_hedefi_apiye_gonderilmez(self):
        m=Model([])
        p=ChatPromptTemplate.from_messages([('system','Kural'),('human','{input}')])
        r=AjanDongusu(m,[],p).invoke({'input':'Çok uzun hedef '*10000})
        self.assertEqual(m.mesajlar,[])
        self.assertEqual(r['ajan_durumu']['sonuc'],'engelli')
        self.assertIn('bağlamına sığmıyor',r['output'])

    def test_dev_arac_semasi_etkinlestirilmez(self):
        def buyuk() -> str:
            """Büyük araç."""
            return 'bilgi'
        t=StructuredTool.from_function(buyuk,description='Açıklama '*10000)
        _,_,m=self.calistir([cagir('araclari_sec',adlar=['buyuk']),bitir(sonuc='yanit')],[t])
        self.assertNotIn('buyuk',m.baglanan[0])
        self.assertNotIn('buyuk',m.baglanan[1])
        self.assertTrue(any('Daha az araç' in x.content for x in m.mesajlar[1] if isinstance(x,ToolMessage)))
