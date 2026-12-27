"""Kamera okumasını modelden ayırır, yalnızca en güncel kareyi tutar."""
import threading
import time


class LatestCamera:
    def __init__(self, index):
        self.index = index
        self.condition = threading.Condition()
        self.stop = threading.Event()
        self.frame = None
        self.sequence = 0
        self.consumed = 0
        self.error = None
        self.thread = threading.Thread(target=self._run, name='MFY-camera-reader', daemon=True)
        self.thread.start()

    def _run(self):
        import cv2
        capture = None
        try:
            capture = cv2.VideoCapture(self.index,cv2.CAP_DSHOW)
            capture.set(cv2.CAP_PROP_FRAME_WIDTH,1280)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT,720)
            capture.set(cv2.CAP_PROP_FPS,30)
            if not capture.isOpened():
                raise RuntimeError('Kamera açılamadı. Kamera izinlerini kontrol edin.')
            while not self.stop.is_set():
                ok, frame = capture.read()
                if not ok:
                    raise RuntimeError('Kamera bağlantısı kesildi.')
                with self.condition:
                    self.frame = frame
                    self.sequence += 1
                    self.condition.notify_all()
        except Exception as exc:
            with self.condition:
                self.error = str(exc)
                self.condition.notify_all()
        finally:
            if capture is not None:
                capture.release()

    def read(self):
        with self.condition:
            available = self.condition.wait_for(lambda: self.sequence != self.consumed or self.error or self.stop.is_set(),timeout=3)
            if self.error:
                raise RuntimeError(self.error)
            if not available or self.stop.is_set():
                return False,None
            self.consumed = self.sequence
            return True,self.frame

    def release(self):
        self.stop.set()
        with self.condition:
            self.condition.notify_all()
        self.thread.join(timeout=4)
        if self.thread.is_alive():
            raise RuntimeError('Kamera sürücüsü zamanında kapanmadı. Yeniden başlatmadan önce kamera bağlantısını kontrol edin.')
