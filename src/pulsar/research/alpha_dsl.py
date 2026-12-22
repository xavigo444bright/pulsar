"""安全受限 Alpha DSL 表达式引擎：纯 Python AST + NumPy，零 eval/exec。

编译期强制白名单语法、深度/节点数上限与正整数常量窗口，从根源阻断代码注入与前视泄露；
所有时序算子严格因果，支持 1D 单标的与 2D (T, N) 面板，横截面算子在 1D 下显式拒收。
"""

from __future__ import annotations

import ast
import hashlib
import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from pulsar.research.rsi.indicators import rsi as rsi_indicator

MAX_EXPR_LEN = 500
MAX_AST_DEPTH = 8
MAX_AST_NODES = 40
MIN_WINDOW = 2
MAX_WINDOW = 500
MIN_DELAY = 1
MAX_DELAY = 500

BASE_INPUT_COLUMNS = frozenset({"open", "high", "low", "close", "volume", "vwap", "returns"})
FEATURE_COLUMNS = frozenset(
    {
        "funding_rate",
        "open_interest",
        "basis_bps",
        "market_breadth",
        "rel_strength",
        "realized_vol_20",
    }
)
INPUT_COLUMNS = BASE_INPUT_COLUMNS | FEATURE_COLUMNS
TS_DELAY_OPS = frozenset({"ts_delay", "ts_delta", "ts_pct_change"})
TS_WINDOW_UNARY_OPS = frozenset(
    {
        "ts_mean",
        "ts_ema",
        "ts_std",
        "ts_sum",
        "ts_min",
        "ts_max",
        "ts_rank",
        "ts_zscore",
        "decay_linear",
        "ts_argmax",
        "ts_argmin",
        "rsi_expr",
    }
)
TS_WINDOW_BINARY_OPS = frozenset({"ts_corr", "ts_cov"})
TS_NO_ARRAY_WINDOW_OPS = frozenset({"atr"})
CS_OPS = frozenset({"cs_rank", "cs_zscore", "cs_demean"})
ELEM_UNARY_OPS = frozenset({"abs", "sign", "log", "sqrt"})
ELEM_BINARY_OPS = frozenset({"min", "max"})
ELEM_TERNARY_OPS = frozenset({"clip", "where"})

ALL_OPS = (
    TS_DELAY_OPS
    | TS_WINDOW_UNARY_OPS
    | TS_WINDOW_BINARY_OPS
    | TS_NO_ARRAY_WINDOW_OPS
    | CS_OPS
    | ELEM_UNARY_OPS
    | ELEM_BINARY_OPS
    | ELEM_TERNARY_OPS
)

_BIN_OP_SYM = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.Div: "/",
}
_UNARY_OP_SYM = {
    ast.UAdd: "+",
    ast.USub: "-",
}
_CMP_OP_SYM = {
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.Lt: "<",
    ast.LtE: "<=",
}


