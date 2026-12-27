"""MFY masaüstü için küçük, temaya uyumlu görsel bileşenler."""
import math
from PySide6.QtCore import Qt, QRectF, QSize, QVariantAnimation, QEasingCurve, QPropertyAnimation, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QLinearGradient, QTextCursor, QPainterPath, QRadialGradient, QFont
from PySide6.QtWidgets import (QWidget, QPushButton, QFrame, QLabel, QHBoxLayout, QVBoxLayout,
                              QGraphicsOpacityEffect, QProgressBar, QTextEdit)

AZ_HAREKET = False
KOYU = True
RENK = dict(bg="#080f1d", panel="#0b1424", kart="#101d31", kart2="#14243a", metin="#e5edf8",
            vurgu="#36b6f5", sinir="#23354e", soluk="#90a2bc", secili="#142e49")


def ton(ad, alfa=255):
    c = QColor(RENK[ad])
    c.setAlpha(alfa)
    return c


class CamYuzey(QWidget):
    """Çerçevesiz araç pencereleri için yarı saydam, çift kenarlı yüzey."""
    def __init__(self, flags=Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint):
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setObjectName("camYuzey")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(8, 7, -8, -10)
        p.setPen(Qt.NoPen)
        for i in range(7, 0, -1):
            p.setBrush(QColor(1, 12, 29, 3 + (7-i)*2))
            p.drawRoundedRect(r.adjusted(-i, 2-i, i, 2+i), 17+i, 17+i)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, ton("kart2", 238))
        g.setColorAt(.55, ton("panel", 246))
        g.setColorAt(1, ton("kart", 239))
        p.setBrush(g)
        p.setPen(QPen(ton("sinir", 204), 1))
        p.drawRoundedRect(r, 17, 17)
        refle = QLinearGradient(r.topLeft(), r.bottomLeft())
        refle.setColorAt(0, QColor(255, 255, 255, 55 if KOYU else 230))
        refle.setColorAt(1, ton("vurgu", 15))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(refle, 1))
        p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 16, 16)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()


