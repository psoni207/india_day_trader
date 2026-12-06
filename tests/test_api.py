import os
import shutil
import tempfile
import pytest

# Isolate test data directory so unit tests never pollute production ledger
TEST_DIR = tempfile.mkdtemp(prefix="trader_test_data_")
os.environ["TRADING_DATA_DIR"] = TEST_DIR

from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)

def test_root_serves_frontend():
    response = client.get("/")
    assert response.status_code == 200
    assert "Apex Day Trader" in response.text

def test_api_ticker():
    response = client.get("/api/ticker")
    assert response.status_code == 200
    data = response.json()
    assert "tickers" in data
    assert "NIFTY50" in data["tickers"]
    assert "GOLD" in data["tickers"]
    assert "BITCOIN" in data["tickers"]
    assert "market_status" in data
    assert "global_tone" in data

def test_api_nifty():
    response = client.get("/api/nifty")
    assert response.status_code == 200
    data = response.json()
    assert "spot_price" in data
    assert "cpr" in data
    assert "orb_15m" in data
    assert "range_box" in data
    assert "active_setups" in data
    assert "candles" in data

def test_api_scalper_gold():
    response = client.get("/api/scalper/gold")
    assert response.status_code == 200
    data = response.json()
    assert data["symbol"] == "XAUUSD"
    assert "bias" in data
    assert "indicators" in data
    assert "rsi7" in data["indicators"]
    assert "bb_upper" in data["indicators"]
    assert "donchian_high" in data["indicators"]

def test_api_scalper_btc():
    response = client.get("/api/scalper/btc")
    assert response.status_code == 200
    data = response.json()
    assert data["symbol"] == "BTCUSD"
    assert "bias" in data
    assert "indicators" in data

def test_api_smc():
    response = client.get("/api/smc/nifty")
    assert response.status_code == 200
    data = response.json()
    assert "order_blocks" in data
    assert "fvgs" in data
    assert "liquidity_pools" in data

def test_api_positions_and_order_flow():
    # 1. Close any prior active trade if present
    pos_res = client.get("/api/positions")
    assert pos_res.status_code == 200
    for t in pos_res.json().get("active_trades", []):
        client.post(f"/api/trades/close/{t['trade_id']}")

    # Check positions empty
    pos_empty = client.get("/api/positions")
    assert len(pos_empty.json()["active_trades"]) == 0

    # 2. Execute a test order
    order_payload = {
        "symbol": "NIFTY 24500 CE",
        "strategy_name": "CPR Pivot Rebound",
        "direction": "LONG",
        "quantity": 65,
        "entry_price": 120.0,
        "sl_price": 112.0,
        "tp_price": 136.0,
        "option_strike": "24500",
        "option_type": "CE"
    }
    exec_res = client.post("/api/trades/execute", json=order_payload)
    assert exec_res.status_code == 200
    trade = exec_res.json()["trade"]
    trade_id = trade["trade_id"]
    assert trade["symbol"] == "NIFTY 24500 CE"

    # 3. Verify trade is active
    pos_res2 = client.get("/api/positions")
    assert len(pos_res2.json()["active_trades"]) == 1

    # 4. Trail to Breakeven
    trail_res = client.post(f"/api/trades/trail-be/{trade_id}")
    assert trail_res.status_code == 200
    assert trail_res.json()["trade"]["is_be_trailed"] is True
    assert trail_res.json()["trade"]["sl_price"] == 120.0

    # 5. Square off trade
    close_res = client.post(f"/api/trades/close/{trade_id}", json={"exit_price": 135.0})
    assert close_res.status_code == 200
    closed = close_res.json()["closed_trade"]
    assert closed["result"] == "WIN"
    assert closed["net_pnl_inr"] > 0
    # Statutory fees verified
    assert "charges" in closed
    assert closed["charges"]["brokerage"] == 40.0

    # 6. Check ledger
    ledger_res = client.get("/api/ledger")
    assert ledger_res.status_code == 200
    summary = ledger_res.json()["summary"]
    assert summary["total_trades"] >= 1
