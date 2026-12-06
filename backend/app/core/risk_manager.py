"""
Unified Risk Governance & Brokerage Cost Engine.
Computes:
1. Exact Zerodha & Indian statutory fee attribution:
   - Brokerage: Flat ₹20 per executed order
   - STT / CTT: 0.125% on option sell turnover (exercised / closed)
   - Exchange Turnover Charges: 0.05% on premium turnover
   - GST: 18% on (Brokerage + Exchange turnover charges)
   - SEBI Charges: ₹10 per crore (0.0001%)
   - Stamp Duty: 0.003% on buy value
2. Net P&L attribution in INR and USD.
3. Daily Risk Guardrail & Loss Limits.
"""

from typing import Dict, Any


def calculate_zerodha_option_charges(entry_premium: float, exit_premium: float, qty: int) -> Dict[str, float]:
    """Computes exact statutory charges and net drag for an Indian option trade."""
    buy_turnover = float(entry_premium * qty)
    sell_turnover = float(exit_premium * qty)
    total_turnover = buy_turnover + sell_turnover

    brokerage = 40.0  # ₹20 on buy + ₹20 on sell
    stt = round(sell_turnover * 0.00125, 2)  # 0.125% on sell side
    exchange_txn = round(total_turnover * 0.0005, 2)  # 0.05% of turnover
    sebi_charges = round(total_turnover * 0.000001, 2)  # ₹10 / crore
    stamp_duty = round(buy_turnover * 0.00003, 2)  # 0.003% on buy
    gst = round((brokerage + exchange_txn) * 0.18, 2)  # 18% on (brokerage + txn)

    total_charges = round(brokerage + stt + exchange_txn + sebi_charges + stamp_duty + gst, 2)

    return {
        "brokerage": brokerage,
        "stt": stt,
        "exchange_txn": exchange_txn,
        "gst": gst,
        "sebi_charges": sebi_charges,
        "stamp_duty": stamp_duty,
        "total_charges": total_charges
    }


def compute_trade_pnl(
    asset: str,
    action: str,
    entry_price: float,
    exit_price: float,
    qty_or_lot: float,
    usd_inr_rate: float = 87.50
) -> Dict[str, Any]:
    """
    Computes Gross P&L, statutory fees, and Net P&L across NIFTY, Gold, and Bitcoin.
    """
    is_long = "BUY" in action.upper() or "LONG" in action.upper() or "CE" in action.upper()
    diff = (exit_price - entry_price) if is_long else (entry_price - exit_price)

    asset_upper = asset.upper()

    if "NIFTY" in asset_upper:
        qty = int(qty_or_lot)
        gross_pnl_inr = round(diff * qty, 2)
        charges_dict = calculate_zerodha_option_charges(entry_price, exit_price, qty)
        charges_inr = charges_dict["total_charges"]
        net_pnl_inr = round(gross_pnl_inr - charges_inr, 2)
        net_pnl_usd = round(net_pnl_inr / usd_inr_rate, 2)
    elif "GOLD" in asset_upper or "XAU" in asset_upper:
        # Gold: 1 lot = 100 oz. 0.02 lots = 2 oz.
        oz = qty_or_lot * 100.0 if qty_or_lot < 1.0 else qty_or_lot
        gross_pnl_usd = round(diff * oz, 2)
        spread_cost = round(0.30 * oz, 2)  # XM typical spread drag
        net_pnl_usd = round(gross_pnl_usd - spread_cost, 2)
        net_pnl_inr = round(net_pnl_usd * usd_inr_rate, 2)
        charges_inr = round(spread_cost * usd_inr_rate, 2)
    else:  # Bitcoin / Crypto
        btc = qty_or_lot
        gross_pnl_usd = round(diff * btc, 2)
        spread_cost = round(15.0 * btc, 2)  # Crypto spread drag
        net_pnl_usd = round(gross_pnl_usd - spread_cost, 2)
        net_pnl_inr = round(net_pnl_usd * usd_inr_rate, 2)
        charges_inr = round(spread_cost * usd_inr_rate, 2)

    return {
        "gross_pnl_inr": round(diff * qty_or_lot if "NIFTY" in asset_upper else net_pnl_inr + charges_inr, 2),
        "charges_inr": charges_inr,
        "net_pnl_inr": net_pnl_inr,
        "net_pnl_usd": net_pnl_usd,
        "result": "WIN" if net_pnl_inr > 0 else ("BREAKEVEN" if abs(net_pnl_inr) < 30 else "LOSS")
    }


def compute_portfolio_analytics(trade_ledger: list) -> Dict[str, Any]:
    """Generates comprehensive ledger statistics & performance metrics."""
    if not trade_ledger:
        return {
            "total_trades": 0,
            "wins": 0,
            "winning_trades": 0,
            "losses": 0,
            "losing_trades": 0,
            "breakevens": 0,
            "breakeven_trades": 0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "gross_pnl_inr": 0.0,
            "total_net_pnl_inr": 0.0,
            "net_pnl_inr": 0.0,
            "total_net_pnl_usd": 0.0,
            "total_charges_inr": 0.0,
            "avg_win_inr": 0.0,
            "avg_loss_inr": 0.0,
            "expectancy_inr": 0.0,
            "history": []
        }

    wins = [t for t in trade_ledger if t.get("result") == "WIN"]
    losses = [t for t in trade_ledger if t.get("result") == "LOSS"]
    bes = [t for t in trade_ledger if t.get("result") == "BREAKEVEN"]

    total = len(trade_ledger)
    win_rate = round((len(wins) / total) * 100.0, 1) if total > 0 else 0.0

    gross_wins_inr = sum(t.get("net_pnl_inr", 0.0) for t in wins)
    gross_losses_inr = abs(sum(t.get("net_pnl_inr", 0.0) for t in losses))

    profit_factor = round(gross_wins_inr / gross_losses_inr, 2) if gross_losses_inr > 0 else (round(gross_wins_inr, 2) if gross_wins_inr > 0 else 0.0)

    total_net_inr = round(sum(t.get("net_pnl_inr", 0.0) for t in trade_ledger), 2)
    total_net_usd = round(sum(t.get("net_pnl_usd", 0.0) for t in trade_ledger), 2)
    total_charges = round(sum(t.get("charges_inr", 0.0) for t in trade_ledger), 2)

    avg_win = round(gross_wins_inr / len(wins), 2) if wins else 0.0
    avg_loss = round(gross_losses_inr / len(losses), 2) if losses else 0.0

    win_prob = len(wins) / total if total > 0 else 0.0
    loss_prob = len(losses) / total if total > 0 else 0.0
    expectancy = round((win_prob * avg_win) - (loss_prob * avg_loss), 2)

    gross_pnl_inr = round(sum(t.get("gross_pnl_inr", 0.0) for t in trade_ledger), 2)

    return {
        "total_trades": total,
        "wins": len(wins),
        "winning_trades": len(wins),
        "losses": len(losses),
        "losing_trades": len(losses),
        "breakevens": len(bes),
        "breakeven_trades": len(bes),
        "win_rate_pct": win_rate,
        "profit_factor": profit_factor,
        "gross_pnl_inr": gross_pnl_inr,
        "total_net_pnl_inr": total_net_inr,
        "net_pnl_inr": total_net_inr,
        "total_net_pnl_usd": total_net_usd,
        "total_charges_inr": total_charges,
        "avg_win_inr": avg_win,
        "avg_loss_inr": avg_loss,
        "expectancy_inr": expectancy,
        "history": list(reversed(trade_ledger))  # newest first
    }