class KomutaAlani(QWidget):
    """Metinlerin arkasında düşük kontrastlı teknik çizim yüzeyi."""
    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), ton("bg"))
        for x, y, a in ((.18, .02, 26), (.92, .86, 16)):
            g = QRadialGradient(self.width()*x, self.height()*y, max(1, self.width()*.72))
            g.setColorAt(0, ton("vurgu", a if KOYU else a//2))
            g.setColorAt(1, ton("vurgu", 0))
            p.fillRect(self.rect(), g)


def belirme(widget):
    """Yerleşimi oynatmadan tek seferlik, kısa giriş animasyonu."""
    if AZ_HAREKET:
        return
    efekt = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(efekt)
    anim = QPropertyAnimation(efekt, b"opacity", widget)
    anim.setDuration(180)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    widget._belirme_anim = anim
    anim.finished.connect(lambda: widget.setGraphicsEffect(None))
    anim.start()


class HareketliDugme(QPushButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._vurgu = 0.0
        self._hover = QVariantAnimation(self)
        self._hover.setDuration(150)
        self._hover.valueChanged.connect(self._boya)

    def _boya(self, deger):
        self._vurgu = float(deger)
        self.update()

    def _gecis(self, hedef):
        self._hover.stop()
        if AZ_HAREKET:
            self._boya(hedef)
        else:
            self._hover.setStartValue(self._vurgu)
            self._hover.setEndValue(hedef)
            self._hover.start()

    def enterEvent(self, event):
        self._gecis(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._gecis(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._vurgu and self.isEnabled():
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 164, 255, int(25 * self._vurgu)))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)



def simge(ad, renk="#39b7ff"):
    pix = QPixmap(48, 48)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2, 2)
    p.setPen(QPen(QColor(renk), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if ad == "menu":
        p.drawRoundedRect(QRectF(4, 4, 16, 16), 3, 3)
        p.drawLine(9, 5, 9, 19)
    elif ad == "plus":
        p.drawLine(5, 12, 19, 12); p.drawLine(12, 5, 12, 19)
    elif ad == "search":
        p.drawEllipse(QRectF(4, 4, 11, 11)); p.drawLine(14, 14, 20, 20)
    elif ad == "mic":
        p.drawRoundedRect(QRectF(9, 3, 6, 12), 3, 3)
        p.drawArc(QRectF(5, 7, 14, 12), 180 * 16, 180 * 16)
        p.drawLine(12, 19, 12, 22)
    elif ad == "headphones":
        p.drawArc(QRectF(4, 4, 16, 17), 0, 180 * 16)
        p.drawRoundedRect(QRectF(3, 12, 4, 8), 2, 2)
        p.drawRoundedRect(QRectF(17, 12, 4, 8), 2, 2)
    elif ad == "settings":
        p.drawEllipse(QRectF(5, 5, 14, 14)); p.drawEllipse(QRectF(9, 9, 6, 6))
        for a in range(0, 360, 45):
            r = math.radians(a)
            p.drawLine(int(12+8*math.cos(r)), int(12+8*math.sin(r)), int(12+10*math.cos(r)), int(12+10*math.sin(r)))
    elif ad == "chat":
        p.drawRoundedRect(QRectF(4, 4, 16, 13), 4, 4)
        p.drawLine(7, 17, 7, 21); p.drawLine(7, 21, 12, 17)
    elif ad == "copy":
        p.drawRoundedRect(QRectF(8, 8, 12, 12), 2, 2)
        p.drawLine(4, 15, 4, 4); p.drawLine(4, 4, 15, 4)
    elif ad == "dashboard":
        for x, y, h in [(4,4,9),(14,4,5),(4,16,4),(14,12,8)]:
            p.drawRoundedRect(QRectF(x,y,6,h),1,1)
    elif ad == "folder":
        p.drawRoundedRect(QRectF(3,7,18,13),2,2)
        p.drawLine(4,7,4,4); p.drawLine(4,4,10,4); p.drawLine(10,4,13,7)
    elif ad == "code":
        p.drawLine(8,6,3,12); p.drawLine(3,12,8,18)
        p.drawLine(16,6,21,12); p.drawLine(21,12,16,18)
        p.drawLine(14,4,10,20)
    elif ad == "flow":
        p.drawRoundedRect(QRectF(3,3,6,6),1,1)
        p.drawRoundedRect(QRectF(15,15,6,6),1,1)
        p.drawLine(9,6,18,6); p.drawLine(18,6,18,15)
    elif ad == "bell":
        p.drawArc(QRectF(6,3,12,14), 0, 180*16)
        p.drawLine(6,10,6,17); p.drawLine(18,10,18,17)
        p.drawLine(4,17,20,17); p.drawArc(QRectF(10,18,4,3),180*16,180*16)
    else:
        p.drawLine(12, 3, 12, 21); p.drawLine(3, 12, 21, 12)
        p.drawLine(7, 7, 17, 17); p.drawLine(7, 17, 17, 7)
    p.end()
    return QIcon(pix)


def ikon_ayarla(dugme, ad, renk="#39b7ff"):
    dugme.setProperty("ikonAdi", ad)
    dugme.setIcon(simge(ad, renk))
    dugme.setIconSize(QSize(19, 19))


class Marka(QWidget):
    def __init__(self, boyut=120, parent=None):
        super().__init__(parent)
        self.setFixedSize(boyut, boyut)
        self.setAccessibleName("MFYAI çekirdeği")
        self._aci = 0
        self._zaman = QTimer(self)
        self._zaman.setInterval(50)
        self._zaman.timeout.connect(self._ilerle)

    def showEvent(self, event):
        if not AZ_HAREKET:
            self._zaman.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self._zaman.stop()
        super().hideEvent(event)

    def _ilerle(self):
        if AZ_HAREKET:
            self._zaman.stop()
            return
        self._aci = (self._aci + 1) % 360
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.width()/120, self.height()/120)
        p.translate(60, 60)
        g = QRadialGradient(0, 0, 56)
        nefes = 55 if AZ_HAREKET else 55 + int(12 * math.sin(math.radians(self._aci)))
        g.setColorAt(0, QColor(29, 155, 241, nefes))
        g.setColorAt(1, QColor(29, 155, 241, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(QRectF(-59, -59, 118, 118))
        p.setBrush(QColor("#101f35" if KOYU else "#e4f3ff"))
        p.setPen(QPen(QColor("#264c70"), 1))
        p.drawRoundedRect(QRectF(-34, -34, 68, 68), 22, 22)
        noktalar = [(-18,-10), (-10,-22), (7,-21), (20,-8), (17,12), (1,24), (-17,15), (0,0)]
        p.setPen(QPen(QColor("#269edb"), 1.8))
        for a,b in [(0,1),(1,2),(2,3),(3,4),(4,5),(5,6),(6,0),(0,7),(2,7),(4,7),(6,7),(1,6)]:
            p.drawLine(*noktalar[a], *noktalar[b])
        for i, (x,y) in enumerate(noktalar):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#75d9ff" if i % 2 else "#2aa9f3"))
            p.drawEllipse(x-3, y-3, 6, 6)



class SesDalgasi(QWidget):
    """Yalnızca gerçek mikrofon RMS düzeyiyle beslenen seviye çizimi."""
    def __init__(self):
        super().__init__()
        self.setFixedSize(64, 24)
        self._seviye = 0.0
        self.aktif = False

    def seviye_ayarla(self, deger, aktif):
        self.aktif = aktif
        self._seviye = min(1., max(0., float(deger))) if aktif else 0.
        self.setAccessibleName("Mikrofon açık" if aktif else "Mikrofon kapalı")
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#69bfaa" if self.aktif else "#777d90"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for i, oran in enumerate([.3, .55, .8, 1, .8, .55, .3]):
            h = 2 + (16*self._seviye*oran if not AZ_HAREKET else 0)
            p.drawLine(int(8+i*8), int(12-h/2), int(8+i*8), int(12+h/2))


class GorevKarti(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("gorevKarti")
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(16, 12, 16, 12)
        ust = QHBoxLayout()
        self.baslik = QLabel("Yanıt hazırlanıyor")
        self.baslik.setTextFormat(Qt.TextFormat.PlainText)
        self.baslik.setObjectName("gorevBaslik")
        ust.addWidget(self.baslik, 1)
        self.ayrinti_dugme = HareketliDugme("Ayrıntılar")
        self.ayrinti_dugme.setObjectName("kopyala")
        self.ayrinti_dugme.setCheckable(True)
        ust.addWidget(self.ayrinti_dugme)
        duzen.addLayout(ust)
        self.aciklama = QLabel("İsteğin değerlendiriliyor.")
        self.aciklama.setTextFormat(Qt.TextFormat.PlainText)
        self.aciklama.setObjectName("ayarAciklama")
        self.aciklama.setWordWrap(True)
        duzen.addWidget(self.aciklama)
        self.cubuk = QProgressBar()
        self.cubuk.setTextVisible(False)
        self.cubuk.setFixedHeight(3)
        duzen.addWidget(self.cubuk)
        self.ayrintilar = QTextEdit()
        self.ayrintilar.setReadOnly(True)
        self.ayrintilar.document().setMaximumBlockCount(200)
        self.ayrintilar.setMaximumHeight(120)
        self.ayrintilar.setObjectName("gorevAyrinti")
        self.ayrintilar.hide()
        self.ayrinti_dugme.toggled.connect(self.ayrintilar.setVisible)
        duzen.addWidget(self.ayrintilar)
        self.hide()

    def baslat(self):
        self.ayrintilar.clear()
        self.ayrinti_dugme.setChecked(False)
        self.guncelle("calisiyor", "Yanıt hazırlanıyor", "İsteğin değerlendiriliyor.")
        self.show()

    def guncelle(self, durum, baslik, detay=""):
        self.setProperty("durum", durum)
        self.baslik.setText(baslik)
        self.aciklama.setText(detay[:220] or "İşlem sürüyor. İstediğin zaman durdurabilirsin.")
        if baslik == "İşlem yürütülüyor":
            self.aciklama.setText("İsteğin için gereken işlem çalışıyor. İstediğin zaman durdurabilirsin.")
        if detay:
            self.ayrintilar.moveCursor(QTextCursor.MoveOperation.End)
            self.ayrintilar.insertPlainText(baslik + "\n" + detay[:2000] + "\n\n")
        aktif = durum in {"calisiyor", "onay"}
        self.cubuk.setRange(0, 0 if aktif and not AZ_HAREKET else 1)
        self.cubuk.setValue(0 if aktif else 1)
        self.style().unpolish(self); self.style().polish(self)
