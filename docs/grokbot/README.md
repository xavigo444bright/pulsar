# Grok Bot workers

Planet-sheet Grok Bot research is folded (D035). Whole-agent Recursive Self-Improvement is the outer loop: quote resources, collect a human grant, then run. Legacy CLI still drains the old paper queue. Grok Bot cannot grant, cannot hold live keys, and cannot place orders.

## Named bots

Create three Bots. Same computer, so **do not store live keys there**.

### pulsar-researcher

Job: clone this repo, `pip install -e .`, `pulsar research`, then optionally `pulsar improve --mode thrifty --sleeve crypto_spot`. Stay inside the RSI family. Recursive Self-Improvement may only change the research harness. Never ask for Binance live or IBKR live credentials.

### pulsar-validator

Job: `pytest -q` and `pulsar overview`. If `noise_control` is not rejected, stop and report a product bug.

### pulsar-sentry

Job: poll `GET /v1/overview` if the API is running on this computer, or run `pulsar overview`. If kill switch is tripped, message the owner. Do not reset limits. Do not place orders.

## How to run on the Bot computer

```bash
git clone <this-repo>
cd pulsar
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env
# leave PULSAR_LIVE=false, do not paste live keys
pulsar seed
```

If you need HTTP MCP from another Bot, start `pulsar serve` on the operator computer and call `POST /mcp/call`. Tools are paper-scoped. `place_live_order` is always 403.

On the planet sheet, **Grok Bot** enqueues research plus replay for that asteroid (`POST /v1/grokbot`) and returns immediately. The serve process drains the queue in the background. Pulse tools still rename, pin, edit hypotheses, trip kill, and start local research, using the operator's chat key. Cursor's model list is not that chat loop. Grok Bot cannot grant, cannot hold live keys, and cannot place orders.

Pulse can also queue a job (`queue_grokbot`) without putting live keys in the payload. On that same computer, drain one job with:

```bash
pulsar grokbot jobs
pulsar grokbot work
```

Overnight is the same queue, not a second product. `pulsar grokbot overnight` drains jobs already queued until the wall-clock, round, or token budget in D009 stops it (`thrifty` / `chunked` / `global`). It does not open a cloud loop, does not install a scheduler, and does not run when the queue is empty. A Bot that can reach the API may call MCP `work_grokbot` for one job instead. The job runs where the API runs. Research fills stay on the local paper book.

## Skills to save after one demo

See `docs/grokbot/skills/`.
