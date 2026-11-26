"""第二沙箱对照在脉冲总览里的可读性（§11）。"""

from __future__ import annotations

from pulsar.agents.chat import format_overview, format_second_sandbox


FORBIDDEN = ("过门", "真宇宙", "风控")


def _base_overview(**sandbox: object) -> dict:
    return {
        "live_enabled": False,
        "kill": {},
        "accounts": [],
        "sandbox": sandbox,
        "quote_stream": {"running": False, "cache_last": {}},
        "board": [],
        "asteroids": [],
    }


def test_format_overview_empty_freezes():
    text = format_overview(_base_overview(freezes=[]))
    assert "还没有冻住的对照" in text
    assert "赢过现在最好的之后才会冻住" in text
    assert "冻住 0 条" not in text
    for word in FORBIDDEN:
        assert word not in text


def test_format_overview_three_sleeves_and_honesty():
    text = format_overview(
        _base_overview(
            freeze_n=3,
            freezes=[
                {"name": "相对强弱", "sleeve_id": "crypto_spot", "second_sample_n": 4, "fill_n": 1},
                {"name": "MACD", "sleeve_id": "us_equity", "second_sample_n": 2, "fill_n": 0},
                {"name": "趋势", "sleeve_id": "us_future", "second_sample_n": 0, "fill_n": 0},
            ],
            by_sleeve={"crypto_spot": 4, "us_equity": 2, "us_future": 0},
            second_sample_n=6,
            fill_n=1,
            pending_n=2,
            auto_follow=True,
            last_skip_summary={"no_new_bars": 1},
            last_skipped=[
                {
                    "reason": "no_new_bars",
                    "name": "趋势",
                    "sleeve_id": "us_future",
                    "factor_id": "trend",
                }
            ],
        )
    )
    assert "冻住 3 条" in text
    assert "BTC 现货第二段 4 根" in text
    assert "美股 2 根" in text
    assert "美股期货 0 根" in text
    assert "合计 6 根" in text
    assert "待下一根 2" in text
    assert "第二实测 1 笔" in text
    assert "冻住之后还没有新的真 K 线，没有编成交" in text
    assert "服务会自己跟进对照。还在等下一根真 K 线落下来" in text
    assert "对照还在变长，不会拿去准许盈透纸面" in text
    assert "第一沙箱只拉行情" in text
    assert "未开主网" in text
    assert "no_new_bars" not in text
    assert "sleeve_id" not in text
    for word in FORBIDDEN:
        assert word not in text
    # 递归自我改进不得缩写成 RSI；本段也不该把 RSI 当外环
    assert "RSI" not in text or "相对强弱" in text


def test_format_overview_aggregates_by_sleeve_when_field_missing():
    text = format_overview(
        _base_overview(
            freezes=[
                {"name": "A", "sleeve_id": "crypto_spot", "second_sample_n": 3, "fill_n": 0},
                {"name": "B", "sleeve_id": "us_equity", "second_sample_n": 5, "fill_n": 2},
                {"name": "C", "sleeve_id": "us_future", "second_sample_n": 1, "fill_n": 0},
            ],
            auto_follow=False,
        )
    )
    assert "BTC 现货第二段 3 根" in text
    assert "美股 5 根" in text
    assert "美股期货 1 根" in text
    assert "合计 9 根" in text
    assert "第二实测 2 笔" in text
    assert "服务会自己跟进对照" not in text


def test_format_overview_zero_sample_diagnoses_no_new_bars():
    text = format_overview(
        _base_overview(
            freezes=[
                {
                    "name": "相对强弱",
                    "sleeve_id": "crypto_spot",
                    "second_sample_n": 0,
                    "fill_n": 0,
                    "factor_id": "rsi14_mr",
                }
            ],
            second_sample_n=0,
            fill_n=0,
            auto_follow=False,
        )
    )
    assert "「相对强弱」BTC 现货：冻住之后还没有新的真 K 线，没有编成交。" in text
    assert "no_new_bars" not in text


def test_format_overview_not_paper_from_last_skip_summary_only():
    text = format_overview(
        _base_overview(
            freezes=[
                {
                    "name": "相对强弱",
                    "sleeve_id": "crypto_spot",
                    "second_sample_n": 2,
                    "fill_n": 0,
                }
            ],
            by_sleeve={"crypto_spot": 2, "us_equity": 0, "us_future": 0},
            second_sample_n=2,
            fill_n=0,
            last_skip_summary={"not_paper": 1},
            auto_follow=False,
        )
    )
    assert "还有策略没晋级到模拟实盘，不成交。" in text
    assert "还有策略还没晋级" not in text
    assert "not_paper" not in text


def test_format_second_sandbox_no_new_bars_and_unqualified():
    no_bars = format_second_sandbox(
        {
            "fills": [],
            "skipped": [
                {
                    "reason": "no_new_bars",
                    "name": "相对强弱",
                    "sleeve_id": "us_equity",
                    "factor_id": "rsi14_mr",
                }
            ],
            "reports": [],
            "walked": [],
        }
    )
    assert "「相对强弱」美股：冻住之后还没有新的真 K 线，没有编成交。" in no_bars
    assert "no_new_bars" not in no_bars
    assert "第一沙箱只拉行情" in no_bars

    bad = format_second_sandbox(
        {
            "fills": [],
            "skipped": [
                {
                    "reason": "unqualified",
                    "name": "相对强弱",
                    "sleeve_id": "crypto_spot",
                    "symbol": "BTCUSDT",
                    "factor_id": "rsi14_mr",
                }
            ],
            "reports": [],
        }
    )
    assert "「相对强弱」BTC 现货：研究档案不合格，跳过对照。" in bad
    assert "没有改这份已存的 K 线，也没有补造 K 线。" in bad
    assert "涉及 BTCUSDT。" in bad
    assert "unqualified" not in bad
    for word in FORBIDDEN:
        assert word not in bad


def test_format_second_sandbox_sample_without_fill():
    text = format_second_sandbox(
        {
            "fills": [],
            "skipped": [],
            "reports": [],
            "walked": [
                {
                    "asteroid_id": "ast_1",
                    "name": "相对强弱",
                    "sleeve_id": "crypto_spot",
                    "factor_id": "rsi14_mr",
                    "second_sample_n": 8,
                    "reason": None,
                }
            ],
        }
    )
    assert "「相对强弱」BTC 现货：第二段已有 8 根真 K 线。信号没变，没有新成交。" in text


def test_format_second_sandbox_busy():
    assert format_second_sandbox({"reason": "busy", "fills": [], "skipped": []}) == (
        "对照正在跟进，这一轮先跳过。"
    )


def test_format_second_sandbox_not_paper_and_no_local_tape():
    text = format_second_sandbox(
        {
            "fills": [],
            "skipped": [
                {"reason": "not_paper", "name": "候选甲", "sleeve_id": "us_equity", "factor_id": "a"},
                {
                    "reason": "no_local_tape",
                    "name": "候选乙",
                    "sleeve_id": "us_future",
                    "factor_id": "b",
                },
            ],
        }
    )
    assert "「候选甲」还没晋级到模拟实盘，不成交。" in text
    assert "「候选乙」美股期货：本机没有已存真 K 线，不成交。通道断了也不会编。" in text
    assert "not_paper" not in text
    assert "no_local_tape" not in text
