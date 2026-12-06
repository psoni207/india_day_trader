"""
Phase 11: Real-Time XM Broker Crypto Execution, Margin & Lifecycle Tracker.
Engineered specifically for BTCUSD trading on XM Trade App (Ultra Low Standard 1000:1 leverage).
Handles:
1. Account balance and leverage configuration (e.g. ₹10,000 INR -> $101.68 USD @ 1:1000).
2. Dynamic margin, free margin, and margin level monitoring.
3. Autonomous trade lifecycle:
   - WAITING_FOR_SIGNAL: Continuously listens for 5m/15m algorithmic setups.
   - OPEN: Automatically enters on confirmed A+ momentum trigger.
   - ACTIVE_TRACKING: Sub-second tick monitoring, Target 1 breakeven ratchet, Target 2 exit, and Stop Loss.
4. Complete historical trade journal & cumulative performance analytics.
Outputs state to trader/crypto_live_trade.json and trader/crypto_trade_history.json.
"""

import os
import json
import datetime as dt
import pandas as pd
import numpy as np

from crypto_signals import fetch_live_crypto_ticker, generate_crypto_signals, get_usd_inr_rate

STATE_DIR = "trader"
CONFIG_FILE = os.path.join(STATE_DIR, "crypto_account_config.json")
ACTIVE_TRADE_FILE = os.path.join(STATE_DIR, "crypto_live_trade.json")
HISTORY_FILE = os.path.join(STATE_DIR, "crypto_trade_history.json")

DEFAULT_CONFIG = {
    "capital_inr": 10000.0,
    "capital_usd": 101.68,
    "leverage": 1000,
    "lot_size": 0.05,
    "target_profit_inr": 1500.0,
    "trade_style": "intraday_momentum",
    "auto_execute": True,
    "sync_interval_sec": 10,
    "spread_usd": 15.0,  # XM typical BTCUSD spread
    "trailing_tp1_be": True,
    "timeframe": "5m"
}


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def load_crypto_config() -> dict:
    ensure_state_dir()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                c = json.load(f)
                res = dict(DEFAULT_CONFIG)
                res.update(c)
                return res
        except Exception:
            pass
    save_crypto_config(DEFAULT_CONFIG)
    return dict(DEFAULT_CONFIG)


