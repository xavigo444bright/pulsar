from datetime import date

from pulsar.markets.mining_backfill import prioritize_backfill_members


def test_backfill_puts_established_and_new_listings_ahead_of_stubs():
    members = [
        {"symbol": "OLD", "listed_from": "1996-01-02"},
        {"symbol": "NEWB", "listed_from": "2024-06-01"},
        {"symbol": "UNK"},
        {"symbol": "NEWA", "listed_from": "2025-01-15"},
        {"symbol": "AAPL", "listed_from": "1996-01-02"},
        {"symbol": "SCATR", "listed_from": "2026-10-08"},
        {"symbol": "OKLO", "listed_from": "2024-05-03"},
        {"symbol": "CRWV", "listed_from": "2025-03-28"},
        {"symbol": "MGOL", "listed_from": "2026-10-14"},
    ]
    out = [row["symbol"] for row in prioritize_backfill_members(members, date(2026, 11, 21))]
    assert out[0] == "AAPL"
    assert out.index("OLD") < out.index("OKLO")
    assert out.index("OKLO") < out.index("CRWV")
    assert out.index("CRWV") < out.index("MGOL")
    assert out.index("MGOL") < out.index("SCATR")
    assert out[-1] == "UNK"
