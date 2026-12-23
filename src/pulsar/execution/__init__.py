"""纸面优先执行引擎：OMS 委托状态机、组合再平衡、独立对账与灰度准入体检。"""

from pulsar.execution.oms import (
    MainnetLockedError,
    PaperFirstOMS,
    deterministic_client_order_id,
    match_on_bar,
)
from pulsar.execution.readiness import (
    CANARY_ALLOC_MAX,
    CANARY_ALLOC_MIN,
    CANARY_MIN_DAYS,
    evaluate_canary_readiness,
)
from pulsar.execution.rebalancer import PortfolioRebalancer
from pulsar.execution.reconciler import (
    aggregate_oms_positions,
    reconcile_sleeve,
    slippage_drift_report,
)

__all__ = [
    "CANARY_ALLOC_MAX",
    "CANARY_ALLOC_MIN",
    "CANARY_MIN_DAYS",
    "MainnetLockedError",
    "PaperFirstOMS",
    "PortfolioRebalancer",
    "aggregate_oms_positions",
    "deterministic_client_order_id",
    "evaluate_canary_readiness",
    "match_on_bar",
    "reconcile_sleeve",
    "slippage_drift_report",
]
