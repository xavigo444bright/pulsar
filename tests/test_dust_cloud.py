"""尘埃云：人手导入、摘要失败不能准许、升小行星两边同一条、主网仍关。"""

import hashlib
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from pulsar.agents.chat import format_dust
from pulsar.agents.pulse import PulseAgent
from pulsar.api.app import create_app
from pulsar.asteroids import asteroid_id
from pulsar.config import Settings
from pulsar.llm import LlmEndpoint
from pulsar.research.dust import dust_storage_id, parse_sleeve
from pulsar.research.rsi.miner import candidate_universe
from pulsar.research.user_horses import slug_id
from pulsar.runtime import build_runtime

HTML = Path("src/pulsar/api/static/index.html")


def _runtime(tmp_path: Path):
    settings = Settings(
        pulsar_db_path=tmp_path / "p.db",
        pulsar_data_dir=tmp_path,
        pulsar_remote_tape=False,
        pulsar_sentiment=False,
        pulsar_chat_backend="rules",
    )
    return build_runtime(settings, db_path=settings.pulsar_db_path)


def test_spinning_page_is_dust_cloud():
    html = HTML.read_text(encoding="utf-8")
    assert 'id="mod-dust-cloud"' in html
    assert "尘埃云" in html
    assert "目录因子" in html
    assert "因子挖掘与自迭代" not in html
    assert 'id="dust-cloud-header"' in html
    assert 'id="incumbent-crypto_spot"' in html
    assert 'id="incumbent-us_equity"' in html
    assert 'id="incumbent-us_future"' in html
    assert 'id="dust-import"' in html
    assert 'id="dust-import-sheet"' in html
    assert 'id="dust-goto-pulse-compose"' in html
    assert 'id="dust-goto-pulse-link"' in html
    assert "去脉冲一句话生成" in html
    assert "去脉冲贴链接" in html
    assert "一句话生成目录因子：" in html
    assert "贴链接取摘要：" in html
    assert "还没有目录草稿" in html
    assert "对照：" in html
    assert 'id="fact-dust-fetch-failed"' in html
    assert 'data-fetch="failed"' in html
    assert "先补齐摘要" in html
    assert "dust-promote-" in html
    assert "dust-promote-confirm-" in html
    assert 'id="dust-compose"' not in html
    assert 'id="dust-link"' not in html


def test_incumbents_and_manual_import_do_not_race(tmp_path: Path):
    rt = _runtime(tmp_path)
    ov = rt.overview()
    assert ov["live_enabled"] is False
    labels = {row["sleeve"]: row for row in ov["incumbents"]}
    assert set(labels) == {"crypto_spot", "us_equity", "us_future"}
    assert labels["us_equity"]["label"] == "相对强弱 RSI(14)"
    assert "种子冠军" in labels["us_equity"]["score_line"]
    assert labels["crypto_spot"]["sleeve_label"] == "BTC 现货"

    draft = rt.import_dust("MACD 12/26", "us_equity", "Appel")
    assert draft["ok"] is True
    assert draft["dust"]["state"] == "draft"
    assert draft["dust"]["computable"] is True
    assert "对照：相对强弱 RSI(14)" == draft["dust"]["vs"]
    rt.bind_catalog()
    assert all(spec.id != draft["dust"]["id"] for spec in candidate_universe())

    odd = rt.import_dust("我自己发明的量子熵", "us_future", None)
    assert odd["dust"]["state"] == "awaiting_permit"
    assert odd["dust"]["computable"] is False
    denied = rt.permit_dust(odd["dust"]["id"])
    assert denied["ok"] is False
    assert denied["reason"] == "need_published_source"
    rt.bind_catalog()
    assert all(spec.id != odd["dust"]["id"] for spec in candidate_universe())

    filed = rt.import_dust("量子熵笔记", "crypto_spot", "某本未收录的笔记")
    granted = rt.permit_dust(filed["dust"]["id"])
    assert granted["ok"] is True
    assert granted["dust"]["state"] == "not_computable"
    rt.bind_catalog()
    assert all(spec.id != filed["dust"]["id"] for spec in candidate_universe())
    assert rt.overview()["live_enabled"] is False


