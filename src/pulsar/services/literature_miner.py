"""联网量化文献与市场异象挖掘员（M11）。

严守边界：
- 外网检索 ArXiv 公开 Atom API 须先校验 runtime.has_capability("network")，绝不绕过任何付费墙或验证码；
- 严格执行 PIT published_at <= as_of 硬过滤，任何晚于或缺少可靠发布时点的未来文献一律拦截不落盘；
- 采纳文献写入 sputnik_intel（kind="research_report"）并同步 HybridMemoryIndex，固定 promotion_eligible=False；
- 转译出的假设必须通过 compile_alpha_dsl 与 validate_hypothesis_schema，并交由六态科研循环冷酷检验，绝不自动晋升或下单。
"""

from __future__ import annotations

import inspect
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import httpx

from pulsar.research.alpha_dsl import AlphaDslError, compile_alpha_dsl
from pulsar.research.hybrid_memory import clamp_as_of, parse_ts
from pulsar.research.second_sandbox import as_of_upper_bound
from pulsar.services.dsl_explore import load_sleeve_panel
from pulsar.services.research_loop import validate_hypothesis_schema
from pulsar.sleeves import SLEEVE_BY_ID

ARXIV_API_URL = "https://export.arxiv.org/api/query"
DEFAULT_ARXIV_CATEGORIES: tuple[str, ...] = ("q-fin.TR", "q-fin.PM", "q-fin.ST")
MAX_MINED_HYPOTHESES = 8
_ATOM_NS = "http://www.w3.org/2005/Atom"
_ARXIV_NS = "http://arxiv.org/schemas/atom"


def _clean_text(raw: Any) -> str:
    return " ".join(str(raw or "").split())


def _find_child(elem: ET.Element, tag: str, ns: str | None) -> ET.Element | None:
    if ns:
        found = elem.find(f"{{{ns}}}{tag}")
        if found is not None:
            return found
    return elem.find(tag)


def _find_children(elem: ET.Element, tag: str, ns: str | None) -> list[ET.Element]:
    if ns:
        rows = elem.findall(f"{{{ns}}}{tag}")
        if rows:
            return rows
    return elem.findall(tag)


def _normalize_iso_ts(raw: Any) -> str:
    dt = parse_ts(raw)
    if dt is None:
        return ""
    return dt.replace(microsecond=0).isoformat()


def _extract_arxiv_id(raw_id: str) -> str:
    text = _clean_text(raw_id)
    if not text:
        return ""
    if "/abs/" in text:
        return text.split("/abs/", 1)[-1].strip("/")
    if "/" in text:
        return text.rstrip("/").rsplit("/", 1)[-1]
    return text


def parse_arxiv_atom(xml_text: str) -> list[dict[str, Any]]:
    """使用标准库 xml.etree.ElementTree 稳健解析 ArXiv Atom XML；畸形或空输入返回 []。"""
    text = str(xml_text or "").strip()
    if not text:
        return []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []

    ns: str | None = _ATOM_NS if root.tag.startswith(f"{{{_ATOM_NS}}}") else None
    entries = _find_children(root, "entry", ns)
    if not entries and ns is None:
        entries = _find_children(root, "entry", _ATOM_NS)
        if entries:
            ns = _ATOM_NS

    papers: list[dict[str, Any]] = []
    for entry in entries:
        id_elem = _find_child(entry, "id", ns)
        raw_id = _clean_text(id_elem.text if id_elem is not None else "")
        arxiv_id = _extract_arxiv_id(raw_id)

        title_elem = _find_child(entry, "title", ns)
        summary_elem = _find_child(entry, "summary", ns)
        pub_elem = _find_child(entry, "published", ns)
        upd_elem = _find_child(entry, "updated", ns)

        title = _clean_text(title_elem.text if title_elem is not None else "")
        summary = _clean_text(summary_elem.text if summary_elem is not None else "")
        published_at = _normalize_iso_ts(pub_elem.text if pub_elem is not None else "")
        updated_at = _normalize_iso_ts(upd_elem.text if upd_elem is not None else "")

        authors: list[str] = []
        for author_el in _find_children(entry, "author", ns):
            name_el = _find_child(author_el, "name", ns)
            name = _clean_text(name_el.text if name_el is not None else "")
            if name and name not in authors:
                authors.append(name)

        categories: list[str] = []
        prim_el = entry.find(f"{{{_ARXIV_NS}}}primary_category")
        if prim_el is not None:
            term = _clean_text(prim_el.attrib.get("term", ""))
            if term:
                categories.append(term)
        for cat_el in _find_children(entry, "category", ns):
            term = _clean_text(cat_el.attrib.get("term", ""))
            if term and term not in categories:
                categories.append(term)

        url = ""
        fallback_url = ""
        for link_el in _find_children(entry, "link", ns):
            href = _clean_text(link_el.attrib.get("href", ""))
            if not href:
                continue
            rel = _clean_text(link_el.attrib.get("rel", ""))
            ltype = _clean_text(link_el.attrib.get("type", ""))
            if rel == "alternate" and (ltype == "text/html" or not url):
                url = href
            elif not fallback_url and rel != "related":
                fallback_url = href
        if not url:
            if fallback_url:
                url = fallback_url
            elif raw_id.startswith("http"):
                url = raw_id
            elif arxiv_id:
                url = f"https://arxiv.org/abs/{arxiv_id}"

        if not (arxiv_id or title or summary):
            continue
        papers.append(
            {
                "arxiv_id": arxiv_id,
                "title": title,
                "summary": summary,
                "published_at": published_at,
                "updated_at": updated_at,
                "authors": authors,
                "categories": categories,
                "url": url,
            }
        )
    return papers


