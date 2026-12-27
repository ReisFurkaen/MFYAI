"""MFYAI çalışma alanı: gerçek durumlar, ölçümler ve yerel proje yönetimi."""
import json
import math
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QUrl
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath, QLinearGradient, QDesktopServices
from PySide6.QtWidgets import (QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout,
    QGridLayout, QScrollArea, QPushButton, QTextEdit, QListWidget, QListWidgetItem,
    QLineEdit, QSpinBox, QFileDialog, QComboBox, QSizePolicy, QProgressBar)
import olcumler
import psutil
import ui_bilesenleri as ui
import cam_tema


def etiket(metin, stil="ayarAciklama"):
    w = QLabel(metin)
    w.setObjectName(stil)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(True)
    return w


def dugme(metin, islev, birincil=False):
    w = ui.HareketliDugme(metin)
    w.setObjectName("ekleDugme" if birincil else "kenarDugme")
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    w.clicked.connect(islev)
    return w


def kart(baslik, aciklama=""):
    w = QFrame()
    w.setObjectName("panelKart")
    cam_tema.golge(w, QColor(1, 13, 35, 33))
    d = QVBoxLayout(w)
    d.setContentsMargins(22, 20, 22, 20)
    d.setSpacing(12)
    d.addWidget(etiket(baslik, "panelBaslik"))
    if aciklama:
        d.addWidget(etiket(aciklama))
    return w, d


class Sayfa(QScrollArea):
    def __init__(self, baslik, aciklama):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        govde = QWidget()
        govde.setObjectName("calismaGovde")
        self.d = QVBoxLayout(govde)
        self.d.setContentsMargins(30, 28, 30, 26)
        self.d.setSpacing(22)
        self.d.addWidget(etiket(baslik, "sayfaBasligi"))
        self.d.addWidget(etiket(aciklama))
        self.setWidget(govde)


def olcumleri_oku(yol):
    """Dönen dosyanın son bölümünü okur; bozuk/sonsuz değerleri çizmez."""
    try:
        with Path(yol).open("rb") as f:
            f.seek(0, 2)
            bas = max(0, f.tell()-131072)
            f.seek(bas)
            if bas:
                f.readline()
            satirlar = f.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []
    sonuc = []
    for satir in satirlar:
        try:
            v = json.loads(satir)
            deger = float(v["sure_ms"])
            if v["tur"] in {"gorev", "ilk_token"} and math.isfinite(deger) and deger >= 0:
                sonuc.append(v)
        except (ValueError, TypeError, KeyError):
            continue
    return sonuc


