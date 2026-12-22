from __future__ import annotations

import time

import psutil


def process_memory_mb() -> float:
    return float(round(psutil.Process().memory_info().rss / (1024 * 1024), 2))


class Timer:
    def __init__(self) -> None:
        self.started = time.perf_counter()

    def ms(self) -> float:
        return round((time.perf_counter() - self.started) * 1000, 3)
