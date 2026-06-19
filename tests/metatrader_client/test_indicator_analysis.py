from datetime import datetime, timedelta, timezone
import importlib

import pandas as pd
import pytest

from metatrader_client.client_market import MT5Market
from metatrader_client.exceptions import InvalidParameterError

analyze_module = importlib.import_module("metatrader_client.market.analyze_indicators")


def make_candles(count: int = 220) -> pd.DataFrame:
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    rows = []
    for index in range(count):
        close = 100 + (index * 0.5)
        rows.append(
            {
                "time": start + timedelta(minutes=index),
                "open": close - 0.2,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "tick_volume": 100 + index,
                "spread": 2,
                "real_volume": 0,
            }
        )
    return pd.DataFrame(rows).sort_values("time", ascending=False)


def test_analyze_indicators_returns_default_indicator_payload(monkeypatch):
    monkeypatch.setattr(analyze_module, "get_candles_latest", lambda *args, **kwargs: make_candles())

    result = analyze_module.analyze_indicators(object(), "BTCUSD.vx", "M15")

    assert result["symbol"] == "BTCUSD.vx"
    assert result["timeframe"] == "M15"
    assert result["candles"] == 220
    assert result["latest_candle"]["close"] == 209.5
    assert set(result["indicators"]) == {"sma", "ema", "rsi", "atr", "macd", "bollinger"}
    assert result["indicators"]["sma"]["period_20"] is not None
    assert result["indicators"]["ema"]["period_50"] is not None
    assert result["indicators"]["rsi"]["period_14"] is not None
    assert result["indicators"]["atr"]["period_14"] is not None
    assert result["indicators"]["macd"]["histogram"] is not None
    assert result["indicators"]["bollinger"]["period_20"]["upper"] is not None
    assert "No trade recommendation" in result["notes"]


def test_analyze_indicators_can_limit_requested_indicators(monkeypatch):
    monkeypatch.setattr(analyze_module, "get_candles_latest", lambda *args, **kwargs: make_candles())

    result = analyze_module.analyze_indicators(object(), "EURUSD", "H1", indicators=["rsi", "macd"])

    assert set(result["indicators"]) == {"rsi", "macd"}


def test_analyze_indicators_rejects_low_count():
    with pytest.raises(InvalidParameterError, match="count must be at least 50"):
        analyze_module.analyze_indicators(object(), "EURUSD", "M1", count=20)


def test_analyze_indicators_rejects_unknown_indicator(monkeypatch):
    monkeypatch.setattr(analyze_module, "get_candles_latest", lambda *args, **kwargs: make_candles())

    with pytest.raises(InvalidParameterError, match="Unsupported indicators: ichimoku"):
        analyze_module.analyze_indicators(object(), "EURUSD", "M1", indicators=["rsi", "ichimoku"])


def test_market_facade_forwards_indicator_analysis(monkeypatch):
    calls = {}

    def fake_analyze(connection, symbol_name, timeframe, count, indicators):
        calls["args"] = (connection, symbol_name, timeframe, count, indicators)
        return {"ok": True}

    monkeypatch.setattr("metatrader_client.client_market.analyze_indicators", fake_analyze)

    connection = object()
    market = MT5Market(connection)

    result = market.analyze_indicators("BTCUSD.vx", "M5", 150, ["ema"])

    assert result == {"ok": True}
    assert calls["args"] == (connection, "BTCUSD.vx", "M5", 150, ["ema"])