def save_crypto_config(cfg: dict):
    ensure_state_dir()
    temp_file = os.path.join(STATE_DIR, f"crypto_account_config.tmp.{os.getpid()}")
    with open(temp_file, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(temp_file, CONFIG_FILE)


def calculate_xm_margin(balance_usd: float, ltp: float, leverage: int = 1000, lots: float = 0.50) -> dict:
    """
    Computes exact XM CFD margin requirements for BTCUSD.
    1 lot = 1 BTC token.
    Notional = lots * ltp.
    Required Margin = Notional / leverage.
    """
    notional = round(lots * ltp, 2)
    leverage_val = max(1, int(leverage))
    margin_req = round(notional / leverage_val, 2)
    free_margin = round(balance_usd - margin_req, 2)
    margin_level = round((balance_usd / margin_req) * 100, 1) if margin_req > 0 else 999.0
    val_per_dollar_move = round(lots, 2)
    # XM stop-out level is typically 20% margin level
    stop_out_equity = round(margin_req * 0.20, 2)
    max_adverse_move = round((balance_usd - stop_out_equity) / max(0.01, lots), 2) if lots > 0 else 0.0

    return {
        "balance_usd": balance_usd,
        "notional_usd": notional,
        "leverage": leverage_val,
        "lots": lots,
        "margin_req_usd": margin_req,
        "margin_req_inr": round(margin_req * get_usd_inr_rate(), 2),
        "free_margin_usd": free_margin,
        "margin_level_pct": margin_level,
        "val_per_dollar_move": val_per_dollar_move,
        "max_adverse_move_usd": max_adverse_move,
        "is_safe_margin": margin_level >= 150.0
    }


def calculate_resilient_sizing(
    capital_inr: float,
    target_profit_inr: float = 1500.0,
    trade_style: str = "intraday_momentum",
    ltp: float = 78000.0,
    leverage: int = 1000
) -> dict:
    """
    Computes mathematically sound, resilient lot sizing and capital adequacy
    specifically designed to prevent stop-out/liquidation while targeting a steady
    ₹1,000 - ₹2,000 INR profit on XM BTCUSD.
    
    Trade Styles:
    - fast_scalp: Expected BTC move ~$220 (5m fast momentum)
    - intraday_momentum: Expected BTC move ~$380 (15m/1h swing - RECOMMENDED)
    - swing_trend: Expected BTC move ~$750 (4h trend - MAXIMUM BUFFER)
    """
    usd_inr = get_usd_inr_rate()
    target_profit_usd = max(5.0, target_profit_inr / usd_inr)
    capital_usd = max(10.0, capital_inr / usd_inr)
    
    style_moves = {
        "fast_scalp": {"expected_move": 220.0, "name": "⚡ Fast Scalp (5m)", "hold_desc": "10 - 30 mins (Tight Stop)"},
        "intraday_momentum": {"expected_move": 380.0, "name": "🟢 Intraday Momentum (15m/1h)", "hold_desc": "1 - 4 hours (Balanced Swing)"},
        "swing_trend": {"expected_move": 750.0, "name": "🛡️ Patient Swing (4h/Daily)", "hold_desc": "Multi-hour / Overnight (Maximum Noise Buffer)"}
    }
    style_data = style_moves.get(trade_style, style_moves["intraday_momentum"])
    expected_move = style_data["expected_move"]
    
    # Lot calculation: how many BTC tokens needed to make target_profit_usd on expected_move?
    # Profit = Lots * expected_move  => Lots = Profit / expected_move
    calculated_lots = round(target_profit_usd / expected_move, 2)
    # Clamp lots between 0.01 and 1.00
    safe_lots = max(0.01, min(1.0, calculated_lots))
    
    # Margin & Account Safety at current leverage
    margin_req_usd = round((safe_lots * ltp) / max(1, leverage), 2)
    margin_req_inr = round(margin_req_usd * usd_inr, 2)
    free_margin_usd = round(capital_usd - margin_req_usd, 2)
    stop_out_equity = round(margin_req_usd * 0.20, 2)  # XM 20% margin call stop-out
    
    # Adverse move before XM liquidation
    liquidation_buffer_usd = round((capital_usd - stop_out_equity) / safe_lots, 2)
    liquidation_buffer_pct = round((liquidation_buffer_usd / max(1.0, ltp)) * 100, 2)
    
    # Stop loss and target recommendations (1:2 Risk/Reward)
    sl_distance = round(expected_move * 0.5, 2)
    tp1_distance = round(expected_move * 0.8, 2)
    tp2_distance = round(expected_move * 1.3, 2)
    
    max_risk_usd = round(sl_distance * safe_lots, 2)
    max_risk_inr = round(max_risk_usd * usd_inr, 2)
    risk_pct = round((max_risk_usd / capital_usd) * 100, 1)
    
    # Determine resilience tier
    if liquidation_buffer_usd >= 1400.0 and risk_pct <= 12.0:
        resilience_tier = "🟢 RESILIENT (INSTITUTIONAL GRADE)"
        resilience_badge = "Safe to Hold Longer"
        resilience_color = "#00D284"
        guidance = "High survivability. Your balance can easily withstand standard intraday Bitcoin noise without auto-liquidation."
    elif liquidation_buffer_usd >= 700.0 and risk_pct <= 25.0:
        resilience_tier = "🟡 MODERATE RISK"
        resilience_badge = "Moderate Buffer"
        resilience_color = "#FFB020"
        guidance = "Sufficient for intraday moves, but keep a disciplined stop loss. Do not hold overnight."
    else:
        resilience_tier = "🔴 HIGH LIQUIDATION RISK"
        resilience_badge = "Dangerous"
        resilience_color = "#FF3860"
        guidance = "High risk of margin call / wipeout! A minor 0.3% wick could liquidate the account."

    # Minimum Recommended Capital to trade this target at conservative risk (<= 8% risk per trade)
    min_safe_capital_usd = round(max_risk_usd / 0.08, 2)
    min_safe_capital_inr = round(min_safe_capital_usd * usd_inr, 0)
    
    # Comparison vs previous 0.50 tokens trade
    danger_lots = 0.50
    danger_margin_usd = round((danger_lots * ltp) / max(1, leverage), 2)
    danger_stop_out = round(danger_margin_usd * 0.20, 2)
    danger_buffer_usd = round((capital_usd - danger_stop_out) / danger_lots, 2)
    danger_buffer_pct = round((danger_buffer_usd / max(1.0, ltp)) * 100, 2)

    return {
        "capital_inr": capital_inr,
        "capital_usd": capital_usd,
        "target_profit_inr": target_profit_inr,
        "target_profit_usd": target_profit_usd,
        "trade_style": trade_style,
        "trade_style_name": style_data["name"],
        "hold_desc": style_data["hold_desc"],
        "expected_move_usd": expected_move,
        "recommended_lots": safe_lots,
        "margin_req_usd": margin_req_usd,
        "margin_req_inr": margin_req_inr,
        "free_margin_usd": free_margin_usd,
        "liquidation_buffer_usd": liquidation_buffer_usd,
        "liquidation_buffer_pct": liquidation_buffer_pct,
        "sl_distance_usd": sl_distance,
        "tp1_distance_usd": tp1_distance,
        "tp2_distance_usd": tp2_distance,
        "max_risk_usd": max_risk_usd,
        "max_risk_inr": max_risk_inr,
        "risk_pct_of_capital": risk_pct,
        "resilience_tier": resilience_tier,
        "resilience_badge": resilience_badge,
        "resilience_color": resilience_color,
        "guidance": guidance,
        "min_safe_capital_inr": min_safe_capital_inr,
        "min_safe_capital_usd": min_safe_capital_usd,
        "danger_comparison": {
            "danger_lots": danger_lots,
            "danger_buffer_usd": danger_buffer_usd,
            "danger_buffer_pct": danger_buffer_pct,
            "margin_req_usd": danger_margin_usd,
            "margin_req_inr": round(danger_margin_usd * usd_inr, 2)
        }
    }


def load_active_crypto_trade() -> dict:
    ensure_state_dir()
    if os.path.exists(ACTIVE_TRADE_FILE):
        try:
            with open(ACTIVE_TRADE_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"status": "WAITING_FOR_SIGNAL"}


def save_active_crypto_trade(trade: dict):
    ensure_state_dir()
    temp_file = os.path.join(STATE_DIR, f"crypto_live_trade.tmp.{os.getpid()}")
    with open(temp_file, "w") as f:
        json.dump(trade, f, indent=2)
    os.replace(temp_file, ACTIVE_TRADE_FILE)


def load_crypto_history() -> list:
    ensure_state_dir()
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    # Seed initial trade from user if completely fresh
    seed_trade = [{
        "trade_id": "XM-BTC-000",
        "symbol": "BTCUSD",
        "side": "LONG",
        "lots": 0.50,
        "entry_px": 76850.00,
        "exit_px": 76892.80,
        "entry_time": "2026-11-03 14:15:00 IST",
        "exit_time": "2026-11-03 14:38:20 IST",
        "margin_used_usd": 38.43,
        "gross_pnl_usd": 21.40,
        "net_pnl_usd": 21.40,
        "net_pnl_inr": round(21.40 * 86.50, 2),
        "return_on_margin_pct": 55.7,
        "exit_reason": "TARGET_HIT",
        "notes": "Initial XM Trade (0.50 tokens @ 1:1000, banked +$21.40)"
    }]
    save_crypto_history(seed_trade)
    return seed_trade


def save_crypto_history(history: list):
    ensure_state_dir()
    temp_file = os.path.join(STATE_DIR, f"crypto_trade_history.tmp.{os.getpid()}")
    with open(temp_file, "w") as f:
        json.dump(history, f, indent=2)
    os.replace(temp_file, HISTORY_FILE)


def open_crypto_trade(
    symbol: str = "BTCUSD",
    side: str = "LONG",
    entry_px: float = None,
    stop_px: float = None,
    tp1_px: float = None,
    tp2_px: float = None,
    lots: float = 0.50,
    leverage: int = 1000,
    trigger_reason: str = "5m Fast Momentum Ribbon"
) -> dict:
    """Enters an actionable live paper trade at instantaneous spot price and persists it to disk."""
    if entry_px is None or entry_px <= 0:
        base = "BTC" if "BTC" in symbol else "ETH"
        live_ticker = fetch_live_crypto_ticker(base)
        entry_px = float(live_ticker.get("ltp", 78000.0))

    if stop_px is None or tp1_px is None or tp2_px is None:
        stop_px = round(entry_px * 0.995, 2) if side.upper() == "LONG" else round(entry_px * 1.005, 2)
        tp1_px = round(entry_px * 1.006, 2) if side.upper() == "LONG" else round(entry_px * 0.994, 2)
        tp2_px = round(entry_px * 1.012, 2) if side.upper() == "LONG" else round(entry_px * 0.988, 2)

    existing = load_active_crypto_trade()
    # Guard against accidental duplicate or unclosed position overwrites
    if existing.get("status") == "OPEN":
        if existing.get("side") == side.upper():
            return existing
        # Opposite side: explicitly close prior position first to guarantee complete ledger audit
        close_crypto_trade(exit_price=entry_px, exit_reason="REVERSED_TO_OPPOSITE_SIGNAL")

    cfg = load_crypto_config()
    history = load_crypto_history()
    last_closed = history[-1] if history else None
    trade_num = len(history) + 1
    trade_id = f"XM-BTC-{trade_num:03d}"
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST")

    margin_info = calculate_xm_margin(cfg["capital_usd"], entry_px, leverage, lots)

    trade = {
        "status": "OPEN",
        "trade_id": trade_id,
        "symbol": symbol,
        "side": side.upper(),
        "lots": lots,
        "leverage": leverage,
        "entry_px": round(entry_px, 2),
        "current_ltp": round(entry_px, 2),
        "stop_px": round(stop_px, 2),
        "active_stop_px": round(stop_px, 2),
        "tp1_px": round(tp1_px, 2),
        "tp2_px": round(tp2_px, 2),
        "tp1_hit": False,
        "margin_used_usd": margin_info["margin_req_usd"],
        "unrealized_pnl_usd": 0.0,
        "unrealized_pnl_inr": 0.0,
        "entry_time": now_str,
        "trigger_reason": trigger_reason,
        "spread_usd": cfg.get("spread_usd", 15.0),
        "last_closed_trade": last_closed
    }

    save_active_crypto_trade(trade)
    return trade


def close_crypto_trade(exit_price: float, exit_reason: str = "MANUAL_CLOSE") -> dict:
    """Closes open trade, computes realized P&L, updates balance, and logs to history."""
    trade = load_active_crypto_trade()
    if trade.get("status") != "OPEN":
        return {"status": "NO_OPEN_TRADE"}

    cfg = load_crypto_config()
    history = load_crypto_history()
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST")

    entry_px = trade["entry_px"]
    lots = trade["lots"]
    side = trade["side"]

    if side == "LONG":
        gross_pnl = (exit_price - entry_px) * lots
    else:
        gross_pnl = (entry_px - exit_price) * lots

    spread_cost = (trade.get("spread_usd", 15.0) * lots)
    net_pnl = round(gross_pnl - spread_cost, 2)
    usd_inr = get_usd_inr_rate()
    net_inr = round(net_pnl * usd_inr, 2)
    margin_used = trade.get("margin_used_usd", 38.0)
    ret_margin = round((net_pnl / max(1.0, margin_used)) * 100, 1)

    closed_record = {
        "trade_id": trade["trade_id"],
        "symbol": trade["symbol"],
        "side": side,
        "lots": lots,
        "entry_px": entry_px,
        "exit_px": round(exit_price, 2),
        "entry_time": trade["entry_time"],
        "exit_time": now_str,
        "margin_used_usd": margin_used,
        "gross_pnl_usd": round(gross_pnl, 2),
        "net_pnl_usd": net_pnl,
        "net_pnl_inr": net_inr,
        "return_on_margin_pct": ret_margin,
        "exit_reason": exit_reason,
        "notes": f"{side} closed via {exit_reason} ({lots} tokens @ 1:{trade.get('leverage', 1000)})"
    }

    history.append(closed_record)
    save_crypto_history(history)

    # Update account balance
    new_bal = round(cfg["capital_usd"] + net_pnl, 2)
    cfg["capital_usd"] = max(10.0, new_bal)
    cfg["capital_inr"] = round(cfg["capital_usd"] * usd_inr, 2)
    save_crypto_config(cfg)

    # Reset active trade to waiting with cooldown
    cooldown_sec = 180 if "STOP_LOSS" in exit_reason else 60
    cooldown_dt = dt.datetime.now() + dt.timedelta(seconds=cooldown_sec)
    idle_state = {
        "status": "WAITING_FOR_SIGNAL",
        "last_closed_trade": closed_record,
        "cooldown_until": cooldown_dt.strftime("%Y-%m-%d %H:%M:%S IST"),
        "updated_at": now_str
    }
    save_active_crypto_trade(idle_state)
    return closed_record


def trail_active_crypto_stop_to_breakeven() -> bool:
    """Manually or automatically ratchets stop to entry price + spread."""
    trade = load_active_crypto_trade()
    if trade.get("status") != "OPEN":
        return False
    entry = trade["entry_px"]
    side = trade["side"]
    spread_buffer = trade.get("spread_usd", 15.0)

    if side == "LONG":
        trade["active_stop_px"] = round(entry + (spread_buffer * 0.5), 2)
    else:
        trade["active_stop_px"] = round(entry - (spread_buffer * 0.5), 2)

    trade["tp1_hit"] = True
    save_active_crypto_trade(trade)
    return True


def sync_crypto_live_engine(auto_execute: bool = None, timeframe: str = "5m") -> dict:
    """
    Core continuous execution engine.
    1. Fetches instantaneous live Binance/Coinbase spot tick.
    2. If trade is OPEN: Updates unrealized PnL and verifies Target/Stop triggers.
    3. If WAITING_FOR_SIGNAL: Evaluates multi-indicator momentum and auto-executes if eligible.
    """
    ensure_state_dir()
    cfg = load_crypto_config()
    if auto_execute is not None:
        cfg["auto_execute"] = auto_execute
        save_crypto_config(cfg)

    active_trade = load_active_crypto_trade()
    live_ticker = fetch_live_crypto_ticker("BTC")
    ltp = float(live_ticker["ltp"])
    usd_inr = get_usd_inr_rate()
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST")

    event_msg = None

    # Fetch signals once so btc_info is always defined and fresh (sub-second cached)
    signals_payload = generate_crypto_signals(timeframe=timeframe)
    btc_info = signals_payload.get("pairs", {}).get("BTC-USD", {})

    # CASE A: TRADE IS CURRENTLY OPEN -> UPDATE TICK & EVALUATE EXITS
    if active_trade.get("status") == "OPEN":
        active_trade["current_ltp"] = ltp
        side = active_trade["side"]
        entry_px = active_trade["entry_px"]
        lots = active_trade["lots"]
        tp1_px = active_trade["tp1_px"]
        tp2_px = active_trade["tp2_px"]
        active_stop = active_trade["active_stop_px"]

        # Calculate unrealized P&L
        if side == "LONG":
            gross = (ltp - entry_px) * lots
            unrealized_usd = round(gross - (active_trade.get("spread_usd", 15.0) * lots), 2)
        else:
            gross = (entry_px - ltp) * lots
            unrealized_usd = round(gross - (active_trade.get("spread_usd", 15.0) * lots), 2)

        active_trade["unrealized_pnl_usd"] = unrealized_usd
        active_trade["unrealized_pnl_inr"] = round(unrealized_usd * usd_inr, 2)
        active_trade["last_tick_time"] = now_str

        # Check Target 1 Breakeven Ratchet
        if not active_trade.get("tp1_hit", False):
            if (side == "LONG" and ltp >= tp1_px) or (side == "SHORT" and ltp <= tp1_px):
                trail_active_crypto_stop_to_breakeven()
                active_trade = load_active_crypto_trade()
                event_msg = f"🎯 TP1 Hit at ${ltp:,.2f}! Stop loss moved to Breakeven (${active_trade['active_stop_px']:,.2f})"

        # Check Target 2 Exit
        if (side == "LONG" and ltp >= tp2_px) or (side == "SHORT" and ltp <= tp2_px):
            closed = close_crypto_trade(exit_price=tp2_px, exit_reason="TARGET_2_HIT")
            event_msg = f"🚀 Target 2 Hit! Profit locked: +${closed.get('net_pnl_usd', 0):,.2f} (+₹{closed.get('net_pnl_inr', 0):,.2f})"
            active_trade = load_active_crypto_trade()

        # Check Stop Loss Exit
        elif (side == "LONG" and ltp <= active_stop) or (side == "SHORT" and ltp >= active_stop):
            reason = "BREAKEVEN_LOCKED" if active_trade.get("tp1_hit") else "STOP_LOSS_HIT"
            closed = close_crypto_trade(exit_price=active_stop, exit_reason=reason)
            event_msg = f"🛑 Stop Exited at ${active_stop:,.2f} ({reason}): ${closed.get('net_pnl_usd', 0):,.2f}"
            active_trade = load_active_crypto_trade()
        else:
            save_active_crypto_trade(active_trade)

    # CASE B: WAITING FOR SIGNAL -> EVALUATE MOMENTUM TRIGGER
    elif active_trade.get("status") == "WAITING_FOR_SIGNAL":
        # Check if cooldown is active after a stop loss to prevent rapid whipsaws
        cooldown_str = active_trade.get("cooldown_until")
        if cooldown_str:
            try:
                cooldown_time = dt.datetime.strptime(cooldown_str.replace(" IST", ""), "%Y-%m-%d %H:%M:%S")
                now_cmp = dt.datetime.strptime(now_str.replace(" IST", ""), "%Y-%m-%d %H:%M:%S")
                if now_cmp < cooldown_time:
                    rem_sec = int((cooldown_time - now_cmp).total_seconds())
                    margin_status = calculate_xm_margin(cfg["capital_usd"], ltp, cfg["leverage"], cfg["lot_size"])
                    return {
                        "timestamp": now_str,
                        "ltp": ltp,
                        "active_trade": active_trade,
                        "margin_status": margin_status,
                        "config": cfg,
                        "signal_info": btc_info,
                        "event_alert": f"⏳ Cooldown Active: Pausing {rem_sec}s after stop-out to prevent market whipsaw."
                    }
            except Exception:
                pass

        sig = btc_info.get("signal", "NEUTRAL")
        trade_plan = btc_info.get("trade_plan", {})
        is_permitted = btc_info.get("is_trade_permitted", False)
        filter_reason = btc_info.get("filter_reason", "Market in consolidation")
        active_trade["waiting_reason"] = filter_reason

        # Strict Execution Gate: Only take trades when there is genuine statistical chance of profit (A+ Setup)
        if cfg.get("auto_execute", True) and is_permitted and sig in ("STRONG BUY", "STRONG SELL"):
            side = "LONG" if "BUY" in sig else "SHORT"
            entry_px = ltp

            # Compute dynamic resilient trade levels
            res_plan = calculate_resilient_sizing(
                capital_inr=cfg.get("capital_inr", 10000.0),
                target_profit_inr=cfg.get("target_profit_inr", 1500.0),
                trade_style=cfg.get("trade_style", "intraday_momentum"),
                ltp=ltp,
                leverage=cfg.get("leverage", 1000)
            )
            sl_dist = res_plan["sl_distance_usd"]
            tp1_dist = res_plan["tp1_distance_usd"]
            tp2_dist = res_plan["tp2_distance_usd"]

            stop_px = round(ltp - sl_dist if side == "LONG" else ltp + sl_dist, 2)
            tp1_px = round(ltp + tp1_dist if side == "LONG" else ltp - tp1_dist, 2)
            tp2_px = round(ltp + tp2_dist if side == "LONG" else ltp - tp2_dist, 2)
            lots_to_trade = cfg.get("lot_size", res_plan["recommended_lots"])

            reasons = "; ".join(btc_info.get("signals_list", ["5m Momentum Cross"]))
            new_trade = open_crypto_trade(
                symbol="BTCUSD",
                side=side,
                entry_px=entry_px,
                stop_px=stop_px,
                tp1_px=tp1_px,
                tp2_px=tp2_px,
                lots=lots_to_trade,
                leverage=cfg.get("leverage", 1000),
                trigger_reason=f"{sig} (Score {btc_info.get('score', 0)}/6): {reasons}"
            )
            event_msg = f"⚡ AUTO-TRADE EXECUTED: BTCUSD {side} @ ${entry_px:,.2f} ({lots_to_trade} tokens)"
            active_trade = new_trade

    margin_status = calculate_xm_margin(cfg["capital_usd"], ltp, cfg["leverage"], cfg["lot_size"])

    return {
        "timestamp": now_str,
        "ltp": ltp,
        "active_trade": active_trade,
        "margin_status": margin_status,
        "config": cfg,
        "signal_info": btc_info,
        "event_alert": event_msg
    }


def get_crypto_analytics() -> dict:
    """Computes comprehensive performance statistics across all XM crypto trades."""
    history = load_crypto_history()
    cfg = load_crypto_config()
    usd_inr = get_usd_inr_rate()

    if not history:
        return {
            "total_trades": 0,
            "win_rate_pct": 0.0,
            "wins": 0,
            "losses": 0,
            "profit_factor": 0.0,
            "total_net_pnl_usd": 0.0,
            "total_net_pnl_inr": 0.0,
            "avg_win_usd": 0.0,
            "avg_loss_usd": 0.0,
            "best_trade_usd": 0.0,
            "current_equity_usd": cfg["capital_usd"],
            "current_equity_inr": cfg["capital_inr"],
            "trades": []
        }

    df = pd.DataFrame(history)
    wins = df[df["net_pnl_usd"] > 0]
    losses = df[df["net_pnl_usd"] <= 0]

    win_count = len(wins)
    loss_count = len(losses)
    total_trades = len(df)
    win_rate = round((win_count / total_trades) * 100, 1)

    total_net_usd = round(float(df["net_pnl_usd"].sum()), 2)
    total_net_inr = round(total_net_usd * usd_inr, 2)

    gross_profit = float(wins["net_pnl_usd"].sum()) if not wins.empty else 0.0
    gross_loss = abs(float(losses["net_pnl_usd"].sum())) if not losses.empty else 0.0
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (round(gross_profit, 2) if gross_profit > 0 else 0.0)

    avg_win = round(float(wins["net_pnl_usd"].mean()), 2) if not wins.empty else 0.0
    avg_loss = round(float(losses["net_pnl_usd"].mean()), 2) if not losses.empty else 0.0
    best_trade = round(float(df["net_pnl_usd"].max()), 2) if not df.empty else 0.0

    return {
        "total_trades": total_trades,
        "win_rate_pct": win_rate,
        "wins": win_count,
        "losses": loss_count,
        "profit_factor": profit_factor,
        "total_net_pnl_usd": total_net_usd,
        "total_net_pnl_inr": total_net_inr,
        "avg_win_usd": avg_win,
        "avg_loss_usd": avg_loss,
        "best_trade_usd": best_trade,
        "current_equity_usd": cfg["capital_usd"],
        "current_equity_inr": cfg["capital_inr"],
        "trades": history[::-1]
    }


def get_cross_crypto_telemetry(current_ltp: float = None) -> dict:
    """
    Computes cross-engine synthesis between:
    1. Quantitative Momentum & Volatility Gate (Terminal)
    2. Adaptive Machine Learning Regression (FreqAI)
    Returns unified consensus, agreement score, and telemetry.
    """
    import freqai_engine
    import crypto_signals

    # 1. Terminal quantitative state
    try:
        t_signals = crypto_signals.generate_crypto_signals(timeframe="5m")
        btc_info = t_signals.get("pairs", {}).get("BTC-USD", {})
    except Exception:
        btc_info = {}

    term_action = btc_info.get("signal", "NO TRADE")
    term_permitted = btc_info.get("is_trade_permitted", False)
    term_reason = btc_info.get("filter_reason", "Evaluating market volatility")
    term_atr = btc_info.get("indicators", {}).get("ATR (14)", 0.0)
    term_vwap = btc_info.get("indicators", {}).get("VWAP", 0.0)
    ema9 = btc_info.get("indicators", {}).get("EMA 9 (Fast)", 0.0)
    ema21 = btc_info.get("indicators", {}).get("EMA 21 (Fast)", 0.0)
    fast_ribbon = "BULLISH" if ema9 >= ema21 else "BEARISH"

    # 2. FreqAI ML state
    try:
        f_sig = freqai_engine.generate_freqai_signal(current_ltp=current_ltp, timeframe="5m")
    except Exception:
        f_sig = {"action": "FLAT", "pred_return_pct": 0.0, "confidence": 0.0, "reason": "Evaluating model inference"}

    freq_action = f_sig.get("action", "FLAT")
    pred_ret = f_sig.get("pred_return_pct", 0.0)
    conf = f_sig.get("confidence", 0.0)
    freq_reason = f_sig.get("reason", "")

    # 3. Cross-Validation Consensus Logic
    is_confluent = False
    is_divergent = False

    if "BUY" in term_action and term_permitted and freq_action == "LONG":
        is_confluent = True
        confluence_verdict = "A+ DUAL-ENGINE CONFLUENCE (STRONG BUY)"
        confluence_badge = "badge-long"
        confluence_notes = (
            f"Both engines agree bullish! Terminal confirms Fast 9/21 Ribbon + Above VWAP (ATR ${term_atr:.1f}), "
            f"and FreqAI ML predicts +{pred_ret:.2f}% forward expansion with {conf:.1f}x conviction. Maximum statistical edge."
        )
    elif "SELL" in term_action and term_permitted and freq_action == "SHORT":
        is_confluent = True
        confluence_verdict = "A+ DUAL-ENGINE CONFLUENCE (STRONG SELL)"
        confluence_badge = "badge-short"
        confluence_notes = (
            f"Both engines agree bearish! Terminal confirms Below VWAP + Bearish Ribbon, "
            f"and FreqAI ML predicts {pred_ret:.2f}% downward momentum ({conf:.1f}x conviction). Maximum statistical edge."
        )
    elif freq_action in ["LONG", "SHORT"] and not term_permitted:
        is_divergent = True
        confluence_verdict = f"DIVERGENT (FreqAI {freq_action} vs Terminal Gate BLOCKED)"
        confluence_badge = "badge-info"
        confluence_notes = (
            f"FreqAI ML model indicates {freq_action} ({pred_ret:+.2f}%), but Terminal Opportunity Gate is BLOCKED: {term_reason}. "
            f"Exercise caution: Rangebound chop or spread drag risks premature stop-out."
        )
    elif "BUY" in term_action and freq_action == "FLAT":
        is_divergent = True
        confluence_verdict = "DIVERGENT (Terminal BUY vs FreqAI Confidence LOW)"
        confluence_badge = "badge-info"
        confluence_notes = (
            f"Terminal flags technical BUY, but FreqAI ML confidence ({conf:.1f}x) is below entry threshold. "
            f"Possible momentum fakeout or exhaustion."
        )
    elif "SELL" in term_action and freq_action == "FLAT":
        is_divergent = True
        confluence_verdict = "DIVERGENT (Terminal SELL vs FreqAI Confidence LOW)"
        confluence_badge = "badge-info"
        confluence_notes = (
            f"Terminal flags technical SELL, but FreqAI ML confidence ({conf:.1f}x) is below entry threshold. "
            f"Potential mean-reversion snap."
        )
    else:
        confluence_verdict = "NEUTRAL / SIDEWAYS CHOP"
        confluence_badge = "badge-neutral"
        confluence_notes = "Both engines indicate consolidation or mixed signals. Capital preservation active."

    return {
        "terminal": {
            "action": term_action,
            "is_permitted": term_permitted,
            "reason": term_reason,
            "atr": term_atr,
            "vwap": term_vwap,
            "fast_ribbon": fast_ribbon,
            "score": btc_info.get("score", 0)
        },
        "freqai": {
            "action": freq_action,
            "pred_return_pct": pred_ret,
            "confidence": conf,
            "reason": freq_reason
        },
        "confluence": {
            "verdict": confluence_verdict,
            "badge": confluence_badge,
            "is_confluent": is_confluent,
            "is_divergent": is_divergent,
            "notes": confluence_notes
        }
    }


if __name__ == "__main__":
    rep = sync_crypto_live_engine()
    print(json.dumps(rep, indent=2))