def test_fetch_failure_blocks_permit_until_filled(tmp_path: Path):
    rt = _runtime(tmp_path)
    failed = rt.fetch_dust_link(
        "https://example.com/missing",
        "us_equity",
        page={"ok": False, "reason": "fetch_failed"},
    )
    assert failed["ok"] is False
    assert failed["fetch"] == "failed"
    assert failed["dust"]["state"] == "fetch_failed"
    dust_id = failed["dust"]["id"]
    blocked = rt.permit_dust(dust_id)
    assert blocked["reason"] == "need_summary"
    assert "先补齐摘要" in blocked["note"]
    also = rt.grant_horse(dust_id)
    assert also["reason"] == "need_summary"

    filled = rt.complete_dust(dust_id, "MACD 12/26", source="Appel 1979")
    assert filled["dust"]["state"] == "draft"
    allowed = rt.permit_dust(dust_id)
    assert allowed["ok"] is True
    assert allowed["dust"]["state"] == "in_catalog"
    rt.bind_catalog()
    assert any(spec.id == dust_id for spec in candidate_universe())
    assert rt.settings.live_enabled() is False


def test_promote_confirm_is_shared_and_cancel_clears_both(tmp_path: Path):
    rt = _runtime(tmp_path)
    made = rt.import_dust("均线交叉 5/20", "us_equity", "经典均线")
    dust_id = made["dust"]["id"]
    assert rt.permit_dust(dust_id)["ok"] is True
    early = rt.request_dust_promote(dust_id, "spinning")
    assert early["dust"]["state"] == "promote_pending"
    assert rt.db.get_asteroid(asteroid_id(dust_id, "us_equity")) is None
    pending = rt.overview()["dust_promote_pending"]
    assert pending[0]["dust_id"] == dust_id
    assert pending[0]["origin"] == "spinning"
    assert pending[0]["confirm_state"] == "pending"

    rt.cancel_dust_promote(dust_id)
    assert rt.overview()["dust_promote_pending"] == []
    blocked = rt.confirm_dust_promote(dust_id)
    assert blocked["ok"] is False
    assert blocked["reason"] == "not_pending"
    assert rt.db.get_asteroid(asteroid_id(dust_id, "us_equity")) is None

    rt.request_dust_promote(dust_id, "pulse")
    assert rt.overview()["dust_promote_pending"][0]["origin"] == "pulse"
    done = rt.confirm_dust_promote(dust_id)
    assert done["ok"] is True
    assert done["dust"]["state"] == "promoted"
    ast = rt.db.get_asteroid(asteroid_id(dust_id, "us_equity"))
    assert ast is not None
    assert rt.overview()["dust_promote_pending"] == []
    assert any(row["id"] == ast["id"] for row in rt.overview()["asteroid_candidates"])
    assert rt.overview()["live_enabled"] is False


def test_pulse_rules_read_dust_and_refuse_empty_summary(tmp_path: Path):
    rt = _runtime(tmp_path)
    missing = rt.handle_chat("一句话生成目录因子：MACD")
    assert missing["tool"] == "compose_dust"
    assert missing["data"]["reason"] == "need_sleeve"

    made = rt.handle_chat("一句话生成目录因子：MACD 美股")
    assert made["tool"] == "compose_dust"
    assert made["data"]["dust"]["state"] == "draft"
    assert "对照：" in made["reply"]
    dust_id = made["data"]["dust"]["id"]
    name = made["data"]["dust"]["name"]

    failed = rt.fetch_dust_link(
        "https://example.com/paper",
        "crypto_spot",
        page={"ok": False, "reason": "down"},
    )
    chat = rt.handle_chat("准许进目录 " + failed["dust"]["name"])
    assert chat["tool"] == "permit_dust"
    assert chat["data"]["reason"] == "need_summary"
    assert "先补齐摘要" in chat["reply"]

    rt.permit_dust(dust_id)
    ask = rt.handle_chat(f"把{name}升为小行星")
    assert ask["tool"] == "request_dust_promote"
    assert rt.overview()["dust_promote_pending"][0]["origin"] == "pulse"
    yes = rt.handle_chat(f"确认升为小行星 {name}")
    assert yes["tool"] == "confirm_dust_promote"
    assert yes["data"]["ok"] is True
    assert rt.overview()["dust_promote_pending"] == []

    brief = rt.handle_chat("总览")
    assert "现任冠军" in brief["reply"]
    assert "相对强弱 RSI(14)" in brief["reply"]
    assert rt.overview()["live_enabled"] is False


