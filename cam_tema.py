"""MFYAI yüzeyleri. Tüm tonlar etkin uygulama paletinden türetilir."""
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect


def golge(widget, renk):
    efekt = QGraphicsDropShadowEffect(widget)
    efekt.setBlurRadius(22)
    efekt.setOffset(4, 7)
    efekt.setColor(renk)
    widget.setGraphicsEffect(efekt)


def stil(t, punto):
    def alfa(ad, n):
        c = QColor(t[ad])
        return f"rgba({c.red()},{c.green()},{c.blue()},{n})"

    koyu = QColor(t["bg"]).lightness() < 128
    ust = alfa("metin", 34) if koyu else alfa("panel", 248)
    alt = alfa("sinir", 186)
    cizgi = alfa("sinir", 140)
    yuzey = (f"qlineargradient(x1:0,y1:0,x2:0.85,y2:1,stop:0 {alfa('kart2',225)},"
             f"stop:0.44 {alfa('kart',203)},stop:1 {alfa('panel',180)})")
    taban = (f"qradialgradient(cx:0.16,cy:0.04,radius:1.05,fx:0.16,fy:0.04,"
             f"stop:0 {t['secili']},stop:0.5 {t['bg']},stop:1 {t['panel']})")
    gomuk = (f"qlineargradient(x1:0,y1:0,x2:0.18,y2:1,stop:0 {alfa('bg',214)},"
             f"stop:1 {alfa('kart2',173)})")
    kenar = f"border:1px solid {cizgi}; border-top-color:{ust}; border-left-color:{ust}; border-bottom-color:{alt};"
    ic = f"border:1px solid {cizgi}; border-top-color:{alt}; border-left-color:{alt}; border-bottom-color:{ust};"
    vurgu, yazi, soluk = t["vurgu"], t["metin"], t["soluk"]
    return f"""
    QWidget#kok, QWidget#calismaGovde, QWidget#kameraGovde, QWidget#kalibrasyon,
    QDialog, QMessageBox, QInputDialog {{background:{taban}; color:{yazi};}}
    QLabel, QDialog QLabel, QCheckBox, QRadioButton {{background:transparent; color:{yazi};}}
    #kenar, QTabWidget#anaSekmeler {{background:{alfa('panel',172)}; border-right:1px solid {cizgi};}}
    QFrame#panelKart, QFrame#ayarKarti, QFrame#bilgiSatiri, QFrame#gorevKarti,
    #aiBalon, QPushButton#oneri, QWidget#ustCubuk {{
        background:{yuzey}; {kenar} border-radius:18px;
    }}
    QWidget#ustCubuk {{border-radius:0; border-top:none; border-left:none;}}
    #kullaniciBalon {{background:{alfa('kullanici',232)}; {kenar} border-radius:18px;}}
    QLabel#sayfaBasligi {{color:{yazi}; font:600 26px 'Segoe UI';}}
    QLabel#panelBaslik, QLabel#ayarEtiket {{color:{yazi}; font:600 15px 'Segoe UI';}}
    QLabel#metrikDeger {{color:{vurgu}; font:600 27px 'Segoe UI';}}
    QLabel#ayarAciklama, QLabel#metrikAlt {{color:{soluk};}}
    QTabBar::tab {{background:transparent; border:none; border-radius:10px; padding:10px 16px; margin:2px;}}
    QTabWidget#anaSekmeler QTabBar::tab {{padding:11px 10px;}}
    QTabBar::tab:selected, QTabWidget#anaSekmeler QTabBar::tab:selected,
    QPushButton#kenarDugme:checked, QListWidget#gecmis::item:selected {{
        background:{alfa('secili',210)}; {ic} border-radius:10px; color:{vurgu};
    }}
    QTabBar::tab:hover, QPushButton#kenarDugme:hover, QListWidget#gecmis::item:hover {{
        background:{alfa('vurgu',22)}; color:{vurgu};
    }}
    QPushButton, QDialog QPushButton, QToolButton {{
        background:{yuzey}; color:{yazi}; {kenar} border-radius:10px; padding:7px 12px; font-weight:500;
    }}
    QPushButton:hover, QDialog QPushButton:hover, QPushButton#oneri:hover, QToolButton:hover {{
        background:{t['secili']}; border-color:{alfa('vurgu',148)}; color:{vurgu};
    }}
    QPushButton:pressed, QToolButton:pressed {{background:{gomuk}; {ic} color:{vurgu};}}
    QPushButton:disabled, QToolButton:disabled {{color:{soluk}; background:{alfa('kart2',110)};}}
    QPushButton#yeniSohbet, QPushButton#ekleDugme, QPushButton#gonder:enabled,
    QPushButton#camSor, QDialog QPushButton:default {{
        background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {t['vurgu_h']},stop:1 {vurgu});
        color:{t['vurgu_metin']}; border:1px solid {alfa('vurgu',210)}; border-radius:11px; font-weight:600;
    }}
    QPushButton#yeniSohbet:hover, QPushButton#ekleDugme:hover, QPushButton#camSor:hover {{
        background:{t['vurgu_h']}; color:{t['vurgu_metin']};
    }}
    QLineEdit, QComboBox, QSpinBox, QDateTimeEdit, QTextEdit, QPlainTextEdit, QTreeWidget,
    QGraphicsView, QListWidget#projeListesi, QLabel#onizleme, QFrame#girisKapsayici {{
        background:{gomuk}; color:{yazi}; {ic} border-radius:12px;
        selection-background-color:{vurgu}; selection-color:{t['vurgu_metin']};
    }}
    QFrame#girisKapsayici {{border-radius:20px;}}
    QFrame#girisKapsayici[odak="evet"], QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{
        border:1px solid {alfa('vurgu',172)};
    }}
    QTextEdit#giris, QTextEdit#giris:focus {{background:transparent; border:none;}}
    QMenu, QToolTip, QComboBox QAbstractItemView {{
        background:{t['kart']}; {kenar} color:{yazi}; border-radius:12px; padding:6px;
        selection-background-color:{t['secili']}; selection-color:{vurgu};
    }}
    QMenu::item:selected {{background:{alfa('vurgu',30)}; color:{vurgu};}}
    QProgressBar {{background:{gomuk}; border:none; color:{yazi};}}
    QProgressBar::chunk {{background:{vurgu};}}
    QWidget#camYuzey QPushButton {{font:500 12px 'Segoe UI'; padding:5px 10px; border-radius:9px;}}
    QWidget#camYuzey QPushButton#secimIslemi {{text-align:left; background:transparent; border:none; padding:6px 13px;}}
    QWidget#camYuzey QPushButton#secimIslemi:hover {{background:{t['secili']}; color:{vurgu};}}
    QWidget#camYuzey QPushButton#camKapat {{font-size:17px; padding:0; background:transparent; border:none;}}
    QWidget#camYuzey QPushButton#camKapat:hover {{background:{t['secili']};}}
    QLabel#camBaslik {{font:600 13px 'Segoe UI'; color:{vurgu};}}
    QLabel#secimIpucu {{background:{t['panel']}; color:{yazi}; border:1px solid {vurgu};
        font:600 14px 'Segoe UI'; padding:12px 18px; border-radius:15px;}}
    QLabel#camBilgi {{font:400 12px 'Segoe UI'; color:{soluk};}}
    QPlainTextEdit#camYanit, QPlainTextEdit#camYanit:focus {{
        font:400 {max(13,min(17,punto))}px 'Segoe UI'; padding:2px; border:none; background:transparent;
    }}
    QWidget#kalibrasyon QLabel {{background:{yuzey}; {kenar} border-radius:14px; padding:14px; color:{yazi};}}
    """
