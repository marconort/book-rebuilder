"""Estimación de progreso y ETA compartida por CLI y GUI.

La ETA acumulada (transcurrido/actual) es muy pesimista al inicio por el
calentamiento (fuentes, primer modelo OCR, pre-pasada de muestreo), así que la
velocidad se estima con una ventana móvil de las últimas ~12 actualizaciones.
"""

from __future__ import annotations

import time
from collections import deque


class EtaEstimator:
    """ETA suavizada por ventana móvil. ``update`` devuelve (transcurrido, eta) en s."""

    def __init__(self, window: int = 12, clock=time.monotonic):
        self._clock = clock
        self._t0 = clock()
        self._window: deque[tuple[int, float]] = deque(maxlen=window)

    def reset(self) -> None:
        self._t0 = self._clock()
        self._window.clear()

    def update(self, current: int, total: int) -> tuple[float, float]:
        elapsed = self._clock() - self._t0
        self._window.append((current, elapsed))
        eta = 0.0
        if current >= total:
            return elapsed, 0.0
        if len(self._window) >= 2:
            c0, e0 = self._window[0]
            c1, e1 = self._window[-1]
            if c1 > c0 and e1 > e0:
                rate = (c1 - c0) / (e1 - e0)
                eta = (total - current) / rate if rate > 0 else 0.0
        elif current:
            eta = elapsed / current * (total - current)
        return elapsed, eta


def format_seconds(s: float) -> str:
    """'1 h 02 min', '3 min 05 s' o '12 s'."""
    s = max(0, int(round(s)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h} h {m:02d} min"
    if m:
        return f"{m} min {sec:02d} s"
    return f"{sec} s"
