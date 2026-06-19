from typing import Any, Dict, List

import pandas as pd

from ..exceptions import InvalidParameterError, MarketDataError
from .get_candles_latest import get_candles_latest


def _round_optional(value, digits: int = 6):
    return None if value is None else round(float(value), digits)


def _candle_payload(row: pd.Series) -> Dict[str, Any]:
    time_value = row["time"]
    return {
        "time": time_value.isoformat() if hasattr(time_value, "isoformat") else str(time_value),
        "open": _round_optional(row["open"]),
        "high": _round_optional(row["high"]),
        "low": _round_optional(row["low"]),
        "close": _round_optional(row["close"]),
    }


def _add_pattern(patterns: List[Dict[str, Any]], name: str, candle: pd.Series, direction: str, confidence: float, description: str):
    patterns.append(
        {
            "name": name,
            "time": candle["time"].isoformat() if hasattr(candle["time"], "isoformat") else str(candle["time"]),
            "direction": direction,
            "confidence": round(confidence, 2),
            "description": description,
            "candle": _candle_payload(candle),
        }
    )


def _detect_single_candle_patterns(candle: pd.Series) -> List[Dict[str, Any]]:
    patterns: List[Dict[str, Any]] = []
    open_price = float(candle["open"])
    high = float(candle["high"])
    low = float(candle["low"])
    close = float(candle["close"])
    candle_range = high - low

    if candle_range <= 0:
        return patterns

    body = abs(close - open_price)
    upper_shadow = high - max(open_price, close)
    lower_shadow = min(open_price, close) - low
    body_ratio = body / candle_range

    if body_ratio <= 0.1:
        _add_pattern(
            patterns,
            "doji",
            candle,
            "neutral",
            0.7,
            "Open and close are very close, showing indecision.",
        )

    if body > 0 and lower_shadow >= body * 2 and upper_shadow <= body:
        _add_pattern(
            patterns,
            "hammer",
            candle,
            "bullish",
            0.75,
            "Long lower wick with small body, often watched for bullish rejection.",
        )

    if body > 0 and upper_shadow >= body * 2 and lower_shadow <= body:
        _add_pattern(
            patterns,
            "shooting_star",
            candle,
            "bearish",
            0.75,
            "Long upper wick with small body, often watched for bearish rejection.",
        )

    return patterns


def _detect_two_candle_patterns(previous: pd.Series, current: pd.Series) -> List[Dict[str, Any]]:
    patterns: List[Dict[str, Any]] = []
    prev_open = float(previous["open"])
    prev_close = float(previous["close"])
    current_open = float(current["open"])
    current_close = float(current["close"])

    previous_bearish = prev_close < prev_open
    previous_bullish = prev_close > prev_open
    current_bullish = current_close > current_open
    current_bearish = current_close < current_open

    if previous_bearish and current_bullish and current_open <= prev_close and current_close >= prev_open:
        _add_pattern(
            patterns,
            "bullish_engulfing",
            current,
            "bullish",
            0.85,
            "Bullish candle fully engulfs the previous bearish candle body.",
        )

    if previous_bullish and current_bearish and current_open >= prev_close and current_close <= prev_open:
        _add_pattern(
            patterns,
            "bearish_engulfing",
            current,
            "bearish",
            0.85,
            "Bearish candle fully engulfs the previous bullish candle body.",
        )

    return patterns


def analyze_candlestick_patterns(
    connection,
    symbol_name: str,
    timeframe: str,
    count: int = 100,
) -> Dict[str, Any]:
    """Detect common candlestick patterns from recent candle data."""
    if count < 5:
        raise InvalidParameterError("count must be at least 5 for candlestick pattern analysis")

    candles = get_candles_latest(connection, symbol_name, timeframe, count)
    if candles is None or candles.empty:
        raise MarketDataError(f"No candle data available for symbol '{symbol_name}'")

    df = candles.sort_values("time", ascending=True).reset_index(drop=True)
    required_columns = {"time", "open", "high", "low", "close"}
    missing_columns = required_columns - set(df.columns)
    if missing_columns:
        raise MarketDataError(f"Candle data missing required columns: {', '.join(sorted(missing_columns))}")

    df[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]].astype(float)

    patterns: List[Dict[str, Any]] = []
    for index in range(len(df)):
        current = df.iloc[index]
        patterns.extend(_detect_single_candle_patterns(current))
        if index > 0:
            patterns.extend(_detect_two_candle_patterns(df.iloc[index - 1], current))

    patterns = patterns[-20:]
    latest_time = df["time"].iloc[-1]
    latest_time_text = latest_time.isoformat() if hasattr(latest_time, "isoformat") else str(latest_time)

    return {
        "symbol": symbol_name,
        "timeframe": timeframe,
        "candles": int(len(df)),
        "latest_candle": _candle_payload(df.iloc[-1]),
        "latest_patterns": [pattern for pattern in patterns if pattern["time"] == latest_time_text],
        "recent_patterns": patterns,
        "supported_patterns": ["doji", "hammer", "shooting_star", "bullish_engulfing", "bearish_engulfing"],
        "notes": "Candlestick pattern data only. No trade recommendation or financial advice is provided.",
    }
