"""Phase 2: Risk Gate & Cost-Aware Order Sizer (trader/orders.json)
Calculates exact share count, estimates Zerodha charges, and enforces
strict PASS / BLOCK guardrails before any order can reach the ticket.
"""

import os
import json
import math
import datetime as dt

STATE_DIR = "trader"
PLAN_FILE = os.path.join(STATE_DIR, "plan.json")
ORDERS_FILE = os.path.join(STATE_DIR, "orders.json")


def calc_zerodha_charges(buy_px: float, sell_px: float, qty: int) -> float:
    """Exact NSE Equity Intraday statutory charges + Zerodha brokerage."""
    if qty <= 0:
        return 0.0
    buy_turn = buy_px * qty
    sell_turn = sell_px * qty
    tot_turn = buy_turn + sell_turn

    # Brokerage: min(₹20, 0.03%) per executed order
    brok = min(20.0, buy_turn * 0.0003) + min(20.0, sell_turn * 0.0003)
    # STT: 0.025% on sell side only
    stt = sell_turn * 0.00025
    # NSE Transaction Fee: 0.00297%
    nse_txn = tot_turn * 0.0000297
    # SEBI Fee: ₹10/Crore (0.0001%)
    sebi = tot_turn * 0.000001
    # Stamp Duty: 0.003% on buy side only
    stamp = buy_turn * 0.00003
    # GST: 18% on (Brokerage + Txn + SEBI)
    gst = 0.18 * (brok + nse_txn + sebi)

    return round(brok + stt + nse_txn + sebi + stamp + gst, 2)


def evaluate_and_size_trade(
    capital: float = 100000.0,
    exposure_mult: float = 1.5,
    max_all_in_loss: float = 500.0,
    min_rr_ratio: float = 1.5
) -> dict:
    """Reads trader/plan.json, sizes position, and returns PASS or BLOCK."""
    if not os.path.exists(PLAN_FILE):
        return {"status": "BLOCK", "reason": "No trader/plan.json found. Create a Trade Plan first."}

    with open(PLAN_FILE, "r") as f:
        plan = json.load(f)

    if not plan.get("valid", False):
        return {"status": "BLOCK", "reason": f"Plan is marked invalid: {plan.get('error', 'Unknown')}"}

    entry_px = float(plan["entry_px"])
    stop_px = float(plan["stop_px"])
    target_px = float(plan["target_px"])
    side = plan["side"]
    rr_multiple = float(plan["rr_multiple"])

    stop_dist = abs(entry_px - stop_px)
    max_capital_exposure = capital * exposure_mult

    # 1. Check Minimum R:R Guardrail
    if rr_multiple < min_rr_ratio:
        verdict = {
            "status": "BLOCK",
            "reason": f"Reward:Risk ratio ({rr_multiple}R) is below the required minimum ({min_rr_ratio}R)."
        }
        _write_orders_file(verdict)
        return verdict

    # 2. Position Sizing: Solve for Qty such that (stop_dist * qty) + charges <= max_all_in_loss
    max_qty_by_capital = math.floor(max_capital_exposure / entry_px)
    # Estimate starting qty by reserving ~₹115 for taxes/brokerage
    est_price_risk = max(100.0, max_all_in_loss - 115.0)
    qty = min(max_qty_by_capital, math.floor(est_price_risk / stop_dist))

    # Refine downward until total planned loss (price risk + statutory fees) strictly <= max_all_in_loss
    actual_charges = 0.0
    while qty > 0:
        actual_charges = calc_zerodha_charges(entry_px, stop_px, qty)
        total_planned_loss = (stop_dist * qty) + actual_charges
        if total_planned_loss <= max_all_in_loss:
            break
        qty -= 1

    if qty < 1:
        verdict = {
            "status": "BLOCK",
            "reason": (
                f"Stop is too wide (₹{stop_dist:.2f}) or capital too small to buy even 1 share "
                f"within the ₹{max_all_in_loss:.0f} loss budget after statutory charges."
            )
        }
        _write_orders_file(verdict)
        return verdict

    # 3. Calculate Net Reward and Net Loss
    gross_risk = round(stop_dist * qty, 2)
    net_risk = round(gross_risk + actual_charges, 2)

    target_dist = abs(target_px - entry_px)
    gross_reward = round(target_dist * qty, 2)
    target_charges = calc_zerodha_charges(entry_px, target_px, qty)
    net_reward = round(gross_reward - target_charges, 2)
    net_rr = round(net_reward / net_risk, 2) if net_risk > 0 else 0.0

    total_exposure = round(entry_px * qty, 2)

    order_ticket = {
        "status": "PASS",
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "symbol": plan["symbol"],
        "side": side,
        "entry_px": entry_px,
        "stop_px": stop_px,
        "target_px": target_px,
        "qty": qty,
        "total_exposure": total_exposure,
        "exposure_pct": round((total_exposure / capital) * 100, 1),
        "est_charges": actual_charges,
        "planned_net_risk": net_risk,
        "planned_net_reward": net_reward,
        "net_reward_risk_ratio": net_rr,
        "eod_cutoff": plan.get("eod_cutoff", "15:15 IST")
    }

    _write_orders_file(order_ticket)
    return order_ticket


def _write_orders_file(data: dict):
    os.makedirs(STATE_DIR, exist_ok=True)
    temp_file = os.path.join(STATE_DIR, f"orders.tmp.{os.getpid()}")
    with open(temp_file, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(temp_file, ORDERS_FILE)