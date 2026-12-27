"""Chrome/Edge native messaging (stdio) veya Gezgin → yerel Qt bağlantısı."""
import json
import os
import struct
import sys
import threading

from PySide6.QtCore import QCoreApplication, QObject, QTimer, Qt, Signal
from PySide6.QtNetwork import QLocalSocket


def oku(n):
    veri = bytearray()
    while len(veri) < n:
        parca = os.read(0, n - len(veri))
        if not parca:
            raise EOFError
        veri.extend(parca)
    return bytes(veri)


class Host(QObject):
    veri = Signal(bytes)
    bitti = Signal()

    def dinle(self):
        try:
            while True:
                n, = struct.unpack("<I", oku(4))
                if not 0 < n <= 131072:
                    break
                self.veri.emit(json.dumps(json.loads(oku(n)), ensure_ascii=False).encode("utf8") + b"\n")
        except (ValueError, OSError, EOFError, RecursionError):
            pass
        self.bitti.emit()


def main():
    app = QCoreApplication(sys.argv)
    host = Host()
    socket = QLocalSocket()
    socket.connectToServer("MFYAI.Anywhere.v1")
    explorer = len(sys.argv) == 3 and sys.argv[1] == "--path"
    if not socket.waitForConnected(2500):
        if explorer:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "MFYAI’ı açıp Anywhere köprüsünü etkinleştir.", "MFYAI", 48)
        return 1

    def ilet():
        while socket.canReadLine():
            satir = bytes(socket.readLine())
            if not explorer:
                sys.stdout.buffer.write(struct.pack("<I", len(satir)) + satir)
                sys.stdout.buffer.flush()

    socket.readyRead.connect(ilet)
    socket.disconnected.connect(app.quit)
    if explorer:
        socket.write((json.dumps({"type": "path", "text": sys.argv[2]}) + "\n").encode())
        QTimer.singleShot(4000, app.quit)
    else:
        import msvcrt
        msvcrt.setmode(0, os.O_BINARY)
        msvcrt.setmode(1, os.O_BINARY)
        host.veri.connect(socket.write, Qt.QueuedConnection)
        host.bitti.connect(app.quit)
        threading.Thread(target=host.dinle, daemon=True).start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
