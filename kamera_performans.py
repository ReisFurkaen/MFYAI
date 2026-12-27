"""Kamera oturumu boyunca Windows arka plan güç kısıtlamasını yönetir."""
import ctypes
from ctypes import wintypes
import logging


class CameraPerformance:
    def __init__(self):
        self.original = None
        self.timer_active = False
        self.kernel = ctypes.WinDLL('kernel32',use_last_error=True)
        self.winmm = ctypes.WinDLL('winmm')
        class State(ctypes.Structure):
            _fields_ = [('Version',wintypes.ULONG),('ControlMask',wintypes.ULONG),('StateMask',wintypes.ULONG)]
        self.State = State
        self.kernel.GetCurrentProcess.restype = wintypes.HANDLE
        self.handle = self.kernel.GetCurrentProcess()
        for name in ('GetProcessInformation','SetProcessInformation'):
            fn = getattr(self.kernel,name)
            fn.argtypes = [wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
            fn.restype = wintypes.BOOL
        original = State(1,0,0)
        if self.kernel.GetProcessInformation(self.handle,4,ctypes.byref(original),ctypes.sizeof(original)):
            desired = State(1,original.ControlMask|5,original.StateMask & ~5)
            if self.kernel.SetProcessInformation(self.handle,4,ctypes.byref(desired),ctypes.sizeof(desired)):
                self.original = original
            else:
                logging.warning('Kamera güç ayarı uygulanamadı: %s',ctypes.get_last_error())
        self.timer_active = self.winmm.timeBeginPeriod(1) == 0

    def close(self):
        if self.timer_active:
            self.winmm.timeEndPeriod(1)
            self.timer_active = False
        if self.original is not None:
            if not self.kernel.SetProcessInformation(self.handle,4,ctypes.byref(self.original),ctypes.sizeof(self.original)):
                logging.warning('Kamera güç ayarı geri yüklenemedi: %s',ctypes.get_last_error())
            self.original = None