def _build_arxiv_search_query(query: str, categories: Sequence[str]) -> str:
    cats = [str(c).strip() for c in categories if str(c or "").strip()]
    cat_clause = " OR ".join(f"cat:{c}" for c in cats)
    q_tokens = [tok.strip() for tok in _clean_text(query).split() if tok.strip()]
    if q_tokens:
        q_clause = " AND ".join(f"all:{tok}" for tok in q_tokens)
        if len(q_tokens) > 1:
            q_clause = f"({q_clause})"
        if cat_clause:
            return f"({cat_clause}) AND {q_clause}"
        return q_clause
    return cat_clause or "cat:q-fin.TR"


def _invoke_http_get(
    http_get: Callable[..., Any],
    url: str,
    params: dict[str, Any],
    timeout: float,
) -> str:
    try:
        sig = inspect.signature(http_get)
        param_names = sig.parameters
        has_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in param_names.values())
        kwargs: dict[str, Any] = {}
        if has_kwargs or "params" in param_names:
            kwargs["params"] = params
        if has_kwargs or "timeout" in param_names:
            kwargs["timeout"] = timeout
        resp = http_get(url, **kwargs)
    except (TypeError, ValueError):
        resp = http_get(url)

    if isinstance(resp, str):
        return resp
    if hasattr(resp, "raise_for_status") and callable(resp.raise_for_status):
        resp.raise_for_status()
    return str(getattr(resp, "text", "") or "")


