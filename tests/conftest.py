import pytest


@pytest.fixture(autouse=True)
def isolate_broker_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep pytest off the user's .env brokers. Explicit Settings() kwargs still win."""
    monkeypatch.setenv("PULSAR_REMOTE_TAPE", "false")
    monkeypatch.setenv("IBKR_ENABLED", "false")
    monkeypatch.setenv("BINANCE_API_KEY", "")
    monkeypatch.setenv("BINANCE_API_SECRET", "")
    monkeypatch.setenv("PULSAR_LIVE", "false")
    monkeypatch.setenv("PULSAR_LIVE_CONFIRM", "")
    monkeypatch.setenv("PULSAR_FX_USD_CNY", "7.25")
    monkeypatch.setenv("PULSAR_CHAT_BACKEND", "rules")
    monkeypatch.setenv("PULSAR_SENTIMENT", "false")
    monkeypatch.setenv("PULSAR_LLM_API_KEY", "")
    monkeypatch.setenv("PULSAR_DEEPSEEK_API_KEY", "")
