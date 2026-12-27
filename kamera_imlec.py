"""Algılamadan bağımsız, son hedefi kullanan 60 Hz imleç hareketi."""
import threading
import time
import logging
import math


class AdaptiveCursorFilter:
    """Piksel koordinatlarında hıza duyarlı One Euro filtresi."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.raw = None
        self.filtered = None
        self.velocity = (0.0, 0.0)
        self.timestamp = None

    @staticmethod
    def alpha(cutoff, dt):
        return 1.0 / (1.0 + 1.0 / (2.0 * math.pi * cutoff * dt))

    def update(self, position, now):
        if self.timestamp is None or now-self.timestamp > .12:
            self.raw = self.filtered = tuple(position)
            self.velocity = (0.0, 0.0)
            self.timestamp = now
            return self.filtered
        dt = max(.001, now-self.timestamp)
        velocity_alpha = self.alpha(1.0, dt)
        derivative = tuple((value-old)/dt for value,old in zip(position,self.raw))
        self.velocity = tuple(old+velocity_alpha*(new-old) for old,new in zip(self.velocity,derivative))
        cutoff = 1.5 + .02 * math.hypot(*self.velocity)
        position_alpha = self.alpha(cutoff,dt)
        self.filtered = tuple(old+position_alpha*(new-old) for old,new in zip(self.filtered,position))
        self.raw = tuple(position)
        self.timestamp = now
        return self.filtered


class SmoothCursor:
    def __init__(self, enabled):
        self.enabled = enabled
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.target = None
        self.started = 0
        self.origin = None
        self.last_target = 0
        self.filter = AdaptiveCursorFilter()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def move(self, position):
        if not self.enabled:
            return
        import win32api
        with self.lock:
            self.origin = win32api.GetCursorPos()
            now = time.monotonic()
            self.target = self.filter.update(position,now)
            self.started = self.last_target = now

    def freeze(self):
        import win32api
        with self.lock:
            self.target = None
            self.filter.reset()
            return win32api.GetCursorPos()

    def run(self):
        import win32api
        while not self.stop_event.wait(1/60):
            with self.lock:
                if self.target is None:
                    continue
                now = time.monotonic()
                if now-self.last_target > .12:
                    self.target = None
                    self.filter.reset()
                    continue
                fraction = min(1,(now-self.started)/.012)
                position = tuple(round(a+(b-a)*fraction) for a,b in zip(self.origin,self.target))
                try:
                    win32api.SetCursorPos(position)
                except Exception:
                    logging.exception('İmleç güncellenemedi')
                    self.target = None

    def close(self):
        with self.lock:
            self.target = None
            self.filter.reset()
        self.stop_event.set()
        self.thread.join(timeout=1)
