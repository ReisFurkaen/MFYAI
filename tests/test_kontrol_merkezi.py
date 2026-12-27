import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from kontrol_merkezi import olcumleri_oku


class MerkezTestleri(unittest.TestCase):
    def test_bozuk_olcum_ve_sonsuz_deger_cizilmez(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "olcum.jsonl"
            p.write_text('bozuk\n'+json.dumps({"tur": "gorev", "sure_ms": float('nan')})+'\n'+
                         json.dumps({"tur": "gorev", "sure_ms": 1200}), encoding="utf-8")
            self.assertEqual(len(olcumleri_oku(p)), 1)
            self.assertEqual(olcumleri_oku(p)[0]["sure_ms"], 1200)

    def test_hatirlatici_paneli_tam_kimlik_siler(self):
        from araclar import kisisel
        with tempfile.TemporaryDirectory() as d, patch.object(kisisel, "DOSYA", str(Path(d)/"hatirlat.json")), patch.object(kisisel, "_zamanlayicilar", {}):
            kisisel._yaz([{"id":"abc", "mesaj":"Birinci", "zaman":"2030-01-01T10:00:00"},
                          {"id":"xyz", "mesaj":"abc hakkında düşün", "zaman":"2030-01-01T11:00:00"}])
            kisisel.hatirlatici_sil_id("abc")
            self.assertEqual([k["id"] for k in kisisel.hatirlatici_kayitlari()], ["xyz"])

    def test_disk_hatasinda_hatirlatici_zamanlayicisi_kurulmaz(self):
        from araclar import kisisel
        with patch.object(kisisel, "_oku", return_value=[]), patch.object(kisisel, "_yaz", side_effect=OSError("disk")), patch.object(kisisel, "_planla") as plan:
            with self.assertRaises(OSError):
                kisisel.hatirlatici_kur.func(mesaj="Test", dakika_sonra=10)
            plan.assert_not_called()
