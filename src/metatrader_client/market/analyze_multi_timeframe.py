from typing import Any, Dict, List

from ..exceptions import InvalidParameterError
from .analyze_indicators import analyze_indicators


DEFAULT_TIMEFRAMES = ["M15", "H1", "H4", "D1"]


def _normalize_timeframes(timeframes: List[str] | None) -> List[str]:
    if not timeframes:
        return DEFAULT_TIMEFRAMES.copy()

    normalized = []
    for timeframe in timeframes:
        value = timeframe.strip().upper()
        if value:
            normalized.append(value)

    return normalized or DEFAULT_TIMEFRAMES.copy()


def analyze_multi_timeframe(
    connection,
    symbol_name: str,
    timeframes: List[str] | None = None,
    count: int = 200,
    indicators: List[str] | None = None,
) -> Dict[str, Any]:
    """Calculate indicator analysis across multiple timeframes."""
    requested_timeframes = _normalize_timeframes(timeframes)
    if len(requested_timeframes) > 8:
        raise InvalidParameterError("timeframes cannot contain more than 8 values")

    analyses = {}
    for timeframe in requested_timeframes:
        analyses[timeframe] = analyze_indicators(
            connection,
            symbol_name=symbol_name,
            timeframe=timeframe,
            count=count,
            indicators=indicators,
        )

    return {
        "symbol": symbol_name,
        "timeframes": requested_timeframes,
        "count": count,
        "analyses": analyses,
        "notes": "Multi-timeframe indicator data only. No trade recommendation or financial advice is provided.",
    }
