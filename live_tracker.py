"""
Phase 6: Live Position Tracker & Trade Lifecycle Manager (alerts.py equivalent).
Monitors open orders in trader/executed_orders.json, evaluates live 5m candles,
moves stops to breakeven on TP1, triggers exits on TP2 / Stop / 15:15 IST cutoff,
and records realized net P&L after Zerodha charges.
"""

import os
import json
import datetime as dt
import pandas as pd
import yfinance as yf
from risk_engine import calc_zerodha_charges

STATE_DIR = "trader"
EXECUTED_FILE = os.path.join(STATE_DIR, "executed_orders.json")
DESK_CONFIG_FILE = os.path.join(STATE_DIR, "live_desk_config.json")
AUTO_QUEUE_FILE = os.path.join(STATE_DIR, "auto_pipeline_queue.json")

DEFAULT_DESK_CONFIG = {
    "auto_execute": True,
    "sync_interval_sec": 10,
    "max_daily_trades": 4,
    "max_loss_trade": 500.0,
    "cooldown_sec": 180
}


def load_live_desk_config() -> dict:
    os.makedirs(STATE_DIR, exist_ok=True)
    cfg_path = os.path.join(STATE_DIR, "live_desk_config.json")
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r") as f:
                c = json.load(f)
                res = dict(DEFAULT_DESK_CONFIG)
                res.update(c)
                return res
        except Exception:
            pass
    save_live_desk_config(DEFAULT_DESK_CONFIG)
    return dict(DEFAULT_DESK_CONFIG)


