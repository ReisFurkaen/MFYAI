"""İsteğe özel iptal ve araç günlüğü; arayüz veya model bağımlılığı yoktur."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
import subprocess
import threading
import time
import uuid


class GorevIptal(Exception):
    pass


@dataclass
class Gorev:
    oturum_id: str = ""
    kimlik: str = field(default_factory=lambda: uuid.uuid4().hex)
    iptal: threading.Event = field(default_factory=threading.Event)
    sonuclar: list = field(default_factory=list)
    durma_nedeni: str = "Görev durduruldu."
    on_ilerleme: object = None
    ajan_durumu: dict = field(default_factory=dict)
    ajan_sonuc: str | None = None
    checkpoint: object = None

    def kaydet(self):
        if self.checkpoint and self.ajan_durumu:
            self.checkpoint(self.kimlik,self.ajan_durumu)

    def bildir(self, baslik, detay=""):
        if self.on_ilerleme and not self.iptal.is_set():
            self.on_ilerleme(baslik, detay)

    def kontrol(self):
        if self.iptal.is_set():
            raise GorevIptal("Görev kullanıcı tarafından durduruldu.")

    def ozet(self):
        satirlar = [self.durma_nedeni + " Yeni araç çağrısı yapılmayacak."]
        for ad, sonuc in self.sonuclar:
            satirlar.append(f"{ad}: {sonuc.durum} — {sonuc.mesaj[:220]}")
        satirlar.append("Daha önce yapılan işlemler geri alınmadı. Başlatılmış bağımsız/yönetici işlemleri devam ediyor olabilir.")
        return "\n".join(satirlar)


_aktif = ContextVar("mfy_gorev", default=None)


def aktif():
    return _aktif.get()


def kontrol():
    if aktif() is not None:
        aktif().kontrol()


@contextmanager
def kapsam(gorev):
    token = _aktif.set(gorev)
    try:
        yield gorev
    finally:
        _aktif.reset(token)


def bekle(saniye):
    kontrol()
    g = aktif()
    if g is None:
        time.sleep(saniye)
    elif g.iptal.wait(saniye):
        g.kontrol()


def sureci_calistir(arglar, timeout=60, **kwargs):
    """Alt süreci beklerken iptali kontrol eder; stdout/stderr borularını boşaltır.

    Ana çocuk süreç sonlandırılır. Bağımsızlaştırılan/yükseltilmiş süreçler için
    genel geri alma veya sonlandırma garantisi verilmez.
    """
    kontrol()
    kwargs.pop("capture_output", None)
    with subprocess.Popen(arglar, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs) as p:
        bas = time.monotonic()
        try:
            while True:
                kontrol()
                kalan = timeout - (time.monotonic() - bas)
                if kalan <= 0:
                    raise subprocess.TimeoutExpired(arglar, timeout)
                try:
                    out, err = p.communicate(timeout=min(0.1, kalan))
                    kontrol()
                    return subprocess.CompletedProcess(arglar, p.returncode, out, err)
                except subprocess.TimeoutExpired:
                    if time.monotonic() - bas >= timeout:
                        raise
        except BaseException:
            p.kill()
            # Alt süreç boruları başka bir sürece devretmiş olabilir; sonsuz bekleme yok.
            try:
                p.communicate(timeout=1)
            except subprocess.TimeoutExpired:
                for stream in (p.stdout, p.stderr):
                    if stream:
                        stream.close()
            raise
