"""记录首批、最慢批和末批，便于定位查询吞吐变化。"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class BatchTiming:
    first: int
    keys: int
    rows: int
    seconds: float
    detail: str


class BatchTimings:
    def __init__(self) -> None:
        self.count = 0
        self.keys = 0
        self.rows = 0
        self.seconds = 0.0
        self.first: BatchTiming | None = None
        self.slowest: BatchTiming | None = None
        self.last: BatchTiming | None = None

    def add(self, keys: int, rows: int, seconds: float, detail: str) -> None:
        batch = BatchTiming(self.keys + 1, keys, rows, seconds, detail)
        self.count += 1
        self.keys += keys
        self.rows += rows
        self.seconds += seconds
        if self.first is None:
            self.first = batch
        if self.slowest is None or seconds / keys > self.slowest.seconds / self.slowest.keys:
            self.slowest = batch
        self.last = batch

    def summary(self, label: str, processing_seconds: float) -> str:
        samples = []
        seen = set()
        for name, batch in (("首批", self.first), ("最慢批", self.slowest), ("末批", self.last)):
            if batch is None or batch.first in seen:
                continue
            seen.add(batch.first)
            last = batch.first + batch.keys - 1
            rate = f"，{batch.keys / batch.seconds:,.1f} 条/秒" if batch.seconds > 0 else ""
            samples.append(
                f"{name}第 {batch.first:,}–{last:,} 条，"
                f"读回 {batch.rows:,} 行，取数 {batch.seconds:.3f} 秒{rate}"
                + (f"（{batch.detail}）" if batch.detail else "")
            )
        samples_text = "。".join(samples)
        return (f"{label}共 {self.count:,} 批，读回 {self.rows:,} 行，"
                f"取数累计 {self.seconds:.3f} 秒，整理 {processing_seconds:.3f} 秒。"
                + (f"{samples_text}。" if samples_text else ""))
