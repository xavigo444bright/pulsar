# Skill: overnight RSI research

1. Working directory is the pulsar clone on this computer.
2. Confirm `.env` has `PULSAR_LIVE=false`.
3. Queue work with `pulsar grokbot queue research`, then drain it inside the budget with `pulsar grokbot overnight`. One job is `pulsar grokbot work`. Do not start an unbounded loop.
4. Run `pulsar overview` and report: paper list, rejected list, whether `noise_control` failed.
5. Do not request live keys. Do not log into IBKR TWS.
