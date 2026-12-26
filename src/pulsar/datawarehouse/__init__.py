"""只读数据后台。转发现有成员表、研究档、缺口和冻结说明，不复制文件。

历史成员表目录仍叫 membership。对人叫数据后台。
试用残留 research_mining_trial_run 不在读路径里。
"""

from pulsar.datawarehouse.facade import (
    gaps_tail,
    membership_as_of,
    refuse_write,
    snapshot_get,
    tape_coverage,
    warehouse_page,
)
from pulsar.datawarehouse.maintenance import (
    audit_warehouse,
    sync_warehouse,
)
from pulsar.datawarehouse.side import (
    claim_side,
    is_deprecated_archive,
    is_research_primary,
    locate_side,
    relocate_non_primary,
    side_key,
    side_summary,
)
from pulsar.datawarehouse.sputnik import (
    fundamentals_notice,
    split_regime,
    sputnik_context,
    sputnik_intel_list,
    sputnik_regimes,
)

__all__ = [
    "audit_warehouse",
    "claim_side",
    "fundamentals_notice",
    "gaps_tail",
    "is_deprecated_archive",
    "is_research_primary",
    "locate_side",
    "membership_as_of",
    "refuse_write",
    "relocate_non_primary",
    "side_key",
    "side_summary",
    "snapshot_get",
    "split_regime",
    "sputnik_context",
    "sputnik_intel_list",
    "sputnik_regimes",
    "sync_warehouse",
    "tape_coverage",
    "warehouse_page",
]
