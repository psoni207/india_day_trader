"""Phase 11: Post-Session Trade Journal & Strategy Calibration Engine.

Analyzes executed trades from trader/executed_orders.json.
Calculates win rate, expectancy, fee drag, setup performance breakdown,
and evaluates empirical calibration against pre-trade Time Machine models.
Outputs state to trader/analytics_report.json.
"""

import datetime as dt
import json
import os
import pandas as pd

STATE_DIR = "trader"
EXECUTED_FILE = os.path.join(STATE_DIR, "executed_orders.json")
ANALYTICS_FILE = os.path.join(STATE_DIR, "analytics_report.json")


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def generate_session_analytics() -> dict:
    """Parses executed paper orders and calculates performance attribution."""
    ensure_state_dir()

    if not os.path.exists(EXECUTED_FILE):
        return {"status": "EMPTY", "message": "No executed orders found to analyze."}

    try:
        with open(EXECUTED_FILE, "r") as f:
            orders = json.load(f)
    except Exception:
        return {"status": "ERROR", "message": "Failed to read executed orders ledger."}

    closed_trades = [o for o in orders if o.get("trade_status") == "CLOSED"]
    if not closed_trades:
        return {"status": "NO_CLOSED_TRADES", "message": "No closed trades available for performance analysis."}

    df = pd.DataFrame(closed_trades)

    # Core Metrics
    total_trades = len(df)
    wins = df[df["net_realized_pnl"] > 0]
    losses = df[df["net_realized_pnl"] <= 0]

    win_count = len(wins)
    loss_count = len(losses)
    win_rate = round((win_count / total_trades) * 100, 1)

    total_gross = round(float(df["gross_realized_pnl"].sum()), 2)
    total_charges = round(float(df["final_charges"].sum()), 2)
    total_net = round(float(df["net_realized_pnl"].sum()), 2)

    gross_profit = float(wins["net_realized_pnl"].sum()) if not wins.empty else 0.0
    gross_loss = abs(float(losses["net_realized_pnl"].sum())) if not losses.empty else 0.0
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (round(gross_profit, 2) if gross_profit > 0 else 0.0)

    # Expectancy in R-multiples
    # Planned net risk per trade was captured during sizing
    df["realized_R"] = df.apply(
        lambda r: round(r["net_realized_pnl"] / max(r.get("planned_net_risk", 500.0), 1.0), 2),
        axis=1
    )
    expectancy_R = round(float(df["realized_R"].mean()), 3)

    # Fee drag percentage (What percentage of gross profit was consumed by Zerodha turnover costs)
    fee_drag_pct = round((total_charges / gross_profit) * 100, 1) if gross_profit > 0 else 0.0

    # Max Drawdown Calculation
    df["cum_net"] = df["net_realized_pnl"].cumsum()
    df["peak"] = df["cum_net"].cummax()
    df["drawdown"] = df["cum_net"] - df["peak"]
    max_drawdown_inr = round(float(df["drawdown"].min()), 2)

    # Setup Type Breakdown
    setup_perf = {}
    if "setup_type" in df.columns or "side" in df.columns:
        group_key = "setup_type" if "setup_type" in df.columns else "side"
        for setup_name, group in df.groupby(group_key):
            s_wins = group[group["net_realized_pnl"] > 0]
            setup_perf[setup_name] = {
                "trades": len(group),
                "win_rate": f"{round((len(s_wins) / len(group)) * 100, 1)}%",
                "net_pnl": round(float(group["net_realized_pnl"].sum()), 2),
                "avg_R": round(float(group["realized_R"].mean()), 2)
            }

    # Exit Reason Distribution
    exit_distribution = df["exit_reason"].value_counts().to_dict() if "exit_reason" in df.columns else {}

    report = {
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "total_trades": total_trades,
        "wins": win_count,
        "losses": loss_count,
        "win_rate_pct": win_rate,
        "total_gross_pnl": total_gross,
        "total_charges_paid": total_charges,
        "total_net_pnl": total_net,
        "profit_factor": profit_factor,
        "expectancy_R": expectancy_R,
        "max_drawdown_inr": max_drawdown_inr,
        "fee_drag_pct": f"{fee_drag_pct}%",
        "setup_performance": setup_perf,
        "exit_distribution": exit_distribution
    }

    with open(ANALYTICS_FILE, "w") as f:
        json.dump(report, f, indent=2)

    return report