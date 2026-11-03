# Naming

- `RSI` / `rsi` in product copy, dashboard, and Python modules under `research/rsi/` means **Relative Strength Index** only.
- The outer loop is **Recursive Self-Improvement** / `recursive_self_improvement`. Never `rsi`, `RSI`, or `harness_rsi` as a name for that loop.
- Promotion key is `(factor_id, sleeve_id)` where sleeve is `crypto_spot` | `us_equity` | `us_future`.
- User-facing copy: 资产线, never “三个 sleeve”. Mode `paper` / `testnet` displays as **模拟实盘**.
- UI modes: **Pulse** / 脉冲（整页只跟 agent 对话）and **Spinning** / 自转（分模块的传统画布）。Default is Pulse.
- Code token `asteroid`; user-facing copy **小行星**. One pack = one `(factor_id, sleeve_id)` with hypothesis / mining / replay. Pulse may target a named asteroid; it is not the Pulse greeting orb.
- **挖掘大脑** / mining brain: Researcher `interpret` journal on each asteroid. Not a new factor family. `overview.asteroids[].default_name` is the seed title; custom names set `hypothesis_locked`. `pinned` only changes the Pulse row. `GET /v1/asteroids/{id}` also returns `default_name` and `mining` (`thesis`, `chain`, `narrative`, `next_action`, `claim_holds`).
