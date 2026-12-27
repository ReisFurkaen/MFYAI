"""Yerel zamanlama kuyruğu ve gerçek API ile görsel üretim stüdyosu."""
from veri_yollari import veri_yolu
import base64
import json
import os
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QTimer, QDateTime
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QTextEdit, QLineEdit, QComboBox, QHBoxLayout, QDateTimeEdit,
                              QTreeWidget, QTreeWidgetItem, QLabel, QFileDialog, QSizePolicy, QFormLayout)
from kontrol_merkezi import Sayfa, kart, dugme, etiket
import config


class ZamanlamaDeposu:
    def __init__(self, yol):
        self.yol = Path(yol)
        try:
            self.kayitlar = json.loads(self.yol.read_text(encoding='utf-8'))
            if not isinstance(self.kayitlar,list): raise ValueError('Geçersiz görev dosyası')
        except FileNotFoundError:
            self.kayitlar = []
        # Uygulama kapanırken yürüyen işler asla kendiliğinden tekrar edilmez.
        for k in self.kayitlar:
            if not isinstance(k,dict) or not all(isinstance(k.get(a),str) for a in ('id','hedef','zaman','tekrar','durum')):
                raise ValueError('Geçersiz görev kaydı')
            if datetime.fromisoformat(k['zaman']).tzinfo is not None or k['tekrar'] not in ('Bir kez','Her gün','Her hafta'):
                raise ValueError('Geçersiz görev zamanı veya tekrarı')
            if k.get('durum') == 'Çalışıyor': k['durum'] = 'Kesintiye uğradı'
        if len({k['id'] for k in self.kayitlar}) != len(self.kayitlar):
            raise ValueError('Görev kimlikleri benzersiz olmalı')

    def kaydet(self):
        gecici = self.yol.with_suffix('.tmp')
        gecici.write_text(json.dumps(self.kayitlar,ensure_ascii=False,indent=2),encoding='utf-8')
        gecici.replace(self.yol)


