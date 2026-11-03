"""Wall-clock / round / token caps for Grok outer-loop runs."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from pulsar.config import Settings

RunMode = str  # thrifty | chunked | global
MODES = ("thrifty", "chunked", "global")


@dataclass
class Budget:
    mode: str
    max_seconds: float
    max_rounds: int
    max_tokens: int
    started_at: float = field(default_factory=time.monotonic)
    rounds_used: int = 0
    tokens_used: int = 0

    @classmethod
    def from_settings(cls, settings: Settings, mode: str) -> Budget:
        if mode not in MODES:
            raise ValueError(f"unknown run mode {mode}; expected {MODES}")
        return cls(
            mode=mode,
            max_seconds=float(settings.pulsar_improve_max_seconds),
            max_rounds=int(settings.pulsar_improve_max_rounds),
            max_tokens=int(settings.pulsar_improve_max_tokens),
        )

    def charge(self, tokens: int = 0) -> None:
        self.rounds_used += 1
        self.tokens_used += max(0, int(tokens))

    def elapsed(self) -> float:
        return time.monotonic() - self.started_at

    def stop_reason(self) -> str | None:
        if self.rounds_used >= self.max_rounds:
            return "max_rounds"
        if self.elapsed() >= self.max_seconds:
            return "max_seconds"
        if self.tokens_used >= self.max_tokens:
            return "max_tokens"
        return None

    def snapshot(self) -> dict:
        return {
            "mode": self.mode,
            "rounds_used": self.rounds_used,
            "max_rounds": self.max_rounds,
            "tokens_used": self.tokens_used,
            "max_tokens": self.max_tokens,
            "elapsed_s": round(self.elapsed(), 3),
            "max_seconds": self.max_seconds,
            "stop_reason": self.stop_reason(),
        }
