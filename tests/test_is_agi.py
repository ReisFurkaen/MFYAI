import json
import tempfile
import unittest
from pathlib import Path
from is_agi import sirala, yukle
from uretim_panelleri import ZamanlamaDeposu, gorsel_uret
from unittest.mock import patch, MagicMock
from types import SimpleNamespace


class IsAgiTestleri(unittest.TestCase):
    def test_bagimlilik_sirasi(self):
        g = [{'id':'b','hedef':'İkinci','bagli':['a']}, {'id':'a','hedef':'İlk','bagli':[]}]
        self.assertEqual(sirala(g), ['a','b'])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'akis.json'
            p.write_text(json.dumps({'gorevler':g}),encoding='utf-8')
            self.assertEqual(yukle(p),g)

    def test_bozuk_grafik_reddedilir(self):
        for g in ([], [None], [{'id':'a','hedef':'İş','bagli':['a']}],
                  [{'id':'a','hedef':'İş','bagli':['yok']}],
                  [{'id':1,'hedef':'İş','bagli':[]}],
                  [{'id':'a','hedef':'İş','bagli':'a'}]):
            with self.subTest(g=g), self.assertRaises(ValueError): sirala(g)

    def test_yarim_kalan_gorev_tekrar_baslamaz(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'plan.json'
            depo=ZamanlamaDeposu(p)
            depo.kayitlar=[{'id':'1','hedef':'İş','zaman':'2026-11-04T12:00:00','tekrar':'Bir kez','durum':'Çalışıyor'}]
            depo.kaydet()
            self.assertEqual(ZamanlamaDeposu(p).kayitlar[0]['durum'],'Kesintiye uğradı')
            p.write_text('[{}]',encoding='utf-8')
            with self.assertRaises(ValueError): ZamanlamaDeposu(p)

    def test_gorsel_api_sozlesmesi(self):
        client=MagicMock()
        client.__enter__.return_value=client
        client.images.generate.return_value=SimpleNamespace(data=[SimpleNamespace(b64_json='UE5H')])
        with patch.dict('os.environ',{'OPENAI_API_KEY':'test-only'}), patch('openai.OpenAI',return_value=client):
            self.assertEqual(gorsel_uret('deneme','model','1024x1024','medium'),b'PNG')
        self.assertEqual(client.images.generate.call_args.kwargs['output_format'],'png')
