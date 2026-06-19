import importlib
from types import SimpleNamespace

from metatrader_client.client_order import MT5Order
from metatrader_client.types import TradeRequestActions
from metatrader_mcp.server import place_market_order as mcp_place_market_order


send_order_module = importlib.import_module("metatrader_client.order.send_order")


class DummyMarket:
    def __init__(self, connection):
        self.connection = connection

    def get_symbols(self, symbol):
        return [symbol]


class DummyConnection:
    def __init__(self, trade_safety):
        self.config = {"trade_safety": trade_safety}


def setup_mt5(monkeypatch):
    calls = {"order_send": 0}
    symbol_info = SimpleNamespace(filling_mode=1, digits=5, point=0.00001)
    tick = SimpleNamespace(ask=1.10000, bid=1.09990)

    monkeypatch.setattr(send_order_module, "MT5Market", DummyMarket)
    monkeypatch.setattr(send_order_module.mt5, "ORDER_FILLING_FOK", 0, raising=False)
    monkeypatch.setattr(send_order_module.mt5, "ORDER_FILLING_IOC", 1, raising=False)
    monkeypatch.setattr(send_order_module.mt5, "ORDER_FILLING_RETURN", 2, raising=False)
    monkeypatch.setattr(send_order_module.mt5, "symbol_select", lambda symbol, enable: True)
    monkeypatch.setattr(send_order_module.mt5, "symbol_info", lambda symbol: symbol_info)
    monkeypatch.setattr(send_order_module.mt5, "symbol_info_tick", lambda symbol: tick)
    monkeypatch.setattr(send_order_module.mt5, "last_error", lambda: (0, "OK"))

    def order_send(request):
        calls["order_send"] += 1
        return SimpleNamespace(request=SimpleNamespace(symbol=request["symbol"]), volume=request["volume"], price=request["price"], order=12345)

    monkeypatch.setattr(send_order_module.mt5, "order_send", order_send)
    return calls


def test_trade_safety_blocks_volume_above_configured_max(monkeypatch):
    calls = setup_mt5(monkeypatch)
    connection = DummyConnection({"max_volume": 0.5})

    result = send_order_module.send_order(
        connection,
        action=TradeRequestActions.DEAL,
        order_type="BUY",
        symbol="EURUSD",
        volume=1.0,
    )

    assert result == {
        "success": False,
        "message": "Trade safety guard blocked order: volume 1.0 exceeds max_volume 0.5",
        "data": None,
    }
    assert calls["order_send"] == 0


def test_trade_safety_requires_stop_loss_and_take_profit(monkeypatch):
    calls = setup_mt5(monkeypatch)
    connection = DummyConnection({"require_sl_tp": True})

    result = send_order_module.send_order(
        connection,
        action=TradeRequestActions.DEAL,
        order_type="BUY",
        symbol="EURUSD",
        volume=0.1,
        stop_loss=1.09900,
    )

    assert result == {
        "success": False,
        "message": "Trade safety guard blocked order: stop_loss and take_profit are required",
        "data": None,
    }
    assert calls["order_send"] == 0


def test_trade_safety_blocks_close_stop_loss_distance(monkeypatch):
    calls = setup_mt5(monkeypatch)
    connection = DummyConnection({"min_sl_tp_distance_points": 50})

    result = send_order_module.send_order(
        connection,
        action=TradeRequestActions.DEAL,
        order_type="BUY",
        symbol="EURUSD",
        volume=0.1,
        stop_loss=1.09980,
        take_profit=1.10100,
    )

    assert result == {
        "success": False,
        "message": "Trade safety guard blocked order: stop_loss is closer than 50 points",
        "data": None,
    }
    assert calls["order_send"] == 0


def test_trade_safety_dry_run_returns_request_without_sending(monkeypatch):
    calls = setup_mt5(monkeypatch)
    connection = DummyConnection({"dry_run": True})

    result = send_order_module.send_order(
        connection,
        action=TradeRequestActions.DEAL,
        order_type="BUY",
        symbol="EURUSD",
        volume=0.1,
        stop_loss=1.09900,
        take_profit=1.10100,
    )

    assert result["success"] is True
    assert result["dry_run"] is True
    assert result["message"] == "Trade safety guard dry-run: order was not sent"
    assert result["data"]["symbol"] == "EURUSD"
    assert result["data"]["volume"] == 0.1
    assert calls["order_send"] == 0


def test_order_facade_forwards_stop_loss_and_take_profit(monkeypatch):
    captured = {}

    def fake_place_market_order(connection, **kwargs):
        captured.update(kwargs)
        return {"error": False, "message": "ok", "data": None}

    monkeypatch.setattr("metatrader_client.client_order.place_market_order", fake_place_market_order)

    order = MT5Order(DummyConnection({}))
    result = order.place_market_order(
        type="BUY",
        symbol="EURUSD",
        volume=0.1,
        stop_loss=1.09900,
        take_profit=1.10100,
    )

    assert result["error"] is False
    assert captured == {
        "type": "BUY",
        "symbol": "EURUSD",
        "volume": 0.1,
        "stop_loss": 1.09900,
        "take_profit": 1.10100,
    }


def test_mcp_market_order_tool_forwards_stop_loss_and_take_profit():
    captured = {}

    class DummyOrder:
        def place_market_order(self, **kwargs):
            captured.update(kwargs)
            return {"error": False, "message": "ok", "data": kwargs}

    ctx = SimpleNamespace(
        request_context=SimpleNamespace(
            lifespan_context=SimpleNamespace(client=SimpleNamespace(order=DummyOrder()))
        )
    )

    result = mcp_place_market_order(
        ctx,
        symbol="EURUSD",
        volume=0.1,
        type="BUY",
        stop_loss=1.09900,
        take_profit=1.10100,
    )

    assert result["error"] is False
    assert captured == {
        "symbol": "EURUSD",
        "volume": 0.1,
        "type": "BUY",
        "stop_loss": 1.09900,
        "take_profit": 1.10100,
    }
