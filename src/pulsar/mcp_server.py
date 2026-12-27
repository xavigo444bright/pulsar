"""HTTP and stdio MCP tools for Pulsar. Live execution is never exposed."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pulsar.runtime import Runtime

_SLEEVE_ENUM = ["crypto_spot", "us_equity", "us_future"]

_SECRET_KEYS = frozenset(
    {
        "api_key",
        "api_secret",
        "secret",
        "secret_key",
        "password",
        "access_token",
        "refresh_token",
        "private_key",
    }
)

TOOLS = [
    {
        "name": "overview",
        "description": "Accounts, promotion board, kill switch. Paper-safe.",
        "arguments": {},
    },
    {
        "name": "start_research",
        "description": "Run published-catalog mining plus per-sleeve gauntlet. Optional asteroid_id pins one named strategy pack.",
        "arguments": {"asteroid_id": "optional 小行星 id", "sleeve_id": "optional sleeve id"},
    },
    {
        "name": "list_factors",
        "description": "Promotion board.",
        "arguments": {},
    },
    {
        "name": "list_asteroids",
        "description": "Named strategy packs (小行星): hypothesis, sleeve, promotion state. Paper-safe.",
        "arguments": {},
    },
    {
        "name": "get_asteroid",
        "description": "Inspect one 小行星: hypothesis, evidence, evaluations with equity curves.",
        "arguments": {"asteroid_id": "required 小行星 id"},
    },
    {
        "name": "patch_asteroid",
        "description": "Rename a 小行星 or edit its hypothesis. Does not place orders.",
        "arguments": {"asteroid_id": "required id", "name": "optional", "hypothesis": "optional"},
    },
    {
        "name": "why_not_promoted",
        "description": "Explain a rejected factor, or one named 小行星 if asteroid_id is set.",
        "arguments": {
            "factor_id": "optional factor id",
            "sleeve_id": "optional sleeve id",
            "asteroid_id": "optional 小行星 id",
        },
    },
    {
        "name": "risk_status",
        "description": "Kill switch and risk events.",
        "arguments": {},
    },
    {
        "name": "get_evals",
        "description": "Recent gate metrics.",
        "arguments": {},
    },
    {
        "name": "harness_status",
        "description": "Research-harness snapshots. Does not roll back fills.",
        "arguments": {"sleeve_id": "optional sleeve id"},
    },
    {
        "name": "replay",
        "description": "List or load a research-run replay (gate metrics and equity curves). Paper-safe.",
        "arguments": {"run_id": "optional run id"},
    },
    {
        "name": "read_knowledge",
        "description": "Sleeve knowledge catalog, or one expanded card. No walk-forward packet.",
        "arguments": {"sleeve_id": "optional sleeve id", "asteroid_id": "optional 小行星 id"},
    },
    {
        "name": "search_archive",
        "description": "List-search failures, walk-forward cards, and mining notes. Does not return the walk-forward packet.",
        "arguments": {
            "asteroid_id": "optional 小行星 id",
            "factor_id": "optional factor id",
            "sleeve_id": "optional sleeve id",
            "reason": "optional failure reason",
            "backtest_id": "optional walk-forward package id",
            "q": "optional free-text over coaching and session titles",
        },
    },
    {
        "name": "read_path",
        "description": "Read a workspace or repo path. Paper-safe. Does not write.",
        "arguments": {"path": "required relative path"},
    },
    {
        "name": "grep_workspace",
        "description": "Search workspace or repo text. Read only.",
        "arguments": {
            "pattern": "required text",
            "glob": "optional glob",
            "zone": "workspace or repo",
        },
    },
    {
        "name": "audit_honesty",
        "description": "Honesty checklist for a backtest or sleeve season. Gaps stay gaps.",
        "arguments": {"asteroid_id": "optional 小行星 id", "sleeve_id": "optional sleeve id"},
    },
    {
        "name": "start_improve",
        "description": "One Recursive Self-Improvement step on the research harness (thrifty/chunked/global).",
        "arguments": {"mode": "thrifty|chunked|global", "sleeve_id": "optional sleeve id"},
    },
    {
        "name": "propose_self_improve",
        "description": "Wake Recursive Self-Improvement for the whole agent: inventory and resource quote. Does not run until a human grants on the operator laptop. Never enables live.",
        "arguments": {"mode": "thrifty|chunked|global", "sleeve_id": "optional sleeve id"},
    },
    {
        "name": "self_improve_briefing",
        "description": "Read the latest Recursive Self-Improvement stage briefing. Paper-safe.",
        "arguments": {"stage_id": "optional stage id"},
    },
    {
        "name": "queue_grokbot",
        "description": "Legacy paper queue. Planet Grok Bot research is folded. Prefer propose_self_improve.",
        "arguments": {"kind": "research|improve|validate", "asteroid_id": "optional"},
    },
    {
        "name": "list_grokbot_jobs",
        "description": "List Grok Bot jobs on this computer.",
        "arguments": {},
    },
    {
        "name": "work_grokbot",
        "description": "Claim and run the oldest queued Grok Bot job on this computer. Paper only.",
        "arguments": {},
    },
    {
        "name": "screen_universe_alpha",
        "description": "单标的全池分层抽样或全池 Alpha DSL 离线批量初筛。纯本地研究，不下单、不开主网。",
        "arguments": {
            "sleeve_id": "required sleeve id",
            "expr": "required Alpha DSL expression",
            "hypothesis": "optional research hypothesis",
            "sample_size": "optional sample size (default 15)",
            "mode": "stratified|full",
            "symbols": "optional symbol list",
            "exclude_watchlist": "optional boolean",
            "entry": "optional entry z-score threshold",
            "exit": "optional exit z-score threshold",
            "zscore_window": "optional z-score lookback window",
            "hold": "optional hold flag",
            "as_of": "optional YYYY-MM-DD cutoff",
            "dsr_min": "optional minimum deflated Sharpe ratio",
        },
    },
    {
        "name": "explore_alpha_dsl",
        "description": "单标的 Alpha DSL 离线沙箱试算。纯纸面研究，不下单、不开主网。",
        "arguments": {
            "sleeve_id": "required sleeve id",
            "expr": "required Alpha DSL expression",
            "hypothesis": "optional research hypothesis",
            "symbol": "optional target symbol",
            "entry": "optional entry threshold",
            "exit": "optional exit threshold",
            "zscore_window": "optional z-score window",
            "hold": "optional hold flag",
            "as_of": "optional YYYY-MM-DD cutoff",
            "dsr_min": "optional minimum DSR",
        },
    },
    {
        "name": "explore_cross_sectional",
        "description": "全池横截面 Alpha DSL 离线沙箱试算。纯纸面研究，不下单、不开主网。",
        "arguments": {
            "sleeve_id": "required sleeve id",
            "expr": "required Alpha DSL expression",
            "hypothesis": "optional research hypothesis",
            "rebalance_every": "optional rebalance period in bars",
            "top_q": "optional entry top quantile",
            "hold_q": "optional hold quantile",
            "weight_mode": "optional weighting mode",
            "max_symbols": "optional max liquid symbols cap (default full pool)",
            "as_of": "optional YYYY-MM-DD cutoff",
            "dsr_min": "optional minimum DSR",
        },
    },
    {
        "name": "train_rolling_model",
        "description": "严格时间隔离（purged/embargoed）滚动 ML/DL 训练沙箱，支持 symbols 与 sample_size 批量单标的抽样。纯离线，不下单。",
        "arguments": {
            "sleeve_id": "required sleeve id",
            "feature_exprs": "required list of Alpha DSL feature expressions",
            "model_type": "ridge|gbdt|conv1d|gru",
            "eval_mode": "auto|single|cross_sectional",
            "hypothesis": "optional research hypothesis",
            "symbol": "optional single symbol",
            "symbols": "optional list of symbols",
            "max_symbols": "optional max liquid symbols cap for cross-sectional panel (default full pool)",
            "sample_size": "optional batch single-symbol sample size",
            "sample_mode": "stratified|full",
            "exclude_watchlist": "optional boolean",
            "as_of": "optional YYYY-MM-DD cutoff",
        },
    },
    {
        "name": "warehouse_audit",
        "description": "只读数据后台健康自检：三条资产线最新日期、原生 VWAP 覆盖率、待纠偏 overlay 统计与最近缺口。",
        "arguments": {"sleeve_id": "optional sleeve id"},
    },
    {
        "name": "datawarehouse_page",
        "description": "只读斯普特尼克数据后台总览，包含每条资产线 VWAP 覆盖率与缺口摘要。",
        "arguments": {"as_of": "optional YYYY-MM-DD cutoff", "limit": "optional gap rows limit (default 8)"},
    },
    {
        "name": "tape_coverage",
        "description": "只读本机研究档 K 线覆盖详情（含原生 VWAP 覆盖率），不拉取外网行情。",
        "arguments": {"sleeve_id": "optional sleeve id (default us_equity)"},
    },
    {
        "name": "gaps_tail",
        "description": "只读缺口日志尾部与本机最新数据日期。",
        "arguments": {"sleeve_id": "optional sleeve id (default us_equity)", "limit": "optional row limit (default 6)"},
    },
    {
        "name": "llm_status",
        "description": "只读多模型配置状态、活跃模型、常用清单与分流规则。严禁返回任何密钥明文。",
        "arguments": {},
    },
    {
        "name": "llm_usage",
        "description": "只读按模型与档位聚合的近 N 天及累计 Token 用量统计。",
        "arguments": {"days": "optional lookback window in days (default 7)"},
    },
    {
        "name": "run_agent_evals",
        "description": "只读运行双层自检（kernel / behavior / all），固定不写入评测库且不调用外网模型。",
        "arguments": {"layer": "kernel|behavior|all", "suites": "optional suite filter"},
    },
]


def _schema(
    properties: dict[str, dict[str, Any]] | None = None,
    required: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties or {},
        "required": list(required or []),
    }


TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "overview": _schema(),
    "start_research": _schema(
        {
            "asteroid_id": {"type": "string", "description": "可选，指定小行星 ID"},
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，指定资产线 ID"},
        }
    ),
    "list_factors": _schema(),
    "list_asteroids": _schema(),
    "get_asteroid": _schema(
        {"asteroid_id": {"type": "string", "description": "小行星 ID"}},
        required=["asteroid_id"],
    ),
    "patch_asteroid": _schema(
        {
            "asteroid_id": {"type": "string", "description": "小行星 ID"},
            "name": {"type": "string", "description": "可选，新的小行星名称"},
            "hypothesis": {"type": "string", "description": "可选，新的研究假设"},
        },
        required=["asteroid_id"],
    ),
    "why_not_promoted": _schema(
        {
            "factor_id": {"type": "string", "description": "可选，因子 ID"},
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，资产线 ID"},
            "asteroid_id": {"type": "string", "description": "可选，小行星 ID"},
        }
    ),
    "risk_status": _schema(),
    "get_evals": _schema(),
    "harness_status": _schema(
        {"sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，资产线 ID"}}
    ),
    "replay": _schema(
        {"run_id": {"type": "string", "description": "可选，研究批次 run_id"}}
    ),
    "read_knowledge": _schema(
        {
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，资产线 ID"},
            "asteroid_id": {"type": "string", "description": "可选，小行星 ID"},
        }
    ),
    "search_archive": _schema(
        {
            "asteroid_id": {"type": "string", "description": "可选，小行星 ID"},
            "factor_id": {"type": "string", "description": "可选，因子 ID"},
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，资产线 ID"},
            "reason": {"type": "string", "description": "可选，失败原因过滤"},
            "backtest_id": {"type": "string", "description": "可选，回测包 ID"},
            "q": {"type": "string", "description": "可选，自由文本检索关键词"},
        }
    ),
    "read_path": _schema(
        {"path": {"type": "string", "description": "工作区或仓库相对路径"}},
        required=["path"],
    ),
    "grep_workspace": _schema(
        {
            "pattern": {"type": "string", "description": "要检索的文本模式"},
            "glob": {"type": "string", "description": "可选，文件名通配符（默认 *）"},
            "zone": {"type": "string", "enum": ["workspace", "repo"], "description": "检索范围：workspace 或 repo"},
        },
        required=["pattern"],
    ),
    "audit_honesty": _schema(
        {
            "asteroid_id": {"type": "string", "description": "可选，小行星 ID"},
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，资产线 ID"},
        }
    ),
    "start_improve": _schema(
        {
            "mode": {
                "type": "string",
                "enum": ["thrifty", "chunked", "global"],
                "description": "递归自我改进预算档位",
            },
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，资产线 ID"},
        }
    ),
    "propose_self_improve": _schema(
        {
            "mode": {
                "type": "string",
                "enum": ["thrifty", "chunked", "global"],
                "description": "递归自我改进报备档位",
            },
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，资产线 ID"},
        }
    ),
    "self_improve_briefing": _schema(
        {"stage_id": {"type": "string", "description": "可选，递归自我改进阶段 ID"}}
    ),
    "queue_grokbot": _schema(
        {
            "kind": {
                "type": "string",
                "enum": ["research", "improve", "validate"],
                "description": "纸面任务类型",
            },
            "asteroid_id": {"type": "string", "description": "可选，小行星 ID"},
        }
    ),
    "list_grokbot_jobs": _schema(),
    "work_grokbot": _schema(),
    "screen_universe_alpha": _schema(
        {
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "资产线 ID"},
            "expr": {"type": "string", "description": "Alpha DSL 表达式"},
            "hypothesis": {"type": "string", "description": "可选，研究假设说明"},
            "sample_size": {"type": "integer", "description": "可选，分层抽样标的数（默认 15）"},
            "mode": {"type": "string", "enum": ["stratified", "full"], "description": "可选，抽样模式：stratified 或 full"},
            "symbols": {
                "type": "array",
                "items": {"type": "string"},
                "description": "可选，显式指定标的列表",
            },
            "exclude_watchlist": {"type": "boolean", "description": "可选，是否排除关注名单标的"},
            "entry": {"type": "number", "description": "可选，入场 z-score 阈值（默认 0.5）"},
            "exit": {"type": "number", "description": "可选，出场 z-score 阈值（默认 0.0）"},
            "zscore_window": {"type": "integer", "description": "可选，标准化滚动窗口长度（默认 60）"},
            "hold": {"type": "boolean", "description": "可选，是否启用持仓迟滞（默认 true）"},
            "as_of": {"type": "string", "description": "可选，截止日期 YYYY-MM-DD"},
            "dsr_min": {"type": "number", "description": "可选，最小 DSR 门槛（默认 0.95）"},
        },
        required=["sleeve_id", "expr"],
    ),
    "explore_alpha_dsl": _schema(
        {
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "资产线 ID"},
            "expr": {"type": "string", "description": "Alpha DSL 表达式"},
            "hypothesis": {"type": "string", "description": "可选，研究假设说明"},
            "symbol": {"type": "string", "description": "可选，单标的代码"},
            "entry": {"type": "number", "description": "可选，入场阈值（默认 0.5）"},
            "exit": {"type": "number", "description": "可选，出场阈值（默认 0.0）"},
            "zscore_window": {"type": "integer", "description": "可选，标准化窗口长度（默认 60）"},
            "hold": {"type": "boolean", "description": "可选，是否启用持仓迟滞（默认 true）"},
            "as_of": {"type": "string", "description": "可选，截止日期 YYYY-MM-DD"},
            "dsr_min": {"type": "number", "description": "可选，最小 DSR 门槛（默认 0.95）"},
        },
        required=["sleeve_id", "expr"],
    ),
    "explore_cross_sectional": _schema(
        {
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "资产线 ID"},
            "expr": {"type": "string", "description": "横截面 Alpha DSL 表达式"},
            "hypothesis": {"type": "string", "description": "可选，研究假设说明"},
            "rebalance_every": {"type": "integer", "description": "可选，调仓间隔（K 线根数）"},
            "top_q": {"type": "number", "description": "可选，入选头部比例（默认 0.20）"},
            "hold_q": {"type": "number", "description": "可选，保留持仓比例（默认 0.35）"},
            "weight_mode": {"type": "string", "description": "可选，权重模式（默认 equal）"},
            "max_symbols": {"type": "integer", "description": "可选，横截面按流动性截取的标的数上限（默认全池）"},
            "as_of": {"type": "string", "description": "可选，截止日期 YYYY-MM-DD"},
            "dsr_min": {"type": "number", "description": "可选，最小 DSR 门槛（默认 0.95）"},
        },
        required=["sleeve_id", "expr"],
    ),
    "train_rolling_model": _schema(
        {
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "资产线 ID"},
            "feature_exprs": {
                "type": "array",
                "items": {"type": "string"},
                "description": "特征 Alpha DSL 表达式列表",
            },
            "model_type": {
                "type": "string",
                "enum": ["ridge", "gbdt", "conv1d", "gru"],
                "description": "模型类型（默认 ridge）",
            },
            "eval_mode": {
                "type": "string",
                "enum": ["auto", "single", "cross_sectional", "ml_single", "ml_cross_sectional"],
                "description": "评估模式（默认 auto）",
            },
            "hypothesis": {"type": "string", "description": "可选，研究假设说明"},
            "symbol": {"type": "string", "description": "可选，单标的代码（或 auto_sample）"},
            "symbols": {
                "type": "array",
                "items": {"type": "string"},
                "description": "可选，显式标的列表（支持批量单标的训练）",
            },
            "max_symbols": {"type": "integer", "description": "可选，横截面按流动性截取的标的数上限（默认全池）"},
            "sample_size": {"type": "integer", "description": "可选，批量单标的抽样数量"},
            "sample_mode": {"type": "string", "enum": ["stratified", "full"], "description": "可选，抽样模式"},
            "exclude_watchlist": {"type": "boolean", "description": "可选，是否排除关注名单标的"},
            "as_of": {"type": "string", "description": "可选，截止日期 YYYY-MM-DD"},
            "label_horizon": {"type": "integer", "description": "可选，标签前瞻期（K 线根数）"},
            "purge_bars": {"type": "integer", "description": "可选，purged 隔离期（K 线根数）"},
            "embargo_bars": {"type": "integer", "description": "可选，embargo 隔离期（默认 1）"},
            "min_train_bars": {"type": "integer", "description": "可选，最小训练窗口长度"},
            "test_bars": {"type": "integer", "description": "可选，每折测试窗口长度"},
            "rolling_mode": {
                "type": "string",
                "enum": ["expanding", "rolling"],
                "description": "可选，滚动窗口模式（默认 expanding）",
            },
            "max_train_bars": {"type": "integer", "description": "可选，rolling 模式最大训练长度"},
            "top_q": {"type": "number", "description": "可选，横截面头部入选比例"},
            "hold_q": {"type": "number", "description": "可选，横截面保留比例"},
            "rebalance_every": {"type": "integer", "description": "可选，调仓间隔"},
            "weight_mode": {"type": "string", "description": "可选，权重模式"},
            "entry": {"type": "number", "description": "可选，单标的入场阈值"},
            "exit_thr": {"type": "number", "description": "可选，单标的出场阈值"},
            "zscore_window": {"type": "integer", "description": "可选，标准化窗口长度"},
            "dsr_min": {"type": "number", "description": "可选，最小 DSR 门槛"},
            "max_train_seconds": {"type": "number", "description": "可选，单次训练时间预算（秒）"},
            "seed": {"type": "integer", "description": "可选，随机种子（默认 42）"},
        },
        required=["sleeve_id", "feature_exprs"],
    ),
    "warehouse_audit": _schema(
        {"sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，指定单条资产线"}}
    ),
    "datawarehouse_page": _schema(
        {
            "as_of": {"type": "string", "description": "可选，截止日期 YYYY-MM-DD"},
            "limit": {"type": "integer", "description": "可选，每条线展示的最近缺口行数（默认 8）"},
        }
    ),
    "tape_coverage": _schema(
        {"sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，资产线 ID（默认 us_equity）"}}
    ),
    "gaps_tail": _schema(
        {
            "sleeve_id": {"type": "string", "enum": _SLEEVE_ENUM, "description": "可选，资产线 ID（默认 us_equity）"},
            "limit": {"type": "integer", "description": "可选，返回最近缺口行数（默认 6）"},
        }
    ),
    "llm_status": _schema(),
    "llm_usage": _schema(
        {"days": {"type": "integer", "description": "可选，统计近 N 天窗口（默认 7，范围 1-365）"}}
    ),
    "run_agent_evals": _schema(
        {
            "layer": {
                "type": "string",
                "enum": ["kernel", "behavior", "all"],
                "description": "可选，评测层级：kernel、behavior 或 all（默认 all）",
            },
            "suites": {"type": "string", "description": "可选，指定子套件过滤"},
        }
    ),
}


FORBIDDEN = {
    "place_live_order",
    "enable_live",
    "set_limits",
    "ibkr_live",
    "run_shell",
    "write_workspace",
    "edit_workspace",
    "write_repo",
    "web_search",
    "web_fetch",
    "grant_capabilities",
    "grant_self_improve",
    "grant_plugin",
    "grant_horse",
    "grant_external",
    "grant_assembly_limit",
    "grant_sandbox_reset",
    "maintain_warehouse",
    "plugin_call",
    "external_call",
    "propose_external",
    "spawn_worker",
    "trip_kill",
}


def _strip_secrets(value: Any) -> Any:
    """递归移除任意敏感密钥字段，保留 key_hint 等脱敏提示。"""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            low = str(k).strip().lower()
            if low in _SECRET_KEYS or low.endswith("_api_key") or low.endswith("_secret"):
                continue
            cleaned[k] = _strip_secrets(v)
        return cleaned
    if isinstance(value, list):
        return [_strip_secrets(item) for item in value]
    if isinstance(value, tuple):
        return [_strip_secrets(item) for item in value]
    return value


def _parse_symbols(raw: Any) -> list[str] | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        parts = [tok.strip().upper() for tok in raw.replace(";", ",").split(",") if tok.strip()]
        return parts or None
    if isinstance(raw, (list, tuple)):
        parts = [str(tok).strip().upper() for tok in raw if str(tok).strip()]
        return parts or None
    raise ValueError("symbols must be a list of strings or comma-separated string")


def _parse_feature_exprs(raw: Any) -> list[str]:
    if isinstance(raw, str):
        text = raw.strip()
        return [text] if text else []
    if isinstance(raw, (list, tuple)):
        return [str(item).strip() for item in raw if str(item).strip()]
    raise ValueError("feature_exprs must be a non-empty list of Alpha DSL expressions")


def _matrix_shape(raw: Any) -> list[int] | None:
    if isinstance(raw, (list, tuple)):
        if not raw:
            return [0]
        first = raw[0]
        if isinstance(first, (list, tuple)):
            return [len(raw), len(first)]
        return [len(raw)]
    shape = getattr(raw, "shape", None)
    if isinstance(shape, (list, tuple)) and shape:
        return [int(x) for x in shape]
    return None


def _trim_mcp_research_result(payload: dict[str, Any]) -> dict[str, Any]:
    """精简 MCP 研究载荷：剔除巨型原始打分矩阵 oos_score，仅保留维度摘要与全部核心指标。"""
    if not isinstance(payload, dict):
        return payload
    trimmed = dict(payload)
    if "oos_score" in trimmed:
        raw_oos = trimmed.pop("oos_score", None)
        shape = _matrix_shape(raw_oos)
        if shape is not None and "oos_score_shape" not in trimmed:
            trimmed["oos_score_shape"] = shape
    raw_metrics = trimmed.get("metrics")
    if isinstance(raw_metrics, dict) and "oos_score" in raw_metrics:
        metrics_copy = dict(raw_metrics)
        raw_m_oos = metrics_copy.pop("oos_score", None)
        m_shape = _matrix_shape(raw_m_oos)
        if m_shape is not None:
            metrics_copy.setdefault("oos_score_shape", m_shape)
            trimmed.setdefault("oos_score_shape", m_shape)
        trimmed["metrics"] = metrics_copy
    return trimmed


def mcp_json_tools() -> list[dict[str, Any]]:
    """导出符合标准 MCP 协议（tools/list）的 JSON Schema 工具清单。"""
    out: list[dict[str, Any]] = []
    for item in TOOLS:
        name = str(item["name"])
        if name in FORBIDDEN:
            continue
        schema = TOOL_SCHEMAS.get(name) or _schema()
        out.append(
            {
                "name": name,
                "description": str(item.get("description") or ""),
                "inputSchema": {
                    "type": "object",
                    "properties": dict(schema.get("properties") or {}),
                    "required": list(schema.get("required") or []),
                },
            }
        )
    return out


def mcp_manifest() -> dict[str, Any]:
    return {
        "name": "pulsar",
        "version": "0.1.0",
        "scope": "paper",
        "tools": TOOLS,
        "forbidden": sorted(FORBIDDEN),
        "note": "Grok Bot must run this process in paper mode on its own computer. Live keys stay on the operator laptop.",
    }


def mcp_call(runtime: Runtime, tool: str, arguments: dict[str, Any], token_scope: str = "paper") -> dict[str, Any]:
    if tool in FORBIDDEN:
        raise PermissionError(f"{tool} is not available to MCP callers")
    if token_scope not in {"paper", "research", "local"}:
        raise PermissionError("mcp scope cannot include live")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ValueError("arguments must be a JSON object")

    if tool == "overview":
        return runtime.overview()
    if tool == "start_research":
        sleeve_id = arguments.get("sleeve_id")
        sleeve_ids = (sleeve_id,) if sleeve_id else None
        return {
            "results": runtime.research(
                asteroid_id=arguments.get("asteroid_id"),
                sleeve_ids=sleeve_ids,
            )
        }
    if tool == "list_factors":
        return {"board": runtime.overview()["board"]}
    if tool == "list_asteroids":
        return {"asteroids": runtime.list_asteroids()}
    if tool == "get_asteroid":
        asteroid_id = arguments.get("asteroid_id")
        if not asteroid_id:
            raise KeyError("asteroid_id")
        return runtime.get_asteroid(str(asteroid_id))
    if tool == "patch_asteroid":
        asteroid_id = arguments.get("asteroid_id")
        if not asteroid_id:
            raise KeyError("asteroid_id")
        return runtime.patch_asteroid(
            str(asteroid_id),
            {"name": arguments.get("name"), "hypothesis": arguments.get("hypothesis")},
        )
    if tool == "why_not_promoted":
        asteroid_id = arguments.get("asteroid_id")
        if asteroid_id:
            payload, reply = runtime._why_chat(str(asteroid_id))
            return {"items": payload, "reply": reply}
        return {"items": runtime.why(arguments.get("factor_id"), arguments.get("sleeve_id"))}
    if tool == "risk_status":
        ov = runtime.overview()
        return {"kill": ov["kill"], "risk_events": ov["risk_events"], "limits": ov["limits"]}
    if tool == "get_evals":
        return {"evaluations": runtime.overview()["evaluations"]}
    if tool == "replay":
        return runtime.replay(arguments.get("run_id"))
    if tool == "read_knowledge":
        return runtime.read_knowledge(
            sleeve_id=arguments.get("sleeve_id"),
            asteroid_id=arguments.get("asteroid_id"),
        )
    if tool == "search_archive":
        return runtime.search_archive(
            asteroid_id=arguments.get("asteroid_id"),
            factor_id=arguments.get("factor_id"),
            sleeve_id=arguments.get("sleeve_id"),
            reason=arguments.get("reason"),
            backtest_id=arguments.get("backtest_id"),
            q=arguments.get("q") or arguments.get("query"),
        )
    if tool == "read_path":
        from pulsar.agents.workspace import read_path

        return read_path(runtime.settings.pulsar_data_dir, str(arguments.get("path") or ""))
    if tool == "grep_workspace":
        from pulsar.agents.workspace import grep_paths

        zone = "repo" if str(arguments.get("zone") or "") == "repo" else "workspace"
        return grep_paths(
            runtime.settings.pulsar_data_dir,
            str(arguments.get("pattern") or arguments.get("query") or ""),
            str(arguments.get("glob") or "*"),
            zone,
        )
    if tool == "audit_honesty":
        return runtime.audit_honesty(
            asteroid_id=arguments.get("asteroid_id"),
            sleeve_id=arguments.get("sleeve_id"),
        )
    if tool == "harness_status":
        return {"items": runtime.harness_status(arguments.get("sleeve_id"))}
    if tool == "start_improve":
        return runtime.improve(mode=str(arguments.get("mode") or "thrifty"), sleeve_id=arguments.get("sleeve_id"))
    if tool == "propose_self_improve":
        return runtime.propose_self_improve(str(arguments.get("mode") or "global"), arguments.get("sleeve_id"))
    if tool == "self_improve_briefing":
        return runtime.self_improve_public(arguments.get("stage_id"))
    if tool == "queue_grokbot":
        return runtime.queue_grokbot(str(arguments.get("kind") or "research"), arguments.get("asteroid_id"))
    if tool == "list_grokbot_jobs":
        return {"jobs": runtime.grokbot_jobs()}
    if tool == "work_grokbot":
        return runtime.work_grokbot()

    if tool == "screen_universe_alpha":
        sleeve_id = str(arguments.get("sleeve_id") or "").strip()
        expr = str(arguments.get("expr") or "").strip()
        if not sleeve_id or not expr:
            raise ValueError("screen_universe_alpha requires sleeve_id and expr")
        kwargs: dict[str, Any] = {
            "sleeve_id": sleeve_id,
            "expr": expr,
            "hypothesis": str(arguments.get("hypothesis") or ""),
        }
        if arguments.get("sample_size") is not None:
            kwargs["sample_size"] = int(arguments["sample_size"])
        if arguments.get("mode") is not None:
            kwargs["mode"] = str(arguments["mode"])
        syms = _parse_symbols(arguments.get("symbols"))
        if syms is not None:
            kwargs["symbols"] = syms
        if arguments.get("exclude_watchlist") is not None:
            kwargs["exclude_watchlist"] = bool(arguments["exclude_watchlist"])
        if arguments.get("entry") is not None:
            kwargs["entry"] = float(arguments["entry"])
        if arguments.get("exit") is not None:
            kwargs["exit"] = float(arguments["exit"])
        if arguments.get("zscore_window") is not None:
            kwargs["zscore_window"] = int(arguments["zscore_window"])
        if arguments.get("hold") is not None:
            kwargs["hold"] = bool(arguments["hold"])
        if arguments.get("as_of") is not None:
            kwargs["as_of"] = str(arguments["as_of"]).strip() or None
        if arguments.get("dsr_min") is not None:
            kwargs["dsr_min"] = float(arguments["dsr_min"])
        return runtime.screen_universe_alpha(**kwargs)

    if tool == "explore_alpha_dsl":
        sleeve_id = str(arguments.get("sleeve_id") or "").strip()
        expr = str(arguments.get("expr") or "").strip()
        if not sleeve_id or not expr:
            raise ValueError("explore_alpha_dsl requires sleeve_id and expr")
        kwargs = {
            "sleeve_id": sleeve_id,
            "expr": expr,
            "hypothesis": str(arguments.get("hypothesis") or ""),
        }
        if arguments.get("symbol") is not None:
            kwargs["symbol"] = str(arguments["symbol"]).strip() or None
        if arguments.get("entry") is not None:
            kwargs["entry"] = float(arguments["entry"])
        if arguments.get("exit") is not None:
            kwargs["exit"] = float(arguments["exit"])
        if arguments.get("zscore_window") is not None:
            kwargs["zscore_window"] = int(arguments["zscore_window"])
        if arguments.get("hold") is not None:
            kwargs["hold"] = bool(arguments["hold"])
        if arguments.get("as_of") is not None:
            kwargs["as_of"] = str(arguments["as_of"]).strip() or None
        if arguments.get("dsr_min") is not None:
            kwargs["dsr_min"] = float(arguments["dsr_min"])
        return _trim_mcp_research_result(runtime.explore_alpha_dsl(**kwargs))

    if tool == "explore_cross_sectional":
        sleeve_id = str(arguments.get("sleeve_id") or "").strip()
        expr = str(arguments.get("expr") or "").strip()
        if not sleeve_id or not expr:
            raise ValueError("explore_cross_sectional requires sleeve_id and expr")
        kwargs = {
            "sleeve_id": sleeve_id,
            "expr": expr,
            "hypothesis": str(arguments.get("hypothesis") or ""),
        }
        if arguments.get("rebalance_every") is not None:
            kwargs["rebalance_every"] = int(arguments["rebalance_every"])
        if arguments.get("top_q") is not None:
            kwargs["top_q"] = float(arguments["top_q"])
        if arguments.get("hold_q") is not None:
            kwargs["hold_q"] = float(arguments["hold_q"])
        if arguments.get("weight_mode") is not None:
            kwargs["weight_mode"] = str(arguments["weight_mode"])
        from pulsar.services.dsl_explore import normalize_max_symbols

        norm_max_syms = normalize_max_symbols(arguments.get("max_symbols"))
        if norm_max_syms is not None:
            kwargs["max_symbols"] = norm_max_syms
        if arguments.get("as_of") is not None:
            kwargs["as_of"] = str(arguments["as_of"]).strip() or None
        if arguments.get("dsr_min") is not None:
            kwargs["dsr_min"] = float(arguments["dsr_min"])
        return _trim_mcp_research_result(runtime.explore_cross_sectional(**kwargs))

    if tool == "train_rolling_model":
        sleeve_id = str(arguments.get("sleeve_id") or "").strip()
        feature_exprs = _parse_feature_exprs(arguments.get("feature_exprs"))
        if not sleeve_id or not feature_exprs:
            raise ValueError("train_rolling_model requires sleeve_id and non-empty feature_exprs")
        kwargs = {
            "sleeve_id": sleeve_id,
            "feature_exprs": feature_exprs,
        }
        str_fields = ("model_type", "eval_mode", "hypothesis", "symbol", "sample_mode", "as_of", "rolling_mode", "weight_mode")
        for key in str_fields:
            if arguments.get(key) is not None:
                val = str(arguments[key]).strip()
                if key in {"symbol", "as_of"}:
                    kwargs[key] = val or None
                else:
                    kwargs[key] = val
        syms = _parse_symbols(arguments.get("symbols"))
        if syms is not None:
            kwargs["symbols"] = syms
        if arguments.get("exclude_watchlist") is not None:
            kwargs["exclude_watchlist"] = bool(arguments["exclude_watchlist"])
        int_fields = (
            "sample_size",
            "label_horizon",
            "purge_bars",
            "embargo_bars",
            "min_train_bars",
            "test_bars",
            "max_train_bars",
            "rebalance_every",
            "zscore_window",
            "seed",
        )
        for key in int_fields:
            if arguments.get(key) is not None:
                kwargs[key] = int(arguments[key])
        from pulsar.services.dsl_explore import normalize_max_symbols

        norm_max_syms = normalize_max_symbols(arguments.get("max_symbols"))
        if norm_max_syms is not None:
            kwargs["max_symbols"] = norm_max_syms
        float_fields = ("top_q", "hold_q", "entry", "exit_thr", "dsr_min", "max_train_seconds")
        for key in float_fields:
            if arguments.get(key) is not None:
                kwargs[key] = float(arguments[key])
        return _trim_mcp_research_result(runtime.train_rolling_model(**kwargs))

    if tool == "warehouse_audit":
        return runtime.warehouse_audit(sleeve_id=arguments.get("sleeve_id"))

    if tool == "datawarehouse_page":
        limit = int(arguments["limit"]) if arguments.get("limit") is not None else 8
        as_of = str(arguments["as_of"]).strip() if arguments.get("as_of") is not None else None
        return runtime.datawarehouse_page(as_of=as_of or None, limit=limit, live_pull=False)

    if tool == "tape_coverage":
        sleeve_id = str(arguments.get("sleeve_id") or "us_equity").strip() or "us_equity"
        return runtime.tape_coverage(sleeve_id, live_pull=False)

    if tool == "gaps_tail":
        sleeve_id = str(arguments.get("sleeve_id") or "us_equity").strip() or "us_equity"
        limit = int(arguments["limit"]) if arguments.get("limit") is not None else 6
        return runtime.gaps_tail(sleeve_id, limit=limit, live_pull=False)

    if tool == "llm_status":
        return _strip_secrets(runtime.llm_form())

    if tool == "llm_usage":
        days = int(arguments["days"]) if arguments.get("days") is not None else 7
        return runtime.llm_usage(days=days)

    if tool == "run_agent_evals":
        layer = str(arguments.get("layer") or "all").strip() or "all"
        return runtime.run_agent_evals(
            suites=arguments.get("suites"),
            layer=layer,
            live_llm=False,
            persist=False,
        )

    raise KeyError(tool)
