"""
FastAPI REST API & WebSocket Router for India Day Trader & Global Scalper.
Provides high-performance, asynchronous endpoints for all desks and live WebSocket streaming.
"""

import asyncio
import datetime as dt
from typing import Dict, Any, Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from pydantic import BaseModel

from ..core.market_feed import (
    fetch_nifty_spot_and_vix,
    fetch_gold_spot,
    fetch_bitcoin_spot,
    fetch_global_market_radar,
    is_nse_market_open
)
from ..core.nifty_options import scan_nifty_intraday_strategies, estimate_option_contract
from ..core.micro_scalper import evaluate_asset_micro_scalp, sync_all_positions
from ..core.smart_money import analyze_smc_levels
from ..core.risk_manager import compute_portfolio_analytics
from ..core.storage import (
    load_config,
    save_config,
    load_active_trades,
    save_active_trades,
    load_trade_ledger,
    record_closed_trade
)

router = APIRouter()


# -----------------------------------------------------------------------------
# PYDANTIC REQUEST SCHEMAS
# -----------------------------------------------------------------------------
class ExecuteTradeRequest(BaseModel):
    asset: Optional[str] = None
    symbol: str
    signal: Optional[str] = "BUY"
    direction: Optional[str] = "LONG"
    strategy: Optional[str] = None
    strategy_name: Optional[str] = None
    entry_price: Optional[float] = None
    stop_loss: Optional[float] = None
    sl_price: Optional[float] = None
    target_1: Optional[float] = None
    target_2: Optional[float] = None
    tp_price: Optional[float] = None
    lot_size: Optional[float] = None
    quantity: Optional[float] = None
    max_loss_inr: Optional[float] = None
    thesis: Optional[str] = ""
    option_strike: Optional[str] = None
    option_type: Optional[str] = None


class CloseTradeRequest(BaseModel):
    asset: Optional[str] = None
    trade_id: Optional[str] = None
    exit_price: Optional[float] = None
    reason: Optional[str] = "MANUAL_SQUARE_OFF"


# -----------------------------------------------------------------------------
# REST ENDPOINTS
# -----------------------------------------------------------------------------
@router.get("/ticker")
async def get_live_ticker_ribbon():
    """Returns top executive ticker ribbon across all assets and macro sentiment."""
    nifty = fetch_nifty_spot_and_vix()
    gold = fetch_gold_spot()
    btc = fetch_bitcoin_spot()
    macro = fetch_global_market_radar()
    cfg = load_config()

    gate = nifty.get("market_gate", {})
    tickers = {
        "NIFTY50": {
            "symbol": "NIFTY50",
            "name": "NIFTY 50",
            "price": nifty.get("spot", 24200.0),
            "change": nifty.get("change", 50.0),
            "change_pct": nifty.get("change_pct", 0.21),
            "currency": "INR",
            "formatted": f"₹{nifty.get('spot', 24200.0):,.2f}",
        },
        "BANKNIFTY": {
            "symbol": "BANKNIFTY",
            "name": "BANK NIFTY",
            "price": nifty.get("bank_nifty", 51200.0),
            "change": 120.0,
            "change_pct": 0.23,
            "currency": "INR",
            "formatted": f"₹{nifty.get('bank_nifty', 51200.0):,.2f}",
        },
        "GOLD": {
            "symbol": "GOLD",
            "name": "GOLD (XAU)",
            "price": gold.get("price", 2744.50),
            "change": 8.50,
            "change_pct": 0.31,
            "currency": "USD",
            "formatted": f"${gold.get('price', 2744.50):,.2f}",
        },
        "BITCOIN": {
            "symbol": "BITCOIN",
            "name": "BITCOIN (BTC)",
            "price": btc.get("price", 95200.0),
            "change": 450.0,
            "change_pct": 0.47,
            "currency": "USD",
            "formatted": f"${btc.get('price', 95200.0):,.2f}",
        },
        "INDIA_VIX": {
            "symbol": "INDIA_VIX",
            "name": "INDIA VIX",
            "price": nifty.get("vix", 13.50),
            "change": -0.25,
            "change_pct": -1.82,
            "currency": "PTS",
            "formatted": f"{nifty.get('vix', 13.50):.2f}",
        },
    }

    market_status = {
        "is_open": gate.get("is_open", False),
        "session_name": gate.get("status_text", "Market Closed"),
        "message": gate.get("status_text", "09:15 - 15:15 IST"),
        "current_ist": gate.get("current_time_ist", ""),
    }

    global_tone = {
        "tone": macro.get("overall_tone", "NEUTRAL"),
        "bias": "BULLISH" if macro.get("bullish_count", 0) >= macro.get("bearish_count", 0) else "BEARISH",
        "gift_nifty_gap": 65.0,
        "us_vix": 14.8,
        "india_vix": nifty.get("vix", 13.50),
    }

    return {
        "tickers": tickers,
        "market_status": market_status,
        "global_tone": global_tone,
        "nifty": nifty,
        "gold": gold,
        "bitcoin": btc,
        "macro": macro,
        "usd_inr": cfg.get("usd_inr_rate", 87.50),
        "timestamp": dt.datetime.now().strftime("%H:%M:%S IST")
    }