class SureGrafigi(QWidget):
    def __init__(self):
        super().__init__()
        self.veri = []
        self.setMinimumHeight(230)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName("Son görevlerin tamamlanma süreleri, saniye")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        sol, ust, sag, alt = 40, 20, w-14, h-30
        azami = max([float(v['sure_ms'])/1000 for v in self.veri] + [1.0]) * 1.15
        for i in range(5):
            y = ust + (alt-ust)*i/4
            p.setPen(QPen(QColor("#1c304d" if ui.KOYU else "#dce7f1"), 1))
            p.drawLine(sol, int(y), sag, int(y))
            p.setPen(QColor("#8094af" if ui.KOYU else "#536b86"))
            p.drawText(0, int(y)-8, 34, 18, Qt.AlignmentFlag.AlignRight, f"{azami*(1-i/4):.0f}")
        if not self.veri:
            p.setPen(QColor("#90a6c1" if ui.KOYU else "#526b87"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "İlk görev tamamlandığında\ngerçek süreler burada görünecek.")
            return
        noktalar = [(sol+(sag-sol)*i/max(1, len(self.veri)-1), alt-(alt-ust)*float(v['sure_ms'])/1000/azami) for i, v in enumerate(self.veri)]
        yol = QPainterPath()
        yol.moveTo(*noktalar[0])
        for nokta in noktalar[1:]:
            yol.lineTo(*nokta)
        alan = QPainterPath(yol)
        alan.lineTo(noktalar[-1][0], alt)
        alan.lineTo(noktalar[0][0], alt)
        alan.closeSubpath()
        renk = QLinearGradient(0, ust, 0, alt)
        renk.setColorAt(0, QColor(30, 178, 240, 85))
        renk.setColorAt(1, QColor(30, 178, 240, 0))
        p.fillPath(alan, renk)
        p.setPen(QPen(QColor("#36baff" if ui.KOYU else "#0879c5"), 2.2))
        p.drawPath(yol)
        for (x, y), v in zip(noktalar, self.veri):
            p.setBrush(QColor("#47c5ff" if v.get('basarili') else "#ef8294"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(int(x)-3, int(y)-3, 6, 6)
        p.setPen(QColor("#8094af"))
        p.drawText(sol, h-4, "Önceki görevler")
        p.drawText(sag-45, h-4, "Son görev")


class GenelBakis(Sayfa):
    def __init__(self):
        super().__init__("Kontrol sende.", "MFYAI çalışma alanı  /  Genel bakış")
        self.ozet = {}
        grid = QGridLayout()
        self._metrik_grid = grid
        self._metrik_kartlar = []
        grid.setSpacing(14)
        for i, (anahtar, baslik, alt) in enumerate([
            ("model", "ASİSTAN", "Model başlangıç durumu"), ("gorev", "KAYITLI GÖREV", "Son 60 ölçüm içinde"),
            ("sure", "İLK YANIT", "Son 60 ölçümün ortancası"), ("ses", "SESLİ ASİSTAN", "Mikrofon izninle açılır")]):
            k, d = kart(baslik)
            deger = etiket("—", "metrikDeger")
            d.addWidget(deger)
            d.addWidget(etiket(alt, "metrikAlt"))
            self.ozet[anahtar] = deger
            grid.addWidget(k, i//2, i%2)
            self._metrik_kartlar.append(k)
        self.d.addLayout(grid)
        ana = QHBoxLayout()
        ana.setSpacing(18)
        k, d = kart("Görev performansı", "Son 24 görev · saniye · kırmızı noktalar hata / iptal")
        self.grafik = SureGrafigi()
        d.addWidget(self.grafik)
        ana.addWidget(k, 3)
        k, d = kart("Sistem bileşenleri", "Uygulamadan alınan canlı durumlar")
        self.bilesenler = {}
        for ad in ("Model", "Araçlar", "Hafıza", "Konuşma tanıma", "Ses çıkışı"):
            satir = QHBoxLayout()
            satir.addWidget(etiket(ad, "ayarEtiket"), 1)
            v = etiket("Başlatılmadı")
            v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            satir.addWidget(v, 1)
            d.addLayout(satir)
            self.bilesenler[ad] = v
        d.addStretch()
        ana.addWidget(k, 2)
        self.d.addLayout(ana)
        k, d = kart("Etkin görev", "Başlatılan işlemi İş Akışı sekmesinden takip edebilirsin.")
        self.etkin = etiket("Şu anda çalışan bir görev yok.", "ayarEtiket")
        d.addWidget(self.etkin)
        self.d.addWidget(k)
        k, d = kart("Bilgisayar kaynakları", "Bilgisayarın toplam kullanımı · yalnızca MFYAI süreci değildir")
        kaynaklar = QHBoxLayout()
        self.kaynaklar = {}
        for ad in ("İşlemci", "Bellek"):
            kolon = QVBoxLayout()
            yazi = etiket(ad + " · ölçülüyor", "ayarEtiket")
            cubuk = QProgressBar()
            cubuk.setRange(0, 100)
            cubuk.setTextVisible(False)
            cubuk.setFixedHeight(5)
            kolon.addWidget(yazi)
            kolon.addWidget(cubuk)
            kaynaklar.addLayout(kolon, 1)
            self.kaynaklar[ad] = (yazi, cubuk)
        d.addLayout(kaynaklar)
        self.d.addWidget(k)
        psutil.cpu_percent(interval=None)
        self._kaynak_ornek = False
        self._olcum_imza = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        sutun = 4 if self.width() >= 980 else 2
        for i, k in enumerate(self._metrik_kartlar):
            self._metrik_grid.addWidget(k, i//sutun, i%sutun)

    def yenile(self, ai, ses, dusunuyor, gorev_baslik):
        if self._kaynak_ornek:
            try:
                degerler = {"İşlemci": psutil.cpu_percent(interval=None), "Bellek": psutil.virtual_memory().percent}
                for ad, deger in degerler.items():
                    yazi, cubuk = self.kaynaklar[ad]
                    yazi.setText(f"{ad} · %{deger:.0f}")
                    cubuk.setValue(round(deger))
            except (OSError, RuntimeError):
                for ad, (yazi, cubuk) in self.kaynaklar.items():
                    yazi.setText(ad + " · okunamadı")
        self._kaynak_ornek = True
        self.ozet["model"].setText("Hazır" if ai.hazir else "Bağlantı hatası" if ai.yukleme_hatasi else "Hazırlanıyor")
        self.ozet["ses"].setText("Açık" if ses and ses.sesli_asistan else "Kapalı")
        b = getattr(ai.backend, "BILESEN_DURUMLARI", {})
        for ad, kod in (("Model", "model"), ("Araçlar", "araclar"), ("Hafıza", "hafiza")):
            durum = str(b.get(kod, "bekliyor"))
            self.bilesenler[ad].setText({"hazir": "● Hazır", "bekliyor": "○ Bekliyor", "yukleniyor": "◌ Hazırlanıyor"}.get(durum, "! Kontrol gerekli"))
            self.bilesenler[ad].setStyleSheet(f"color: {ui.RENK['vurgu']};" if durum == "hazir" else "")
            self.bilesenler[ad].setToolTip(durum)
        self.bilesenler["Konuşma tanıma"].setText("● Hazır" if ses and ses.giris_hazir else "○ Başlatılmadı")
        self.bilesenler["Ses çıkışı"].setText("● Hazır" if ses and ses.cikis_hazir else "○ Başlatılmadı")
        self.etkin.setText(gorev_baslik if dusunuyor else "Şu anda çalışan bir görev yok.")
        try:
            st = olcumler.YOL.stat()
            imza = (st.st_mtime_ns, st.st_size)
        except OSError:
            imza = (0, 0)
        if imza != self._olcum_imza:
            self._olcum_imza = imza
            veri = olcumleri_oku(olcumler.YOL)
            gorevler = [v for v in veri if v['tur'] == 'gorev'][-60:]
            ilk = sorted(float(v['sure_ms'])/1000 for v in [v for v in veri if v['tur'] == 'ilk_token'][-60:])
            self.ozet["gorev"].setText(str(len(gorevler)))
            self.ozet["sure"].setText(f"{ilk[len(ilk)//2]:.1f} sn" if ilk else "Ölçüm yok")
            self.grafik.veri = gorevler[-24:]
            self.grafik.update()


class IsAkisi(Sayfa):
    baslat = Signal(str)
    durdur = Signal()

    def __init__(self):
        super().__init__("İş akışı", "Bir görev tanımla; ilerleyişini ve bekleyen onayları buradan izle.")
        k, d = kart("Yeni görev")
        self.girdi = QTextEdit()
        self.girdi.setPlaceholderText("Örneğin: İndirilenler klasörünü incele ve düzenleme planı öner.")
        self.girdi.setMaximumHeight(110)
        d.addWidget(self.girdi)
        satir = QHBoxLayout()
        self.baslat_dugme = dugme("Görevi başlat", lambda: self.baslat.emit(self.girdi.toPlainText().strip()), True)
        satir.addWidget(self.baslat_dugme)
        self.durdur_dugme = dugme("Görevi durdur", self.durdur.emit)
        satir.addWidget(self.durdur_dugme)
        satir.addStretch()
        d.addLayout(satir)
        self.d.addWidget(k)
        k, d = kart("Canlı işlem günlüğü", "Bu uygulama oturumundaki durum değişiklikleri · en fazla 100 kayıt")
        self.gunluk = QTextEdit()
        self.gunluk.setReadOnly(True)
        self.gunluk.document().setMaximumBlockCount(100)
        self.gunluk.setMinimumHeight(250)
        d.addWidget(self.gunluk)
        self.d.addWidget(k)
        self.d.addStretch()
        self._son = None

    def olay(self, metin):
        if metin == self._son:
            return
        self._son = metin
        self.gunluk.moveCursor(self.gunluk.textCursor().MoveOperation.End)
        self.gunluk.insertPlainText(datetime.now().strftime("%H:%M:%S") + "   " + metin + "\n")


class Projeler(Sayfa):
    degisti = Signal()
    gelistir = Signal()

    def __init__(self, ayarlar, bildir):
        super().__init__("Projeler", "Yerel çalışma klasörlerini tek yerde topla. Dosyalar bilgisayarında kalır.")
        self.ayarlar, self.bildir = ayarlar, bildir
        kayit = ayarlar.al("projeler") or []
        self.yollar = [p for p in kayit if isinstance(p, str)][:100] if isinstance(kayit, list) else []
        self.liste = QListWidget()
        self.liste.setObjectName("projeListesi")
        self.liste.setMinimumHeight(260)
        self.liste.currentRowChanged.connect(lambda _: self.degisti.emit())
        self.d.addWidget(self.liste)
        satir = QHBoxLayout()
        satir.addWidget(dugme("Klasör ekle", self.ekle, True))
        satir.addWidget(dugme("Klasörü aç", self.ac))
        satir.addWidget(dugme("Geliştirmeye geç", self.gelistir.emit))
        satir.addWidget(dugme("Listeden kaldır", self.kaldir))
        self.d.addLayout(satir)
        self.d.addWidget(etiket("Listeden kaldırmak proje dosyalarını silmez."))
        self.d.addStretch()
        self.yenile()

    def secili(self):
        oge = self.liste.currentItem()
        return oge.data(Qt.ItemDataRole.UserRole) if oge else ""

    def yenile(self):
        self.liste.clear()
        for yol in self.yollar:
            p = Path(yol)
            item = QListWidgetItem(f"{p.name or yol}\n{yol}")
            item.setData(Qt.ItemDataRole.UserRole, yol)
            self.liste.addItem(item)
        if self.liste.count():
            self.liste.setCurrentRow(0)

    def ekle(self):
        yol = QFileDialog.getExistingDirectory(self, "Proje klasörünü seç")
        if not yol:
            return
        yol = str(Path(yol).resolve())
        if yol not in self.yollar:
            yeni = self.yollar + [yol]
            if not self.ayarlar.toplu_kaydet({"projeler": yeni}):
                self.bildir("Proje listesi kaydedilemedi.")
                return
            self.yollar = yeni
            self.yenile()
            self.liste.setCurrentRow(len(self.yollar)-1)

    def ac(self):
        yol = self.secili()
        if not yol or not Path(yol).is_dir():
            self.bildir("Önce erişilebilir bir proje klasörü seç.")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(yol)):
            self.bildir("Klasör açılamadı.")

    def kaldir(self):
        yol = self.secili()
        if yol:
            yeni = [p for p in self.yollar if p != yol]
            if not self.ayarlar.toplu_kaydet({"projeler": yeni}):
                self.bildir("Proje listesi kaydedilemedi.")
                return
            self.yollar = yeni
            self.yenile()
            self.degisti.emit()


class Gelistirme(Sayfa):
    gonder = Signal(str)

    def __init__(self, projeler, bildir):
        super().__init__("Geliştirme", "Seçili proje için inceleme, hata araştırması ve geliştirme görevleri.")
        self.projeler, self.bildir = projeler, bildir
        k, d = kart("Çalışma bağlamı")
        self.proje = etiket("Projeler sekmesinden bir klasör seç.", "ayarEtiket")
        d.addWidget(self.proje)
        self.d.addWidget(k)
        k, d = kart("Asistanla geliştir", "Gönderdiğin görev sohbet üzerinden yürütülür; işlem onayları orada gösterilir.")
        self.komut = QTextEdit()
        self.komut.setMinimumHeight(150)
        self.komut.setPlaceholderText("Bu projede ne geliştirmek istiyorsun?")
        d.addWidget(self.komut)
        satir = QHBoxLayout()
        for ad, metin in [("Projeyi incele", "Projenin yapısını ve önemli bileşenlerini incele, bulguları özetle."),
                          ("Hataları araştır", "Projedeki olası hataları incele, dosya konumlarıyla raporla."),
                          ("Test planı hazırla", "Proje için uygulanabilir bir test planı hazırla.")]:
            satir.addWidget(dugme(ad, lambda _=False, m=metin: self.komut.setPlainText(m)))
        d.addLayout(satir)
        d.addWidget(dugme("Asistana gönder", self._gonder, True))
        self.d.addWidget(k)
        self.d.addStretch()
        projeler.degisti.connect(self.yenile)
        self.yenile()

    def yenile(self):
        self.proje.setText(self.projeler.secili() or "Projeler sekmesinden bir klasör seç.")

    def _gonder(self):
        yol, komut = self.projeler.secili(), self.komut.toPlainText().strip()
        if not yol or not Path(yol).is_dir():
            self.bildir("Projeler sekmesinden erişilebilir bir klasör seç.")
        elif komut:
            self.gonder.emit(f"Çalışma klasörü: {yol}\n\n{komut}")


class Hatirlaticilar(Sayfa):
    sonuc = Signal(object)

    def __init__(self, bildir):
        super().__init__("Hatırlatıcılar", "Planını hafiflet. Zamanı gelince MFYAI sana haber versin.")
        self.bildir = bildir
        self.mesgul = False
        k, d = kart("Yeni hatırlatıcı")
        self.metin = QLineEdit()
        self.metin.setPlaceholderText("Neyi hatırlatayım?")
        self.metin.setMaxLength(200)
        d.addWidget(self.metin)
        satir = QHBoxLayout()
        self.dakika = QSpinBox()
        self.dakika.setRange(1, 43200)
        self.dakika.setValue(20)
        self.dakika.setSuffix(" dakika sonra")
        satir.addWidget(self.dakika)
        self.kur = dugme("Hatırlatıcı ekle", self.ekle, True)
        satir.addWidget(self.kur)
        d.addLayout(satir)
        self.d.addWidget(k)
        self.liste = QListWidget()
        self.liste.setObjectName("projeListesi")
        self.liste.setMinimumHeight(230)
        self.d.addWidget(self.liste)
        satir = QHBoxLayout()
        self.yenile_dugme = dugme("Yenile", self.yenile)
        self.iptal_dugme = dugme("Seçili hatırlatıcıyı iptal et", self.iptal)
        satir.addWidget(self.yenile_dugme)
        satir.addWidget(self.iptal_dugme)
        self.d.addLayout(satir)
        self.durum = etiket("Henüz yüklenmedi.")
        self.d.addWidget(self.durum)
        self.d.addWidget(etiket("Uygulama açıkken bildirim gösterilir. Kapalıyken kaçırılanlar sonraki açılışta bildirilir."))
        self.d.addStretch()
        self.sonuc.connect(self._sonuc)

    def _calistir(self, islem="liste", veri=None):
        if self.mesgul:
            return
        self.mesgul = True
        for b in (self.kur, self.yenile_dugme, self.iptal_dugme):
            b.setEnabled(False)
        self.durum.setText("Güncelleniyor…")
        def isci():
            try:
                from araclar import kisisel
                from arac_sonucu import coz
                mesaj = ""
                if islem == "ekle":
                    mesaj = coz(kisisel.hatirlatici_kur.invoke(veri)).mesaj
                elif islem == "iptal":
                    mesaj = kisisel.hatirlatici_sil_id(veri)
                self.sonuc.emit((kisisel.hatirlatici_kayitlari(), mesaj, None))
            except Exception as e:
                self.sonuc.emit(([], "", str(e)))
        threading.Thread(target=isci, daemon=True).start()

    def _sonuc(self, sonuc):
        self.mesgul = False
        for b in (self.kur, self.yenile_dugme, self.iptal_dugme):
            b.setEnabled(True)
        kayitlar, mesaj, hata = sonuc
        if hata:
            self.durum.setText("Hatırlatıcılar güncellenemedi.")
            self.bildir(hata)
            return
        self.liste.clear()
        for k in kayitlar:
            item = QListWidgetItem(f"{k.get('mesaj', '')}\n{k.get('zaman', '').replace('T', '  ')}")
            item.setData(Qt.ItemDataRole.UserRole, k.get('id'))
            self.liste.addItem(item)
        self.durum.setText(f"{len(kayitlar)} bekleyen hatırlatıcı" if kayitlar else "Planın boş. Yeni bir hatırlatıcı ekleyebilirsin.")
        if mesaj:
            self.bildir(mesaj)

    def yenile(self):
        self._calistir()

    def ekle(self):
        if self.metin.text().strip():
            self._calistir("ekle", {"mesaj": self.metin.text().strip(), "dakika_sonra": self.dakika.value()})

    def iptal(self):
        oge = self.liste.currentItem()
        if oge and oge.data(Qt.ItemDataRole.UserRole):
            self._calistir("iptal", oge.data(Qt.ItemDataRole.UserRole))