def fetch_arxiv_papers(
    query: str,
    *,
    categories: tuple[str, ...] = DEFAULT_ARXIV_CATEGORIES,
    limit: int = 5,
    timeout: float = 8.0,
    http_get: Callable[..., Any] | None = None,
) -> list[dict[str, Any]]:
    """请求官方免费 ArXiv Atom API 抓取定量金融文献摘要（绝不触碰付费墙或验证码绕过）。"""
    cap = max(1, min(int(limit or 5), 25))
    eff_timeout = max(1.0, float(timeout or 8.0))
    params = {
        "search_query": _build_arxiv_search_query(query, categories),
        "start": 0,
        "max_results": cap,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    if http_get is not None:
        xml_text = _invoke_http_get(http_get, ARXIV_API_URL, params, eff_timeout)
    else:
        with httpx.Client(timeout=eff_timeout, follow_redirects=True) as client:
            resp = client.get(
                ARXIV_API_URL,
                params=params,
                headers={"User-Agent": "PulsarQuantResearch/1.0"},
            )
            resp.raise_for_status()
            xml_text = resp.text
    return parse_arxiv_atom(xml_text)[:cap]


def _validate_and_pack_hypothesis(
    raw: Mapping[str, Any],
    *,
    mode: str,
    source_title: str,
    source_url: str,
    published_at: str,
) -> dict[str, Any] | None:
    expr_raw = str(raw.get("expr") or "").strip()
    if not expr_raw:
        return None
    try:
        compiled = compile_alpha_dsl(expr_raw)
    except AlphaDslError:
        return None
    if mode == "single" and compiled.uses_cross_section:
        return None

    candidate = {
        "rationale": _clean_text(raw.get("rationale") or ""),
        "holding_horizon": _clean_text(raw.get("holding_horizon") or ""),
        "failure_condition": _clean_text(raw.get("failure_condition") or ""),
        "expr": compiled.canonical_expr,
        "source_title": source_title,
        "source_url": source_url,
        "published_at": published_at,
    }
    ok_schema, _ = validate_hypothesis_schema(candidate)
    if not ok_schema:
        return None
    return candidate


def _invoke_translator(
    translator_fn: Callable[..., Any],
    paper: dict[str, Any],
    mode: str,
) -> list[dict[str, Any]]:
    try:
        sig = inspect.signature(translator_fn)
        has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        if has_kw or "eval_mode" in sig.parameters:
            out = translator_fn(paper, eval_mode=mode)
        else:
            out = translator_fn(paper)
    except (TypeError, ValueError):
        out = translator_fn(paper)
    if isinstance(out, Mapping):
        return [dict(out)]
    if isinstance(out, Sequence) and not isinstance(out, (str, bytes)):
        return [dict(x) for x in out if isinstance(x, Mapping)]
    return []


def translate_paper_to_hypotheses(
    paper: Mapping[str, Any],
    *,
    eval_mode: str = "cross_sectional",
    translator_fn: Callable[..., Any] | None = None,
) -> list[dict[str, Any]]:
    """把文献标题/摘要结构化转译为经 compile_alpha_dsl 与 Schema 验证的候选假设列表。"""
    mode = "single" if str(eval_mode or "").strip().lower() == "single" else "cross_sectional"
    src_title = _clean_text(paper.get("title") or "未命名文献")[:160]
    src_short = src_title[:48]
    src_url = _clean_text(paper.get("url") or paper.get("source_url") or paper.get("source") or "")
    pub_at = _clean_text(paper.get("published_at") or "")
    blob = f"{src_title} {_clean_text(paper.get('summary') or paper.get('abstract') or paper.get('body') or '')}".lower()

    raw_candidates: list[dict[str, Any]] = []
    if callable(translator_fn):
        raw_candidates.extend(_invoke_translator(translator_fn, dict(paper), mode))

    # 确定性双轨关键词映射（多主题可并发命中，全部经过 Alpha DSL 因果编译器校验）
    if any(kw in blob for kw in ("momentum", "trend", "breakout", "drift", "continuation", "动量", "趋势")):
        raw_candidates.append(
            {
                "rationale": f"文献《{src_short}》指出趋势动量延续效应，用波动率风险调整收益筛选持续走强标的。",
                "holding_horizon": "5d" if mode == "cross_sectional" else "24h",
                "failure_condition": "市场风格急转或动量崩溃引发剧烈反转时失效。",
                "expr": (
                    "cs_rank(ts_pct_change(close, 20) / (ts_std(returns, 20) + 1e-6))"
                    if mode == "cross_sectional"
                    else "decay_linear(ts_delta(close, 12) / (atr(14) + 1e-6), 8)"
                ),
            }
        )

    if any(kw in blob for kw in ("reversion", "reversal", "revert", "oscillator", "rsi", "oversold", "overbought", "回归", "反转", "超跌")):
        raw_candidates.append(
            {
                "rationale": f"文献《{src_short}》揭示短期过度偏离后的均值回归结构，低吸相对超跌标的并回避单边趋势。",
                "holding_horizon": "3d" if mode == "cross_sectional" else "12h",
                "failure_condition": "基本面恶化导致连续单边下挫时接飞刀失效。",
                "expr": (
                    "cs_rank(-ts_zscore(close, 10))"
                    if mode == "cross_sectional"
                    else "50.0 - rsi_expr(close, 14)"
                ),
            }
        )

    if any(kw in blob for kw in ("volatility", "atr", "variance", "vol-managed", "garch", "波动")):
        raw_candidates.append(
            {
                "rationale": f"文献《{src_short}》强调波动率管理与缩放机制，在趋势排序中惩罚高波动尾部标的。",
                "holding_horizon": "5d" if mode == "cross_sectional" else "24h",
                "failure_condition": "全市场流动性危机导致低波标的同步补跌时失效。",
                "expr": (
                    "cs_rank(ts_pct_change(close, 15)) - 0.5 * cs_rank(ts_std(returns, 20))"
                    if mode == "cross_sectional"
                    else "ts_pct_change(close, 10) / (ts_std(returns, 20) + 1e-6)"
                ),
            }
        )

    if any(kw in blob for kw in ("volume", "liquidity", "imbalance", "turnover", "amihud", "order flow", "成交量", "流动性", "量价")):
        raw_candidates.append(
            {
                "rationale": f"文献《{src_short}》刻画量价协同与流动性失衡线索，捕捉放量与趋势同向的资金共识。",
                "holding_horizon": "5d" if mode == "cross_sectional" else "24h",
                "failure_condition": "高位放量滞涨或刷量噪音干扰相关性时失效。",
                "expr": (
                    "cs_rank(ts_corr(close, volume, 15)) + 0.5 * cs_rank(ts_pct_change(close, 10))"
                    if mode == "cross_sectional"
                    else "ts_zscore(ts_corr(close, volume, 15), 20)"
                ),
            }
        )

    if any(kw in blob for kw in ("funding", "资金费率")):
        raw_candidates.append(
            {
                "rationale": f"文献《{src_short}》讨论永续资金费率拥挤度反向溢价，回避多头过度拥挤资产。",
                "holding_horizon": "24h",
                "failure_condition": "极端单边轧空行情下高资金费率持续扩张时受损。",
                "expr": (
                    "cs_rank(-funding_rate) + 0.5 * cs_rank(ts_pct_change(close, 12))"
                    if mode == "cross_sectional"
                    else "ts_zscore(-funding_rate, 20)"
                ),
            }
        )

    if any(kw in blob for kw in ("basis", "基差")):
        raw_candidates.append(
            {
                "rationale": f"文献《{src_short}》分析期货期限基差与套息结构，逆向过滤过度贴水或升水拥挤品种。",
                "holding_horizon": "5d" if mode == "cross_sectional" else "24h",
                "failure_condition": "交割期现货大幅跳变导致基差结构突变时失效。",
                "expr": (
                    "cs_rank(-basis_bps) + 0.5 * cs_rank(ts_pct_change(close, 12))"
                    if mode == "cross_sectional"
                    else "ts_zscore(-basis_bps, 20)"
                ),
            }
        )

    if any(kw in blob for kw in ("crowding", "拥挤")):
        raw_candidates.append(
            {
                "rationale": f"文献《{src_short}》刻画交易拥挤度出清机制，规避短期放量急涨后的拥挤踩踏标的。",
                "holding_horizon": "3d" if mode == "cross_sectional" else "12h",
                "failure_condition": "强主升趋势持续吸引增量资金流入时过早逆向减仓。",
                "expr": (
                    "cs_rank(-ts_pct_change(close, 5)) + 0.3 * cs_rank(-ts_zscore(volume, 20))"
                    if mode == "cross_sectional"
                    else "ts_zscore(-ts_pct_change(close, 5), 20)"
                ),
            }
        )

    out: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()

    def _try_add(raw: Mapping[str, Any]) -> None:
        packed = _validate_and_pack_hypothesis(
            raw,
            mode=mode,
            source_title=src_title,
            source_url=src_url,
            published_at=pub_at,
        )
        if packed is None:
            return
        ast_hash = compile_alpha_dsl(packed["expr"]).ast_hash
        if ast_hash in seen_hashes:
            return
        seen_hashes.add(ast_hash)
        out.append(packed)

    for cand in raw_candidates:
        _try_add(cand)

    if not out:
        _try_add(
            {
                "rationale": f"从文献《{src_short}》提炼中期平滑价格延续机制，抑制短期噪音换手。",
                "holding_horizon": "5d" if mode == "cross_sectional" else "24h",
                "failure_condition": "持续无方向窄幅震荡导致反复小幅磨损。",
                "expr": (
                    "cs_rank(decay_linear(ts_pct_change(close, 15), 10))"
                    if mode == "cross_sectional"
                    else "decay_linear(ts_pct_change(close, 10), 8)"
                ),
            }
        )

    return out


def _normalize_local_abstracts(items: Sequence[dict[str, Any] | str]) -> list[dict[str, Any]]:
    papers: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        if isinstance(item, str):
            text = _clean_text(item)
            if not text:
                continue
            first_part = text.split("。", 1)[0].split(".", 1)[0].strip()
            title = (first_part or text)[:120]
            papers.append(
                {
                    "arxiv_id": "",
                    "title": title,
                    "summary": text,
                    "published_at": "",
                    "updated_at": "",
                    "authors": [],
                    "categories": [],
                    "url": f"local_abstract_{idx + 1}",
                    "source": "本地摘要",
                }
            )
            continue
        if isinstance(item, Mapping):
            title = _clean_text(item.get("title") or "")
            summary = _clean_text(
                item.get("summary") or item.get("abstract") or item.get("body") or item.get("text") or ""
            )
            if not title and summary:
                title = summary[:120]
            if not (title or summary):
                continue
            pub_raw = item.get("published_at") or item.get("published") or item.get("date") or ""
            pub_iso = _normalize_iso_ts(pub_raw)
            authors_raw = item.get("authors")
            authors = (
                [_clean_text(a) for a in authors_raw if _clean_text(a)]
                if isinstance(authors_raw, Sequence) and not isinstance(authors_raw, (str, bytes))
                else ([_clean_text(authors_raw)] if _clean_text(authors_raw) else [])
            )
            papers.append(
                {
                    "arxiv_id": _clean_text(item.get("arxiv_id") or ""),
                    "title": title,
                    "summary": summary or title,
                    "published_at": pub_iso,
                    "updated_at": _normalize_iso_ts(item.get("updated_at") or ""),
                    "authors": authors,
                    "categories": list(item.get("categories") or []),
                    "url": _clean_text(item.get("url") or item.get("source_url") or item.get("source") or ""),
                    "source": _clean_text(item.get("source") or item.get("url") or "本地摘要"),
                }
            )
    return papers


def mine_literature_hypotheses(
    runtime: Any,
    *,
    query: str = "",
    sleeve_id: str = "crypto_spot",
    eval_mode: str = "auto",
    categories: tuple[str, ...] = DEFAULT_ARXIV_CATEGORIES,
    limit: int = 5,
    as_of: str | None = None,
    local_abstracts: list[dict[str, Any] | str] | None = None,
    arxiv_xml: str | None = None,
    run_loop: bool = False,
    max_experiments: int = 4,
    http_get: Callable[..., Any] | None = None,
    translator_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """受 network 权限与 as_of 硬锁保护的量化文献挖掘、PIT 入库与假设转译服务。"""
    sid = str(sleeve_id or "").strip() or "crypto_spot"
    if sid not in SLEEVE_BY_ID:
        return {
            "ok": False,
            "reason": "unknown_sleeve",
            "detail": f"未知资产线：{sid}",
            "promotion_eligible": False,
            "placed_fills": False,
        }

    locked_cutoff = runtime.locked_as_of() if hasattr(runtime, "locked_as_of") else None
    eff_as_of = clamp_as_of(as_of, locked_cutoff=locked_cutoff)
    eff_edge = as_of_upper_bound(eff_as_of)

    has_xml = arxiv_xml is not None and bool(str(arxiv_xml).strip())
    has_local = local_abstracts is not None
    if not has_xml and not has_local and not runtime.has_capability("network"):
        return {
            "ok": False,
            "reason": "need_network",
            "detail": "联网检索 ArXiv 量化文献需要先准许 network 权限，或直接提供论文摘要。",
            "sleeve_id": sid,
            "as_of": eff_as_of,
            "source_kind": "arxiv",
            "papers_n": 0,
            "filtered_future_n": 0,
            "intel_saved_n": 0,
            "hypotheses_n": 0,
            "hypotheses": [],
            "loop_result": None,
            "loop_passed_n": 0,
            "promotion_eligible": False,
            "placed_fills": False,
            "live_enabled": bool(runtime.settings.live_enabled()),
        }

    mode_req = str(eval_mode or "auto").strip().lower()
    if mode_req == "auto":
        panel, _ = load_sleeve_panel(runtime, sid, as_of=eff_as_of)
        resolved_mode = (
            "cross_sectional"
            if panel is not None and len(panel.timestamps) >= 60 and len(panel.symbols) >= 2
            else "single"
        )
    elif mode_req in {"single", "cross_sectional"}:
        resolved_mode = mode_req
    else:
        return {
            "ok": False,
            "reason": "invalid_eval_mode",
            "detail": f"不支持的 eval_mode：{eval_mode}",
            "promotion_eligible": False,
            "placed_fills": False,
        }

    if has_xml:
        source_kind = "arxiv"
        raw_papers = parse_arxiv_atom(str(arxiv_xml))
    elif has_local:
        source_kind = "local_abstracts"
        raw_papers = _normalize_local_abstracts(local_abstracts or [])
    else:
        source_kind = "arxiv"
        try:
            raw_papers = fetch_arxiv_papers(
                query,
                categories=tuple(categories),
                limit=limit,
                http_get=http_get,
            )
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "reason": "fetch_failed",
                "detail": f"抓取 ArXiv 文献失败：{str(exc)[:180]}",
                "sleeve_id": sid,
                "as_of": eff_as_of,
                "source_kind": "arxiv",
                "papers_n": 0,
                "filtered_future_n": 0,
                "intel_saved_n": 0,
                "hypotheses_n": 0,
                "hypotheses": [],
                "loop_result": None,
                "loop_passed_n": 0,
                "promotion_eligible": False,
                "placed_fills": False,
                "live_enabled": bool(runtime.settings.live_enabled()),
            }

    # 硬校验 3：严格 PIT published_at 过滤（无可靠 published_at 或晚于 eff_edge 一律拦截）
    kept_papers: list[dict[str, Any]] = []
    filtered_future_n = 0
    for paper in raw_papers:
        pub_raw = paper.get("published_at")
        pub_dt = parse_ts(pub_raw)
        if eff_edge is not None and (pub_dt is None or pub_dt > eff_edge):
            filtered_future_n += 1
            continue
        kept_papers.append(paper)

    intel_saved_n = 0
    hypotheses: list[dict[str, Any]] = []
    seen_ast_hashes: set[str] = set()

    for paper in kept_papers:
        title = _clean_text(paper.get("title") or "量化文献摘要")[:240]
        summary = _clean_text(paper.get("summary") or title)
        url = _clean_text(paper.get("url") or "")
        authors = ", ".join(str(a) for a in (paper.get("authors") or [])[:5] if str(a).strip())
        body_parts = []
        if authors:
            body_parts.append(f"作者：{authors}")
        if summary:
            body_parts.append(summary)
        if url:
            body_parts.append(f"来源：{url}")
        body = "\n".join(body_parts) or title
        source_label = url or _clean_text(paper.get("source") or ("ArXiv" if source_kind == "arxiv" else "本地摘要"))
        pub_iso = _normalize_iso_ts(paper.get("published_at")) or None

        saved = runtime.add_sputnik_intel(
            sleeve_id=sid,
            kind="research_report",
            title=title,
            body=body,
            source=source_label,
            published_at=pub_iso,
        )
        if saved.get("ok"):
            intel_saved_n += 1

        if len(hypotheses) < MAX_MINED_HYPOTHESES:
            translated = translate_paper_to_hypotheses(
                paper,
                eval_mode=resolved_mode,
                translator_fn=translator_fn,
            )
            for item in translated:
                if len(hypotheses) >= MAX_MINED_HYPOTHESES:
                    break
                ast_hash = compile_alpha_dsl(item["expr"]).ast_hash
                if ast_hash in seen_ast_hashes:
                    continue
                seen_ast_hashes.add(ast_hash)
                hypotheses.append(item)

    loop_result: dict[str, Any] | None = None
    loop_passed_n = 0
    if run_loop and hypotheses:
        loop_result = runtime.run_research_loop(
            sleeve_id=sid,
            eval_mode=resolved_mode,
            max_experiments=max(1, int(max_experiments or 4)),
            as_of=eff_as_of,
            proposer_fn=lambda _ctx: [dict(h) for h in hypotheses],
        )
        loop_passed_n = int((loop_result or {}).get("passed_n") or 0)

    return {
        "ok": True,
        "sleeve_id": sid,
        "eval_mode": resolved_mode,
        "as_of": eff_as_of,
        "query": _clean_text(query),
        "source_kind": source_kind,
        "papers_n": len(raw_papers),
        "kept_papers_n": len(kept_papers),
        "filtered_future_n": filtered_future_n,
        "intel_saved_n": intel_saved_n,
        "hypotheses_n": len(hypotheses),
        "hypotheses": hypotheses,
        "loop_ran": bool(run_loop and hypotheses),
        "loop_result": loop_result,
        "loop_passed_n": loop_passed_n,
        "promotion_eligible": False,
        "placed_fills": False,
        "live_enabled": bool(runtime.settings.live_enabled()),
    }