class ZamanlamaPanel(Sayfa):
    sonuc = Signal(str, bool)
    hata = Signal(str)
    def __init__(self, ai, yol=None):
        super().__init__('Zamanlanan görevler', 'Saatini belirle, tekrarını seç, çalıştırma sonuçlarını izle.')
        self.ai = ai
        self.calisiyor = False
        self.duruyor = False
        self.aktif = None
        self.acilis = datetime.now()
        self.depo = None
        k,d = kart('Görev planla', 'Uygulama açıkken çalışır. Kapalıyken kaçırılan işler otomatik yürütülmez. Onay gerektiren işlemler yanıtını bekler.')
        self.hedef = QLineEdit(); self.hedef.setPlaceholderText('Yapılacak iş')
        d.addWidget(self.hedef)
        satir = QHBoxLayout()
        self.tarih = QDateTimeEdit(QDateTime.currentDateTime().addSecs(300)); self.tarih.setCalendarPopup(True)
        self.tarih.setDisplayFormat('dd.MM.yyyy HH:mm')
        satir.addWidget(self.tarih)
        self.tekrar = QComboBox(); self.tekrar.addItems(['Bir kez', 'Her gün', 'Her hafta'])
        satir.addWidget(self.tekrar)
        self.ekle_dugme = dugme('Planla',self.ekle,True); satir.addWidget(self.ekle_dugme)
        d.addLayout(satir); self.d.addWidget(k)
        self.liste = QTreeWidget(); self.liste.setHeaderLabels(['Görev','Zaman','Tekrar','Durum']); self.liste.setMinimumHeight(240)
        self.liste.itemClicked.connect(self._goster); self.d.addWidget(self.liste)
        satir = QHBoxLayout()
        satir.addWidget(dugme('Seçiliyi duraklat / sürdür',self.degistir))
        satir.addWidget(dugme('Çalışan görevi durdur',self.durdur))
        satir.addWidget(dugme('Seçili kaydı kaldır',self.sil))
        self.d.addWidget(dugme('Kaçırılan görevi yeniden planla',self.yeniden_planla))
        self.d.addLayout(satir)
        self.durum = etiket('Hazır'); self.d.addWidget(self.durum)
        self.cikti = QTextEdit(); self.cikti.setReadOnly(True); self.d.addWidget(self.cikti)
        try:
            self.depo = ZamanlamaDeposu(yol or veri_yolu('zamanlanan_gorevler.json'))
            self.yenile()
        except (OSError,ValueError,TypeError) as e:
            self.durum.setText('Görev dosyası açılamadı: '+str(e)); self.ekle_dugme.setEnabled(False)
        self.sonuc.connect(lambda veri,hata,kimlik:self._sonuc(veri,hata) if kimlik==self._istek_id else None); self.hata.connect(lambda m:self._sonuc(m,False))
        self.timer = QTimer(self); self.timer.timeout.connect(self.kontrol); self.timer.start(1000)

    def yenile(self):
        self.liste.clear()
        for k in self.depo.kayitlar:
            i = QTreeWidgetItem([k['hedef'], k['zaman'].replace('T',' '),k['tekrar'],k['durum']]); i.setData(0,Qt.ItemDataRole.UserRole,k['id']); self.liste.addTopLevelItem(i)

    def secili(self):
        i = self.liste.currentItem()
        return next((k for k in self.depo.kayitlar if k['id']==i.data(0,Qt.ItemDataRole.UserRole)),None) if i and self.depo else None

    def _goster(self,*_):
        k = self.secili()
        if k: self.cikti.setPlainText(k.get('sonuc','Henüz sonuç yok.'))

    def _kaydet(self):
        try: self.depo.kaydet(); self.yenile(); return True
        except OSError as e:
            self.timer.stop(); self.durum.setText('Kayıt hatası; zamanlama durduruldu: '+str(e)); return False

    def ekle(self):
        if not self.hedef.text().strip() or not self.depo: return
        zaman = self.tarih.dateTime().toPython()
        if zaman <= datetime.now(): self.durum.setText('Gelecekte bir zaman seç.'); return
        self.depo.kayitlar.append({'id':uuid.uuid4().hex,'hedef':self.hedef.text().strip(),'zaman':zaman.isoformat(),'tekrar':self.tekrar.currentText(),'durum':'Bekliyor','sonuc':''})
        if self._kaydet(): self.hedef.clear()

    def degistir(self):
        k = self.secili()
        if k and k is not self.aktif:
            k['durum'] = 'Duraklatıldı' if k['durum']=='Bekliyor' else 'Bekliyor'
            if datetime.fromisoformat(k['zaman']) < datetime.now():
                k['zaman'] = (datetime.now()+timedelta(minutes=1)).isoformat()
            self._kaydet()

    def sil(self):
        k = self.secili()
        if k and k is not self.aktif: self.depo.kayitlar.remove(k); self._kaydet()

    def yeniden_planla(self):
        k=self.secili()
        if not k or k is self.aktif:return
        if k['durum'] not in ('Kaçırıldı','Kesintiye uğradı','Kontrol gerekli'):
            self.durum.setText('Yalnızca kaçırılan veya kesintiye uğrayan kayıt yeniden planlanabilir.');return
        k['zaman']=(datetime.now()+timedelta(minutes=1)).isoformat()
        k['durum']='Bekliyor'
        if self._kaydet():self.durum.setText('Görev bir dakika sonrasına alındı. Önceki kısmi işlemleri kontrol edin.')

    def kontrol(self):
        if not self.depo or self.calisiyor: return
        simdi = datetime.now()
        for k in self.depo.kayitlar:
            if k['durum']!='Bekliyor': continue
            zaman = datetime.fromisoformat(k['zaman'])
            if zaman < self.acilis:
                k['durum']='Kaçırıldı'; self._kaydet(); continue
            if zaman > simdi: continue
            if not self.ai.hazir or self.ai.mesgul or getattr(self.ai,'otonom_sahibi',None): return
            k['durum']='Çalışıyor'
            if not self._kaydet(): return
            self.aktif=k; self.calisiyor=True; self.duruyor=False; self.ai.otonom_sahibi=self
            self.durum.setText('Zamanlanan görev çalışıyor')
            self.ai.sor(k['hedef'],[],on_token=lambda _:None,on_cevap=lambda _:None,on_hata=self.hata.emit,
                        oturum_id='zamanlama_'+uuid.uuid4().hex,on_sonuc=self.sonuc.emit)
            return

    def _sonuc(self,metin,basarili):
        if not self.aktif:return
        k=self.aktif; k['sonuc']=metin[-20000:]
        k['durum']='Yanıt alındı' if basarili and not self.duruyor else 'Kontrol gerekli'
        if basarili and not self.duruyor and k['tekrar']!='Bir kez':
            gun=1 if k['tekrar']=='Her gün' else 7
            yeni=datetime.fromisoformat(k['zaman'])+timedelta(days=gun)
            while yeni<=datetime.now(): yeni+=timedelta(days=gun)
            k['zaman']=yeni.isoformat(); k['durum']='Bekliyor'
        self.cikti.setPlainText(metin); self.calisiyor=False; self.aktif=None
        if getattr(self.ai,'otonom_sahibi',None) is self:self.ai.otonom_sahibi=None
        if self._kaydet(): self.durum.setText('Sonuç kaydedildi.')

    def durdur(self):
        if self.calisiyor:self.duruyor=True; self.ai.iptal_et()