@router.get("/nifty")
async def get_nifty_terminal_data():
    """Returns NIFTY 50 Intraday radar, CPR pivots, 5m candles, and active/candidate setup."""
    return scan_nifty_intraday_strategies()


@router.get("/scalper/{asset}")
async def get_scalper_data(asset: str, timeframe: str = "1m"):
    """Returns micro-scalper data for Gold (XAUUSD) or Bitcoin (BTCUSD)."""
    asset_clean = asset.lower()
    if asset_clean not in ["gold", "bitcoin", "xauusd", "btcusd", "btc"]:
        raise HTTPException(status_code=400, detail="Invalid asset. Use 'gold' or 'bitcoin'.")
    target = "gold" if "gold" in asset_clean or "xau" in asset_clean else "bitcoin"
    return evaluate_asset_micro_scalp(target, timeframe=timeframe)


@router.get("/smc/{asset}")
async def get_smc_radar(asset: str = "NIFTY"):
    """Returns institutional order blocks and liquidity gaps."""
    return analyze_smc_levels(asset.upper())


@router.get("/positions")
async def get_active_positions():
    """Returns all open positions synchronized with current live prices."""
    trades = sync_all_positions()
    active_trades = []
    for key, t in trades.items():
        if isinstance(t, dict) and t.get("status") == "OPEN":
            active_trades.append({
                "trade_id": t.get("trade_id", key),
                "symbol": t.get("symbol", key.upper()),
                "strategy_name": t.get("strategy", "Scalp"),
                "direction": "LONG" if "BUY" in t.get("signal", "") or "CE" in t.get("signal", "") or t.get("direction") == "LONG" else "SHORT",
                "quantity": t.get("lot_size", 1),
                "lot_size": t.get("lot_size", 1),
                "entry_price": t.get("entry_price", 0.0),
                "current_price": t.get("live_price", t.get("entry_price", 0.0)),
                "sl_price": t.get("stop_loss", 0.0),
                "tp_price": t.get("target_1", 0.0),
                "is_be_trailed": t.get("is_breakeven_trailed", False),
                "unrealized_pnl": t.get("live_pnl_usd", 0.0),
                "unrealized_pnl_inr": t.get("live_pnl_inr", 0.0),
                "entry_time": t.get("opened_at", "")
            })
    return {
        "active_trades": active_trades,
        "positions": trades,
        "timestamp": dt.datetime.now().strftime("%H:%M:%S IST")
    }


