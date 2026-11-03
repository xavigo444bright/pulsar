# Pulse（脉冲）page override

Master: `design-system/pulsar/MASTER.md`. This file wins on the Pulse surface.

## Density

2/10 — spacious. One centered glass composer. Large continuous cream, not a board of panels.

## Layout

- No dashboard, tables, sleeve columns, module grid, gate table, or audit list.
- Chrome is one glass row: wordmark + mode. No disclaimer. Status icons and $ / ¥ sit in a second cluster under it. Not a status dashboard.
- LIVE / 停机 / 券商与盘口 are icons in that cluster, not on the composer.
- Empty: orb + hello + centered composer. Equal-size asteroid cards only if `overview.asteroids` has items (same 140×168 cell as Spinning).
- Quiet agent chrome on the composer, not a second dashboard: `#pulse-model` (Grok / DeepSeek / 兼容 / 本地规则), collapsed `#pulse-memory`, and `#pulse-self-improve` 「唤醒递归自我改进」 (≥44px). Switching model or granting a stage does **not** open live.
- Sessions (`#pulse-sessions`, `#pulse-session-new`): overlay rail, 44px 新对话. History list only after past chats, and only when the rail is open. Overlay does **not** shift the centered composer.
- After first message: thread is the only information surface; composer docks bottom.
- Waiting is `details.thinking#thinking-row`: small rotating pulsar + visible label 「思考」 + Cursor-like chevron. Not an orb alone, not 「发送中…」, not a CSS ring, not bouncing dots, not 「思考中」. Default collapsed; click summary (≥44px) to read `.thinking-body` muted prose. After the reply the same fold sits above the answer inside `.bot`, still collapsed. Abort is a quiet creek ghost. Edit is 「改」 on the user bubble.

## Motion

Composer is the shared element. Morph to Spinning’s mini Pulse window. Spring 420ms. Reduced motion = instant. Thinking pulsar: core still, beams sweep with `--ease-liquid`; reduced motion keeps the static star.

## Copy density

Greeting once（有事直接问 Pulsar）. No subtitle, no suggestion chips, no input placeholder. No second toolbar. Currency switch is Spinning-only. Visible wait copy is 「思考」 next to the pulsar; composer `aria-label` may say 脉冲在转. Abort = 中止. Edit = 改. Thinking summary = 思考. Session new = 新对话. History = 历史. Memory summary = 记忆. Memory hint = 脉冲会读也会写。这不是设置页，也不会打开主网。 Model picker labels: Grok / DeepSeek / 兼容 / 本地规则. Wake = 唤醒递归自我改进. Dialog intro = 这一阶段要自行进化量化策略，目标是模拟或已准许的成交收益。先看资源和权限，准许后才开工。 Primary = 准许开工. Ghost = 取消. Gates = 永不赋予：改停机门、改限额、挪用真实资金、外环私自打开主网. Live checkbox (disabled, unchecked) = 主网成交 · 不会被外环自己打开. Gaps = 缺口会写明缺什么，不编造舆情或真金。 Briefing kicker = 阶段简报.
