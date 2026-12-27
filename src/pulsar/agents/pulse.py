"""Pulse talks to Grok or DeepSeek, then calls the local runtime. The model never places live orders."""

from __future__ import annotations

import json
import math
import queue
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx

from pulsar.agents.agenda import (
    AGENDA_TOOLS,
    MAX_STEPS,
    SHORT_ROUNDS,
    accept_agenda,
    mark_done,
    next_step,
    pending_count,
)
from pulsar.agents.thought_chain import (
    AGENDA_STATE_TOOLS,
    CHAIN_TOOLS,
    ThoughtChain,
    sanitize_reply_markdown,
)
from pulsar.agents.assembly import system_prompt_block as assembly_prompt_block
from pulsar.agents.coaching import prompt_lines
from pulsar.agents.compaction import FoldTracker, make_llm_summarizer, sleeve_from_asteroid_id
from pulsar.agents.compress import dumps_for_prompt, fold_history, model_context_budget
from pulsar.agents.context_loop import manage as manage_context, prompt_line as context_prompt
from pulsar.agents.distill import format_recalled_memories, recall_cross_session
from pulsar.agents.external_tools import merge_tools
from pulsar.runtime_runs import call_with_transient_retry, is_transient_error
from pulsar.agents.progressive import (
    ALL_GROUPS,
    core_rules_block,
    filter_tools,
    group_rules_block,
    select_active_groups,
)
from pulsar.research.dust import BOARD_EMPTY_ZH, board_packs, spinning_brief
from pulsar.research.hybrid_memory import clamp_as_of, extract_goal_cutoff
from pulsar.research.knowledge import knowledge_catalog, render_catalog
from pulsar.llm import LlmEndpoint, chat_completions_url, chat_ready, extract_http_error_detail, parse_llm_usage

# 长工具：执行期间用线程心跳冒 progress，安静超过阈值冒 stall。
STALL_AFTER_SECONDS = 12.0
# 工具环防空转：连续无工具/只催计划，或同工具同参无进展，超过阈值就停。
IDLE_EMPTY_LIMIT = 3
IDLE_REPEAT_LIMIT = 3
LONG_TOOLS = frozenset(
    {
        "replay_frozen_execution",
        "run_family_season",
        "advance_second_sandbox",
        "paper_trade",
        "start_research",
        "extend_us_equity_daily",
        "extend_mes_daily",
        "extend_btcusdt_hourly",
        "maintain_warehouse",
        "propose_self_improve",
        "grant_self_improve",
        "start_improve",
        "screen_universe_alpha",
        "train_rolling_model",
        "mine_literature_hypotheses",
        "run_agent_evals",
    }
)


def iter_tool_heartbeats(
    run: Callable[[Callable[[str], None]], Any],
    *,
    tool: str,
    stall_after: float | None = None,
) -> Iterator[dict[str, Any]]:
    """在后台跑工具；把 on_progress 文案变成 progress，安静过久变成 stall。

    最后一条是 ``{"type": "_result", "data": ...}``，或抛出工具异常。
    """

    delay = STALL_AFTER_SECONDS if stall_after is None else max(0.5, float(stall_after))
    box: queue.Queue[dict[str, Any]] = queue.Queue()

    def on_progress(text: str) -> None:
        detail = str(text or "").strip()
        if not detail:
            return
        box.put({"type": "progress", "tool": tool, "text": detail})

    def work() -> None:
        try:
            data = run(on_progress)
            box.put({"type": "_result", "data": data})
        except BaseException as exc:  # noqa: BLE001 — 交回调用方
            box.put({"type": "_error", "exc": exc})

    worker = threading.Thread(target=work, name=f"pulse-{tool}", daemon=True)
    worker.start()
    last = time.monotonic()
    while True:
        try:
            item = box.get(timeout=0.25)
        except queue.Empty:
            if time.monotonic() - last >= delay:
                yield {"type": "stall"}
                last = time.monotonic()
            continue
        kind = item.get("type")
        if kind == "_error":
            worker.join(timeout=1.0)
            raise item["exc"]
        if kind == "_result":
            worker.join(timeout=1.0)
            yield item
            return
        last = time.monotonic()
        yield item


TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "overview",
            "description": "Accounts, kill switch, promotion counts, pinned asteroids, second-sandbox freeze progress, quote-stream on/off and short-cache cursor. Paper OMS and live are not granted. Does not start the quote stream. No secrets.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_asteroids",
            "description": "List strategy packs already confirmed onto the board. Untested catalog rows are not on the board and do not freeze trading.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_asteroid",
            "description": "One asteroid: hypothesis, mining note, ledger pnl, fills, replay passes.",
            "parameters": {
                "type": "object",
                "properties": {"asteroid_id": {"type": "string"}},
                "required": ["asteroid_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "patch_asteroid",
            "description": "Rename, edit hypothesis, pin, or set conservative/aggressive stops. Does not place live orders.",
            "parameters": {
                "type": "object",
                "properties": {
                    "asteroid_id": {"type": "string"},
                    "name": {"type": "string"},
                    "hypothesis": {"type": "string"},
                    "pinned": {"type": "boolean"},
                    "style": {"type": "string", "enum": ["conservative", "aggressive"]},
                    "stop_loss_pct": {"type": "number"},
                    "take_profit_pct": {"type": "number"},
                    "factor_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["asteroid_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "retire_asteroid",
            "description": "Set one asteroid to retired so the board hides it unless it is pinned. Does not delete fills or freeze records, and does not unpin. If the name matches more than one, ask and do not retire. Cannot trip kill, change limits, or enable live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "asteroid_id": {"type": "string"},
                    "name": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compose_asteroid",
            "description": "Compose a same-sleeve catalog mix planet. Does not place live orders or invent new operators.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string"},
                    "factor_ids": {"type": "array", "items": {"type": "string"}},
                    "name": {"type": "string"},
                    "style": {"type": "string", "enum": ["conservative", "aggressive"]},
                    "stop_loss_pct": {"type": "number"},
                    "take_profit_pct": {"type": "number"},
                    "hypothesis": {"type": "string"},
                },
                "required": ["sleeve_id", "factor_ids"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "extend_us_equity_daily",
            "description": "Append US equity daily bars from each name's last local bar through the last completed US session or an explicit end. History only. If TWS history is down, fill the short tail from NASDAQ public dailies. Does not run during estimate, proposal, or promotion. Does not place orders. Abandoned names are skipped.",
            "parameters": {
                "type": "object",
                "properties": {
                    "as_of": {"type": "string", "description": "Roster day YYYY-MM-DD. Defaults to the last local SPY bar, not wall clock."},
                    "end": {"type": "string", "description": "Needed through YYYY-MM-DD. Defaults to the last completed US cash session."},
                    "limit": {"type": "integer"},
                    "freeze": {"type": "boolean", "description": "Mint a new research snapshot if any bars were appended. Never rewrites an old snapshot."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "extend_mes_daily",
            "description": "Append MES daily bars from the last local MES bar. Pure MES only. Never splices ES. Never expands to MNQ. History only. Does not run during estimate, proposal, or promotion. Requires TWS open.",
            "parameters": {
                "type": "object",
                "properties": {
                    "as_of": {"type": "string"},
                    "end": {"type": "string"},
                    "freeze": {"type": "boolean", "description": "Mint a new research snapshot if any bars were appended. Never rewrites an old snapshot."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "extend_btcusdt_hourly",
            "description": "Append BTCUSDT hourly bars from Binance public klines after the last local hour. Does not invent daily or minute tapes. History only. Does not run during estimate, proposal, or promotion. No mainnet orders. Does not start the quote stream.",
            "parameters": {
                "type": "object",
                "properties": {
                    "as_of": {"type": "string"},
                    "end": {"type": "string"},
                    "freeze": {"type": "boolean", "description": "Mint a new research snapshot if any bars were appended. Never rewrites an old snapshot."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "start_quote_stream",
            "description": "Start a long-lived watchlist quote stream. US names and MES use a TWS quotes connection; BTCUSDT uses the Binance public kline stream. Writes closed short-period bars only to the realtime short cache, appending after the last cached bar. Does not subscribe SCREEN, the mining universe, or extra local tapes. Does not rewrite research daily/hourly archives or frozen snapshots. Does not place orders. Estimate, proposal, promotion, incremental load, and second-sandbox advance must not call this. If TWS or Binance is down, record which names did not subscribe; do not invent bars.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "stop_quote_stream",
            "description": "Stop the watchlist quote stream. Leaves the realtime short cache in place so the next start can resume from the last written bar.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "quote_stream_status",
            "description": "Show whether the watchlist quote stream is running, which names subscribed or missed, and the short-cache cursor. Does not open TWS or Binance.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "membership_as_of",
            "description": "Read historical membership at one research date via the datawarehouse facade. US equity uses the membership tables. Crypto and futures use a one-row thin table and are not a stock roster. Does not return the full roster, does not pull the market, does not open live, does not change kill or limits, and does not add names to the watchlist.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string"},
                    "as_of": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "tape_coverage",
            "description": "Read how many local research tapes exist and the latest bar date. Does not return bars, does not pull the market, and does not open live.",
            "parameters": {
                "type": "object",
                "properties": {"sleeve_id": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gaps_tail",
            "description": "Read the newest recorded price gaps. Does not invent bars, does not backfill, and does not open live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string"},
                    "limit": {"type": "integer"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "snapshot_get",
            "description": "Read one frozen research snapshot description by id. Does not return the bar series. Replay stays on the existing snapshot path.",
            "parameters": {
                "type": "object",
                "properties": {"snapshot_id": {"type": "string"}},
                "required": ["snapshot_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "sputnik_context",
            "description": "Read-only Sputnik warehouse context: historical membership, local real K-line coverage, gap tail, market regime, and research intel notes (never eligible for promotion). Does not pull live, does not invent bars, does not open live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "description": "crypto_spot, us_equity, or us_future"},
                    "symbol": {"type": "string"},
                    "as_of": {"type": "string"},
                    "limit": {"type": "integer"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "start_research",
            "description": "Run one local research cycle. Optional asteroid_id pins one pack. For a family horse race use run_family_season.",
            "parameters": {
                "type": "object",
                "properties": {"asteroid_id": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "advance_second_sandbox",
            "description": "Walk frozen paper horses with slippage, impact, and commission. When that factor's screening list is on disk, fill only from its closed 1-minute bars: the signal is the previous minute, the fill is the next minute's open, and a minute later than this strategy's clock is ignored. A missing minute is skipped and is not replaced by the daily open or by watchlist hourly. Without that list, equity and MES still walk the research daily archive and BTCUSDT the research hourly archive. Does not read watchlist hourly from the short cache. Estimate, proposal, promotion, and incremental load still do not fill by themselves. Does not send orders to Binance or IBKR. Does not open live. Does not start the quote stream.",
            "parameters": {
                "type": "object",
                "properties": {
                    "asteroid_id": {"type": "string"},
                    "sleeve_id": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "replay_frozen_execution",
            "description": "Replay each frozen strategy from its saved freeze time through the last closed minute. Requires the session goal to be running (propose_goal then user 准许). Does not move the freeze time. The starting list uses only research bars already visible at that time, and is stored by factor and sleeve. Pull closed 1-minute bars for that list only. Do not write the minute still forming, do not read watchlist hourly cache, and do not start the quote stream. A name with no closed minute after the freeze time does not trade and is not filled at the daily open. When those minutes are in hand, walk the execution clock from the freeze time rather than the old daily last_replay: the signal is the previous closed minute and the fill is the next minute's open plus the existing slippage. After that walk finishes, the post-freeze book counts only these minute fills; positions from before the freeze time stay. If the walk does not finish, the old post-freeze fills stay on the book. Do not delete them. Do not open live. Do not change promotion.",
            "parameters": {
                "type": "object",
                "properties": {
                    "asteroid_id": {"type": "string"},
                    "sleeve_id": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_goal",
            "description": "Propose a long-lived session goal (e.g. blind replay). Does not start until the user grants. For blind replay, set resources.tool=replay_frozen_execution; do not invent replay_from=freeze. Without an explicit start the goal stays need_start until the user picks 冻结点 or a custom day on the goal strip. Short Q&A must not call this. Cannot open live, change kill/limits, or grant Recursive Self-Improvement.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "checklist": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "text": {"type": "string"},
                                "done": {"type": "boolean"},
                            },
                        },
                    },
                    "resources": {"type": "object"},
                    "replay_from": {
                        "type": "string",
                        "description": "Blind replay start: freeze | custom | ISO / YYYY-MM-DD. Only set when the user chose a start; never default to freeze.",
                    },
                    "start_ts": {
                        "type": "string",
                        "description": "Custom-day start (with replay_from=custom), or alias of a timestamp start.",
                    },
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grant_goal",
            "description": "Grant the proposed session goal so heavy tools may run. Only when the user explicitly 准许. Blind replay requires an explicit start (replay_from=freeze, or custom+start_ts / a parseable day); without it return need_start — do not default to freeze. Cannot open live, change kill/limits, or grant the outer loop.",
            "parameters": {
                "type": "object",
                "properties": {
                    "replay_from": {"type": "string"},
                    "start_ts": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pause_goal",
            "description": "Pause the running session goal and keep a thin checkpoint (tool name + short progress).",
            "parameters": {
                "type": "object",
                "properties": {
                    "checkpoint": {"type": "object"},
                    "reason": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "resume_goal",
            "description": "Resume a paused session goal. Injects the saved checkpoint. Same budget slice rules; does not open live.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clear_goal",
            "description": "Clear the session goal and return to ordinary one-shot turns.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "goal_status",
            "description": "Show the current session goal, status, checklist, and checkpoint.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "monitor_decay",
            "description": "Independent decay monitor for frozen paper horses on BTCUSDT, SPY, and MES. Re-runs the frozen formula on new bars. Default every two weeks; weekly only if pre-marked short-period microstructure. Skip if not due. Alerts only after the confirmation window. Does not drop, retrain, or change a formula.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_family_season",
            "description": "Run the family horse race: registered catalog horses challenge the sleeve champion. RSI(14) is the seed champion and can lose. Does not invent operators or open live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_catalog",
            "description": "List registered catalog horses: relative strength, MACD, Bollinger, stochastic, CCI, Williams, Donchian, ROC, EMA/SMA, Keltner, MFI, ADX, OBV, time-series momentum, and user-granted published K-line rules. Use when the user asks why mining looks RSI-only, wants to mine themselves, or asks for the factor catalog. Does not invent operators.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_horse",
            "description": "Propose a catalog horse. Requires name, kind, params, source. Unknown kinds are allowed as pending formulas; they do not race until a human grants and the engine can compute them. Blocked when open proposals or granted formulas hit assembly caps.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "kind": {"type": "string"},
                    "params": {"type": "object"},
                    "source": {"type": "string"},
                    "note": {"type": "string"},
                    "formula_text": {"type": "string"},
                },
                "required": ["name", "kind", "source"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grant_horse",
            "description": "Grant a proposed catalog horse so it can race. Only when the user explicitly 准许. Grok Bot cannot grant. Does not open live.",
            "parameters": {
                "type": "object",
                "properties": {"horse_id": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dust_cloud",
            "description": "Read the spinning dust cloud: incumbents, drafts, permits, whether a backtest or season line is readable, the season brief, and pending promotions. Read only. Does not start a season or open live.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compose_dust",
            "description": "Turn one sentence into a dust-cloud draft on Pulse. Computable text stays a draft. Unknown formulas are filed and do not race. Does not open live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "sleeve_id": {"type": "string"},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_dust_link",
            "description": "Fetch a URL summary onto the dust cloud. If the fetch fails, record an explicit failure. Do not permit it until the summary is filled in. Does not open live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "sleeve_id": {"type": "string"},
                },
                "required": ["url", "sleeve_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "complete_dust",
            "description": "Fill in a failed dust-cloud summary so a human may permit it. Does not grant by itself.",
            "parameters": {
                "type": "object",
                "properties": {
                    "dust_id": {"type": "string"},
                    "text": {"type": "string"},
                    "source": {"type": "string"},
                },
                "required": ["dust_id", "text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "permit_dust",
            "description": "Permit one dust row into the catalog after the user explicitly 准许. Refuses when the link summary failed and is still empty. Unknown formulas still do not race. Does not open live.",
            "parameters": {
                "type": "object",
                "properties": {"dust_id": {"type": "string"}},
                "required": ["dust_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "request_dust_promote",
            "description": "Ask to promote a dust row that already has a readable backtest or season line. Stays pending until confirm. Does not place it on the board early and does not open live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "dust_id": {"type": "string"},
                    "origin": {"type": "string"},
                },
                "required": ["dust_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "confirm_dust_promote",
            "description": "Confirm a pending dust promotion onto the board. Same state as Spinning. Does not freeze trading and does not open live.",
            "parameters": {
                "type": "object",
                "properties": {"dust_id": {"type": "string"}},
                "required": ["dust_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_dust_promote",
            "description": "Cancel a pending dust promotion so neither Pulse nor Spinning still shows it as waiting.",
            "parameters": {
                "type": "object",
                "properties": {"dust_id": {"type": "string"}},
                "required": ["dust_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_pending_asteroids",
            "description": "List unconfirmed hypothesis asteroids waiting for pulse confirmation before backtest or promotion. Prefer names in the reply.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "confirm_asteroids",
            "description": "Confirm one or more pending asteroids by id or name so they may enter backtest or promotion. Does not require opening Spinning cards. Returns confirmed, still_pending, backtest_slots_left, pending_n, and a frozen Chinese reply.",
            "parameters": {
                "type": "object",
                "properties": {
                    "asteroid_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["asteroid_ids"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "assembly_limits_status",
            "description": "Show current assembly caps and usage: formulas per factor, new asteroids per sleeve per round, unconfirmed pending, backtests per round, open formula proposals.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_assembly_limit",
            "description": "Propose raising one assembly cap. Does not change the cap until the user grants. Recursive Self-Improvement and the outer loop cannot raise caps themselves.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {
                        "type": "string",
                        "enum": [
                            "formulas_per_factor",
                            "new_asteroids_per_sleeve_round",
                            "unconfirmed_pending_max",
                            "backtests_per_round",
                            "formula_proposals_open",
                        ],
                    },
                    "to": {"type": "integer"},
                    "reason": {"type": "string"},
                    "limit_id": {"type": "string"},
                },
                "required": ["key", "to"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grant_assembly_limit",
            "description": "Grant a proposed assembly-cap raise for this session. Only when the user explicitly 准许. Subagents and Grok Bot cannot grant. Does not open live.",
            "parameters": {
                "type": "object",
                "properties": {"limit_id": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reject_assembly_limit",
            "description": "Reject a proposed assembly-cap raise and keep the old cap. Call when the user refuses, cancels, or says keep the current limit. Marks the proposal rejected so a later 准许 cannot raise it by accident.",
            "parameters": {
                "type": "object",
                "properties": {"limit_id": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "queue_grokbot",
            "description": "Legacy paper queue. Grok Bot planet research is folded. Prefer propose_self_improve for the whole-agent loop. Never sends live keys.",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["research", "improve", "validate"]},
                    "asteroid_id": {"type": "string"},
                },
                "required": ["kind"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "risk_status",
            "description": "Kill switch status.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "trip_kill",
            "description": "Refused on the execution beat. Kill, limits, live, and orders stay unreachable from this turn.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "backtest_asteroid",
            "description": "Walk-forward backtest one asteroid vs the sleeve champion (seed RSI(14)). Does not place fills or open live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "asteroid_id": {"type": "string"},
                    "window": {"type": "string", "description": "1m/3m/6m/1y/2y/ytd/max"},
                    "start": {"type": "string", "description": "YYYY-MM-DD"},
                    "end": {"type": "string", "description": "YYYY-MM-DD"},
                    "style": {"type": "string", "enum": ["conservative", "aggressive"]},
                    "stop_loss_pct": {"type": "number"},
                    "take_profit_pct": {"type": "number"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember",
            "description": "Write a long-term pulse memory the agent should recall later.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recall",
            "description": "List long-term pulse memories.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_agenda",
            "description": "Optional visible plan for multi-step research: goal, steps, which tool layer. Not required for simple Q&A. Mix workspace tools with ledger verbs. Season and grant stay atomic. Kill/live/limits stay off the plan. One user turn, not overnight cron.",
            "parameters": {
                "type": "object",
                "properties": {
                    "goal": {"type": "string"},
                    "steps": {
                        "type": "array",
                        "maxItems": MAX_STEPS,
                        "items": {
                            "type": "object",
                            "properties": {
                                "tool": {"type": "string", "enum": list(AGENDA_TOOLS)},
                                "detail": {"type": "string"},
                            },
                            "required": ["tool"],
                        },
                    },
                },
                "required": ["steps"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_knowledge",
            "description": "Expand one sleeve knowledge card: family rules, mining notes, plan, lessons, and walk-forward summaries. Catalog only if sleeve_id is omitted. Never returns the walk-forward packet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "description": "crypto_spot, us_equity, or us_future"},
                    "asteroid_id": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_archive",
            "description": "List-search archives, pinned coaching, and session titles. Returns cards. Never returns the walk-forward packet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "asteroid_id": {"type": "string"},
                    "factor_id": {"type": "string"},
                    "sleeve_id": {"type": "string"},
                    "reason": {"type": "string", "description": "Failure reason code or the Chinese label, e.g. 时段留出未击败 RSI(14)"},
                    "backtest_id": {"type": "string", "description": "Walk-forward package id"},
                    "q": {"type": "string", "description": "Free-text over coaching, session titles, and notes"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "diagnose_tape",
            "description": "Diagnose one research archive: ok, missing, or unqualified. Use when the user asks 盘口怎么了 / 档案合格吗 / 为何没续上. Returns frozen Chinese in reply. Do not recite protocol keys. Not a research panel. Does not invent bars.",
            "parameters": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string", "description": "Ticker such as SPY, MES, BTCUSDT"},
                    "sleeve_id": {
                        "type": "string",
                        "description": "crypto_spot, us_equity, or us_future",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "warehouse_audit",
            "description": "Read-only datawarehouse health audit: inspects local latest bar dates, native VWAP coverage ratio, stale reconcilable overlay gap counts, and recent gap logs across all sleeves or one specified sleeve. Never pulls remote data, never places orders, never opens mainnet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {
                        "type": "string",
                        "enum": ["crypto_spot", "us_equity", "us_future"],
                        "description": "Optional sleeve filter; omit to inspect all three sleeves.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "maintain_warehouse",
            "description": "Refresh and heal the local datawarehouse via market-data channels only: action='sync' extends local tapes and reconciles overlay; action='backfill_vwap' fills missing native VWAP/turnover without altering existing OHLCV; action='reconcile_overlay' settles stale gap flags against verified local daily bars without modifying append-only gap logs. Never places orders, never opens mainnet, never fabricates bars.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["sync", "backfill_vwap", "reconcile_overlay"],
                        "description": "Warehouse maintenance action to run.",
                    },
                    "sleeve_id": {
                        "type": "string",
                        "enum": ["crypto_spot", "us_equity", "us_future"],
                        "description": "Optional target sleeve.",
                    },
                    "symbols": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional explicit ticker list (used by backfill_vwap).",
                    },
                    "limit_symbols": {
                        "type": "integer",
                        "description": "Max number of symbols to process (default 20).",
                    },
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forget",
            "description": "Delete one long-term pulse memory by id.",
            "parameters": {
                "type": "object",
                "properties": {"memory_id": {"type": "integer"}},
                "required": ["memory_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_watch",
            "description": "Add a quote symbol to the matching sleeve watchlist. Crypto pairs stay on crypto_spot, US tickers on us_equity, index futures on us_future. Cross-sleeve adds are rejected. Quotes only, not a new factor.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string"},
                    "symbol": {"type": "string"},
                },
                "required": ["sleeve_id", "symbol"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_watch",
            "description": "Remove a custom watchlist symbol. Seed names stay.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string"},
                    "symbol": {"type": "string"},
                },
                "required": ["sleeve_id", "symbol"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_self_improve",
            "description": "Wake whole-agent Recursive Self-Improvement: diagnose gaps, quote resources, request permissions. Does not start until the user grants. Default mode is global (all three asset lines). Never enables live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "mode": {"type": "string", "enum": ["thrifty", "chunked", "global"]},
                    "sleeve_id": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grant_self_improve",
            "description": "Grant a proposed Recursive Self-Improvement stage. Diagnoses bottlenecks, runs granted quant steps, writes lessons the next wake must read. Cannot disable kill, raise limits, divert funds, patch risk, or enable live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "stage_id": {"type": "string"},
                    "scopes": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "self_improve_briefing",
            "description": "Latest Recursive Self-Improvement stage briefing: bottleneck, what changed, remaining gaps, next agent step, next human step, memories written.",
            "parameters": {
                "type": "object",
                "properties": {"stage_id": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_coaching",
            "description": "Write down a lesson harvested from the user's praise or debugging talk. Harvest already auto-pins corrections; this is a backup restatement.",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["preference", "process", "constraint", "decision"]},
                    "body": {"type": "string"},
                },
                "required": ["body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pin_coaching",
            "description": "Pin a proposed coaching row so it loads into every later pulse turn. Only when the user asked to keep it.",
            "parameters": {
                "type": "object",
                "properties": {"coaching_id": {"type": "integer"}},
                "required": ["coaching_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "retire_coaching",
            "description": "Retire a coaching row so it no longer loads into the system prompt.",
            "parameters": {
                "type": "object",
                "properties": {"coaching_id": {"type": "integer"}},
                "required": ["coaching_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_path",
            "description": "Read a file or directory. Workspace first, then the repo. Does not write.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_workspace",
            "description": "Write a note under data/workspace. Needs workspace_write grant. Cannot write src, risk, or the formula catalog.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_workspace",
            "description": "Replace one unique string in a workspace file. Needs workspace_write grant.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old": {"type": "string"},
                    "new": {"type": "string"},
                },
                "required": ["path", "old", "new"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grep_workspace",
            "description": "Search workspace or repo text. Read only.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "glob": {"type": "string"},
                    "zone": {"type": "string", "enum": ["workspace", "repo"]},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Run a shell command with cwd fixed to data/workspace. Needs shell grant. Network commands need network grant. Cannot impersonate a season.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the public web. Needs network grant. Use for published rules, not invented formulas.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "Fetch one http(s) URL. Needs network grant.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_repo",
            "description": "Write a repo file after a repo_patch grant. Frozen risk/live/operator paths stay denied. Formula catalog still needs a published source.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ask_user",
            "description": "Stop and ask the user when a constraint is missing. Do not guess sleeve mix, fees, or live.",
            "parameters": {
                "type": "object",
                "properties": {"question": {"type": "string"}},
                "required": ["question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "note_check",
            "description": "Split this turn into 弄清 or 动手 items. Not a tool list. Call again to revise. Do not put the reply here.",
            "parameters": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "maxItems": 8,
                        "items": {
                            "type": "object",
                            "properties": {
                                "kind": {"type": "string", "enum": ["弄清", "动手"]},
                                "what": {"type": "string"},
                            },
                            "required": ["kind", "what"],
                        },
                    }
                },
                "required": ["items"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "note_evidence",
            "description": "Write what this turn is checking, in the model's own words. Amounts must already be in a tool result. Not a tool list.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "note_reading",
            "description": "Explain what the tools showed. Amounts must already be in a tool result. Can revise the check. Execution waits until this exists. Not the user-facing reply.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "kind": {"type": "string", "enum": ["弄清", "动手"]},
                                "what": {"type": "string"},
                            },
                            "required": ["kind", "what"],
                        },
                    },
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "audit_honesty",
            "description": "Code-owned honesty checklist: fees, next-bar clock, warmup, embargo, tape, sentiment, sleeve mix. Call before a season or after a backtest. Gaps stay gaps.",
            "parameters": {
                "type": "object",
                "properties": {
                    "asteroid_id": {"type": "string"},
                    "sleeve_id": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_capabilities",
            "description": "Request workspace_write, shell, network, or repo_patch. Does not start until the user grants. Frozen kernel stays denied.",
            "parameters": {
                "type": "object",
                "properties": {
                    "scopes": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["scopes"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grant_capabilities",
            "description": "Grant proposed workspace/shell/network/repo_patch scopes. Only when the user explicitly 准许. Grok Bot cannot grant.",
            "parameters": {
                "type": "object",
                "properties": {
                    "grant_id": {"type": "string"},
                    "scopes": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "spawn_worker",
            "description": "Spawn a restricted subagent (research/verify/fetch/review). Cannot grant, kill, season, write the repo, or nest workers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["research", "verify", "fetch", "review"]},
                    "goal": {"type": "string"},
                    "tier": {
                        "type": "string",
                        "enum": ["auto", "fast", "default", "reasoning"],
                        "description": "模型档位：auto 按难易自动分流；轻量抓取核验用 fast，复杂投研审计用 reasoning",
                    },
                },
                "required": ["goal"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "verify_page",
            "description": "HTTP-check a page (title, excerpt, optional expect). Local always; remote needs network. Not Playwright. Does not open live.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "expect": {"type": "string"},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_image",
            "description": "Read a workspace image. attach=true puts a data URL into the next model call. Repo/risk files stay metadata-only denied.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "attach": {"type": "boolean"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_plugin",
            "description": "Propose a workspace .py plugin. Does not run until the user grants. Frozen kernel stays denied. Not an outbound MCP/skill.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "command": {"type": "string"},
                    "note": {"type": "string"},
                },
                "required": ["name", "command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grant_plugin",
            "description": "Grant a proposed workspace plugin. Only when the user explicitly 准许. Grok Bot cannot grant.",
            "parameters": {
                "type": "object",
                "properties": {"plugin_id": {"type": "string"}},
                "required": ["plugin_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plugin_call",
            "description": "Run a granted workspace plugin with JSON stdin. Needs a prior human grant. No overnight cron.",
            "parameters": {
                "type": "object",
                "properties": {
                    "plugin_id": {"type": "string"},
                    "payload": {"type": "object"},
                },
                "required": ["plugin_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_external",
            "description": "Propose an outbound skill or MCP tool (not a workspace .py plugin, not inbound Pulsar MCP). Does not run until the user grants. Same permission already granted this session is returned as already_granted.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "kind": {"type": "string", "enum": ["skill", "mcp"]},
                    "entry": {
                        "type": "string",
                        "description": "Skill runner key, or MCP HTTP endpoint URL.",
                    },
                    "description": {"type": "string"},
                    "permission": {"type": "string"},
                    "note": {"type": "string"},
                },
                "required": ["name", "kind", "entry"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grant_external",
            "description": "Grant a proposed outbound skill/MCP tool. Only when the user explicitly 准许. Grok Bot cannot grant.",
            "parameters": {
                "type": "object",
                "properties": {
                    "external_id": {"type": "string"},
                    "name": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "external_call",
            "description": "Call a granted outbound skill or MCP tool by id or name. Ungranted tools stay blocked. Granted tools are also injected into the live tool list by name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "external_id": {"type": "string"},
                    "name": {"type": "string"},
                    "payload": {"type": "object"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "explore_alpha_dsl",
            "description": "Sandbox-test a safe causal Alpha DSL expression on one sleeve with strict DSR, OOS RankIC, 2x cost stress, and causal regime checks. Never places fills, never opens mainnet, never auto-promotes. Deduplicates via experiment_cache.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "expr": {"type": "string", "description": "Safe causal Alpha DSL expression, e.g. ts_zscore(ts_delta(close, 5) / (atr(14) + 1e-6), 20)."},
                    "hypothesis": {"type": "string"},
                    "symbol": {"type": "string"},
                    "entry": {"type": "number"},
                    "exit": {"type": "number"},
                    "zscore_window": {"type": "integer"},
                    "hold": {"type": "boolean"},
                    "as_of": {"type": "string", "description": "Optional YYYY-MM-DD or ISO cutoff; clamped by any locked session cutoff."},
                    "dsr_min": {"type": "number"},
                },
                "required": ["sleeve_id", "expr"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "screen_universe_alpha",
            "description": "Pure local offline-sandbox batch screening of a single-symbol causal Alpha DSL expression across a sleeve universe (stratified 3x3 liquidity x volatility sample, full local pool, or explicit symbols) with PIT membership filtering. Never places fills, never opens mainnet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "expr": {"type": "string", "description": "Single-symbol causal Alpha DSL expression (time-series ts_* operators only; no cs_*)."},
                    "hypothesis": {"type": "string"},
                    "sample_size": {"type": "integer", "description": "Representative sample size for stratified screening (default 15)."},
                    "mode": {"type": "string", "enum": ["stratified", "all", "symbols"]},
                    "symbols": {"type": "array", "items": {"type": "string"}},
                    "exclude_watchlist": {"type": "boolean"},
                    "entry": {"type": "number"},
                    "exit": {"type": "number"},
                    "zscore_window": {"type": "integer"},
                    "hold": {"type": "boolean"},
                    "as_of": {"type": "string", "description": "Optional YYYY-MM-DD or ISO cutoff; clamped by any locked session cutoff."},
                    "dsr_min": {"type": "number"},
                },
                "required": ["sleeve_id", "expr"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_dsl_freeze",
            "description": "Propose a passed Alpha DSL sandbox experiment for human review into catalog_horses (status=proposed). Rejects any experiment that did not pass strict validation. Never auto-grants or places fills.",
            "parameters": {
                "type": "object",
                "properties": {
                    "experiment_id": {"type": "string"},
                    "name": {"type": "string"},
                    "hypothesis": {"type": "string"},
                },
                "required": ["experiment_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "explore_cross_sectional",
            "description": "Sandbox-test a 2D cross-sectional Alpha DSL expression on a multi-symbol sleeve panel with PIT tradable mask, turnover buffer zone, DSR, OOS RankIC, and 2x cost stress. Never places fills or opens mainnet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "expr": {"type": "string", "description": "2D Alpha DSL expression, e.g. cs_rank(ts_pct_change(close, 20))."},
                    "hypothesis": {"type": "string"},
                    "as_of": {"type": "string"},
                    "rebalance_every": {"type": "integer"},
                    "top_q": {"type": "number"},
                    "hold_q": {"type": "number"},
                    "weight_mode": {"type": "string", "enum": ["equal", "inv_vol"]},
                    "max_symbols": {
                        "type": "integer",
                        "description": "Optional max liquid symbols cap for cross-sectional panel (default full pool).",
                    },
                    "dsr_min": {"type": "number"},
                },
                "required": ["sleeve_id", "expr"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "portfolio_risk_summary",
            "description": "Read-only portfolio manager check: correlation matrix and causal volatility-target weights with strategy/symbol/sleeve caps. Never touches kill, limits, or mainnet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "style": {"type": "string", "enum": ["conservative", "aggressive"]},
                    "use_user_preferences": {"type": "boolean"},
                },
                "required": ["sleeve_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_research_loop",
            "description": "Run the 6-state autonomous research loop (HYPOTHESIZE->IMPLEMENT->EVALUATE->CRITIQUE->BRANCH->PROMOTE_GATE) with isolated auditor, DurableRun checkpoints, and human-review proposals only. Never places orders or opens mainnet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "eval_mode": {"type": "string", "enum": ["auto", "single", "cross_sectional"]},
                    "max_experiments": {"type": "integer"},
                    "max_generations": {"type": "integer"},
                    "as_of": {"type": "string"},
                    "run_id": {"type": "string"},
                    "resume": {"type": "boolean"},
                    "use_user_preferences": {"type": "boolean"},
                    "style": {"type": "string", "enum": ["conservative", "aggressive"]},
                },
                "required": ["sleeve_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "train_rolling_model",
            "description": "Train and strictly out-of-sample evaluate a walk-forward purged/embargoed rolling ML/DL model (ridge, gbdt, torch_conv1d, torch_gru) on Alpha DSL features with CausalScaler fitted only per training fold. Never places fills or opens mainnet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "feature_exprs": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Up to 12 causal Alpha DSL expressions.",
                    },
                    "model_type": {"type": "string", "enum": ["ridge", "gbdt", "torch_conv1d", "torch_gru"]},
                    "eval_mode": {"type": "string", "enum": ["auto", "single", "cross_sectional"]},
                    "hypothesis": {"type": "string"},
                    "symbol": {"type": "string"},
                    "symbols": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional explicit symbol list for multi-symbol single-batch (up to 12) or cross-sectional training.",
                    },
                    "max_symbols": {
                        "type": "integer",
                        "description": "Optional max liquid symbols cap for cross-sectional panel (default full pool).",
                    },
                    "sample_size": {
                        "type": "integer",
                        "description": "Optional stratified sample size for single-symbol batch rolling ML (up to 12 symbols).",
                    },
                    "as_of": {"type": "string"},
                    "label_horizon": {"type": "integer"},
                    "purge_bars": {"type": "integer"},
                    "embargo_bars": {"type": "integer"},
                    "min_train_bars": {"type": "integer"},
                    "test_bars": {"type": "integer"},
                    "rolling_mode": {"type": "string", "enum": ["expanding", "rolling"]},
                    "rebalance_every": {"type": "integer"},
                    "top_q": {"type": "number"},
                    "hold_q": {"type": "number"},
                    "weight_mode": {"type": "string", "enum": ["equal", "inv_vol"]},
                    "dsr_min": {"type": "number"},
                },
                "required": ["sleeve_id", "feature_exprs"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mine_literature_hypotheses",
            "description": "Mine quantitative finance papers from ArXiv (requires network capability) or local offline abstracts, enforce strict PIT published_at <= as_of filtering, store non-promotable notes in sputnik_intel, and translate into validated Alpha DSL hypotheses (optionally screening via run_research_loop). Never places fills or opens mainnet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "eval_mode": {"type": "string", "enum": ["auto", "single", "cross_sectional"]},
                    "categories": {"type": "array", "items": {"type": "string"}},
                    "limit": {"type": "integer"},
                    "as_of": {"type": "string"},
                    "local_abstracts": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "summary": {"type": "string"},
                                "published_at": {"type": "string"},
                                "url": {"type": "string"},
                            },
                        },
                    },
                    "run_loop": {"type": "boolean"},
                    "max_experiments": {"type": "integer"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_agent_evals",
            "description": "Run the offline sandbox agent benchmark suites across kernel (E1–E5), behavior (B1–B4), or all (9 cases). Never touches mainnet, orders, or live tape.",
            "parameters": {
                "type": "object",
                "properties": {
                    "layer": {"type": "string", "enum": ["kernel", "behavior", "all"]},
                    "suites": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": [
                                "crash_recovery",
                                "lookahead_traps",
                                "noise_rejection",
                                "planted_alpha_and_branch",
                                "efficiency_and_hygiene",
                                "preference_steering",
                                "negative_memory_avoidance",
                                "anti_sycophancy_guard",
                                "multi_turn_tool_discipline",
                            ],
                        },
                    },
                    "persist": {"type": "boolean"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "oms_execution_status",
            "description": "Read-only summary of PaperFirstOMS orders, maker fill ratio, partial fills, cancelled/expired counts, and slippage drift for a sleeve. Never places orders or opens mainnet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "limit": {"type": "integer"},
                },
                "required": ["sleeve_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reconcile_and_slippage_check",
            "description": "Read-only reconciliation between local OMS fills and ledger snapshot plus slippage drift report. Never edits ledger, places orders, or opens mainnet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "window_fills": {"type": "integer"},
                },
                "required": ["sleeve_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "canary_readiness_check",
            "description": "Read-only 6-gate canary readiness inspection for one or all sleeves (forward days, net return/Sharpe, drawdown, slippage drift, reconciliation, 1%-5% cap). Never opens mainnet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "canary_alloc_pct": {"type": "number"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_sandbox_reset",
            "description": "只读预览并报备重置第二沙箱模拟账：列出将被归档并清空的冻结策略、模拟单笔数与当前盈亏/现金，绝不删除任何数据，等待用户明确准许。",
            "parameters": {
                "type": "object",
                "properties": {
                    "sleeve_id": {"type": "string", "enum": ["crypto_spot", "us_equity", "us_future"]},
                    "asteroid_id": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grant_sandbox_reset",
            "description": "仅在用户明确说准许重置或确认重置后执行：先将目标第二沙箱模拟单与摘要归档留证并写 SHA-256 与不可变审计，再清空对应第二沙箱模拟单并重算账本。外环与子代理无权调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "proposal_id": {"type": "string"},
                },
                "required": [],
            },
        },
    },
]


class PulseAgent:
    _retry_backoff_base: float = 0.8

    def __init__(
        self,
        runtime: Any,
        endpoint: LlmEndpoint,
        *,
        tools: list[dict[str, Any]] | None = None,
        max_rounds: int | None = None,
        worker: bool = False,
        usage_role: str = "pulse",
        usage_tier: str = "default",
    ) -> None:
        self.runtime = runtime
        self.endpoint = endpoint
        self.tools = tools if tools is not None else TOOLS
        self.max_rounds_override = max_rounds
        self.worker = worker
        self.usage_role = str(usage_role or "pulse")
        self.usage_tier = str(usage_tier or "default")
        self._images: list[str] = []
        self._current_groups: set[str] | None = None
        self._last_complete_usage: dict[str, int] | None = None

    def converse(self, text: str, asteroid_id: str | None = None) -> dict[str, Any]:
        result: dict[str, Any] | None = None
        for event in self.converse_events(text, asteroid_id):
            if event.get("type") == "done":
                result = event.get("result")
        if not result:
            raise RuntimeError("empty_model_reply")
        return result

    def converse_events(
        self,
        text: str,
        asteroid_id: str | None = None,
        history: list[dict[str, Any]] | None = None,
        memories: list[dict[str, Any]] | None = None,
        coaching: list[dict[str, Any]] | None = None,
        summary: str | None = None,
        summary_until: int = 0,
        unfinished: str | None = None,
        goal: dict[str, Any] | None = None,
        session_id: str | None = None,
        pre_compacted: bool = False,
        pre_flushed_n: int = 0,
        summarizer: Callable[[str, list[dict[str, Any]]], str | None] | None = None,
        recalled_memories: list[dict[str, Any]] | None = None,
        locked_as_of: str | None = None,
    ):
        budget_info = self._context_budget()
        budget = int(budget_info["budget_chars"])
        budget_tokens = int(budget_info["budget_tokens"])
        budget_model = str(budget_info["model"] or self.endpoint.model or "")
        pulse_rounds, pulse_seconds = self._pulse_limits()
        started = time.monotonic()
        active_summarizer = summarizer
        if active_summarizer is None and self.endpoint.api_key and chat_ready(self.endpoint.base_url):
            active_summarizer = make_llm_summarizer(self.endpoint)
        active_sid = session_id or getattr(self.runtime, "_chat_session_id", None)
        fold_tracker = FoldTracker(
            getattr(self.runtime, "db", None),
            session_id=active_sid,
            asteroid_id=asteroid_id,
            enabled=not self.worker,
            compacted=bool(pre_compacted),
            flushed_n=max(0, int(pre_flushed_n or 0)),
        )

        text_summary, context_until, recent = fold_history(
            list(history or []),
            summary or "",
            summary_until,
            budget_chars=budget,
            summarizer=active_summarizer,
            on_fold=fold_tracker.on_fold,
        )
        pending_note = str(unfinished or "").strip()
        goal_box = goal if isinstance(goal, dict) else None
        called_tools: set[str] = set()
        agenda: dict[str, Any] | None = None

        def _live_goal() -> dict[str, Any] | None:
            live_goal = goal_box
            getter = getattr(self.runtime, "goal_status", None)
            if callable(getter):
                try:
                    live = getter()
                    if isinstance(live, dict) and isinstance(live.get("goal"), dict):
                        live_goal = live.get("goal")
                except Exception:  # noqa: BLE001
                    pass
            return live_goal

        def _locked_cutoff() -> str | None:
            live = _live_goal()
            from_goal = extract_goal_cutoff(live)
            rt_lock = getattr(self.runtime, "locked_as_of", None)
            from_rt = None
            if callable(rt_lock):
                try:
                    from_rt = rt_lock(session_id=active_sid, goal=live)
                except Exception:  # noqa: BLE001
                    from_rt = None
            base_lock = clamp_as_of(from_goal, locked_cutoff=from_rt)
            return clamp_as_of(locked_as_of, locked_cutoff=base_lock) if locked_as_of else base_lock

        def _runtime_signals() -> tuple[bool, bool, bool]:
            has_ext = False
            reg = getattr(self.runtime, "external_tools", None)
            if reg is not None and not self.worker:
                try:
                    has_ext = bool(reg.granted_tool_schemas(set()))
                except Exception:  # noqa: BLE001
                    has_ext = False
            has_dust = False
            try:
                dust_fn = getattr(self.runtime, "dust_public", None)
                if callable(dust_fn):
                    dust_data = dust_fn()
                    if isinstance(dust_data, dict):
                        has_dust = bool(dust_data.get("drafts") or dust_data.get("pending_promotions"))
            except Exception:  # noqa: BLE001
                has_dust = False
            has_si = False
            try:
                db = getattr(self.runtime, "db", None)
                if db is not None and hasattr(db, "last_self_improve_stage"):
                    has_si = bool(
                        db.last_self_improve_stage("proposed")
                        or db.last_self_improve_stage("running")
                    )
            except Exception:  # noqa: BLE001
                has_si = False
            return has_ext, has_dust, has_si

        has_ext_init, has_dust_init, has_si_init = _runtime_signals()

        def _compute_groups() -> set[str]:
            return select_active_groups(
                text=text,
                history=recent,
                asteroid_id=asteroid_id,
                goal=_live_goal(),
                called_tools=called_tools,
                agenda=agenda,
                has_external=has_ext_init,
                has_pending_dust=has_dust_init,
                has_active_self_improve=has_si_init,
            )

        active_groups = _compute_groups()
        self._current_groups = active_groups

        if recalled_memories is not None:
            recalled_list = list(recalled_memories)
        elif not self.worker:
            mem_idx = getattr(self.runtime, "memory_index", None)
            recalled_list = recall_cross_session(
                mem_idx,
                query=text,
                current_session_id=active_sid,
                sleeve_id=sleeve_from_asteroid_id(asteroid_id),
                as_of=_locked_cutoff(),
                regime_fn=getattr(self.runtime, "_current_regime_tag", None),
                champion_fn=getattr(self.runtime, "_current_champion_id", None),
                limit=4,
            )
        else:
            recalled_list = []

        def rebuild_system(ctx: dict[str, Any] | None = None) -> str:
            return self._system(
                asteroid_id,
                memories,
                text_summary,
                coaching,
                context=ctx,
                worker=self.worker,
                unfinished=pending_note,
                goal=_live_goal(),
                active_groups=active_groups,
                recalled_memories=recalled_list,
            )

        usage_total: dict[str, int] = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
        usage_audited = False

        def _record_usage_audit() -> None:
            nonlocal usage_audited
            if usage_audited or usage_total["total_tokens"] <= 0:
                return
            usage_audited = True
            self.runtime.db.audit(
                "llm",
                "usage",
                {
                    "provider": self.endpoint.provider,
                    "model": self.endpoint.model,
                    "prompt_tokens": usage_total["prompt_tokens"],
                    "completion_tokens": usage_total["completion_tokens"],
                    "total_tokens": usage_total["total_tokens"],
                    "role": self.usage_role,
                    "tier": self.usage_tier,
                },
            )

        try:
            system = rebuild_system()
            overhead = len(system) + len(text) + 2000
            tightened, tightened_until, tightened_recent = fold_history(
                recent,
                text_summary,
                context_until,
                budget_chars=budget,
                overhead_chars=overhead,
                summarizer=active_summarizer,
                on_fold=fold_tracker.on_fold,
            )
            if tightened != text_summary or len(tightened_recent) != len(recent):
                text_summary = tightened
                context_until = tightened_until
                recent = tightened_recent
                system = rebuild_system()
            messages: list[dict[str, Any]] = [
                {"role": "system", "content": system},
            ]
            for item in recent:
                role = item.get("role")
                content = str(item.get("content") or "").strip()
                if role in {"user", "assistant"} and content:
                    messages.append({"role": role, "content": content})
            messages.append({"role": "user", "content": text})
            last_tool = "overview"
            last_data: Any = None
            seen_business_tool = False
            trace: list[dict[str, Any]] = []
            chain = ThoughtChain(
                text,
                history_user_texts=[
                    str(item.get("content") or "")
                    for item in recent
                    if item.get("role") == "user"
                ],
            )

            def _measure_context() -> dict[str, Any]:
                snap = manage_context(
                    messages,
                    budget,
                    model=budget_model,
                    budget_tokens=budget_tokens,
                    history_compacted=fold_tracker.compacted,
                    flushed_n=fold_tracker.flushed_n,
                )
                if snap.get("compacted"):
                    fold_tracker.compacted = True
                snap["recalled_n"] = len(recalled_list)
                snap["active_groups"] = sorted(active_groups)
                return snap

            ctx: dict[str, Any] = _measure_context()
            messages[0]["content"] = rebuild_system(ctx)
            rounds = 0
            max_rounds = pulse_rounds
            idle_empty_streak = 0
            repeat_sig: str | None = None
            repeat_fp: str | None = None
            repeat_streak = 0
            while rounds < max_rounds:
                if time.monotonic() - started > pulse_seconds:
                    raise RuntimeError("tool_loop_exceeded")
                rounds += 1
                active_groups = _compute_groups()
                self._current_groups = active_groups
                ctx = _measure_context()
                messages[0]["content"] = rebuild_system(ctx)
                message: dict[str, Any] | None = None
                streamed_thought = False
                for event in self._complete_stream(messages):
                    if event.get("type") == "thought":
                        streamed_thought = True
                        chunk = str(event.get("text") or "")
                        if chunk:
                            trace.append({"kind": "thought", "text": chunk})
                            yield event
                    elif event.get("type") == "message":
                        message = event.get("message") or {}
                        step_usage = parse_llm_usage(
                            event.get("usage")
                            if event.get("usage") is not None
                            else (message.get("usage") if isinstance(message, dict) else None)
                        )
                        _merge_usage(usage_total, step_usage)
                if message is None:
                    raise RuntimeError("empty_model_reply")
                thought = _thought(message)
                if thought and not streamed_thought:
                    trace.append({"kind": "thought", "text": thought})
                    yield {"type": "thought", "text": thought}
                calls = message.get("tool_calls") or []
                scratch = (message.get("content") or "").strip()
                if calls and scratch and not thought and not streamed_thought:
                    trace.append({"kind": "thought", "text": scratch})
                    yield {"type": "thought", "text": scratch}
                if not calls:
                    if agenda and pending_count(agenda):
                        # 只催计划不调工具：计入空转，到阈值就停，不无限 continue。
                        idle_empty_streak += 1
                        if idle_empty_streak >= IDLE_EMPTY_LIMIT:
                            raise RuntimeError("empty_model_reply")
                        messages.append({"role": "assistant", "content": scratch})
                        nudge = _agenda_nudge(agenda)
                        messages.append({"role": "user", "content": nudge})
                        yield {"type": "thought", "text": nudge + "\n"}
                        continue
                    if not scratch:
                        raise RuntimeError("empty_model_reply")
                    idle_empty_streak = 0
                    held = chain.hold_reply()
                    if held:
                        messages.append({"role": "assistant", "content": scratch})
                        messages.append({"role": "user", "content": held})
                        trace.append({"kind": "thought", "text": held})
                        yield {"type": "thought", "text": held + "\n"}
                        continue
                    reply = sanitize_reply_markdown(scratch)
                    if not reply:
                        raise RuntimeError("empty_model_reply")
                    rejected = chain.reject_reply(reply)
                    if rejected:
                        messages.append({"role": "assistant", "content": scratch})
                        messages.append({"role": "user", "content": rejected})
                        trace.append({"kind": "thought", "text": rejected})
                        yield {"type": "thought", "text": rejected + "\n"}
                        continue
                    self.runtime.db.audit(
                        "pulse",
                        last_tool,
                        {"text": text, "asteroid_id": asteroid_id, "model": self.endpoint.label},
                    )
                    _record_usage_audit()
                    yield {
                        "type": "done",
                        "result": {
                            "tool": last_tool,
                            "reply": reply,
                            "data": last_data,
                            "model": self.endpoint.label,
                            "trace": trace,
                            "agenda": agenda,
                            "context_summary": text_summary,
                            "context_until": context_until,
                            "context": ctx,
                            "recalled_n": len(recalled_list),
                            "active_groups": sorted(active_groups),
                            "usage": dict(usage_total),
                        },
                    }
                    return
                idle_empty_streak = 0
                normalized_calls = _normalize_tool_calls(calls, round_idx=rounds)
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": normalized_calls,
                }
                msg_extra = message.get("extra_content")
                if isinstance(msg_extra, dict) and msg_extra:
                    assistant_msg["extra_content"] = msg_extra
                if self.endpoint.provider == "deepseek":
                    reasoning_text = message.get("reasoning_content")
                    if isinstance(reasoning_text, str) and reasoning_text:
                        assistant_msg["reasoning_content"] = reasoning_text
                messages.append(assistant_msg)
                asked = False
                bounced = ""
                for call in normalized_calls:
                    name, args, call_id = _parse_call(call)
                    if name:
                        called_tools.add(name)
                    step_data: Any = None
                    beat = ""
                    public_args = _public_args(args)
                    trace.append({"kind": "tool", "name": name, "args": public_args})
                    yield {"type": "tool", "name": name, "args": public_args}

                    tool_name = name
                    tool_args = dict(args) if isinstance(args, dict) else {}
                    if tool_name in {
                        "search_archive",
                        "sputnik_context",
                        "membership_as_of",
                        "explore_alpha_dsl",
                        "screen_universe_alpha",
                        "explore_cross_sectional",
                        "run_research_loop",
                        "train_rolling_model",
                        "mine_literature_hypotheses",
                    }:
                        eff_as_of = clamp_as_of(tool_args.get("as_of"), locked_cutoff=_locked_cutoff())
                        if eff_as_of is not None:
                            tool_args["as_of"] = eff_as_of

                    def _dispatch(on_progress: Callable[[str], None] | None = None) -> Any:
                        return self.runtime.pulse_dispatch(
                            tool_name, tool_args, text, asteroid_id, on_progress=on_progress
                        )

                    if name == "submit_agenda" and not self.worker:
                        step_data, agenda, max_rounds = _take_agenda(
                            args, agenda, rounds, max_rounds, pulse_rounds
                        )
                    elif name in CHAIN_TOOLS:
                        step_data, beat = chain.apply(name, args)
                    elif agenda is not None:
                        denial = chain.block(name) if name in AGENDA_STATE_TOOLS else None
                        if denial is not None:
                            step_data = denial
                            beat = str(denial.get("detail") or "")
                        else:
                            expected = next_step(agenda)
                            if expected is None:
                                step_data = {"ok": False, "reason": "agenda_complete"}
                            elif name != expected.get("tool"):
                                step_data = {
                                    "ok": False,
                                    "reason": "agenda_next",
                                    "expected": expected.get("tool"),
                                    "called": name,
                                }
                            else:
                                if name in LONG_TOOLS:
                                    step_data = None
                                    for ev in iter_tool_heartbeats(_dispatch, tool=name):
                                        if ev.get("type") == "_result":
                                            step_data = ev.get("data")
                                        else:
                                            yield ev
                                else:
                                    step_data = _dispatch()
                                mark_done(agenda, name)
                                chain.observe(name, step_data, execution=name in AGENDA_STATE_TOOLS)
                    else:
                        denial = chain.block(name)
                        if denial is not None:
                            step_data = denial
                            beat = str(denial.get("detail") or "")
                        else:
                            if name in LONG_TOOLS:
                                step_data = None
                                for ev in iter_tool_heartbeats(_dispatch, tool=name):
                                    if ev.get("type") == "_result":
                                        step_data = ev.get("data")
                                    else:
                                        yield ev
                            else:
                                step_data = _dispatch()
                            chain.observe(name, step_data, execution=True)
                    if name not in CHAIN_TOOLS:
                        seen_business_tool = True
                        last_tool = name or last_tool
                        last_data = step_data
                    elif not seen_business_tool:
                        last_tool = name or last_tool
                        last_data = step_data
                    if beat:
                        trace.append({"kind": "thought", "text": beat})
                        yield {"type": "thought", "text": beat if beat.endswith("\n") else beat + "\n"}
                    sig = _tool_signature(name, args)
                    fp = _result_fingerprint(step_data)
                    if sig == repeat_sig and fp == repeat_fp:
                        repeat_streak += 1
                    else:
                        repeat_sig = sig
                        repeat_fp = fp
                        repeat_streak = 1
                    if repeat_streak >= IDLE_REPEAT_LIMIT:
                        raise RuntimeError("repeated_idle")
                    if name == "read_image" and isinstance(step_data, dict) and step_data.get("data_url"):
                        self._images.append(str(step_data["data_url"]))
                        self._images = self._images[-2:]
                    tool_msg: dict[str, Any] = {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "content": _compact(step_data, budget),
                    }
                    if name:
                        tool_msg["name"] = name
                    messages.append(tool_msg)
                    ctx = _measure_context()
                    if isinstance(step_data, dict) and step_data.get("ask_user"):
                        ambiguous = str(step_data.get("reason") or "") == "ambiguous"
                        question = sanitize_reply_markdown(str(step_data.get("question") or ""))
                        if ambiguous:
                            asked = True
                            break
                        held = chain.hold_reply()
                        if held:
                            bounced = held
                        else:
                            bounced = chain.reject_reply(question) or ""
                        if bounced:
                            chain.asked = False
                            break
                        asked = True
                        break
                if bounced:
                    messages.append({"role": "user", "content": bounced})
                    trace.append({"kind": "thought", "text": bounced})
                    yield {"type": "thought", "text": bounced + "\n"}
                    continue
                if asked:
                    raw_question = str((last_data or {}).get("question") or "")
                    question = sanitize_reply_markdown(raw_question) or "需要你补一句约束。"
                    self.runtime.db.audit(
                        "pulse",
                        last_tool,
                        {"text": text, "asteroid_id": asteroid_id, "model": self.endpoint.label},
                    )
                    _record_usage_audit()
                    yield {
                        "type": "done",
                        "result": {
                            "tool": last_tool,
                            "reply": question,
                            "data": last_data,
                            "model": self.endpoint.label,
                            "trace": trace,
                            "agenda": agenda,
                            "context_summary": text_summary,
                            "context_until": context_until,
                            "context": ctx,
                            "recalled_n": len(recalled_list),
                            "active_groups": sorted(active_groups),
                            "usage": dict(usage_total),
                        },
                    }
                    return
            raise RuntimeError("tool_loop_exceeded")
        finally:
            _record_usage_audit()
            self._current_groups = None

    def _system(
        self,
        asteroid_id: str | None,
        memories: list[dict[str, Any]] | None = None,
        summary: str | None = None,
        coaching: list[dict[str, Any]] | None = None,
        context: dict[str, Any] | None = None,
        worker: bool = False,
        unfinished: str | None = None,
        goal: dict[str, Any] | None = None,
        active_groups: set[str] | None = None,
        recalled_memories: list[dict[str, Any]] | None = None,
    ) -> str:
        focus = asteroid_id or "未对准"
        groups = set(ALL_GROUPS) if active_groups is None else set(active_groups)
        rows = []
        try:
            for row in board_packs(self.runtime.list_asteroids())[:24]:
                pin = "钉住" if row.get("pinned") else ""
                rows.append(f"{row.get('id')} {row.get('name')} {row.get('state')} {row.get('sleeve_id')} {pin}".strip())
        except Exception:  # noqa: BLE001
            rows = []
        catalog = "\n".join(rows) or BOARD_EMPTY_ZH
        notes = []
        for item in memories or []:
            title = str(item.get("title") or "").strip()
            body = str(item.get("body") or "").strip()
            if title or body:
                notes.append(f"- {title}: {body}" if title else f"- {body}")
        memory_block = "\n".join(notes) or "还没有长期记忆。"
        coaching_block = "\n".join(prompt_lines(coaching)) or "还没有钉住的调教。"
        lesson_block = ""
        if "self_improve" in groups:
            lesson_lines = []
            try:
                for row in self.runtime.db.list_self_improve_lessons(6):
                    text = str(row.get("lesson") or "").strip()
                    if text:
                        lesson_lines.append(f"- {text}")
            except Exception:  # noqa: BLE001
                lesson_lines = []
            lesson_block = "\n".join(lesson_lines) or "还没有递归自我改进教训。"
        summary_block = (summary or "").strip()
        summary_text = f"较早对话摘要：\n{summary_block}\n" if summary_block else ""
        capacity = context_prompt(context)
        capacity_text = f"{capacity}\n" if capacity else ""
        try:
            catalog_text = render_catalog(knowledge_catalog(self.runtime.db)) + "\n"
        except Exception:  # noqa: BLE001
            catalog_text = ""
        unfinished_text = ""
        if unfinished and str(unfinished).strip():
            unfinished_text = f"还有一句没做成，接着做：{str(unfinished).strip()}\n"
        goal_text = _goal_prompt(goal)
        recalled_text = format_recalled_memories(recalled_memories)
        dust_text = ""
        if worker or "factor_season" in groups:
            try:
                dust_text = spinning_brief(self.runtime.dust_public()) + "\n"
            except Exception:  # noqa: BLE001
                dust_text = "自转尘埃云：—\n"
        if worker:
            return (
                "你是 Pulsar 的脉冲子代理。只完成这一件，用简体中文。事实只能来自工具。\n"
                "不许准许、停机、开赛、改仓库、再派子代理、打开主网。目录外公式只许报备，不许自己准许。\n"
                f"{capacity_text}"
                f"{dust_text}"
                f"当前对准的小行星：{focus}。\n"
                f"钉住的调教：\n{coaching_block}\n"
            )
        rules_core = core_rules_block(catalog_text)
        rules_extra = group_rules_block(
            active_groups,
            dust_text=dust_text,
            assembly_block=assembly_prompt_block(),
        )
        lesson_section = (
            f"递归自我改进教训（下一阶段必须读，不许重复无效旋钮）：\n{lesson_block}"
            if "self_improve" in groups
            else ""
        )
        return (
            f"{rules_core}"
            f"{rules_extra}"
            f"{capacity_text}"
            f"{summary_text}"
            f"{unfinished_text}"
            f"{goal_text}"
            f"{recalled_text}"
            f"当前对准的小行星：{focus}。\n"
            f"棋盘上的小行星：\n{catalog}\n"
            f"钉住的调教：\n{coaching_block}\n"
            f"长期记忆：\n{memory_block}\n"
            f"{lesson_section}"
        )

    def _pulse_limits(self) -> tuple[int, float]:
        settings = getattr(self.runtime, "settings", None)
        rounds = int(getattr(settings, "pulsar_pulse_max_rounds", SHORT_ROUNDS) or SHORT_ROUNDS)
        if self.max_rounds_override is not None:
            rounds = int(self.max_rounds_override)
        seconds = float(getattr(settings, "pulsar_pulse_max_seconds", 600.0) or 600.0)
        return max(1, rounds), max(1.0, seconds)

    def _context_budget(self) -> dict[str, Any]:
        settings = getattr(self.runtime, "settings", None)
        return model_context_budget(self.endpoint.model, settings)

    def _context_chars(self) -> int:
        return int(self._context_budget()["budget_chars"])

    def _active_tools(self, active_groups: set[str] | None = None) -> list[dict[str, Any]]:
        """按需展开工具表；active_groups=None 时返回全量（含已准许外部 skill/MCP）保持兼容。"""
        groups = active_groups if active_groups is not None else self._current_groups
        base = filter_tools(self.tools, groups)
        registry = getattr(self.runtime, "external_tools", None)
        if registry is None or self.worker:
            return base
        if groups is not None and "workspace_external" not in groups:
            return base
        granted = registry.granted_tool_schemas(
            {str((item.get("function") or {}).get("name") or "") for item in base}
        )
        return merge_tools(base, granted)

    def _chat_temperature(self) -> float:
        """读取并钳位对话温度，默认 0.3。"""
        settings = getattr(self.runtime, "settings", None)
        raw = getattr(settings, "pulsar_chat_temperature", 0.3)
        try:
            temp = 0.3 if raw is None else float(raw)
        except (TypeError, ValueError):
            temp = 0.3
        if math.isnan(temp):
            temp = 0.3
        return max(0.0, min(1.0, temp))

    def _complete_body(self, messages: list[dict[str, Any]], stream: bool) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.endpoint.model,
            "temperature": self._chat_temperature(),
            "messages": self._with_images(messages),
            "tools": self._active_tools(),
            "stream": stream,
        }
        if self.endpoint.provider == "deepseek":
            body["thinking"] = {"type": "enabled"}
        elif _grok_host(self.endpoint.base_url):
            # grok-4.6 defaults to high effort and hides the trace unless we ask.
            body["reasoning_effort"] = "low"
        return body

    def _with_images(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self._images:
            return messages
        out = [dict(item) for item in messages]
        for item in reversed(out):
            if item.get("role") != "user":
                continue
            text = item.get("content")
            if not isinstance(text, str):
                break
            item["content"] = [{"type": "text", "text": text}] + [
                {"type": "image_url", "image_url": {"url": url}} for url in self._images[-2:]
            ]
            break
        return out

    def _complete_once(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        url = chat_completions_url(self.endpoint.base_url)
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                url,
                headers={"Authorization": f"Bearer {self.endpoint.api_key}"},
                json=self._complete_body(messages, False),
            )
            resp.raise_for_status()
            body = resp.json()
            self._last_complete_usage = parse_llm_usage(body.get("usage") if isinstance(body, dict) else None)
            return body["choices"][0]["message"]

    def _complete(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        return call_with_transient_retry(
            lambda: self._complete_once(messages),
            max_retries=2,
            backoff_base=self._retry_backoff_base,
        )

    def _complete_stream(self, messages: list[dict[str, Any]]):
        try:
            yield from self._iter_stream(messages)
        except Exception as stream_exc:
            self._last_complete_usage = None
            try:
                message = self._complete(messages)
            except Exception as fallback_exc:
                # 流式失败常常只有 stream_400 这种没有响应体的错。后面再连不上时把状态码留在原因里。
                if fallback_exc is not stream_exc:
                    raise fallback_exc from stream_exc
                raise
            fallback_usage = self._last_complete_usage
            self._last_complete_usage = None
            thought = _thought(message)
            if thought:
                yield {"type": "thought", "text": thought}
            ev: dict[str, Any] = {"type": "message", "message": message}
            if fallback_usage and fallback_usage.get("total_tokens", 0) > 0:
                ev["usage"] = fallback_usage
            yield ev

    def _iter_stream(self, messages: list[dict[str, Any]]):
        url = chat_completions_url(self.endpoint.base_url)
        timeout = httpx.Timeout(120.0, connect=15.0)
        max_retries = 2
        attempt = 0
        while True:
            tool_calls: dict[int, dict[str, Any]] = {}
            content: list[str] = []
            reasoning: list[str] = []
            message_extra_content: Any = None
            stream_usage: dict[str, int] = {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            }
            emitted_model_output = False
            try:
                with httpx.Client(timeout=timeout) as client:
                    with client.stream(
                        "POST",
                        url,
                        headers={
                            "Authorization": f"Bearer {self.endpoint.api_key}",
                            "Accept": "text/event-stream",
                        },
                        json=self._complete_body(messages, True),
                    ) as resp:
                        if resp.status_code >= 400:
                            raw_err = b""
                            try:
                                raw_err = resp.read()[:4096]
                            except Exception:  # noqa: BLE001
                                raw_err = b""
                            detail = extract_http_error_detail(raw_err, self.endpoint.api_key)
                            if detail:
                                raise RuntimeError(f"stream_{resp.status_code}: {detail}")
                            raise RuntimeError(f"stream_{resp.status_code}")
                        for raw in resp.iter_lines():
                            line = raw.decode() if isinstance(raw, bytes) else str(raw)
                            if not line.startswith("data:"):
                                continue
                            data = line[5:].strip()
                            if not data or data == "[DONE]":
                                continue
                            try:
                                chunk = json.loads(data)
                            except json.JSONDecodeError:
                                continue
                            parsed_usage = parse_llm_usage(chunk.get("usage") if isinstance(chunk, dict) else None)
                            if parsed_usage["total_tokens"] > 0:
                                stream_usage = parsed_usage
                            choice = (chunk.get("choices") or [{}])[0]
                            delta = choice.get("delta") or choice.get("message") or {}
                            if isinstance(delta, dict) and delta.get("extra_content") is not None:
                                message_extra_content = _merge_extra_content(
                                    message_extra_content, delta.get("extra_content")
                                )
                            thought = _delta_thought(delta)
                            if thought:
                                emitted_model_output = True
                                reasoning.append(thought)
                                yield {"type": "thought", "text": thought}
                            piece = delta.get("content")
                            if isinstance(piece, str) and piece:
                                emitted_model_output = True
                                content.append(piece)
                            for pos, call in enumerate(delta.get("tool_calls") or []):
                                if not isinstance(call, dict):
                                    continue
                                emitted_model_output = True
                                idx = _resolve_stream_tool_index(tool_calls, call, pos)
                                slot = tool_calls.setdefault(
                                    idx,
                                    {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                                )
                                if call.get("id"):
                                    slot["id"] = str(call["id"])
                                if call.get("type"):
                                    slot["type"] = str(call["type"])
                                if call.get("extra_content") is not None:
                                    slot["extra_content"] = _merge_extra_content(
                                        slot.get("extra_content"), call.get("extra_content")
                                    )
                                if call.get("thought_signature"):
                                    slot["thought_signature"] = call["thought_signature"]
                                fn = call.get("function") or {}
                                if isinstance(fn, dict):
                                    if fn.get("name"):
                                        slot["function"]["name"] += str(fn["name"])
                                    if fn.get("arguments"):
                                        slot["function"]["arguments"] += str(fn["arguments"])
                break
            except Exception as exc:
                transient, code = is_transient_error(exc)
                if not emitted_model_output and transient and attempt < max_retries:
                    attempt += 1
                    yield {"type": "thought", "text": f"接口瞬时抖动（{code}），正在第 {attempt} 次重试…\n"}
                    delay = self._retry_backoff_base * (2 ** (attempt - 1))
                    if delay > 0:
                        time.sleep(delay)
                    continue
                raise
        message: dict[str, Any] = {
            "role": "assistant",
            "content": "".join(content),
            "reasoning_content": "".join(reasoning),
        }
        if isinstance(message_extra_content, dict) and message_extra_content:
            message["extra_content"] = message_extra_content
        if tool_calls:
            message["tool_calls"] = [tool_calls[idx] for idx in sorted(tool_calls)]
        ev: dict[str, Any] = {"type": "message", "message": message}
        if stream_usage["total_tokens"] > 0:
            ev["usage"] = stream_usage
        yield ev


def _goal_prompt(goal: dict[str, Any] | None) -> str:
    if not isinstance(goal, dict) or not goal.get("text"):
        return "当前会话目标：无。短问答不必立项。\n"
    status = str(goal.get("status") or "")
    label = {
        "proposed": "待准许",
        "running": "运行中",
        "paused": "已暂停",
        "done": "已完成",
    }.get(status, status or "?")
    lines = [f"当前会话目标（{label}）：{goal.get('text')}"]
    resources = goal.get("resources") if isinstance(goal.get("resources"), dict) else {}
    has_start = bool(
        (resources or {}).get("start_ts")
        or (
            (resources or {}).get("replay_from")
            and str((resources or {}).get("replay_from")) not in {"", "custom"}
        )
    )
    blind_bits = [str(goal.get("text") or "")]
    for item in goal.get("checklist") or []:
        if isinstance(item, dict):
            blind_bits.append(str(item.get("text") or ""))
        else:
            blind_bits.append(str(item or ""))
    blind_blob = " ".join(blind_bits)
    blind = (resources or {}).get("tool") == "replay_frozen_execution" or any(
        word in blind_blob for word in ("从冻结时点", "重放分钟", "重放", "重跑", "replay_frozen")
    )
    if status == "proposed":
        if blind and not has_start:
            lines.append("蒙眼重放还没选起点。引导人去目标条选「冻结点」或自选日，不要 grant_goal，也不要默认 freeze。")
        else:
            lines.append("等人说准许后才可调重工具。")
    elif status == "paused":
        lines.append("等人说继续后再跑。")
    elif status == "running":
        lines.append("可调已立项的重工具；超预算会暂停。")
        if blind and not has_start:
            lines.append("当前重放未记起点。")
    checkpoint = goal.get("checkpoint") if isinstance(goal.get("checkpoint"), dict) else None
    if checkpoint:
        tool = str(checkpoint.get("tool") or "").strip()
        progress = str(checkpoint.get("progress") or checkpoint.get("note") or "").strip()
        bits = [part for part in (tool, progress) if part]
        if bits:
            lines.append("检查点：" + " · ".join(bits))
    return "\n".join(lines) + "\n"


def _merge_extra_content(dst: Any, src: Any) -> Any:
    """合并上游返回的 extra_content（如 Gemini 的 google.thought_signature）。"""
    if src is None or src == "" or src == {}:
        return dst
    if isinstance(dst, dict) and isinstance(src, dict):
        merged = dict(dst)
        for key, val in src.items():
            if key in merged:
                merged[key] = _merge_extra_content(merged[key], val)
            else:
                merged[key] = val
        return merged
    return src


def _resolve_stream_tool_index(
    tool_calls: dict[int, dict[str, Any]],
    call: dict[str, Any],
    pos: int,
) -> int:
    """为流式 delta.tool_calls 选择槽位：缺省 index 时按新 id / 新函数名 / 并行位置分槽，续片复用末尾槽。"""
    raw_idx = call.get("index")
    if raw_idx is not None and not isinstance(raw_idx, bool):
        try:
            return int(raw_idx)
        except (TypeError, ValueError):
            pass
    call_id = str(call.get("id") or "").strip()
    fn = call.get("function")
    fn_name = str(fn.get("name") or "").strip() if isinstance(fn, dict) else ""
    if call_id:
        for existing_idx, slot in tool_calls.items():
            if str(slot.get("id") or "").strip() == call_id:
                return existing_idx
        return max(tool_calls, default=-1) + 1
    if fn_name or pos > 0:
        return max(tool_calls, default=-1) + 1
    return max(tool_calls) if tool_calls else 0


def _normalize_tool_calls(calls: list[Any], round_idx: int = 1) -> list[dict[str, Any]]:
    """归一化工具调用列表，确保每条都有跨轮次唯一的稳定非空 id 且原样保留扩展字段。"""
    normalized: list[dict[str, Any]] = []
    used_ids: set[str] = {
        str(raw.get("id") or "").strip()
        for raw in (calls or [])
        if isinstance(raw, dict) and str(raw.get("id") or "").strip()
    }
    for idx, raw in enumerate(calls or []):
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        fn = item.get("function")
        if isinstance(fn, dict):
            item["function"] = dict(fn)
            fn_name = str(fn.get("name") or "").strip()
        else:
            fn_name = ""
        if not str(item.get("type") or "").strip():
            item["type"] = "function"
        existing_id = str(item.get("id") or "").strip()
        if existing_id:
            item["id"] = existing_id
        else:
            base = f"call_r{round_idx}_{idx}_{fn_name or 'fn'}"
            candidate = base
            seq = 1
            while candidate in used_ids:
                candidate = f"{base}_{seq}"
                seq += 1
            item["id"] = candidate
            used_ids.add(candidate)
        normalized.append(item)
    return normalized


def _parse_call(call: dict[str, Any]) -> tuple[str, dict[str, Any], str]:
    fn = call.get("function") or {}
    name = str(fn.get("name") or "")
    raw = fn.get("arguments") or "{}"
    if isinstance(raw, str):
        try:
            args = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            args = {}
    elif isinstance(raw, dict):
        args = raw
    else:
        args = {}
    return name, args, str(call.get("id") or name)


def _thought(message: dict[str, Any]) -> str:
    return _delta_thought(message)[:4000]


def _grok_host(base: str) -> bool:
    return "x.ai" in (base or "").lower()


def _delta_thought(delta: dict[str, Any]) -> str:
    for key in ("reasoning_content", "reasoning", "thinking", "reasoning_text"):
        val = delta.get(key)
        if isinstance(val, str) and val:
            return val
        if isinstance(val, list):
            parts: list[str] = []
            for item in val:
                if isinstance(item, str) and item:
                    parts.append(item)
                elif isinstance(item, dict):
                    text = item.get("text") or item.get("content") or ""
                    if isinstance(text, str) and text:
                        parts.append(text)
            if parts:
                return "".join(parts)
        if isinstance(val, dict):
            text = val.get("content") or val.get("text") or ""
            if isinstance(text, str) and text:
                return text
    return ""


def _public_args(args: dict[str, Any]) -> dict[str, Any]:
    keep = (
        "asteroid_id",
        "kind",
        "name",
        "pinned",
        "hypothesis",
        "style",
        "stop_loss_pct",
        "take_profit_pct",
        "factor_ids",
        "sleeve_id",
        "title",
        "body",
        "memory_id",
        "symbol",
        "reason",
        "backtest_id",
        "factor_id",
        "path",
        "command",
        "query",
        "q",
        "url",
        "question",
        "coaching_id",
        "grant_id",
        "plugin_id",
        "payload",
        "expect",
        "attach",
        "goal",
        "scopes",
        "pattern",
        "glob",
        "zone",
        "stage_id",
        "text",
        "items",
        "as_of",
        "limit",
        "layer",
        "window_fills",
        "canary_alloc_pct",
        "use_user_preferences",
        "proposal_id",
        "tier",
    )
    return {key: args[key] for key in keep if key in args}


def _merge_usage(acc: dict[str, int], delta: dict[str, int]) -> None:
    if not delta:
        return
    acc["prompt_tokens"] += max(0, int(delta.get("prompt_tokens") or 0))
    acc["completion_tokens"] += max(0, int(delta.get("completion_tokens") or 0))
    acc["total_tokens"] += max(0, int(delta.get("total_tokens") or 0))


def _take_agenda(
    args: dict[str, Any],
    agenda: dict[str, Any] | None,
    rounds: int,
    max_rounds: int,
    pulse_cap: int,
) -> tuple[dict[str, Any], dict[str, Any] | None, int]:
    if agenda is not None:
        return {"ok": False, "reason": "agenda_exists"}, agenda, max_rounds
    parsed, err = accept_agenda(args)
    if err or parsed is None:
        return {"ok": False, "reason": err or "empty_agenda"}, None, max_rounds
    needed = rounds + len(parsed["steps"]) + 2
    return parsed, parsed, min(max(needed, max_rounds), pulse_cap)


def _agenda_nudge(agenda: dict[str, Any]) -> str:
    step = next_step(agenda)
    tool = step.get("tool") if step else "下一步"
    detail = step.get("detail") if step else ""
    extra = f"：{detail}" if detail else ""
    left = pending_count(agenda)
    return f"议程还剩 {left} 步。现在执行 {tool}{extra}。不要停在中途。"


def _tool_signature(name: str, args: dict[str, Any]) -> str:
    payload = _public_args(args) if isinstance(args, dict) else {}
    return f"{name}|{json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)}"


def _result_fingerprint(data: Any) -> str:
    """同参空转：失败看 reason；成功看压缩后的稳定摘要。"""

    if isinstance(data, dict):
        if data.get("ok") is False:
            reason = str(data.get("reason") or data.get("error") or "fail")
            return f"fail:{reason}"
        return _compact(data, 400)
    return _compact(data, 400)


def _compact(payload: Any, limit: int | None = None) -> str:
    return dumps_for_prompt(payload, limit)