def save_live_desk_config(cfg: dict):
    os.makedirs(STATE_DIR, exist_ok=True)
    cfg_path = os.path.join(STATE_DIR, "live_desk_config.json")
    temp_file = os.path.join(STATE_DIR, f"live_desk_config.tmp.{os.getpid()}")
    with open(temp_file, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(temp_file, cfg_path)


def load_executed_orders() -> list:
    if not os.path.exists(EXECUTED_FILE):
        return []
    try:
        with open(EXECUTED_FILE, "r") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_executed_orders(orders: list):
    os.makedirs(STATE_DIR, exist_ok=True)
    temp_file = os.path.join(STATE_DIR, f"executed_orders.tmp.{os.getpid()}")
    with open(temp_file, "w") as f:
        json.dump(orders, f, indent=2)
    os.replace(temp_file, EXECUTED_FILE)


def is_nse_market_open(now: dt.datetime = None) -> dict:
    """
    Checks whether the Indian Equity Market (NSE/BSE) is currently open for live intraday trading.
    Standard Trading Session:
    - Trading Days: Monday to Friday
    - Weekend: Saturday (5) & Sunday (6) -> CLOSED
    - Active Intraday Window: 09:15 IST to 15:15 IST (MIS Auto Square-Off Cutoff)
    - Post-Market / After Hours: 15:15 IST to 09:15 IST next day -> CLOSED
    """
    if now is None:
        now = dt.datetime.now()

    weekday = now.weekday()  # Monday = 0, Sunday = 6
    time_str = now.strftime("%H:%M")
    date_str = now.strftime("%Y-%m-%d")

    # 1. Weekend Check
    if weekday == 5:
        return {
            "is_open": False,
            "status": "CLOSED_WEEKEND",
            "reason": "Weekend (Saturday) — Market Closed",
            "message": "NSE Cash market is closed on Saturday. Next session opens Monday at 09:15 IST.",
            "next_session": "Monday 09:15 IST",
            "current_time": now.strftime("%H:%M:%S IST")
        }
    elif weekday == 6:
        return {
            "is_open": False,
            "status": "CLOSED_WEEKEND",
            "reason": "Weekend (Sunday) — Market Closed",
            "message": "NSE Cash market is closed on Sunday. Next session opens Monday at 09:15 IST.",
            "next_session": "Monday 09:15 IST",
            "current_time": now.strftime("%H:%M:%S IST")
        }

    # 2. Pre-Market Check (< 09:15 IST)
    if time_str < "09:15":
        return {
            "is_open": False,
            "status": "PRE_MARKET",
            "reason": f"Pre-Market Hours ({time_str} IST) — Opens at 09:15 IST",
            "message": f"Pre-market session. Regular intraday execution begins at 09:15 IST.",
            "next_session": f"Today ({date_str}) 09:15 IST",
            "current_time": now.strftime("%H:%M:%S IST")
        }

    # 3. Post-Market Check (>= 15:15 IST)
    if time_str >= "15:15":
        next_day = "Tomorrow" if weekday < 4 else "Monday"
        return {
            "is_open": False,
            "status": "POST_MARKET_CLOSED",
            "reason": f"After Market Hours ({time_str} IST) — Closed at 15:15 IST",
            "message": f"NSE intraday market is closed. Next session opens {next_day} at 09:15 IST.",
            "next_session": f"{next_day} 09:15 IST",
            "current_time": now.strftime("%H:%M:%S IST")
        }

    # 4. Market is Open (09:15 <= time_str < 15:15 on Mon-Fri)
    return {
        "is_open": True,
        "status": "OPEN",
        "reason": f"Regular Trading Session ({time_str} IST)",
        "message": "NSE Cash Intraday Market is OPEN. Live execution enabled.",
        "next_session": "Active Live Session",
        "current_time": now.strftime("%H:%M:%S IST")
    }


def execute_trade_proposal(proposal: dict, trigger_reason: str = "Manual Trader Authorization", enforce_market_hours: bool = True) -> dict:
    """
    Formalizes entry for a vetted trade proposal, assigns order_id (NSE-XXXX),
    persists to executed_orders.json, and initializes real-time tracking.
    Blocks execution outside 09:15 - 15:15 IST if enforce_market_hours is True.
    """
    if enforce_market_hours:
        m_stat = is_nse_market_open()
        if not m_stat["is_open"]:
            return {
                "trade_status": "BLOCKED_MARKET_CLOSED",
                "symbol": proposal.get("symbol", ""),
                "reason": m_stat["reason"],
                "message": f"Execution Blocked: {m_stat['message']}"
            }

    ledger = load_executed_orders()
    sym = proposal["symbol"]
    side = proposal["side"]

    # Prevent duplicate open orders for the same symbol
    for o in ledger:
        if o.get("symbol") == sym and o.get("trade_status") == "OPEN":
            return o

    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST")
    order_data = proposal.get("order_payload", {})
    entry_px = float(proposal.get("entry_px", order_data.get("entry_px", 0.0)))
    stop_px = float(proposal.get("stop_px", order_data.get("stop_px", 0.0)))
    target_px = float(proposal.get("target_px", order_data.get("target_px", 0.0)))
    qty = int(proposal.get("qty", order_data.get("qty", 1)))

    if side == "LONG":
        tp1_px = round(entry_px + (target_px - entry_px) * 0.60, 2)
    else:
        tp1_px = round(entry_px - (entry_px - target_px) * 0.60, 2)

    entry_ticket = dict(order_data) if order_data else {}
    entry_ticket.update({
        "symbol": sym,
        "side": side,
        "entry_px": entry_px,
        "stop_px": stop_px,
        "active_stop_px": stop_px,
        "tp1_px": tp1_px,
        "target_px": target_px,
        "qty": qty,
        "order_id": f"NSE-{len(ledger) + 1:04d}",
        "executed_at": now_str,
        "trade_status": "OPEN",
        "tp1_hit": False,
        "current_ltp": entry_px,
        "net_unrealized_pnl": 0.0,
        "trigger_reason": trigger_reason,
        "setup": proposal.get("setup", "15m ORB Breakout"),
        "conviction_score": proposal.get("conviction_score", 1.0)
    })
    ledger.append(entry_ticket)
    save_executed_orders(ledger)
    return entry_ticket


def auto_execute_vetted_proposals(max_to_take: int = 1, enforce_market_hours: bool = True) -> list:
    """
    Reads vetted proposals from the 7-stage pipeline queue.
    If auto_execute is ON, market is OPEN (09:15-15:15 IST), and daily budget has open slots,
    automatically executes the top ranked setup(s) into the live position tracker.
    """
    if enforce_market_hours:
        m_stat = is_nse_market_open()
        if not m_stat["is_open"]:
            return []

    cfg = load_live_desk_config()
    if not cfg.get("auto_execute", True):
        return []

    q_file = os.path.join(STATE_DIR, "auto_pipeline_queue.json")
    if not os.path.exists(q_file):
        return []

    try:
        with open(q_file, "r") as f:
            q_data = json.load(f)
    except Exception:
        return []

    proposals = q_data.get("proposals", [])
    if not proposals:
        return []

    ledger = load_executed_orders()
    open_syms = {o["symbol"] for o in ledger if o.get("trade_status") == "OPEN"}
    executed = []

    for prop in proposals:
        if len(executed) >= max_to_take:
            break
        sym = prop.get("symbol")
        if sym in open_syms:
            continue
        t = execute_trade_proposal(
            prop,
            trigger_reason=f"Autonomous 7-Stage Auto-Execution (Rank #{prop.get('rank', 1)} | Conviction: {prop.get('conviction_score', 1.0)})",
            enforce_market_hours=enforce_market_hours
        )
        if t.get("trade_status") == "OPEN":
            executed.append(t)
            open_syms.add(sym)

    return executed


def get_equity_analytics() -> dict:
    """
    Computes performance analytics for the NSE equity trading desk:
    Win Rate %, Net Realized P&L, Total Brokerage/Charges Paid, Profit Factor,
    Average Win / Average Loss, and Last Closed Trade for lifecycle transparency.
    """
    orders = load_executed_orders()
    closed = [o for o in orders if o.get("trade_status") == "CLOSED"]
    open_orders = [o for o in orders if o.get("trade_status", "OPEN") == "OPEN"]

    today_str = dt.datetime.now().strftime("%Y-%m-%d")
    today_orders = [o for o in orders if str(o.get("executed_at", "")).startswith(today_str)]

    total_net_pnl = sum(o.get("net_realized_pnl", 0.0) for o in closed)
    total_gross_pnl = sum(o.get("gross_realized_pnl", 0.0) for o in closed)
    total_charges = sum(o.get("final_charges", 0.0) for o in closed)

    wins = [o for o in closed if o.get("net_realized_pnl", 0.0) > 0]
    losses = [o for o in closed if o.get("net_realized_pnl", 0.0) <= 0]

    win_rate = round((len(wins) / len(closed)) * 100, 1) if closed else 0.0
    gross_wins = sum(o.get("gross_realized_pnl", 0.0) for o in wins)
    gross_losses = abs(sum(o.get("gross_realized_pnl", 0.0) for o in losses))
    profit_factor = round(gross_wins / max(1.0, gross_losses), 2) if gross_losses > 0 else (round(gross_wins, 2) if gross_wins > 0 else 0.0)

    avg_win = round(sum(o.get("net_realized_pnl", 0.0) for o in wins) / len(wins), 2) if wins else 0.0
    avg_loss = round(sum(o.get("net_realized_pnl", 0.0) for o in losses) / len(losses), 2) if losses else 0.0
    best_trade = max([o.get("net_realized_pnl", 0.0) for o in closed], default=0.0)

    last_closed = closed[-1] if closed else None

    return {
        "total_trades": len(orders),
        "closed_trades_count": len(closed),
        "open_trades_count": len(open_orders),
        "today_trades_count": len(today_orders),
        "wins_count": len(wins),
        "losses_count": len(losses),
        "win_rate_pct": win_rate,
        "total_net_pnl": round(total_net_pnl, 2),
        "total_gross_pnl": round(total_gross_pnl, 2),
        "total_charges_paid": round(total_charges, 2),
        "profit_factor": profit_factor,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "best_trade": best_trade,
        "last_closed_trade": last_closed,
        "closed_trades": closed,
        "open_trades": open_orders
    }


def sync_active_positions() -> dict:
    """
    Polls live market prices for all open trades, updates their telemetry,
    checks for Stop / TP / Breakeven triggers, and auto-resolves exits.
    """
    orders = load_executed_orders()
    if not orders:
        return {"open_count": 0, "updates": []}

    open_orders = [o for o in orders if o.get("trade_status", "OPEN") == "OPEN"]
    if not open_orders:
        return {"open_count": 0, "updates": []}

    symbols = list({o["symbol"] for o in open_orders})
    tickers = [f"{s}.NS" for s in symbols]

    raw_data = pd.DataFrame()
    try:
        raw_data = yf.download(tickers, period="1d", interval="5m", group_by="ticker", progress=False)
    except Exception:
        pass

    now = dt.datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S IST")
    time_str = now.strftime("%H:%M")
    updates = []

    for order in orders:
        if order.get("trade_status", "OPEN") != "OPEN":
            continue

        sym = order["symbol"]
        side = order["side"]
        qty = int(order["qty"])
        entry_px = float(order["entry_px"])
        current_stop = float(order.get("active_stop_px", order["stop_px"]))
        tp2_px = float(order["target_px"])
        # TP1 calculation: 60% of distance toward 2R target (equivalent to ~1.2R)
        if side == "LONG":
            tp1_px = round(entry_px + (tp2_px - entry_px) * 0.60, 2)
        else:
            tp1_px = round(entry_px - (entry_px - tp2_px) * 0.60, 2)
        order["tp1_px"] = tp1_px
        tp1_hit = order.get("tp1_hit", False)

        try:
            high_px = None
            low_px = None
            current_px = None

            if isinstance(raw_data, pd.DataFrame) and not raw_data.empty:
                try:
                    df = raw_data[f"{sym}.NS"].dropna() if len(symbols) > 1 else raw_data.dropna()
                    if not df.empty:
                        latest_bar = df.iloc[-1]
                        high_px = float(latest_bar["High"])
                        low_px = float(latest_bar["Low"])
                        current_px = float(latest_bar["Close"])
                except Exception:
                    pass

            if current_px is None:
                current_px = float(order.get("current_ltp", entry_px))
                high_px = current_px
                low_px = current_px

            # Compute Current Unrealized P&L
            gross_unrealized = (current_px - entry_px) * qty if side == "LONG" else (entry_px - current_px) * qty
            current_charges = calc_zerodha_charges(entry_px, current_px, qty)
            net_unrealized = round(gross_unrealized - current_charges, 2)

            order["current_ltp"] = round(current_px, 2)
            order["net_unrealized_pnl"] = net_unrealized
            order["last_polled"] = now_str

            # -------------------------------------------------------------
            # LIFECYCLE CHECK 1: TP1 Hit -> Move Stop to Breakeven
            # -------------------------------------------------------------
            if not tp1_hit:
                if (side == "LONG" and high_px >= tp1_px) or (side == "SHORT" and low_px <= tp1_px):
                    order["tp1_hit"] = True
                    # Breakeven stop: Entry + 0.10% to cover round-trip statutory costs
                    be_stop = round(entry_px * 1.001, 2) if side == "LONG" else round(entry_px * 0.999, 2)
                    order["active_stop_px"] = be_stop
                    current_stop = be_stop
                    updates.append(f"🎯 {sym}: TP1 reached! Stop moved to Breakeven (₹{be_stop}).")

            # -------------------------------------------------------------
            # LIFECYCLE CHECK 2: Stop-Loss Hit
            # -------------------------------------------------------------
            exit_triggered = False
            exit_price = 0.0
            exit_reason = ""

            if side == "LONG" and low_px <= current_stop:
                exit_triggered = True
                exit_price = current_stop
                exit_reason = "STOP_LOSS_HIT"
            elif side == "SHORT" and high_px >= current_stop:
                exit_triggered = True
                exit_price = current_stop
                exit_reason = "STOP_LOSS_HIT"

            # -------------------------------------------------------------
            # LIFECYCLE CHECK 3: TP2 (Full Runner Target) Hit
            # -------------------------------------------------------------
            elif side == "LONG" and high_px >= tp2_px:
                exit_triggered = True
                exit_price = tp2_px
                exit_reason = "TARGET_2_HIT"
            elif side == "SHORT" and low_px <= tp2_px:
                exit_triggered = True
                exit_price = tp2_px
                exit_reason = "TARGET_2_HIT"

            # -------------------------------------------------------------
            # LIFECYCLE CHECK 4: 15:15 IST Mandatory Intraday Square-off
            # -------------------------------------------------------------
            elif time_str >= "15:15":
                exit_triggered = True
                exit_price = current_px
                exit_reason = "15:15_EOD_SQUAREOFF"

            # Finalize Trade if exit condition met
            if exit_triggered:
                gross_realized = (exit_price - entry_px) * qty if side == "LONG" else (entry_px - exit_price) * qty
                final_charges = calc_zerodha_charges(entry_px, exit_price, qty)
                net_realized = round(gross_realized - final_charges, 2)

                order["trade_status"] = "CLOSED"
                order["exit_px"] = round(exit_price, 2)
                order["exit_timestamp"] = now_str
                order["exit_reason"] = exit_reason
                order["gross_realized_pnl"] = round(gross_realized, 2)
                order["final_charges"] = final_charges
                order["net_realized_pnl"] = net_realized
                updates.append(f"🏁 {sym} {order['order_id']} Closed: {exit_reason} @ ₹{exit_price:.2f} | Net: ₹{net_realized:+,.2f}")

        except Exception as e:
            continue

    save_executed_orders(orders)
    return {"open_count": len(open_orders), "updates": updates}


def manual_close_position(order_id: str, current_exit_px: float):
    """Allows manual instant market square-off directly from the UI."""
    orders = load_executed_orders()
    for o in orders:
        if o.get("order_id") == order_id and o.get("trade_status", "OPEN") == "OPEN":
            qty = int(o["qty"])
            entry_px = float(o["entry_px"])
            side = o["side"]
            now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST")

            gross = (current_exit_px - entry_px) * qty if side == "LONG" else (entry_px - current_exit_px) * qty
            ch = calc_zerodha_charges(entry_px, current_exit_px, qty)
            net = round(gross - ch, 2)

            o["trade_status"] = "CLOSED"
            o["exit_px"] = round(current_exit_px, 2)
            o["exit_timestamp"] = now_str
            o["exit_reason"] = "MANUAL_UI_SQUAREOFF"
            o["gross_realized_pnl"] = round(gross, 2)
            o["final_charges"] = ch
            o["net_realized_pnl"] = net
            break
    save_executed_orders(orders)


def trail_to_breakeven(order_id: str) -> bool:
    """Manually trails stop to breakeven (+0.10% round trip buffer) immediately."""
    orders = load_executed_orders()
    updated = False
    for o in orders:
        if o.get("order_id") == order_id and o.get("trade_status", "OPEN") == "OPEN":
            entry_px = float(o["entry_px"])
            side = o["side"]
            be_stop = round(entry_px * 1.001, 2) if side == "LONG" else round(entry_px * 0.999, 2)
            o["active_stop_px"] = be_stop
            o["tp1_hit"] = True
            updated = True
            break
    if updated:
        save_executed_orders(orders)
    return updated


def close_all_open_positions() -> int:
    """Emergency square-off of all active open positions at their latest LTP or entry price."""
    orders = load_executed_orders()
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST")
    closed_count = 0

    for o in orders:
        if o.get("trade_status", "OPEN") == "OPEN":
            qty = int(o["qty"])
            entry_px = float(o["entry_px"])
            current_px = float(o.get("current_ltp", entry_px))
            side = o["side"]

            gross = (current_px - entry_px) * qty if side == "LONG" else (entry_px - current_px) * qty
            ch = calc_zerodha_charges(entry_px, current_px, qty)
            net = round(gross - ch, 2)

            o["trade_status"] = "CLOSED"
            o["exit_px"] = round(current_px, 2)
            o["exit_timestamp"] = now_str
            o["exit_reason"] = "EMERGENCY_PANIC_SQUAREOFF"
            o["gross_realized_pnl"] = round(gross, 2)
            o["final_charges"] = ch
            o["net_realized_pnl"] = net
            closed_count += 1

    if closed_count > 0:
        save_executed_orders(orders)
    return closed_count