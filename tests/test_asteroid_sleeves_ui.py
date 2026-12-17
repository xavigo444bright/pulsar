"""§16 小行星三线板块 · pin · 资产点 · 废 mod-paper 契约。"""

import base64
from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.api.app import create_app
from pulsar.config import Settings
from pulsar.runtime import build_runtime


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_chat_backend="rules",
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_fx_usd_cny=7.25,
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_home_has_sleeve_board_hooks_and_drops_paper_assets(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    home = client.get("/").text

    assert 'id="mod-asteroids"' in home
    assert 'id="asteroids-body"' in home
    assert 'id="chrome-assets-dot"' in home
    assert 'id="chrome-assets-pop"' in home
    assert 'id="asteroid-pin"' in home
    assert ">钉住<" in home or 'id="asteroid-pin"' in home and "钉住" in home
    assert "钉到脉冲" not in home
    assert 'id="mod-paper"' not in home
    assert 'class="module mod-paper"' not in home
    assert 'id="paper-body"' not in home
    assert "模拟实盘与复盘自进化" not in home
    assert 'class="module mod-assets"' not in home
    assert 'id="assets-body"' not in home
    assert "个人资产纵览" not in home
    assert "已 pin" not in home
    assert "grid-area: assets" not in home
    assert "grid-area: paper" not in home
    assert 'id="mod-tape"' not in home
    assert '"tape     pulse"' not in home
    assert '"asteroids"' in home
    assert '"factors"' in home
    assert '"pulse"' in home
    assert '"assets   tape"' not in home
    assert "#F7931A" in home
    assert "function sleeveBadgeMarkup" in home
    assert 'id="asteroid-sleeve-crypto_spot"' in home
    assert 'id="asteroid-sleeve-us_equity"' in home
    assert 'id="asteroid-sleeve-us_future"' in home
    assert 'id="asteroid-sleeve-head-crypto_spot"' in home
    assert 'id="asteroid-belt-crypto_spot"' in home
    assert 'id="asteroid-collapsed-crypto_spot"' in home
    assert "renderAsteroidBelt" in home
    assert "paintChromeAssets" in home
    assert "data-pinned" in home
    # 角标：BTC 橙圆白₿矢量；美股丝带 N base64；美股期货 G2 线框合约（#0A1B2E）
    badge_src = home[home.index("function sleeveBadgeMarkup"): home.index("function pinGlyphSvg")]
    assert badge_src.count("data:image/png;base64,") == 1
    assert "/marks/nasdaq-ribbon-n.png" not in badge_src
    assert "/marks/us-future-contract-flat.png" not in badge_src
    assert "iVBORw0KGgoAAAANSUhEUgAAANQ" not in badge_src
    assert 'viewBox="0 0 64 64"' in badge_src
    assert "#F7931A" in badge_src
    assert "#0A1B2E" in badge_src
    assert "<text" not in badge_src
    assert "asteroid-sleeve-mark-img" in badge_src
    assert "object-fit: contain" in home
    marks = Path(__file__).resolve().parents[1] / "src/pulsar/api/static/marks"
    expected_eq = base64.b64encode((marks / "nasdaq-ribbon-n.png").read_bytes()).decode("ascii")
    assert expected_eq in badge_src
    assert len(expected_eq) > 1000
    for mark_name in ("pulsar-star-core.jpg", "pulsar-p2.svg", "sputnik-s1.svg", "us-future-contract.svg"):
        assert (marks / mark_name).exists(), f"missing synced mark: {mark_name}"

    # 52px 紧凑空态 + 右侧已收起折叠按钮 + 删除冗余底注
    assert 'class="asteroid-empty-strip"' in home
    assert "暂无露出的小行星 · 在尘埃云回测后可升格" in home
    assert "data-collapsed-sleeve" in home
    assert ".btn-ghost.asteroid-collapsed-toggle {" in home
    assert ".btn-ghost.asteroid-collapsed-toggle::after {" in home
    assert "min-height: var(--hit);" in home[home.index(".btn-ghost.asteroid-collapsed-toggle::after") : home.index(".btn-ghost.asteroid-collapsed-toggle:hover")]
    assert "第一沙箱只拉真 K 线，不下单" not in home
    assert "已升级的策略包；点开看回测、假设与模拟实测" in home
    assert "--asteroid-card-h: 178px;" in home
    name_block = home[home.index(".asteroid-name {") : home.index(".asteroid-name::-webkit-scrollbar")]
    assert "overflow-y: visible;" in name_block
    assert "overflow-y: hidden" not in name_block
    model_block = home[home.index("#pulse-model {") : home.index("#pulse-model:hover")]
    assert "-webkit-appearance: none;" in model_block
    assert "appearance: none;" in model_block
    assert "height: var(--hit);" in model_block
    assert "line-height: calc(var(--hit) - 2px);" in model_block
    assert "data:image/svg+xml" in model_block
    assert "#pulse-model::picker-icon { display: none; }" in home
    assert "#pulse-model::-ms-expand { display: none; }" in home


def test_hidden_list_and_pin_visibility(tmp_path: Path):
    rt = _runtime(tmp_path)
    ov = rt.overview()
    assert "asteroids_hidden" in ov
    assert isinstance(ov["asteroids_hidden"], list)
    seed = next(row for row in ov["asteroids"] if row["id"] == "ast_rsi14_mr_crypto_spot")
    # 尘埃云闸门：种子未升格不算 board_ready
    assert seed["board_ready"] is False

    rt.db.set_promotion("rsi14_slope", "crypto_spot", "rejected", "did_not_beat_incumbent")
    again = rt.overview()
    hidden_ids = {row["id"] for row in again["asteroids_hidden"]}
    assert "ast_rsi14_slope_crypto_spot" in hidden_ids
    assert "ast_rsi14_slope_crypto_spot" not in {row["id"] for row in again["asteroids"]}
    assert again["asteroids_hidden_n"] >= 1

    client = TestClient(create_app(rt))
    payload = client.get("/v1/asteroids").json()
    assert "asteroids_hidden" in payload
    assert any(row["id"] == "ast_rsi14_slope_crypto_spot" for row in payload["asteroids_hidden"])


def test_pinned_rejected_stays_visible_not_in_hidden(tmp_path: Path):
    rt = _runtime(tmp_path)
    aid = "ast_rsi14_slope_crypto_spot"
    rt.overview()
    rt.patch_asteroid(aid, {"pinned": True})
    rt.db.set_promotion("rsi14_slope", "crypto_spot", "rejected", "did_not_beat_incumbent")
    ov = rt.overview()
    visible = next(row for row in ov["asteroids"] if row["id"] == aid)
    assert visible["pinned"] is True
    assert visible["hidden"] is False
    assert aid not in {row["id"] for row in ov["asteroids_hidden"]}


def test_draft_ids_not_on_board_lists(tmp_path: Path):
    """边界1：未升格草稿不进 overview.asteroids / asteroids_hidden。"""
    rt = _runtime(tmp_path)
    ov = rt.overview()
    ids = {row["id"] for row in ov["asteroids"]} | {row["id"] for row in ov["asteroids_hidden"]}
    assert not any(str(i).startswith("draft:") for i in ids)
