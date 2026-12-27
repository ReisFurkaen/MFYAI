import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import depolama
import izinler
import gorev_kaydi

class StabiliteTests(unittest.TestCase):
    def test_bozuk_sohbet_uzerine_yazilmaz(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'sessions.json';p.write_text('{broken',encoding='utf-8')
            store=depolama.OturumDeposu(str(p))
            self.assertTrue(store.yukleme_hatasi)
            with self.assertRaises(OSError):store.yeni_oturum('deneme')
            self.assertEqual(p.read_text(),'{broken')
    def test_yazma_hatasi_bellekte_geri_alinir(self):
        with tempfile.TemporaryDirectory() as d:
            store=depolama.OturumDeposu(str(Path(d)/'sessions.json'));sid=store.yeni_oturum('ilk')
            with patch.object(depolama,'_yaz',return_value=False):
                with self.assertRaises(OSError):store.mesaj_ekle(sid,'Sen','kayip',False)
            self.assertEqual(store.mesajlar(sid),[])
    def test_yedek_onceki_surumu_tutar(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'sessions.json';store=depolama.OturumDeposu(str(p));sid=store.yeni_oturum('ilk')
            store.mesaj_ekle(sid,'Sen','mesaj',False)
            self.assertEqual(depolama.OturumDeposu(str(p)+'.bak1').mesajlar(sid),[])
    def test_baglanti_hedefi_kapsam_disina_cikamaz(self):
        import os
        root=os.path.abspath('allowed');outside=os.path.abspath('outside')
        real=os.path.realpath
        with patch('izinler.os.path.realpath',side_effect=lambda p:outside if str(p).endswith('link') else real(p)):
            self.assertFalse(izinler.altinda_mi(os.path.join(root,'link'),root))
    def test_kontrol_noktasi_saklanir_eylem_cagrilmaz(self):
        with tempfile.TemporaryDirectory() as d,patch.object(gorev_kaydi,'ROOT',Path(d)):
            state={'hedef':'dosya incele','bekleyen_eylem':{'arac':'ornek'},'plan':['incele']}
            gorev_kaydi.kaydet('a'*32,state)
            self.assertEqual(gorev_kaydi.yukle(Path(d)/('a'*32+'.json')),state)
    def test_veri_gocu_eski_dosyayi_silmez(self):
        import os
        import veri_yollari
        with tempfile.TemporaryDirectory() as d:
            old=Path(d)/'old';old.mkdir();new=Path(d)/'new'
            (old/'a.json').write_text('{"x":1}',encoding='utf-8')
            with patch.object(veri_yollari,'LEGACY',old),patch.dict(os.environ,{'MFY_VERI_DIZINI':str(new)}):
                path=veri_yollari.veri_yolu('a.json')
                self.assertEqual(Path(path).read_text(),'{"x":1}')
                self.assertTrue((old/'a.json').exists())
                Path(path).write_text('{"x":2}')
                self.assertEqual(Path(veri_yollari.veri_yolu('a.json')).read_text(),'{"x":2}')

    def test_izole_worktree_kaynagi_degistirmez(self):
        import subprocess
        from gelistirme_alani import ayir
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'source';source.mkdir()
            def git(*args):
                return subprocess.run(['git',*args],cwd=source,capture_output=True,check=True)
            git('init')
            (source/'app.txt').write_text('before')
            git('add','app.txt')
            git('-c','user.name=MFY Test','-c','user.email=test@example.invalid','commit','-m','test baseline')
            target=Path(ayir(source,Path(d)/'workspaces'))
            (target/'app.txt').write_text('after')
            self.assertEqual((source/'app.txt').read_text(),'before')
            self.assertEqual(git('status','--porcelain').stdout,b'')
            (source/'app.txt').write_text('pending')
            with self.assertRaises(ValueError):ayir(source,Path(d)/'workspaces')

    def test_panel_metin_etiketiyle_tamamlanmaz(self):
        from PySide6.QtWidgets import QApplication
        from otonom_panel import OtonomPanel
        from unittest.mock import Mock
        app=QApplication.instance() or QApplication([])
        ai=Mock();ai.mesgul=False;ai.otonom_sahibi=None;ai.hazir=True
        panel=OtonomPanel(ai,'gelistirme')
        panel.calisiyor=True;panel.sira=1;panel.sinir=4
        from PySide6.QtWidgets import QTreeWidgetItem
        panel.dugum=QTreeWidgetItem(['test','test'])
        panel._bitti('Alıntı: [HEDEF TAMAM]',True)
        self.assertTrue(panel.calisiyor)
        panel.son_rapor={'sonuc':'tamam'}
        panel._bitti('Kanıtlarla tamamlandı',True)
        self.assertFalse(panel.calisiyor)
        panel.deleteLater();app.processEvents()

    def test_servis_yapilandirilmis_sonucu_panelden_once_iletir(self):
        from ai_servisi import AIServisi
        from gorev import Gorev
        from types import SimpleNamespace
        events=[];task=Gorev()
        task.on_sonuc=lambda text,ok:events.append(('sonuc',ok))
        task.on_rapor=lambda report:events.append(('rapor',report['sonuc']))
        task.checkpoint=lambda *_:None
        def answer(*args,**kwargs):
            task.ajan_sonuc='tamam';task.ajan_durumu={'hedef':'test','sonuc':'tamam'}
            return 'Doğrulandı'
        service=AIServisi();service._istek=task;service.backend=SimpleNamespace(yapay_zekaya_sor=answer)
        service._sor_is('test',[],None,lambda _:None,lambda error:self.fail(error),False,task)
        self.assertEqual(events,[('rapor','tamam'),('sonuc',True)])
        self.assertFalse(service.mesgul)