class AlphaDslError(ValueError):
    """Alpha DSL 编译或执行期安全/语义异常。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = str(code)
        self.message = str(message)


@dataclass(frozen=True)
class CompiledAlpha:
    expr: str
    canonical_expr: str
    ast_hash: str
    warmup_bars: int
    complexity: int
    uses_cross_section: bool
    operators: tuple[str, ...]
    inputs: tuple[str, ...]
    depth: int
    nodes: int
    _root: ast.AST

    def evaluate(self, arrays: dict[str, np.ndarray]) -> np.ndarray:
        """在严格因果输入列上向量化求值，返回与 close 同形状的浮点打分数组。"""
        env = _prepare_env(arrays)
        shape = env["close"].shape
        val = _eval_node(self._root, env)
        if np.ndim(val) == 0:
            return np.full(shape, float(val), dtype=float)
        arr = np.asarray(val, dtype=float)
        if arr.shape != shape:
            arr = np.broadcast_to(arr, shape).astype(float, copy=True)
        return arr


def _require_const_int(node: ast.AST, lo: int, hi: int, op_name: str) -> int:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        if isinstance(node.operand, ast.Constant) and type(node.operand.value) is int:
            signed = -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
            if signed < lo or signed > hi:
                raise AlphaDslError(
                    "invalid_window",
                    f"{op_name} 参数 {signed} 超出允许范围 [{lo}, {hi}]，不允许负数或零窗口。",
                )
            return signed
    if not isinstance(node, ast.Constant) or type(node.value) is not int:
        raise AlphaDslError(
            "invalid_window",
            f"{op_name} 窗口或滞后参数必须为常量整数。",
        )
    val = int(node.value)
    if val < lo or val > hi:
        raise AlphaDslError(
            "invalid_window",
            f"{op_name} 参数 {val} 超出允许范围 [{lo}, {hi}]。",
        )
    return val


def compile_alpha_dsl(expr: str) -> CompiledAlpha:
    """静态白名单校验并编译 Alpha DSL 表达式（零 eval/exec）。"""
    text = str(expr or "").strip()
    if not text:
        raise AlphaDslError("empty_expr", "表达式不能为空。")
    if len(text) > MAX_EXPR_LEN:
        raise AlphaDslError("expr_too_long", f"表达式长度超过上限 {MAX_EXPR_LEN} 字符。")
    try:
        parsed = ast.parse(text, mode="eval")
    except SyntaxError as exc:
        raise AlphaDslError("syntax_error", f"表达式语法错误：{exc.msg}") from exc

    operators: list[str] = []
    inputs: set[str] = set()
    node_count = 0
    max_depth = 0
    uses_cs = False

    def _visit(node: ast.AST, depth: int) -> tuple[str, int]:
        nonlocal node_count, max_depth, uses_cs
        node_count += 1
        if node_count > MAX_AST_NODES:
            raise AlphaDslError("max_nodes_exceeded", f"表达式节点数超过上限 {MAX_AST_NODES}。")
        if depth > MAX_AST_DEPTH:
            raise AlphaDslError("max_depth_exceeded", f"表达式嵌套深度超过上限 {MAX_AST_DEPTH}。")
        if depth > max_depth:
            max_depth = depth

        if isinstance(node, ast.Constant):
            if type(node.value) not in (int, float):
                raise AlphaDslError("disallowed_syntax", "仅允许整数或浮点数字常量。")
            val = float(node.value)
            if not math.isfinite(val):
                raise AlphaDslError("disallowed_syntax", "常量必须为有限数值。")
            canon = repr(node.value) if type(node.value) is int else f"{val:.12g}"
            return canon, 0

        if isinstance(node, ast.Name):
            if not isinstance(node.ctx, ast.Load):
                raise AlphaDslError("disallowed_syntax", "不允许赋值语法。")
            if node.id not in INPUT_COLUMNS:
                raise AlphaDslError("unknown_input", f"未允许的输入列：{node.id}")
            inputs.add(node.id)
            return node.id, 1 if node.id == "returns" else 0

        if isinstance(node, ast.UnaryOp):
            sym = _UNARY_OP_SYM.get(type(node.op))
            if sym is None:
                raise AlphaDslError("disallowed_syntax", "不支持该一元运算符。")
            sub_c, sub_w = _visit(node.operand, depth + 1)
            if sym == "+":
                return sub_c, sub_w
            return f"(-{sub_c})", sub_w

        if isinstance(node, ast.BinOp):
            sym = _BIN_OP_SYM.get(type(node.op))
            if sym is None:
                raise AlphaDslError("disallowed_syntax", "二元运算仅支持 + - * /。")
            lc, lw = _visit(node.left, depth + 1)
            rc, rw = _visit(node.right, depth + 1)
            return f"({lc} {sym} {rc})", max(lw, rw)

        if isinstance(node, ast.Compare):
            if len(node.ops) != 1 or len(node.comparators) != 1:
                raise AlphaDslError("disallowed_syntax", "仅支持单次大小比较（> >= < <=）。")
            sym = _CMP_OP_SYM.get(type(node.ops[0]))
            if sym is None:
                raise AlphaDslError("disallowed_syntax", "比较运算仅支持 > >= < <=。")
            lc, lw = _visit(node.left, depth + 1)
            rc, rw = _visit(node.comparators[0], depth + 1)
            return f"({lc} {sym} {rc})", max(lw, rw)

        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise AlphaDslError("disallowed_syntax", "不允许属性调用或高阶调用。")
            if node.keywords:
                raise AlphaDslError("disallowed_syntax", "算子调用不支持关键字参数。")
            op = node.func.id
            if op not in ALL_OPS:
                raise AlphaDslError("unknown_operator", f"未在白名单内的算子：{op}")
            operators.append(op)
            args = node.args

            if op in TS_DELAY_OPS:
                if len(args) != 2:
                    raise AlphaDslError("invalid_arity", f"{op} 需要 2 个参数 (x, d)。")
                xc, xw = _visit(args[0], depth + 1)
                d = _require_const_int(args[1], MIN_DELAY, MAX_DELAY, op)
                node_count += 1
                if node_count > MAX_AST_NODES:
                    raise AlphaDslError("max_nodes_exceeded", f"表达式节点数超过上限 {MAX_AST_NODES}。")
                return f"{op}({xc}, {d})", xw + d

            if op in TS_WINDOW_UNARY_OPS:
                if len(args) != 2:
                    raise AlphaDslError("invalid_arity", f"{op} 需要 2 个参数 (x, w)。")
                xc, xw = _visit(args[0], depth + 1)
                w = _require_const_int(args[1], MIN_WINDOW, MAX_WINDOW, op)
                node_count += 1
                if node_count > MAX_AST_NODES:
                    raise AlphaDslError("max_nodes_exceeded", f"表达式节点数超过上限 {MAX_AST_NODES}。")
                return f"{op}({xc}, {w})", xw + w

            if op in TS_WINDOW_BINARY_OPS:
                if len(args) != 3:
                    raise AlphaDslError("invalid_arity", f"{op} 需要 3 个参数 (x, y, w)。")
                xc, xw = _visit(args[0], depth + 1)
                yc, yw = _visit(args[1], depth + 1)
                w = _require_const_int(args[2], MIN_WINDOW, MAX_WINDOW, op)
                node_count += 1
                if node_count > MAX_AST_NODES:
                    raise AlphaDslError("max_nodes_exceeded", f"表达式节点数超过上限 {MAX_AST_NODES}。")
                return f"{op}({xc}, {yc}, {w})", max(xw, yw) + w

            if op in TS_NO_ARRAY_WINDOW_OPS:
                if len(args) != 1:
                    raise AlphaDslError("invalid_arity", f"{op} 需要 1 个参数 (w)。")
                w = _require_const_int(args[0], MIN_WINDOW, MAX_WINDOW, op)
                node_count += 1
                if node_count > MAX_AST_NODES:
                    raise AlphaDslError("max_nodes_exceeded", f"表达式节点数超过上限 {MAX_AST_NODES}。")
                inputs.update({"high", "low", "close"})
                return f"{op}({w})", w

            if op in CS_OPS:
                if len(args) != 1:
                    raise AlphaDslError("invalid_arity", f"{op} 需要 1 个参数 (x)。")
                uses_cs = True
                xc, xw = _visit(args[0], depth + 1)
                return f"{op}({xc})", xw

            if op in ELEM_UNARY_OPS:
                if len(args) != 1:
                    raise AlphaDslError("invalid_arity", f"{op} 需要 1 个参数 (x)。")
                xc, xw = _visit(args[0], depth + 1)
                return f"{op}({xc})", xw

            if op in ELEM_BINARY_OPS:
                if len(args) != 2:
                    raise AlphaDslError("invalid_arity", f"{op} 需要 2 个参数 (a, b)。")
                ac, aw = _visit(args[0], depth + 1)
                bc, bw = _visit(args[1], depth + 1)
                return f"{op}({ac}, {bc})", max(aw, bw)

            if op in ELEM_TERNARY_OPS:
                if len(args) != 3:
                    raise AlphaDslError("invalid_arity", f"{op} 需要 3 个参数。")
                ac, aw = _visit(args[0], depth + 1)
                bc, bw = _visit(args[1], depth + 1)
                cc, cw = _visit(args[2], depth + 1)
                return f"{op}({ac}, {bc}, {cc})", max(aw, bw, cw)

        raise AlphaDslError("disallowed_syntax", f"不允许的语法节点：{type(node).__name__}")

    canonical, raw_warmup = _visit(parsed.body, 1)
    ast_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    distinct_ops = tuple(sorted(set(operators)))
    warmup = max(2, min(600, int(raw_warmup)))
    complexity = min(6, max(1, (len(distinct_ops) + max(0, max_depth - 1)) // 2 + 1))

    return CompiledAlpha(
        expr=text,
        canonical_expr=canonical,
        ast_hash=ast_hash,
        warmup_bars=warmup,
        complexity=complexity,
        uses_cross_section=uses_cs,
        operators=distinct_ops,
        inputs=tuple(sorted(inputs)),
        depth=max_depth,
        nodes=node_count,
        _root=parsed.body,
    )


def _safe_div(a: np.ndarray | float, b: np.ndarray | float) -> np.ndarray:
    a_arr = np.asarray(a, dtype=float)
    b_arr = np.asarray(b, dtype=float)
    valid = np.isfinite(b_arr) & (np.abs(b_arr) > 1e-15)
    safe_b = np.where(valid, b_arr, 1.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        res = np.where(valid, a_arr / safe_b, np.nan)
    return res


def _ts_delay(x: np.ndarray, d: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    if arr.shape[0] > d:
        out[d:] = arr[:-d]
    return out


def _ts_delta(x: np.ndarray, d: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    return arr - _ts_delay(arr, d)


def _ts_pct_change(x: np.ndarray, d: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    prev = _ts_delay(arr, d)
    return _safe_div(arr - prev, prev)


def _rolling_views(x: np.ndarray, w: int) -> np.ndarray | None:
    arr = np.asarray(x, dtype=float)
    if arr.shape[0] < w:
        return None
    return np.lib.stride_tricks.sliding_window_view(arr, w, axis=0)


def _ts_mean(x: np.ndarray, w: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    views = _rolling_views(arr, w)
    if views is not None:
        out[w - 1 :] = np.mean(views, axis=-1)
    return out


def _ts_sum(x: np.ndarray, w: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    views = _rolling_views(arr, w)
    if views is not None:
        out[w - 1 :] = np.sum(views, axis=-1)
    return out


def _ts_std(x: np.ndarray, w: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    views = _rolling_views(arr, w)
    if views is not None:
        out[w - 1 :] = np.std(views, axis=-1, ddof=0)
    return out


def _ts_min(x: np.ndarray, w: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    views = _rolling_views(arr, w)
    if views is not None:
        out[w - 1 :] = np.min(views, axis=-1)
    return out


def _ts_max(x: np.ndarray, w: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    views = _rolling_views(arr, w)
    if views is not None:
        out[w - 1 :] = np.max(views, axis=-1)
    return out


def _ts_zscore(x: np.ndarray, w: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    mu = _ts_mean(arr, w)
    sd = _ts_std(arr, w)
    return (arr - mu) / (sd + 1e-12)


def _ts_rank(x: np.ndarray, w: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    views = _rolling_views(arr, w)
    if views is None:
        return out
    valid = np.all(np.isfinite(views), axis=-1)
    curr = views[..., -1:]
    less = np.sum(views < curr, axis=-1)
    equal = np.sum(views == curr, axis=-1)
    denom = max(1.0, float(w - 1))
    ranked = (less + 0.5 * (equal - 1.0)) / denom
    out[w - 1 :] = np.where(valid, ranked, np.nan)
    return out


def _decay_linear(x: np.ndarray, w: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    views = _rolling_views(arr, w)
    if views is None:
        return out
    weights = np.arange(1, w + 1, dtype=float)
    weights /= float(weights.sum())
    out[w - 1 :] = np.tensordot(views, weights, axes=([-1], [0]))
    return out


def _ts_argext(x: np.ndarray, w: int, *, take_max: bool) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    views = _rolling_views(arr, w)
    if views is None:
        return out
    valid = np.all(np.isfinite(views), axis=-1)
    safe = np.where(np.isfinite(views), views, -np.inf if take_max else np.inf)
    idx = np.argmax(safe, axis=-1) if take_max else np.argmin(safe, axis=-1)
    out[w - 1 :] = np.where(valid, idx / max(1.0, float(w - 1)), np.nan)
    return out


def _ts_cov_corr(x: np.ndarray, y: np.ndarray, w: int, *, corr: bool) -> np.ndarray:
    x_arr, y_arr = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
    out = np.full(x_arr.shape, np.nan, dtype=float)
    vx = _rolling_views(x_arr, w)
    vy = _rolling_views(y_arr, w)
    if vx is None or vy is None:
        return out
    dx = vx - np.mean(vx, axis=-1, keepdims=True)
    dy = vy - np.mean(vy, axis=-1, keepdims=True)
    cov = np.mean(dx * dy, axis=-1)
    if not corr:
        out[w - 1 :] = cov
        return out
    denom = np.sqrt(np.mean(dx * dx, axis=-1) * np.mean(dy * dy, axis=-1))
    c = _safe_div(cov, denom)
    out[w - 1 :] = np.clip(c, -1.0, 1.0)
    return out


def _ts_ema(x: np.ndarray, w: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    n = arr.shape[0]
    if n < w:
        return out
    alpha = 2.0 / (float(w) + 1.0)
    if arr.ndim == 1:
        state = np.nan
        seen = 0
        for t in range(n):
            v = arr[t]
            if not math.isfinite(v):
                state = np.nan
                seen = 0
                continue
            if seen == 0:
                state = v
            else:
                state = alpha * v + (1.0 - alpha) * state
            seen += 1
            if seen >= w:
                out[t] = state
        return out
    for col in range(arr.shape[1]):
        out[:, col] = _ts_ema(arr[:, col], w)
    return out


def _atr(env: dict[str, np.ndarray], w: int) -> np.ndarray:
    high = env["high"]
    low = env["low"]
    close = env["close"]
    prev_c = _ts_delay(close, 1)
    hl = high - low
    tr_full = np.maximum(
        hl,
        np.maximum(np.abs(high - prev_c), np.abs(low - prev_c)),
    )
    # 首根有效上市 K 线（prev_c 为 NaN 但当日 high/low 有限）用 high - low，避免新上市首根被误置 NaN
    tr = np.where(np.isfinite(prev_c), tr_full, hl)
    return _ts_mean(tr, w)


def _rsi_1d(arr: np.ndarray, w: int) -> np.ndarray:
    out = np.full_like(arr, np.nan, dtype=float)
    finite_idx = np.flatnonzero(np.isfinite(arr))
    if len(finite_idx) == 0:
        return out
    i0 = int(finite_idx[0])
    seg = arr[i0:]
    if len(seg) <= w:
        return out
    # 若中间存在非有限值，仅沿因果前值填充给指标，再把非有限位置还原为 NaN
    filled = seg.copy()
    last = float(filled[0])
    for t in range(len(filled)):
        if math.isfinite(filled[t]):
            last = float(filled[t])
        else:
            filled[t] = last
    vals = rsi_indicator(filled, w)
    vals[:w] = np.nan
    vals[~np.isfinite(seg)] = np.nan
    out[i0:] = vals
    return out


def _rsi_expr(x: np.ndarray, w: int) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    if arr.ndim == 1:
        return _rsi_1d(arr, w)
    out = np.full_like(arr, np.nan, dtype=float)
    for col in range(arr.shape[1]):
        out[:, col] = _rsi_1d(arr[:, col], w)
    return out


def _require_panel(x: np.ndarray, op: str) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    if arr.ndim != 2:
        raise AlphaDslError(
            "cs_requires_panel",
            f"横截面算子 {op} 需要二维多标的面板 (T, N)，单标的请使用 ts_* 算子。",
        )
    return arr


def _cs_demean(x: np.ndarray) -> np.ndarray:
    arr = _require_panel(x, "cs_demean")
    finite = np.isfinite(arr)
    cnt = np.sum(finite, axis=1, keepdims=True)
    safe = np.where(finite, arr, 0.0)
    mu = np.where(cnt > 0, np.sum(safe, axis=1, keepdims=True) / np.where(cnt > 0, cnt, 1.0), np.nan)
    return arr - mu


def _cs_zscore(x: np.ndarray) -> np.ndarray:
    arr = _require_panel(x, "cs_zscore")
    finite = np.isfinite(arr)
    cnt = np.sum(finite, axis=1, keepdims=True)
    safe = np.where(finite, arr, 0.0)
    denom = np.where(cnt > 0, cnt, 1.0)
    mu = np.where(cnt > 0, np.sum(safe, axis=1, keepdims=True) / denom, np.nan)
    diff = np.where(finite, arr - np.where(np.isfinite(mu), mu, 0.0), 0.0)
    var = np.where(cnt > 0, np.sum(diff * diff, axis=1, keepdims=True) / denom, np.nan)
    sd = np.sqrt(var)
    return (arr - mu) / (sd + 1e-12)


def _cs_rank(x: np.ndarray) -> np.ndarray:
    arr = _require_panel(x, "cs_rank")
    out = np.full_like(arr, np.nan, dtype=float)
    for t in range(arr.shape[0]):
        row = arr[t]
        mask = np.isfinite(row)
        idx = np.flatnonzero(mask)
        m = len(idx)
        if m == 0:
            continue
        if m == 1:
            out[t, idx[0]] = 0.5
            continue
        vals = row[idx]
        order = np.argsort(vals, kind="mergesort")
        svals = vals[order]
        ranks = np.empty(m, dtype=float)
        i = 0
        while i < m:
            j = i + 1
            while j < m and svals[j] == svals[i]:
                j += 1
            avg = 0.5 * (i + j - 1)
            ranks[order[i:j]] = avg / float(m - 1)
            i = j
        out[t, idx] = ranks
    return out


def _prepare_env(arrays: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    if "close" not in arrays:
        raise AlphaDslError("missing_close", "输入数组缺少 close 列。")
    close = np.asarray(arrays["close"], dtype=float)
    open_ = np.asarray(arrays["open"], dtype=float) if "open" in arrays else close
    high = np.asarray(arrays["high"], dtype=float) if "high" in arrays else close
    low = np.asarray(arrays["low"], dtype=float) if "low" in arrays else close
    volume = np.asarray(arrays["volume"], dtype=float) if "volume" in arrays else np.zeros_like(close)
    if "vwap" in arrays and np.asarray(arrays["vwap"]).size:
        vwap = np.asarray(arrays["vwap"], dtype=float)
    else:
        vwap = (high + low + close) / 3.0
    returns = _ts_pct_change(close, 1)
    env: dict[str, np.ndarray] = {
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
        "vwap": vwap,
        "returns": returns,
    }
    for fname in FEATURE_COLUMNS:
        raw = arrays.get(fname)
        if raw is None:
            continue
        f_arr = np.asarray(raw, dtype=float)
        if f_arr.shape == close.shape and np.any(np.isfinite(f_arr)):
            env[fname] = f_arr
    return env


def _to_array(val: Any, ref: np.ndarray) -> np.ndarray:
    arr = np.asarray(val, dtype=float)
    if arr.ndim == 0:
        return np.full(ref.shape, float(arr), dtype=float)
    return arr


def _const_int_val(node: ast.AST) -> int:
    if isinstance(node, ast.Constant):
        return int(node.value)  # type: ignore[arg-type]
    if isinstance(node, ast.UnaryOp) and isinstance(node.operand, ast.Constant):
        val = int(node.operand.value)  # type: ignore[arg-type]
        return -val if isinstance(node.op, ast.USub) else val
    raise AlphaDslError("invalid_window", "窗口参数必须为常量整数。")


def _eval_node(node: ast.AST, env: dict[str, np.ndarray]) -> Any:
    if isinstance(node, ast.Constant):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise AlphaDslError("missing_feature", f"缺少特征列 {node.id}，不会填 0 伪造。")
        return env[node.id]
    if isinstance(node, ast.UnaryOp):
        v = _eval_node(node.operand, env)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, env)
        right = _eval_node(node.right, env)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return _safe_div(left, right)
    if isinstance(node, ast.Compare):
        left = np.asarray(_eval_node(node.left, env), dtype=float)
        right = np.asarray(_eval_node(node.comparators[0], env), dtype=float)
        op = node.ops[0]
        with np.errstate(invalid="ignore"):
            if isinstance(op, ast.Gt):
                flag = left > right
            elif isinstance(op, ast.GtE):
                flag = left >= right
            elif isinstance(op, ast.Lt):
                flag = left < right
            else:
                flag = left <= right
        return np.where(np.isfinite(left) & np.isfinite(right) & flag, 1.0, 0.0)
    if isinstance(node, ast.Call):
        op = node.func.id  # type: ignore[attr-defined]
        args = node.args
        ref = env["close"]

        if op == "ts_delay":
            return _ts_delay(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_delta":
            return _ts_delta(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_pct_change":
            return _ts_pct_change(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_mean":
            return _ts_mean(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_ema":
            return _ts_ema(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_std":
            return _ts_std(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_sum":
            return _ts_sum(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_min":
            return _ts_min(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_max":
            return _ts_max(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_rank":
            return _ts_rank(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_zscore":
            return _ts_zscore(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "decay_linear":
            return _decay_linear(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_argmax":
            return _ts_argext(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]), take_max=True)
        if op == "ts_argmin":
            return _ts_argext(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]), take_max=False)
        if op == "rsi_expr":
            return _rsi_expr(_to_array(_eval_node(args[0], env), ref), _const_int_val(args[1]))
        if op == "ts_corr":
            return _ts_cov_corr(
                _to_array(_eval_node(args[0], env), ref),
                _to_array(_eval_node(args[1], env), ref),
                _const_int_val(args[2]),
                corr=True,
            )
        if op == "ts_cov":
            return _ts_cov_corr(
                _to_array(_eval_node(args[0], env), ref),
                _to_array(_eval_node(args[1], env), ref),
                _const_int_val(args[2]),
                corr=False,
            )
        if op == "atr":
            return _atr(env, _const_int_val(args[0]))
        if op == "cs_rank":
            return _cs_rank(_to_array(_eval_node(args[0], env), ref))
        if op == "cs_zscore":
            return _cs_zscore(_to_array(_eval_node(args[0], env), ref))
        if op == "cs_demean":
            return _cs_demean(_to_array(_eval_node(args[0], env), ref))
        if op == "abs":
            return np.abs(_eval_node(args[0], env))
        if op == "sign":
            return np.sign(_eval_node(args[0], env))
        if op == "log":
            v = np.asarray(_eval_node(args[0], env), dtype=float)
            with np.errstate(divide="ignore", invalid="ignore"):
                return np.where(v > 0.0, np.log(np.where(v > 0.0, v, 1.0)), np.nan)
        if op == "sqrt":
            v = np.asarray(_eval_node(args[0], env), dtype=float)
            with np.errstate(invalid="ignore"):
                return np.where(v >= 0.0, np.sqrt(np.where(v >= 0.0, v, 0.0)), np.nan)
        if op == "min":
            return np.minimum(_eval_node(args[0], env), _eval_node(args[1], env))
        if op == "max":
            return np.maximum(_eval_node(args[0], env), _eval_node(args[1], env))
        if op == "clip":
            return np.clip(
                _eval_node(args[0], env),
                _eval_node(args[1], env),
                _eval_node(args[2], env),
            )
        if op == "where":
            cond = np.asarray(_eval_node(args[0], env), dtype=float)
            a = _eval_node(args[1], env)
            b = _eval_node(args[2], env)
            return np.where(np.nan_to_num(cond, nan=0.0) > 0.0, a, b)

    raise AlphaDslError("eval_error", f"不支持的求值节点：{type(node).__name__}")


def score_to_signal(
    score: np.ndarray,
    *,
    entry: float = 0.5,
    exit: float = 0.0,
    zscore_window: int = 60,
    hold: bool = True,
) -> np.ndarray:
    """将连续因子打分严格因果地转换为 {-1, 0, +1} 离散交易信号。"""
    arr = np.asarray(score, dtype=float).ravel()
    n = len(arr)
    if n == 0:
        return np.zeros(0, dtype=float)

    zw = max(0, int(zscore_window or 0))
    norm = _ts_zscore(arr, zw) if zw >= 5 else arr.copy()

    ent = abs(float(entry))
    ext = max(0.0, min(ent, abs(float(exit))))

    out = np.zeros(n, dtype=float)
    pos = 0.0
    for t in range(n):
        v = float(norm[t])
        if not math.isfinite(v):
            pos = 0.0
            out[t] = 0.0
            continue
        if v > ent:
            pos = 1.0
        elif v < -ent:
            pos = -1.0
        elif hold:
            if pos > 0.0 and v < ext:
                pos = 0.0
            elif pos < 0.0 and v > -ext:
                pos = 0.0
        else:
            pos = 0.0
        out[t] = pos
    return out


def rank_score_to_long_short(
    score: np.ndarray,
    *,
    top_q: float = 0.20,
    allow_short: bool = False,
    min_names: int = 2,
    tradable_mask: np.ndarray | None = None,
) -> np.ndarray:
    """将 2D (T, N) 截面因子打分映射为等权多头或多空目标权重矩阵。"""
    arr = np.asarray(score, dtype=float)
    if arr.ndim != 2:
        raise AlphaDslError("cs_requires_panel", "rank_score_to_long_short 需要二维面板 (T, N)。")
    t_len, n_sym = arr.shape
    weights = np.zeros((t_len, n_sym), dtype=float)
    mask_base = (
        np.asarray(tradable_mask, dtype=bool)
        if tradable_mask is not None
        else np.ones((t_len, n_sym), dtype=bool)
    )
    q = min(0.5, max(0.01, float(top_q)))
    floor_n = max(1, int(min_names))
    for t in range(t_len):
        elig = np.flatnonzero(mask_base[t] & np.isfinite(arr[t]))
        m = len(elig)
        if m < floor_n:
            continue
        order = elig[np.argsort(-arr[t, elig], kind="mergesort")]
        k = min(m, max(floor_n, int(math.ceil(m * q))))
        longs = order[:k]
        if allow_short and m >= 2 * floor_n:
            k_short = min(m - len(longs), k)
            shorts = order[-k_short:] if k_short > 0 else np.zeros(0, dtype=int)
            if len(shorts) >= floor_n:
                weights[t, longs] = 0.5 / float(len(longs))
                weights[t, shorts] = -0.5 / float(len(shorts))
            else:
                weights[t, longs] = 1.0 / float(len(longs))
        else:
            weights[t, longs] = 1.0 / float(len(longs))
    return weights
