from __future__ import annotations

from pulsar.promotion.machine import PromotionMachine, PromotionRecord
from pulsar.research.required_reading import RequiredReadingError, assert_required_reading


class Validator:
    """Runs the gauntlet. Cannot place orders or change risk limits."""

    name = "validator"
    tools = ("run_gauntlet",)

    def __init__(self, machine: PromotionMachine) -> None:
        self.machine = machine

    def run_gauntlet(self, markets, live_enabled: bool = False, **kwargs) -> list[PromotionRecord]:
        if kwargs.get("required_reading") is None:
            raise RequiredReadingError("研究循环启动必须读入第五层教训和第四层相关失败")
        assert_required_reading(kwargs.get("required_reading"))
        return self.machine.run_cycle(markets, live_enabled=live_enabled, **kwargs)
