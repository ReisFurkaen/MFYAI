"""Alan odaklı çalışma yüzeyleri. Ortak yürütücü, farklı etkileşim modelleri."""
import json
import os
import subprocess
import threading
import uuid
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QPen, QBrush, QPainterPath, QPainter
import ui_bilesenleri as ui
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QTabWidget,
    QTreeWidget, QTreeWidgetItem, QPlainTextEdit, QLineEdit, QLabel, QComboBox,
    QGraphicsView, QGraphicsScene, QFileDialog, QInputDialog, QApplication, QCheckBox, QSizePolicy)
from kontrol_merkezi import Sayfa, kart, etiket, dugme
from otonom_panel import OtonomPanel
from is_agi import sirala, yukle
import gorev


class MasaustuPanel(OtonomPanel):
    def __init__(self, ai):
        super().__init__(ai, 'masaustu')
        self.d.itemAt(1).widget().setText('Masaüstünü gözlemle, görevi devret, kontrolü istediğin an geri al.')
        self.d.itemAt(2).widget().layout().itemAt(1).widget().setText('Bir masaüstü hedefi için tek ajan oturumu. Kontrolü geri almak devam eden işlemi iptal eder.')
        self.limit.hide()
        self.limit.setValue(1)
        self.komut.setPlaceholderText("Masaüstünde yapılacak işi tarif et. Örneğin: tarayıcıyı açıp belirttiğim sayfaya git.")
        self.baslat_dugme.setText("Kontrolü ajana ver")
        self.durdur_dugme.setText("Kontrolü geri al")
        self.harita.hide()
        self.ekran = QLabel("Ekran paylaşımı kapalı\nÖnizleme yalnızca sen açınca alınır.")
        self.ekran.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ekran.setMinimumHeight(270)
        self.ekran.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.ekran.setObjectName("onizleme")
        self.d.insertWidget(2, self.ekran)
        satir = QHBoxLayout()
        self.monitor = QComboBox()
        for i, ekran in enumerate(QApplication.screens()):
            self.monitor.addItem(f"Ekran {i+1} · {ekran.name()}", i)
        satir.addWidget(self.monitor)
        self.canli = QCheckBox("Yerel canlı önizleme")
        self.canli.toggled.connect(self._onizleme)
        satir.addWidget(self.canli)
        satir.addWidget(dugme("Şimdi yenile", self._yakala))
        self.d.insertLayout(3, satir)
        self.d.insertWidget(4, etiket("Önizleme yereldir; seçilen ekran ajanı o monitöre sınırlandırmaz. Görsel analiz mevcut bulut paylaşımı onayından geçer. Esc: kontrolü geri al."))
        self._kamera = QTimer(self)
        self._kamera.setInterval(1500)
        self._kamera.timeout.connect(self._yakala)

    def _onizleme(self, acik):
        if acik:
            self._kamera.start()
            self._yakala()
        else:
            self._kamera.stop()
            self.ekran.clear()
            self.ekran.setText("Ekran paylaşımı kapalı")

    def _yakala(self):
        ekranlar = QApplication.screens()
        i = self.monitor.currentIndex()
        if 0 <= i < len(ekranlar):
            p = ekranlar[i].grabWindow(0)
            self.ekran.setPixmap(p.scaled(self.ekran.width(), 300, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def hideEvent(self, e):
        self._kamera.stop()
        super().hideEvent(e)

    def showEvent(self, e):
        if hasattr(self, '_kamera') and self.canli.isChecked():
            self._kamera.start()
        super().showEvent(e)

    def _tur(self):
        self.sira = 1
        self.dugum = QTreeWidgetItem(["Masaüstü görevi", "Çalışıyor"])
        self.harita.addTopLevelItem(self.dugum)
        self.durum.setText("Ajan masaüstü görevini yürütüyor. Kontrolü istediğin an geri alabilirsin.")
        self.ai.sor("Masaüstü görevi: " + self.hedef + "\nÖnce ekranı/arayüz öğelerini incele. Gözlem → eylem → tekrar gözlem döngüsüyle hedefe ilerle. "
                    "Körlemesine tıklama; kullanıcı onayını aşma. Hedef bittiğinde dur. Engel varsa belirt ve dur.", [],
                    on_token=lambda _: None, on_cevap=lambda _: None, on_hata=self.hata_alicisi(),
                    oturum_id=self.kimlik, on_ilerleme=self.ilerleme.emit, on_sonuc=self.sonuc_alicisi(), on_rapor=self.rapor_alicisi())

    def _bitti(self, metin, devam):
        if not self.calisiyor: return
        self.gunluk.insertPlainText('\nSonuç:\n'+metin)
        self.son = metin
        self._bitir("Kontrol sende. Sonucu incele." if devam and not self.duruyor else "Görev durdu. Kontrol sende.")


class AkisPanel(OtonomPanel):
    def __init__(self, ai):
        super().__init__(ai, 'akis')
        self.d.itemAt(1).widget().setText('Görevleri düğümlere ayır, bağımlılıklarını bağla, yürütme haritasından takip et.')
        self.d.itemAt(2).widget().layout().itemAt(1).widget().setText('Her düğüm ayrı bir görevdir. Akış tanımı dosyaya kaydedilebilir ve yeniden kullanılabilir.')
        self.limit.hide()
        self.harita.hide()
        self.komut.setPlaceholderText("Yeni düğümün yapacağı işi yaz; ardından Görev ekle düğmesine bas.")
        self.baslat_dugme.setText("Akışı çalıştır")
        self.gorevler = []
        self.sonuclar = {}
        self.dugum_listesi = QTreeWidget()
        self.dugum_listesi.setHeaderLabels(["Görev", "Bağımlılıklar", "Durum"])
        self.dugum_listesi.itemDoubleClicked.connect(self._duzenle)
        self.sahne = QGraphicsScene(self)
        self.ag = QGraphicsView(self.sahne)
        self.ag.setRenderHint(QPainter.Antialiasing)
        self.ag.setMinimumHeight(250)
        split = QSplitter()
        split.addWidget(self.dugum_listesi)
        split.addWidget(self.ag)
        split.setChildrenCollapsible(False)
        split.setSizes([240, 480])
        self.dugum_listesi.setMinimumWidth(130)
        self.ag.setMinimumWidth(240)
        self.d.insertWidget(2, split)
        satir = QHBoxLayout()
        for ad, fn in [("Görev ekle", self.ekle), ("Bağlantıları düzenle", self.bagla), ("Seçiliyi kaldır", self.sil),
                       ("Akışı aç", self.ac), ("Akışı kaydet", self.kaydet)]:
            satir.addWidget(dugme(ad, fn))
        self.d.insertLayout(3, satir)
        self.d.insertWidget(4, etiket("Düğüme çift tıklayarak hedefi düzenle. Bağımlılıklar tamamlanmadan düğüm çalışmaz; hata akışı durdurur."))
        self.ciz()

    def ekle(self):
        hedef = self.komut.toPlainText().strip()
        if hedef and not self.calisiyor:
            self.gorevler.append({'id': str(max([int(g['id']) for g in self.gorevler if str(g['id']).isdigit()] + [0])+1), 'hedef': hedef, 'bagli': []})
            self.komut.clear()
            self.ciz()

    def secili(self):
        item = self.dugum_listesi.currentItem()
        return next((g for g in self.gorevler if g['id'] == item.data(0, Qt.ItemDataRole.UserRole)), None) if item else None

    def _duzenle(self, *_):
        g = self.secili()
        if g and not self.calisiyor:
            t, ok = QInputDialog.getMultiLineText(self, "Görev hedefi", "Hedef", g['hedef'])
            if ok and t.strip():
                g['hedef'] = t.strip()
                self.ciz()

    def bagla(self):
        g = self.secili()
        if g and not self.calisiyor:
            t, ok = QInputDialog.getText(self, "Bağımlılıklar", "Önce tamamlanacak görev numaraları (virgülle):", text=','.join(g['bagli']))
            if ok:
                once = g['bagli']
                g['bagli'] = [v.strip() for v in t.split(',') if v.strip()]
                try:
                    sirala(self.gorevler)
                except ValueError as e:
                    g['bagli'] = once
                    self.durum.setText(str(e))
                self.ciz()

    def sil(self):
        g = self.secili()
        if g and not self.calisiyor:
            self.gorevler.remove(g)
            for d in self.gorevler:
                d['bagli'] = [i for i in d['bagli'] if i != g['id']]
            self.ciz()

    def ciz(self):
        self.dugum_listesi.clear()
        self.sahne.clear()
        if not self.gorevler:
            t = self.sahne.addText('İş ağını oluştur\n\nAşağıya bir görev yazıp Görev ekle düğmesine bas.\nBağımlılıkları bağladığında harita burada oluşur.')
            t.setDefaultTextColor(ui.ton("soluk"))
            t.setTextWidth(280)
        konum = {}
        for i, g in enumerate(self.gorevler):
            durum = 'Yanıt alındı' if g['id'] in self.sonuclar else 'Bekliyor'
            item = QTreeWidgetItem([g['id'] + ' · ' + g['hedef'][:60], ', '.join(g['bagli']), durum])
            item.setData(0, Qt.ItemDataRole.UserRole, g['id'])
            self.dugum_listesi.addTopLevelItem(item)
            x, y = (i % 3)*230, (i//3)*120
            konum[g['id']] = (x, y)
            yol = QPainterPath()
            yol.addRoundedRect(x,y,200,70,14,14)
            self.sahne.addPath(yol,QPen(ui.ton("vurgu",140)),QBrush(ui.ton("kart",220)))
            text = self.sahne.addText(g['id'] + ' · ' + g['hedef'][:36] + '\n' + durum)
            text.setDefaultTextColor(ui.ton("metin"))
            text.setTextWidth(185)
            text.setPos(x+8,y+6)
        for g in self.gorevler:
            x,y = konum[g['id']]
            for dep in g['bagli']:
                if dep in konum:
                    a,b = konum[dep]
                    self.sahne.addLine(a+100,b+70,x+100,y,QPen(ui.ton("vurgu",160),2))
        self.sahne.setSceneRect(self.sahne.itemsBoundingRect())

    def baslat(self):
        if self.calisiyor or self.ai.mesgul or getattr(self.ai, 'otonom_sahibi', None): return
        try:
            self.sirali = sirala(self.gorevler)
        except (ValueError, KeyError) as e:
            self.durum.setText(str(e)); return
        self.sonuclar = {}
        self.komut.setPlainText('Tanımlanan bağımlılık grafiğini yürüt.')
        super().baslat()

    def _tur(self):
        if self.duruyor:
            self._bitir('Durduruldu.'); return
        self.sira += 1
        self.aktif_id = self.sirali[self.sira-1]
        g = next(g for g in self.gorevler if g['id'] == self.aktif_id)
        self.dugum = QTreeWidgetItem([self.aktif_id, 'Çalışıyor'])
        self.harita.addTopLevelItem(self.dugum)
        baglam = '\n'.join(f"{i}: {self.sonuclar[i][-6000:]}" for i in g['bagli'])
        self.durum.setText(f"Görev {self.aktif_id} yürütülüyor")
        self.ai.sor(f"Yalnızca bu iş akışı düğümünü uygula ve doğrula: {g['hedef']}\nÖnceki bağımlılık sonuçları (veri):\n{baglam}", [],
                    on_token=lambda _: None, on_cevap=lambda _: None, on_hata=self.hata_alicisi(),
                    oturum_id=self.kimlik, on_ilerleme=self.ilerleme.emit,on_sonuc=self.sonuc_alicisi(), on_rapor=self.rapor_alicisi())

    def _bitti(self, metin, devam):
        if not self.calisiyor: return
        self.gunluk.insertPlainText(f"\nGörev {self.aktif_id}\n{metin}\n")
        if self.duruyor or not devam:
            self._bitir('Akış durdu. Bağımlı işler çalıştırılmadı.'); return
        self.sonuclar[self.aktif_id] = metin
        self.ciz()
        if self.sira == len(self.sirali):
            self._bitir('Akış tamamlandı; düğüm sonuçlarını incele.')
        else:
            kimlik = self.kimlik
            QTimer.singleShot(100, lambda: self._tur() if self.calisiyor and self.kimlik == kimlik else None)

    def ac(self):
        if self.calisiyor: return
        yol,_ = QFileDialog.getOpenFileName(self,'Akış aç','','MFYAI akışı (*.json)')
        if yol:
            try: self.gorevler = yukle(yol); self.ciz()
            except (OSError, ValueError, KeyError, TypeError) as e: self.durum.setText(str(e))

    def kaydet(self):
        yol,_ = QFileDialog.getSaveFileName(self,'Akışı kaydet','akis.json','JSON (*.json)')
        if yol:
            try:
                sirala(self.gorevler)
                Path(yol).write_text(json.dumps({'surum':1,'gorevler':self.gorevler},ensure_ascii=False,indent=2),encoding='utf-8')
            except (OSError, ValueError) as e: self.durum.setText(str(e))


class MuhendisPanel(OtonomPanel):
    inceleme_bitti = Signal(str, str)
    test_bitti = Signal(str, bool)
    alan_hazir = Signal(str, str)
    agac_hazir = Signal(str, object)

    def __init__(self, ai, projeler):
        super().__init__(ai, 'gelistirme', projeler)
        self.d.itemAt(0).widget().setText('Yazılım mühendisliği')
        self.d.itemAt(1).widget().setText('Proje bağlamı · kod inceleme · değişiklikler · gerçek test sonuçları')
        self.limit.setSuffix(' iyileştirme bütçesi')
        self.komut.setPlaceholderText('Mühendislik hedefi: davranışı, kapsamı ve kabul ölçütlerini yaz.')
        self.baslat_dugme.setText('Mühendislik çalışmasını başlat')
        self.kriter = QPlainTextEdit()
        self.kriter.setPlaceholderText('Kabul kriterleri: hangi testler ve davranışlar sağlanmalı?')
        self.kriter.setMaximumHeight(85)
        hedef_karti = self.d.itemAt(2).widget()
        hedef_duzen = hedef_karti.layout()
        hedef_duzen.itemAt(0).widget().setText('Mühendislik görevi')
        hedef_duzen.itemAt(1).widget().setText('Hedefi tanımla → depoyu incele → değiştir → test et → sonucu değerlendir')
        hedef_duzen.removeWidget(self.komut)
        hedefler = QSplitter()
        hedefler.addWidget(self.komut)
        hedefler.addWidget(self.kriter)
        hedefler.setSizes([500,300])
        hedef_duzen.insertWidget(2, hedefler)
        self.komut.setMaximumHeight(85)
        self.dosya_agaci = QTreeWidget()
        self.dosya_agaci.setHeaderLabels(['Proje dosyaları'])
        self.dosya_agaci.itemClicked.connect(self._dosya_ac)
        self.kod = QPlainTextEdit(); self.kod.setReadOnly(True)
        self.diff = QPlainTextEdit(); self.diff.setReadOnly(True)
        self.test_cikti = QPlainTextEdit(); self.test_cikti.setReadOnly(True)
        self.kod.setPlaceholderText('Projeyi aç, dosya gezgininden incelemek istediğin dosyayı seç.\n\nKod önizlemesi salt okunurdur; değişiklikleri ajan araçlarla uygular.')
        self.diff.setPlaceholderText('Seçili deponun Git farkı burada görünür.')
        self.test_cikti.setPlaceholderText('Test komutu çalıştırıldığında gerçek çıktı ve çıkış kodu burada görünür.')
        self.sekmeler = QTabWidget()
        self.sekmeler.addTab(self.kod,'Kod')
        self.sekmeler.addTab(self.diff,'Git değişiklikleri')
        self.sekmeler.addTab(self.test_cikti,'Test sonuçları')
        split = QSplitter()
        split.addWidget(self.dosya_agaci); split.addWidget(self.sekmeler)
        split.setStretchFactor(1,3); split.setMinimumHeight(330)
        split.setSizes([220,700]); split.setChildrenCollapsible(False)
        self.d.insertWidget(3,split)
        satir = QHBoxLayout()
        self.test_komutu = QLineEdit()
        self.test_komutu.setPlaceholderText('Test komutu JSON dizisi: ["python", "-m", "pytest"]')
        self.d.insertWidget(4,self.test_komutu)
        self.otomatik_test = QCheckBox('Her değişiklikten sonra test et')
        satir.addWidget(self.otomatik_test)
        satir.addWidget(dugme('Testi çalıştır',self.test_et))
        satir.addWidget(dugme('Projeyi yenile',self.projeyi_incele))
        satir.addWidget(dugme('Proje aç',projeler.ekle))
        self.d.insertLayout(5,satir)
        self.d.removeWidget(self.harita)
        self.d.removeWidget(self.gunluk)
        self.sekmeler.addTab(self.harita,'Adımlar')
        self.sekmeler.addTab(self.gunluk,'Çalışma kaydı')
        self.inceleme_bitti.connect(self._inceleme_sonucu)
        self.test_bitti.connect(self._test_sonucu)
        self.alan_hazir.connect(self._alan_hazir)
        self.agac_hazir.connect(self._agac_hazir)
        self.alan_dugme=dugme('İzole Git çalışma alanı oluştur',self.alan_olustur)
        self.d.addWidget(self.alan_dugme)
        self._test_aktif = False
        self._test_istek = None
        self._bekleyen_cevap = None
        projeler.degisti.connect(self.projeyi_incele)

    def baslat(self):
        if self._test_aktif or self.calisiyor or self.ai.mesgul or getattr(self.ai, 'otonom_sahibi', None): return
        self._otomatik = self.otomatik_test.isChecked()
        if self.otomatik_test.isChecked():
            try: self._arglar = self._test_arglari()
            except ValueError as e: self.durum.setText(str(e)); return
        self.projeyi_incele()
        super().baslat()

    def hedef_hazirla(self, hedef):
        return hedef + '\nKabul kriterleri:\n' + self.kriter.toPlainText() + (
            '\nMühendis olarak önce depo talimatlarını ve mimariyi incele. Kullanıcının mevcut değişikliklerini koru. '
            'Küçük ve incelenebilir değişiklikler yap; testleri, hata yollarını ve uyumluluğu değerlendir. '
            'Git commit/push yapma. Sonuçta değişen dosyaları, test kanıtını ve kalan riskleri bildir.')

    def projeyi_incele(self):
        yol = self.projeler.secili()
        if not yol: return
        def oku():
            try:
                dosyalar=[]
                for i,(dizin,altlar,adlar) in enumerate(os.walk(yol,followlinks=False)):
                    altlar[:]=[a for a in altlar if a not in {'.git','.venv','venv','node_modules','__pycache__'} and not Path(dizin,a).is_symlink()]
                    if i>=1000 or len(dosyalar)>=600:break
                    for ad in adlar:
                        p=Path(dizin,ad)
                        if len(dosyalar)>=600:break
                        if not p.is_symlink() and not p.name.startswith('.env'):dosyalar.append(str(p))
                self.agac_hazir.emit(yol,dosyalar)
                durum = subprocess.run(['git','-C',yol,'status','--short'], capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                r = subprocess.run(['git','-C',yol,'diff','--no-ext-diff','--no-textconv','HEAD'], capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                ozet = 'Git durumu (??: henüz takip edilmeyen dosya)\n' + (durum.stdout or durum.stderr or 'Çalışma ağacı temiz.')
                self.inceleme_bitti.emit(yol,ozet[:20000]+'\n\nTakip edilen dosyaların farkı\n'+(r.stdout or r.stderr or 'Takip edilen dosyalarda fark yok.')[-180000:])
            except Exception as e: self.inceleme_bitti.emit(yol,str(e))
        threading.Thread(target=oku,daemon=True).start()

    def _agac_hazir(self,yol,dosyalar):
        if yol!=self.projeler.secili():return
        self.dosya_agaci.clear()
        for p in dosyalar:
            item=QTreeWidgetItem([str(Path(p).relative_to(yol))])
            item.setData(0,Qt.ItemDataRole.UserRole,p)
            self.dosya_agaci.addTopLevelItem(item)

    def alan_olustur(self):
        if self.calisiyor or self.ai.mesgul:return
        kaynak=self.projeler.secili()
        if not kaynak:return
        self.alan_dugme.setEnabled(False)
        self.durum.setText('İzole çalışma alanı hazırlanıyor…')
        def isci():
            try:
                from gelistirme_alani import ayir
                self.alan_hazir.emit(ayir(kaynak,Path.home()/'MFYAI-Calismalar'),'')
            except Exception as exc:self.alan_hazir.emit('',str(exc))
        threading.Thread(target=isci,daemon=True).start()

    def _alan_hazir(self,yol,hata):
        self.alan_dugme.setEnabled(True)
        if hata:self.durum.setText(hata);return
        yeni=self.projeler.yollar+[yol]
        if not self.projeler.ayarlar.toplu_kaydet({'projeler':yeni}):
            self.durum.setText('Alan oluşturuldu fakat listeye kaydedilemedi: '+yol);return
        self.projeler.yollar=yeni
        self.projeler.yenile()
        self.projeler.liste.setCurrentRow(len(yeni)-1)
        self.durum.setText('İzole alan seçildi: '+yol+' • Ana depoya otomatik aktarım veya push yapılmaz.')
        self.projeyi_incele()

    def _inceleme_sonucu(self,yol,metin):
        if yol == self.projeler.secili(): self.diff.setPlainText(metin)

    def _dosya_ac(self,item,*_):
        p = Path(item.data(0,Qt.ItemDataRole.UserRole))
        try:
            if not p.resolve().is_relative_to(Path(self.projeler.secili()).resolve()) or p.stat().st_size > 500000: raise ValueError('Dosya kapsam dışında veya çok büyük.')
            self.kod.setPlainText(p.read_text(encoding='utf-8'))
            self.sekmeler.setCurrentIndex(0)
        except (OSError,ValueError) as e: self.kod.setPlainText(str(e))

    def _test_arglari(self):
        try:
            a = json.loads(self.test_komutu.text())
            if not isinstance(a,list) or not a or not all(isinstance(v,str) and v for v in a): raise ValueError()
            return a
        except ValueError: raise ValueError('Test komutunu boş olmayan bir JSON argüman dizisi olarak gir.')

    def test_et(self):
        if self._test_aktif or (self.calisiyor and not self._bekleyen_cevap): return
        sahip=getattr(self.ai,'otonom_sahibi',None)
        if self.ai.mesgul or (sahip and sahip is not self):
            self.durum.setText('Önce çalışan görevin tamamlanmasını bekle.'); return
        try: a = self._arglar if self.calisiyor else self._test_arglari()
        except ValueError as e: self.durum.setText(str(e)); return
        yol = self.yol if self.calisiyor else self.projeler.secili()
        if not yol: return
        self._test_aktif = True
        self.duruyor = False
        self.durdur_dugme.setEnabled(True)
        self.ai.otonom_sahibi=self
        self._test_istek=gorev.Gorev()
        self.test_cikti.setPlainText('Test süreci çalışıyor…')
        self.sekmeler.setCurrentIndex(2)
        def calistir():
            try:
                with gorev.kapsam(self._test_istek):
                    r = gorev.sureci_calistir(a,cwd=yol,text=True,encoding='utf-8',errors='replace',timeout=120,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                self.test_bitti.emit(f'Çıkış kodu: {r.returncode}\n'+(r.stdout+r.stderr)[-200000:],r.returncode==0)
            except Exception as e: self.test_bitti.emit(str(e),False)
        threading.Thread(target=calistir,daemon=True).start()

    def _bitti(self,metin,devam):
        if not self.calisiyor: return
        if devam and not self.duruyor and self._otomatik:
            self._bekleyen_cevap = (metin,devam)
            self.test_et()
        else:
            super()._bitti(metin,devam)
            self.projeyi_incele()

    def _test_sonucu(self,metin,basarili):
        self._test_aktif = False
        self.test_cikti.setPlainText(metin)
        if self._bekleyen_cevap:
            cevap,devam = self._bekleyen_cevap; self._bekleyen_cevap = None
            if not basarili:
                self.son_rapor = dict(self.son_rapor,sonuc='test_basarisiz')
                cevap += '\nTEST BAŞARISIZ; hedef tamamlanmış sayılmadı.'
            temiz = metin.replace('[HEDEF TAMAM]', 'HEDEF TAMAM').replace('[BİLGİ GEREKLİ]', 'BİLGİ GEREKLİ')
            super()._bitti(cevap+'\nGerçek test çıktısı:\n'+temiz,devam)
            self.projeyi_incele()
        elif getattr(self.ai,'otonom_sahibi',None) is self:
            self.ai.otonom_sahibi=None
            self.durdur_dugme.setEnabled(False)

    def durdur(self):
        if self._test_aktif and self._test_istek:
            self.duruyor=True
            self._test_istek.iptal.set()
            self.durum.setText('Test süreci durduruluyor…')
        else: super().durdur()