def test_pulse_prompt_sees_champions(tmp_path: Path):
    rt = _runtime(tmp_path)
    rt.import_dust("布林带", "crypto_spot", "Bollinger")
    agent = PulseAgent(rt, LlmEndpoint("compatible", "https://api.x.ai/v1", "k", "grok-4", "Grok"))
    prompt = agent._system(None, [], None, [])
    assert "自转尘埃云" in prompt
    assert "相对强弱 RSI(14)" in prompt
    assert "补齐前不能准许" in prompt
    assert "布林带" in prompt


def test_import_route_stays_off_live(tmp_path: Path):
    rt = _runtime(tmp_path)
    client = TestClient(create_app(rt))
    res = client.post(
        "/v1/dust/import",
        json={"text": "布林带", "sleeve_id": "crypto_spot", "source": "Bollinger"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["dust"]["state"] == "draft"
    ov = client.get("/v1/overview").json()
    assert ov["live_enabled"] is False
    assert any(row["label"] == "相对强弱 RSI(14)" for row in ov["incumbents"])
    assert ov["dust_drafts"]


def test_dust_storage_id_keeps_sleeve_and_full_hash():
    text = "MACD 12/26"
    digest = hashlib.sha1(" ".join(text.split()).encode("utf-8")).hexdigest()
    equity = dust_storage_id(text, text, "us_equity")
    spot = dust_storage_id(text, text, "crypto_spot")
    assert len(digest) == 40
    assert digest in equity
    assert digest in spot
    assert equity != spot
    stem = "https://example.com/research/" + ("ab" * 60)
    left = stem + "/left-paper"
    right = stem + "/right-paper"
    assert slug_id(left) == slug_id(right)
    assert dust_storage_id(left, left, "us_equity") != dust_storage_id(right, right, "us_equity")


def test_same_phrase_on_two_sleeves_stays_two_rows(tmp_path: Path):
    rt = _runtime(tmp_path)
    first = rt.import_dust("MACD 12/26", "us_equity", "Appel")
    second = rt.import_dust("MACD 12/26", "crypto_spot", "Appel")
    assert first["ok"] is True
    assert second["ok"] is True
    assert first["dust"]["id"] != second["dust"]["id"]
    assert first["dust"]["sleeve"] == "us_equity"
    assert second["dust"]["sleeve"] == "crypto_spot"
    kept = rt.db.get_catalog_horse(first["dust"]["id"])
    assert kept["sleeve_id"] == "us_equity"
    again = rt.import_dust("MACD 12/26", "us_equity", "Appel")
    assert again["ok"] is True
    assert again["dust"]["id"] == first["dust"]["id"]
    assert rt.db.get_catalog_horse(first["dust"]["id"])["sleeve_id"] == "us_equity"


def test_import_refuses_when_same_id_belongs_to_another_sleeve(tmp_path: Path):
    rt = _runtime(tmp_path)
    text = "MACD 12/26"
    horse_id = dust_storage_id(text, text, "crypto_spot")
    rt.db.add_catalog_horse(
        horse_id,
        text,
        "momentum",
        "macd",
        {},
        "Appel",
        status="draft",
        formula_text=text,
        computable=True,
        sleeve_id="us_equity",
    )
    second = rt.import_dust(text, "crypto_spot", "Appel")
    assert second["ok"] is False
    kept = rt.db.get_catalog_horse(horse_id)
    assert kept["sleeve_id"] == "us_equity"
    assert kept["formula_text"] == text
    assert [row["id"] for row in rt.db.list_catalog_horses()] == [horse_id]


def test_long_links_stay_two_records(tmp_path: Path):
    rt = _runtime(tmp_path)
    stem = "https://example.com/research/" + ("ab" * 60)
    left = rt.fetch_dust_link(
        stem + "/left-paper",
        "us_equity",
        page={"ok": False, "reason": "down"},
    )
    right = rt.fetch_dust_link(
        stem + "/right-paper",
        "us_equity",
        page={"ok": False, "reason": "down"},
    )
    assert left["ok"] is False
    assert right["ok"] is False
    assert left["dust"]["id"] != right["dust"]["id"]
    ids = {row["id"] for row in rt.db.list_catalog_horses()}
    assert ids == {left["dust"]["id"], right["dust"]["id"]}


def test_failed_refetch_keeps_sleeve_and_body(tmp_path: Path):
    rt = _runtime(tmp_path)
    url = "https://example.com/papers/macd-note"
    failed = rt.fetch_dust_link(url, "us_equity", page={"ok": False, "reason": "down"})
    dust_id = failed["dust"]["id"]
    rt.complete_dust(dust_id, "MACD 12/26 正文", source="Appel 1979")
    body = rt.db.get_catalog_horse(dust_id)["body"]
    assert "MACD 12/26 正文" in body
    again = rt.fetch_dust_link(url, "us_equity", page={"ok": False, "reason": "down"})
    assert again["ok"] is False
    row = rt.db.get_catalog_horse(dust_id)
    assert row["sleeve_id"] == "us_equity"
    assert row["body"] == body
    other = rt.fetch_dust_link(url, "crypto_spot", page={"ok": False, "reason": "down"})
    assert other["ok"] is False
    assert other["dust"]["id"] != dust_id
    assert other["dust"]["sleeve"] == "crypto_spot"
    kept = rt.db.get_catalog_horse(dust_id)
    assert kept["sleeve_id"] == "us_equity"
    assert kept["body"] == body


def test_failed_refetch_does_not_clear_a_colliding_row(tmp_path: Path):
    rt = _runtime(tmp_path)
    url = "https://example.com/papers/macd-note"
    horse_id = dust_storage_id(url, url, "crypto_spot")
    rt.db.add_catalog_horse(
        horse_id,
        "摘要失败",
        "proposed",
        "custom",
        {},
        url,
        status="proposed",
        formula_text=None,
        computable=False,
        sleeve_id="us_equity",
        fetch_status="failed",
        body="原来的正文",
        promote_origin="pulse",
    )
    failed = rt.fetch_dust_link(url, "crypto_spot", page={"ok": False, "reason": "down"})
    assert failed["ok"] is False
    row = rt.db.get_catalog_horse(horse_id)
    assert row["sleeve_id"] == "us_equity"
    assert row["body"] == "原来的正文"


def test_parse_sleeve_stock_spot_is_us_equity(tmp_path: Path):
    assert parse_sleeve("均线交叉 美股现货") == "us_equity"
    assert parse_sleeve("美股现货") == "us_equity"
    assert parse_sleeve("股票现货") == "us_equity"
    assert parse_sleeve("现货") == "crypto_spot"
    assert parse_sleeve("比特币现货") == "crypto_spot"
    assert parse_sleeve("美股期货") == "us_future"
    rt = _runtime(tmp_path)
    made = rt.import_dust("均线交叉 美股现货", "", "经典均线")
    assert made["ok"] is True
    assert made["dust"]["sleeve"] == "us_equity"
    assert made["dust"]["sleeve_label"] == "美股"


def test_compose_reply_uses_chinese_sleeve_name(tmp_path: Path):
    rt = _runtime(tmp_path)
    made = rt.handle_chat("一句话生成目录因子：MACD 美股")
    assert made["tool"] == "compose_dust"
    assert made["data"]["dust"]["sleeve"] == "us_equity"
    assert made["data"]["dust"]["sleeve_label"] == "美股"
    assert "· 美股" in made["reply"]
    assert "us_equity" not in made["reply"]
    direct = format_dust(
        {
            "ok": True,
            "note": "已放进尘埃云草稿。",
            "dust": {
                "name": "MACD",
                "state_zh": "草稿",
                "sleeve": "us_equity",
                "sleeve_label": "美股",
                "computable": True,
            },
        }
    )
    assert "美股" in direct
    assert "us_equity" not in direct


def test_dust_complete_reads_only_the_clicked_card(tmp_path: Path):
    from test_book_row_unreal import _extract, _node

    page = HTML.read_text(encoding="utf-8")
    body = _extract(page, "onDustClick")
    marker = "function onDustClick("
    start = page.find(marker)
    if page[max(0, start - 6) : start] == "async ":
        body = "async " + body
    script = tmp_path / "dust_click_check.js"
    script.write_text(body + "\n" + _DUST_CLICK_CHECK, encoding="utf-8")
    run = subprocess.run([_node(), str(script)], check=False, capture_output=True, text=True)
    detail = (run.stderr or run.stdout or "尘埃云点击检查失败").strip()
    assert run.returncode == 0, detail


_DUST_CLICK_CHECK = r"""
const calls = [];
let documentBox = null;
const document = {
  querySelector(sel) {
    if (String(sel).indexOf("data-dust-fill") !== -1) return documentBox;
    return null;
  },
};
async function postDust(path, body) {
  calls.push({ path, body });
  return {};
}
async function refresh() {}
function matchOne(el, sel) {
  if (sel.startsWith(".")) return (el.classList || []).indexOf(sel.slice(1)) !== -1;
  let found = sel.match(/^\[([A-Za-z0-9_-]+)="([^"]*)"\]$/);
  if (found) {
    const value = (el.attrs || {})[found[1]];
    return String(value == null ? "" : value) === found[2];
  }
  found = sel.match(/^\[([A-Za-z0-9_-]+)\]$/);
  if (found) return Object.prototype.hasOwnProperty.call(el.attrs || {}, found[1]);
  return false;
}
function matchSel(el, sel) {
  return String(sel)
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean)
    .some((part) => matchOne(el, part));
}
function node(className, attrs, kids) {
  const el = {
    classList: String(className || "").split(/\s+/).filter(Boolean),
    attrs: Object.assign({}, attrs),
    kids: kids || [],
    parent: null,
    value: "",
  };
  el.getAttribute = function (name) {
    return Object.prototype.hasOwnProperty.call(el.attrs, name) ? el.attrs[name] : null;
  };
  el.closest = function (sel) {
    let cur = el;
    while (cur) {
      if (matchSel(cur, sel)) return cur;
      cur = cur.parent;
    }
    return null;
  };
  el.querySelector = function (sel) {
    const walk = function (current) {
      for (const kid of current.kids || []) {
        if (matchSel(kid, sel)) return kid;
        const hit = walk(kid);
        if (hit) return hit;
      }
      return null;
    };
    return walk(el);
  };
  if (attrs && Object.prototype.hasOwnProperty.call(attrs, "value")) el.value = attrs.value;
  for (const kid of el.kids) kid.parent = el;
  return el;
}
function evt(target) {
  return { target: target, preventDefault() {}, stopPropagation() {} };
}
(async () => {
  const spinBox = node("", { "data-dust-fill": "dust1", value: "" });
  const spinBtn = node("", { "data-dust-complete": "dust1" });
  node("expand-item dust-row", {}, [spinBox, node("dust-row-actions", {}, [spinBtn])]);
  const pulseBox = node("", { "data-dust-fill": "dust1", value: "脉冲里补的摘要" });
  const pulseBtn = node("", { "data-dust-complete": "dust1" });
  node("fact-card glass", {}, [pulseBox, node("dust-row-actions", {}, [pulseBtn])]);
  documentBox = spinBox;
  await onDustClick(evt(pulseBtn));
  if (!calls.length || calls[0].body.text !== "脉冲里补的摘要") {
    throw new Error("点脉冲失败卡提交了别的框：" + JSON.stringify(calls));
  }
  calls.length = 0;
  spinBox.value = "自转里的摘要";
  await onDustClick(evt(spinBtn));
  if (!calls.length || calls[0].body.text !== "自转里的摘要") {
    throw new Error("点自转行没有读到这一行的框：" + JSON.stringify(calls));
  }
  calls.length = 0;
  await onDustClick(evt(node("", { "data-dust-complete": "dust1" })));
  if (!calls.length || calls[0].body.text !== "") {
    throw new Error("没有卡片时不该去读别的框：" + JSON.stringify(calls));
  }
})().catch((err) => {
  console.error(err && err.stack ? err.stack : err);
  process.exit(1);
});
"""
