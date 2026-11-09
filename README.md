# Pulsar

Paper-first personal wealth agent. Large models propose **published OHLCV catalog** factors (relative strength, MACD, bands, oscillators, trend, volume). A Jev-shaped **DecisionPort** makes typed judgments. Statistical gates and paper trading decide promotion. Code — not the model — places orders, and only inside isolated risk books.

**Not financial advice. Default is simulated/paper trading. Live Binance spot is a double-flag opt-in. IBKR live is not enabled in v1.**

中文：这是开源财富 Agent 的可演示雏形。默认 **脉冲 Pulse**（整页只跟 agent 说话）；**自转 Spinning** 再展开模块。挖因子在已登记的已发表 K 线目录里，不是只锁相对强弱。BTC 现货是第一条实盘闭环；美股/美股期货走 IBKR 纸交易适配。Grok Bot 只能跑研究与纸交易。

## 60-second demo

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
pulsar seed
pulsar serve
```

Pulse / Spinning UI: `http://127.0.0.1:8000`  
Health: `http://127.0.0.1:8000/health`

Optional Next.js workspace lives in `apps/web` if you want a separate frontend process.

Or one process:

```bash
docker compose up --build
```

Without exchange keys, Pulsar uses deterministic synthetic OHLCV for `BTCUSDT`, `SPY`, `QQQ`, `MES`.

## Connect paper tape (optional)

Do this **before** inventing more factors. The RSI family already mines; it is starving for a real book, not more modules.

**Binance research tape** (public klines, no key):

```bash
cp .env.example .env
# in .env
PULSAR_REMOTE_TAPE=true
BINANCE_TESTNET=true
pulsar research
```

Public klines prefer `data-api.binance.vision` (real BTC); `api.binance.com` is often geo-blocked. Testnet HMAC keys at [testnet.binance.vision](https://testnet.binance.vision) are used for a signed **account probe** (`pulsar venues`). Research still fills the **local** paper book at last close so cycles cannot spam the testnet account. Put API key/secret in `.env` only on your laptop.

**IBKR paper** (real SPY / MES history via TWS):

1. Install IBKR Client Portal / TWS, log into a **paper** account.
2. Configure → API → Enable ActiveX and Socket Clients. Port **7497** (paper). Check Read-Only API if you only want tape.
3. `pip install -e ".[brokers]"`
4. `.env`: `IBKR_ENABLED=true`, `IBKR_HOST=127.0.0.1`, `IBKR_PORT=7497`, `IBKR_PAPER=true`
5. `pulsar research`

If TWS is down, that sleeve falls back to synthetic bars. IBKR **live** stays off in v1. Grok Bot never gets these keys.

Replay a research cycle (gates + downsampled equity curves, not fill rollback):

```bash
pulsar research
pulsar replay
```

## What is gated

```
hypothesis → DecisionPort (published catalog?) → per-sleeve walk-forward / holdout vs sleeve champion (seed RSI(14))
         → paper only on the sleeve that passed (crypto_spot / us_equity / us_future)
         → live only if you opt in
         → cross-sleeve fragility is a diagnostic, not a hard gate
```

The LLM never receives a live order tool. Grok Bot MCP never exposes `place_live_order`.

## Markets

| Adapter | Asset | v1 depth |
| --- | --- | --- |
| `binance_spot` | BTC/USDT | sim / testnet / live opt-in |
| `ibkr_equity` | SPY / QQQ | paper (synthetic if TWS is off) |
| `ibkr_futures` | MES / ES | paper, **separate risk book** |
| `binance_perp` | — | reserved stub |

Binance-only clone still works. IBKR is optional.

## Architecture ports

- **DecisionPort** — `choice` / `score` / `noul`. Backends: `rules` (default), `llm`, `jev` (TypeSafe, optional).
- **MarketPort** — candles, account, orders. Factors never import `ccxt` or `ib_insync`.
- **ComputePort** — research may run on a Grok Bot computer; **execution stays local**.

## Agent roles

Researcher, Validator, Operator, RiskOfficer. See [docs/agent-spec.md](docs/agent-spec.md).

## Grok Bot

Named workers: `pulsar-researcher`, `pulsar-validator`, `pulsar-sentry`.  
They clone this repo **on the cloud computer**, run `pulsar research` in paper mode, and must never receive live keys.  
HTTP MCP: `GET /mcp/manifest`, `POST /mcp/call`. Guide: [docs/grokbot/README.md](docs/grokbot/README.md).

## Live opt-in

```
PULSAR_LIVE=true
PULSAR_LIVE_CONFIRM=I_UNDERSTAND_THE_RISK
```

Both required. IBKR live stays false in v1 regardless.

## Docs

- [AGENTS.md](AGENTS.md) — new-session entry
- [docs/pm-log/008-quant-agent-handoff.md](docs/pm-log/008-quant-agent-handoff.md) — progress, frozen constraints, remaining quant-agent iterations
- [DISCLAIMER.md](DISCLAIMER.md)
- [docs/NAMING.md](docs/NAMING.md) — RSI = Relative Strength Index only; Recursive Self-Improvement is always spelled out
- [docs/prd.md](docs/prd.md)
- [docs/agent-spec.md](docs/agent-spec.md)
- [docs/safety.md](docs/safety.md)
- [docs/eval-plan.md](docs/eval-plan.md)
- [docs/pm-log/DIARY.md](docs/pm-log/DIARY.md) — product decision diary for interview review

## Tests

```bash
pytest
```

CI runs the same suite, including agent permission evals.
