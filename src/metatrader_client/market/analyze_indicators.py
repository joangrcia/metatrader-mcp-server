from typing import Any, Dict, List

import pandas as pd

from ..exceptions import InvalidParameterError, MarketDataError
from .get_candles_latest import get_candles_latest


DEFAULT_INDICATORS = ["sma", "ema", "rsi", "atr", "macd", "bollinger"]


def _last_float(series: pd.Series):
    value = series.dropna().iloc[-1] if not series.dropna().empty else None
    return None if value is None else float(value)


def _round_optional(value, digits: int = 6):
    return None if value is None else round(float(value), digits)


def _normalize_indicators(indicators: List[str] | None) -> List[str]:
    if not indicators:
        return DEFAULT_INDICATORS.copy()
    normalized = []
    for indicator in indicators:
        value = indicator.strip().lower()
        if value:
            normalized.append(value)
    return normalized or DEFAULT_INDICATORS.copy()


def _safe_percent_change(current, previous):
    if current is None or previous in (None, 0):
        return None
    return ((current - previous) / previous) * 100


def analyze_indicators(
    connection,
    symbol_name: str,
    timeframe: str,
    count: int = 200,
    indicators: List[str] | None = None,
) -> Dict[str, Any]:
    """Calculate common technical indicators from recent candle data."""
    if count < 50:
        raise InvalidParameterError("count must be at least 50 for indicator analysis")

    requested = _normalize_indicators(indicators)
    unsupported = sorted(set(requested) - set(DEFAULT_INDICATORS))
    if unsupported:
        raise InvalidParameterError(f"Unsupported indicators: {', '.join(unsupported)}")

    candles = get_candles_latest(connection, symbol_name, timeframe, count)
    if candles is None or candles.empty:
        raise MarketDataError(f"No candle data available for symbol '{symbol_name}'")

    df = candles.sort_values("time", ascending=True).reset_index(drop=True)
    required_columns = {"time", "open", "high", "low", "close"}
    missing_columns = required_columns - set(df.columns)
    if missing_columns:
        raise MarketDataError(f"Candle data missing required columns: {', '.join(sorted(missing_columns))}")

    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    open_ = df["open"].astype(float)

    latest_close = float(close.iloc[-1])
    previous_close = float(close.iloc[-2]) if len(close) > 1 else None

    result: Dict[str, Any] = {
        "symbol": symbol_name,
        "timeframe": timeframe,
        "candles": int(len(df)),
        "latest_candle": {
            "time": df["time"].iloc[-1].isoformat() if hasattr(df["time"].iloc[-1], "isoformat") else str(df["time"].iloc[-1]),
            "open": _round_optional(open_.iloc[-1]),
            "high": _round_optional(high.iloc[-1]),
            "low": _round_optional(low.iloc[-1]),
            "close": _round_optional(latest_close),
        },
        "price_change": {
            "previous_close": _round_optional(previous_close),
            "change": _round_optional(latest_close - previous_close) if previous_close is not None else None,
            "change_percent": _round_optional(_safe_percent_change(latest_close, previous_close)),
        },
        "indicators": {},
        "notes": "Indicator data only. No trade recommendation or financial advice is provided.",
    }

    if "sma" in requested:
        result["indicators"]["sma"] = {
            "period_20": _round_optional(_last_float(close.rolling(window=20).mean())),
            "period_50": _round_optional(_last_float(close.rolling(window=50).mean())),
            "period_200": _round_optional(_last_float(close.rolling(window=200).mean())),
        }

    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_20 = close.ewm(span=20, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()
    ema_50 = close.ewm(span=50, adjust=False).mean()

    if "ema" in requested:
        result["indicators"]["ema"] = {
            "period_12": _round_optional(_last_float(ema_12)),
            "period_20": _round_optional(_last_float(ema_20)),
            "period_26": _round_optional(_last_float(ema_26)),
            "period_50": _round_optional(_last_float(ema_50)),
        }

    if "rsi" in requested:
        delta = close.diff()
        gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
        rs = gain / loss.replace(0, float("nan"))
        rsi = (100 - (100 / (1 + rs))).fillna(100)
        result["indicators"]["rsi"] = {"period_14": _round_optional(_last_float(rsi))}

    true_range = pd.concat(
        [
            high - low,
            (high - close.shift()).abs(),
            (low - close.shift()).abs(),
        ],
        axis=1,
    ).max(axis=1)

    if "atr" in requested:
        atr = true_range.ewm(alpha=1 / 14, adjust=False).mean()
        result["indicators"]["atr"] = {"period_14": _round_optional(_last_float(atr))}

    if "macd" in requested:
        macd_line = ema_12 - ema_26
        signal_line = macd_line.ewm(span=9, adjust=False).mean()
        histogram = macd_line - signal_line
        result["indicators"]["macd"] = {
            "line": _round_optional(_last_float(macd_line)),
            "signal": _round_optional(_last_float(signal_line)),
            "histogram": _round_optional(_last_float(histogram)),
        }

    if "bollinger" in requested:
        middle = close.rolling(window=20).mean()
        std = close.rolling(window=20).std()
        upper = middle + (std * 2)
        lower = middle - (std * 2)
        current_middle = _last_float(middle)
        current_upper = _last_float(upper)
        current_lower = _last_float(lower)
        result["indicators"]["bollinger"] = {
            "period_20": {
                "upper": _round_optional(current_upper),
                "middle": _round_optional(current_middle),
                "lower": _round_optional(current_lower),
                "width": _round_optional(current_upper - current_lower) if current_upper is not None and current_lower is not None else None,
            }
        }

    return result