@router.post("/trades/execute")
async def execute_trade(req: ExecuteTradeRequest):
    """Executes a new trade ticket and updates persistent active state."""
    trades = load_active_trades()
    raw_asset = (req.asset or req.symbol).lower()
    asset_key = "gold" if "gold" in raw_asset or "xau" in raw_asset else (
        "bitcoin" if "btc" in raw_asset or "bitcoin" in raw_asset else "nifty"
    )

    entry_px = float(req.entry_price or 100.0)
    sl_px = float(req.sl_price or req.stop_loss or (entry_px - 8.0))
    tp1_px = float(req.tp_price or req.target_1 or (entry_px + 16.0))
    tp2_px = float(req.target_2 or (entry_px + 24.0))
    qty = float(req.quantity or req.lot_size or (65.0 if asset_key == "nifty" else 1.0))
    direction = req.direction or ("LONG" if "BUY" in (req.signal or "BUY") else "SHORT")

    new_trade = {
        "status": "OPEN",
        "trade_id": f"TRD_{asset_key.upper()}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}",
        "asset": asset_key,
        "symbol": req.symbol,
        "signal": f"BUY {direction}",
        "direction": direction,
        "strategy": req.strategy or req.strategy_name or "Institutional Setup",
        "entry_price": entry_px,
        "live_price": entry_px,
        "stop_loss": sl_px,
        "sl_price": sl_px,
        "target_1": tp1_px,
        "target_2": tp2_px,
        "tp_price": tp1_px,
        "lot_size": qty,
        "quantity": qty,
        "max_loss_inr": req.max_loss_inr or abs(entry_px - sl_px) * qty,
        "live_pnl_inr": 0.0,
        "live_pnl_usd": 0.0,
        "is_breakeven_trailed": False,
        "is_be_trailed": False,
        "opened_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "thesis": req.thesis or ""
    }

    trades[asset_key] = new_trade
    save_active_trades(trades)

    return {"success": True, "trade": new_trade, "message": f"{req.symbol} trade executed successfully!"}


@router.post("/trades/trail-be/{trade_id}")
@router.post("/trades/trail-be")
async def trail_stop_to_breakeven(trade_id: Optional[str] = None, asset: Optional[str] = None):
    """Manually ratchets an active trade's stop loss to entry price (breakeven)."""
    trades = load_active_trades()
    target_key = None

    if trade_id:
        for k, t in trades.items():
            if isinstance(t, dict) and (t.get("trade_id") == trade_id or k.lower() == trade_id.lower()):
                target_key = k
                break
    if not target_key and asset:
        target_key = asset.lower()
    if not target_key:
        for k, t in trades.items():
            if isinstance(t, dict) and t.get("status") == "OPEN":
                target_key = k
                break

    if not target_key or not trades.get(target_key) or trades[target_key].get("status") != "OPEN":
        raise HTTPException(status_code=404, detail="No active open position found to trail.")

    trade = trades[target_key]
    trade["is_breakeven_trailed"] = True
    trade["is_be_trailed"] = True
    trade["stop_loss"] = trade["entry_price"]
    trade["sl_price"] = trade["entry_price"]
    trade["notes"] = "Stop manually ratcheted to breakeven."
    save_active_trades(trades)

    return {"success": True, "trade": trade, "message": f"Stop moved to breakeven!"}