def gorsel_uret(istem,model,boyut,kalite):
    from openai import OpenAI
    anahtar=os.getenv('OPENAI_API_KEY')
    if not anahtar:raise ValueError('Görsel üretimi için .env dosyasında OPENAI_API_KEY tanımlanmalı.')
    with OpenAI(api_key=anahtar,timeout=180,max_retries=0) as istemci:
        yanit=istemci.images.generate(model=model,prompt=istem,size=boyut,quality=kalite,n=1,output_format='png')
    veri=yanit.data[0].b64_json
    if not veri or len(veri)>40*1024*1024:raise ValueError('Görsel yanıtı boş veya çok büyük.')
    return base64.b64decode(veri,validate=True)


class GorselPanel(Sayfa):
    sonuc=Signal(object,str,int)
    def __init__(self):
        super().__init__('Görsel Stüdyo','Fikirden görsele: istemini yaz, üret, önizle ve kaydet.')
        self.veri=None
        self._istek_id=0
        self.istem=QTextEdit(); self.istem.setPlaceholderText('Sahneyi, kompozisyonu, ışığı ve görsel tarzı anlat…'); self.istem.setMaximumHeight(140); self.d.addWidget(self.istem)
        satir=QFormLayout()
        self.model=QComboBox(); self.model.setEditable(True); self.model.addItems(['gpt-image-1.5']); self.model.setToolTip('Hesabınızda erişilebilir görsel model kimliğini girebilirsiniz.')
        self.boyut=QComboBox(); self.boyut.addItems(['1024x1024','1536x1024','1024x1536'])
        self.kalite=QComboBox()
        for ad,kod in [('Standart','medium'),('Yüksek','high'),('Taslak','low')]:self.kalite.addItem(ad,kod)
        for ad,w in [('Model',self.model),('Boyut',self.boyut),('Kalite',self.kalite)]:satir.addRow(etiket(ad),w)
        self.d.addLayout(satir)
        self.d.addWidget(etiket('OpenAI API kullanılır; istemin sağlayıcıya gönderilir. API kullanımı hesabında ücret oluşturabilir.'))
        satir=QHBoxLayout(); self.uret=dugme('Görsel oluştur',self.baslat,True); satir.addWidget(self.uret); satir.addWidget(dugme('PNG olarak kaydet',self.kaydet)); self.iptal_dugme=dugme('Beklemeyi iptal et',self.iptal); self.iptal_dugme.setEnabled(False);satir.addWidget(self.iptal_dugme);self.d.addLayout(satir)
        self.durum=etiket('Üretime hazır');self.d.addWidget(self.durum)
        self.onizleme=QLabel('Görselin burada görünecek.');self.onizleme.setAlignment(Qt.AlignmentFlag.AlignCenter);self.onizleme.setMinimumHeight(350);self.d.addWidget(self.onizleme)
        self.onizleme.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.sonuc.connect(lambda veri,hata,kimlik:self._sonuc(veri,hata) if kimlik==self._istek_id else None)

    def baslat(self):
        istem=self.istem.toPlainText().strip()
        if not istem:return
        model,boyut,kalite=self.model.currentText(),self.boyut.currentText(),self.kalite.currentData()
        self._istek_id+=1;kimlik=self._istek_id
        self.uret.setEnabled(False);self.iptal_dugme.setEnabled(True); self.durum.setText('Görsel üretiliyor…')
        def isci():
            try:self.sonuc.emit(gorsel_uret(istem,model,boyut,kalite),'',kimlik)
            except Exception as e:self.sonuc.emit(None,str(e)[:300],kimlik)
        threading.Thread(target=isci,daemon=True).start()

    def iptal(self):
        self._istek_id+=1
        self.uret.setEnabled(True);self.iptal_dugme.setEnabled(False)
        self.durum.setText('Bekleme iptal edildi. Sağlayıcıdaki üretim ve ücretlendirme devam edebilir; geç sonuç kullanılmayacak.')

    def _sonuc(self,veri,hata):
        self.iptal_dugme.setEnabled(False)
        self.uret.setEnabled(True)
        if hata:self.durum.setText('Üretim başarısız: '+hata);return
        p=QPixmap()
        if not p.loadFromData(veri):self.durum.setText('Görsel çözümlenemedi.');return
        self.veri=veri;self.onizleme.setPixmap(p.scaled(max(200,self.onizleme.width()),500,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation));self.durum.setText('Görsel hazır. PNG olarak kaydedebilirsin.')

    def kaydet(self):
        if not self.veri:return
        yol,_=QFileDialog.getSaveFileName(self,'Görseli kaydet','mfyai-gorsel.png','PNG (*.png)')
        if yol:
            try:Path(yol).write_bytes(self.veri);self.durum.setText('Görsel kaydedildi.')
            except OSError as e:self.durum.setText(str(e))
