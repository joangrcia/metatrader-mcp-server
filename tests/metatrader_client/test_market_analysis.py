from datetime import datetime, timedelta, timezone
import importlib

import pandas as pd
import pytest

from metatrader_client.client_market import MT5Market
from metatrader_client.exceptions import InvalidParameterError

pattern_module = importlib.import_module("metatrader_client.market.analyze_candlestick_patterns")
multi_tf_module = importlib.import_module("metatrader_client.market.analyze_multi_timeframe")


def make_candles(rows) -> pd.DataFrame:
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    candles = []
    for index, row in enumerate(rows):
        candles.append(
            {
                "time": start + timedelta(minutes=index),
                "open": row[0],
                "high": row[1],
                "low": row[2],
                "close": row[3],
                "tick_volume": 100 + index,
                "spread": 2,
                "real_volume": 0,
            }
        )
    return pd.DataFrame(candles).sort_values("time", ascending=False)


def test_analyze_candlestick_patterns_detects_latest_bullish_engulfing(monkeypatch):
    rows = [
        (100, 101, 99, 100.5),
        (101, 102, 97, 98),
        (97, 103, 96, 102),
    ]
    monkeypatch.setattr(pattern_module, "get_candles_latest", lambda *args, **kwargs: make_candles(rows))

    result = pattern_module.analyze_candlestick_patterns(object(), "BTCUSD.vx", "H1", count=10)

    assert result["symbol"] == "BTCUSD.vx"
    assert result["timeframe"] == "H1"
    assert result["latest_candle"]["close"] == 102
    assert any(pattern["name"] == "bullish_engulfing" for pattern in result["latest_patterns"])
    assert "No trade recommendation" in result["notes"]


def test_analyze_candlestick_patterns_rejects_low_count():
    with pytest.raises(InvalidParameterError, match="count must be at least 5"):
        pattern_module.analyze_candlestick_patterns(object(), "BTCUSD.vx", "M1", count=3)


def test_analyze_multi_timeframe_returns_default_timeframes(monkeypatch):
    calls = []

    def fake_analyze(connection, symbol_name, timeframe, count, indicators):
        calls.append((connection, symbol_name, timeframe, count, indicators))
        return {"timeframe": timeframe}

    monkeypatch.setattr(multi_tf_module, "analyze_indicators", fake_analyze)

    connection = object()
    result = multi_tf_module.analyze_multi_timeframe(connection, "BTCUSD.vx", indicators=["rsi"])

    assert result["timeframes"] == ["M15", "H1", "H4", "D1"]
    assert set(result["analyses"]) == {"M15", "H1", "H4", "D1"}
    assert calls[0] == (connection, "BTCUSD.vx", "M15", 200, ["rsi"])
    assert "No trade recommendation" in result["notes"]


def test_analyze_multi_timeframe_rejects_too_many_timeframes():
    with pytest.raises(InvalidParameterError, match="timeframes cannot contain more than 8"):
        multi_tf_module.analyze_multi_timeframe(object(), "BTCUSD.vx", ["M1"] * 9)


def test_market_facade_forwards_new_analysis_methods(monkeypatch):
    calls = {}

    def fake_multi(connection, symbol_name, timeframes, count, indicators):
        calls["multi"] = (connection, symbol_name, timeframes, count, indicators)
        return {"multi": True}

    def fake_patterns(connection, symbol_name, timeframe, count):
        calls["patterns"] = (connection, symbol_name, timeframe, count)
        return {"patterns": True}

    monkeypatch.setattr("metatrader_client.client_market.analyze_multi_timeframe", fake_multi)
    monkeypatch.setattr("metatrader_client.client_market.analyze_candlestick_patterns", fake_patterns)

    connection = object()
    market = MT5Market(connection)

    assert market.analyze_multi_timeframe("BTCUSD.vx", ["H1"], 150, ["macd"]) == {"multi": True}
    assert market.analyze_candlestick_patterns("BTCUSD.vx", "H1", 80) == {"patterns": True}
    assert calls["multi"] == (connection, "BTCUSD.vx", ["H1"], 150, ["macd"])
    assert calls["patterns"] == (connection, "BTCUSD.vx", "H1", 80)