@router.post("/trades/close/{trade_id}")
@router.post("/trades/close")
async def close_trade(trade_id: Optional[str] = None, req: Optional[CloseTradeRequest] = None):
    """Manually squares off an active open position."""
    trades = load_active_trades()
    target_key = None

    search_id = trade_id or (req.trade_id if req else None) or (req.asset if req else None)
    if search_id:
        for k, t in trades.items():
            if isinstance(t, dict) and (t.get("trade_id") == search_id or k.lower() == search_id.lower()):
                target_key = k
                break
    if not target_key:
        for k, t in trades.items():
            if isinstance(t, dict) and t.get("status") == "OPEN":
                target_key = k
                break

    if not target_key or not trades.get(target_key) or trades[target_key].get("status") != "OPEN":
        raise HTTPException(status_code=404, detail="No open position found to square off.")

    trade = trades[target_key]
    cfg = load_config()
    usd_inr = cfg.get("usd_inr_rate", 87.50)

    exit_px = (req.exit_price if req and req.exit_price else None) or trade.get("live_price", trade["entry_price"])

    from ..core.risk_manager import compute_trade_pnl
    pnl = compute_trade_pnl(
        asset=target_key,
        action=trade["signal"],
        entry_price=trade["entry_price"],
        exit_price=exit_px,
        qty_or_lot=trade.get("lot_size", 1),
        usd_inr_rate=usd_inr
    )

    from ..core.risk_manager import calculate_zerodha_option_charges
    charges = calculate_zerodha_option_charges(
        entry_premium=trade["entry_price"],
        exit_premium=exit_px,
        qty=int(trade.get("lot_size", 65))
    )

    closed_record = {
        **trade,
        "status": "CLOSED",
        "exit_price": round(exit_px, 2),
        "exit_reason": (req.reason if req else "MANUAL_SQUARE_OFF") or "MANUAL_SQUARE_OFF",
        "gross_pnl": round(exit_px - trade["entry_price"], 2),
        "gross_pnl_inr": pnl["gross_pnl_inr"],
        "charges": charges,
        "charges_inr": charges["total_charges"],
        "net_pnl": round(pnl["gross_pnl_inr"] - charges["total_charges"], 2),
        "net_pnl_inr": round(pnl["gross_pnl_inr"] - charges["total_charges"], 2),
        "net_pnl_usd": pnl["net_pnl_usd"],
        "result": "WIN" if (pnl["gross_pnl_inr"] - charges["total_charges"]) > 0 else "LOSS",
        "closed_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST")
    }

    record_closed_trade(closed_record)
    trades[target_key] = None
    save_active_trades(trades)

    return {"success": True, "closed_trade": closed_record, "message": f"{trade.get('symbol')} squared off successfully."}


@router.get("/ledger")
async def get_ledger_and_analytics():
    """Returns permanent audit ledger, win rate, and expectancy."""
    ledger = load_trade_ledger()
    summary = compute_portfolio_analytics(ledger)
    return {
        "summary": summary,
        "trades": list(reversed(ledger)),
        **summary
    }


@router.post("/ledger/reset")
async def reset_trade_ledger(asset: Optional[str] = None):
    """Clears trade ledger entries (entire ledger or by asset)."""
    from backend.app.core.storage import clear_trade_ledger
    remaining = clear_trade_ledger(asset)
    summary = compute_portfolio_analytics(remaining)
    return {
        "success": True,
        "message": f"Ledger reset successfully{' for ' + asset if asset else ''}.",
        "summary": summary,
        "trades": remaining
    }


@router.get("/config")
async def get_platform_config():
    """Returns platform parameters & risk budget."""
    return load_config()


@router.post("/config")
async def update_platform_config(cfg: Dict[str, Any]):
    """Saves updated risk & sizing settings."""
    save_config(cfg)
    return {"success": True, "config": cfg}


# -----------------------------------------------------------------------------
# WEBSOCKET STREAM (Real-Time Ticks & Synchronized Positions)
# -----------------------------------------------------------------------------
@router.websocket("/ws/live")
async def live_market_websocket(websocket: WebSocket):
    """
    Sub-second real-time WebSocket tick stream for the modern frontend.
    Streams ticker ribbon and open position P&L without requiring page reloads.
    """
    await websocket.accept()
    try:
        while True:
            # Sync positions with latest price
            active_trades = sync_all_positions()
            nifty = fetch_nifty_spot_and_vix()
            gold = fetch_gold_spot()
            btc = fetch_bitcoin_spot()

            payload = {
                "type": "TICK_UPDATE",
                "nifty": nifty,
                "gold": gold,
                "bitcoin": btc,
                "positions": active_trades,
                "timestamp": dt.datetime.now().strftime("%H:%M:%S IST")
            }

            await websocket.send_json(payload)
            await asyncio.sleep(2.0)  # Stream every 2 seconds
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
