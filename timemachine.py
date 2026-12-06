"""Phase 1: NSE 'Time Machine' (60-Day Rule Replay + 10,000-Session Monte Carlo Bootstrap)
and File-Based Trade Plan State (trader/plan.json).
"""

import os
import json
import math
import random
import datetime as dt
import pandas as pd
import numpy as np
import yfinance as yf

STATE_DIR = "trader"
PLAN_FILE = os.path.join(STATE_DIR, "plan.json")
TM_REPORT_FILE = os.path.join(STATE_DIR, "timemachine_report.json")


def ensure_state_dir():
    """Ensures the local state persistence directory exists."""
    os.makedirs(STATE_DIR, exist_ok=True)


def create_trade_plan(
    symbol: str,
    side: str,
    entry_px: float,
    stop_px: float,
    rr_multiple: float = 2.0,
    setup_type: str = "ORB_15M"
) -> dict:
    """Validates and writes trader/plan.json.

    Rejects invalid stop locations and stops narrower than 0.20% to prevent
    NSE bid-ask spreads and Zerodha turnover charges from eroding the edge.
    """
    ensure_state_dir()
    side = side.upper()
    risk_per_share = (entry_px - stop_px) if side == "LONG" else (stop_px - entry_px)

    if risk_per_share <= 0:
        return {
            "valid": False,
            "error": f"Invalid stop (₹{stop_px:.2f}): Stop must be below entry for LONG and above entry for SHORT."
        }

    stop_pct = (risk_per_share / entry_px) * 100.0
    if stop_pct < 0.20:
        return {
            "valid": False,
            "error": f"Stop too tight ({stop_pct:.2f}%): Minimum 0.20% required to clear NSE friction & Zerodha charges."
        }

    target_px = (
        round(entry_px + (risk_per_share * rr_multiple), 2)
        if side == "LONG"
        else round(entry_px - (risk_per_share * rr_multiple), 2)
    )

    plan = {
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "valid": True,
        "symbol": symbol.upper(),
        "side": side,
        "setup_type": setup_type,
        "entry_px": round(entry_px, 2),
        "stop_px": round(stop_px, 2),
        "target_px": target_px,
        "risk_per_share": round(risk_per_share, 2),
        "stop_pct": round(stop_pct, 2),
        "rr_multiple": rr_multiple,
        "eod_cutoff": "15:15 IST"
    }

    with open(PLAN_FILE, "w") as f:
        json.dump(plan, f, indent=2)

    return plan


def run_time_machine(plan: dict = None, iterations: int = 10000) -> dict:
    """Runs a dual empirical test for the plan:

    1. Actual 60-day historical replay of 15m Opening Range Breakouts on that specific stock.
    2. 10,000-session Monte Carlo bootstrap sampling post-09:30 intraday returns to 15:15 IST.
    """
    ensure_state_dir()
    if plan is None:
        if not os.path.exists(PLAN_FILE):
            return {"error": "No trader/plan.json found. Create an Exit Plan first."}
        with open(PLAN_FILE, "r") as f:
            plan = json.load(f)

    if not plan.get("valid"):
        return {"error": plan.get("error", "Invalid trade plan.")}

    symbol = plan["symbol"]
    side = plan["side"]
    entry_px = float(plan["entry_px"])
    stop_px = float(plan["stop_px"])
    target_px = float(plan["target_px"])
    rr = float(plan["rr_multiple"])

    # Format ticker for NSE / Yahoo Finance
    ticker_str = (
        f"{symbol}.NS"
        if not symbol.endswith(".NS") and symbol not in ("BTC-USD", "ETH-USD", "CL=F", "GC=F")
        else symbol
    )

    try:
        df = yf.Ticker(ticker_str).history(period="60d", interval="5m")
    except Exception:
        try:
            df = yf.download(ticker_str, period="60d", interval="5m", progress=False)
        except Exception:
            df = pd.DataFrame()

    if df is None or df.empty or len(df) < 50:
        return {"error": f"Could not fetch 60-day 5m historical data for {symbol}."}

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [str(c[0]).lower() if isinstance(c, tuple) else str(c).lower() for c in df.columns]
    else:
        df.columns = [str(c).lower() for c in df.columns]
    df.index = (
        df.index.tz_localize("Asia/Kolkata")
        if df.index.tz is None
        else df.index.tz_convert("Asia/Kolkata")
    )
    df = df.between_time("09:15", "15:20").copy()
    df["date"] = df.index.date
    df["time_str"] = df.index.strftime("%H:%M")

    # -----------------------------------------------------------------
    # 1. 60-DAY HISTORICAL BACKTEST (REAL SESSIONS)
    # -----------------------------------------------------------------
    sessions = df.groupby("date")
    hist_trades = 0
    hist_wins = 0
    hist_losses = 0
    hist_eod = 0
    hist_r_multiples = []
    intraday_returns = []

    for _, day_df in sessions:
        if len(day_df) < 15:
            continue

        closes = day_df["close"].values
        highs = day_df["high"].values
        lows = day_df["low"].values

        for i in range(1, len(closes)):
            prev_c = closes[i - 1]
            if prev_c > 0:
                intraday_returns.append((
                    (highs[i] - prev_c) / prev_c,
                    (lows[i] - prev_c) / prev_c,
                    (closes[i] - prev_c) / prev_c
                ))

        orb_bars = day_df[day_df["time_str"].isin(["09:15", "09:20", "09:25"])]
        post_orb = day_df[day_df["time_str"] >= "09:30"]
        if len(orb_bars) < 3 or post_orb.empty:
            continue

        orb_h = float(orb_bars["high"].max())
        orb_l = float(orb_bars["low"].min())
        orb_mid = (orb_h + orb_l) / 2.0

        if orb_h <= orb_l:
            continue

        triggered = False
        h_entry = h_stop = h_target = 0.0

        for _, bar in post_orb.iterrows():
            t_s = bar["time_str"]
            b_c = float(bar["close"])
            b_h = float(bar["high"])
            b_l = float(bar["low"])

            if not triggered:
                if t_s > "14:00":
                    break
                if side == "LONG" and b_c > orb_h:
                    triggered = True
                    h_entry = b_c
                    h_stop = orb_mid
                    h_risk = max(h_entry - h_stop, h_entry * 0.0025)
                    h_target = h_entry + (h_risk * rr)
                    hist_trades += 1
                elif side == "SHORT" and b_c < orb_l:
                    triggered = True
                    h_entry = b_c
                    h_stop = orb_mid
                    h_risk = max(h_stop - h_entry, h_entry * 0.0025)
                    h_target = h_entry - (h_risk * rr)
                    hist_trades += 1
            else:
                if side == "LONG":
                    if b_l <= h_stop:
                        hist_losses += 1
                        hist_r_multiples.append(-1.0)
                        break
                    elif b_h >= h_target:
                        hist_wins += 1
                        hist_r_multiples.append(rr)
                        break
                    elif t_s >= "15:15":
                        hist_eod += 1
                        r_eod = (b_c - h_entry) / max(h_entry - h_stop, 0.01)
                        hist_r_multiples.append(round(r_eod, 2))
                        break
                else:
                    if b_h >= h_stop:
                        hist_losses += 1
                        hist_r_multiples.append(-1.0)
                        break
                    elif b_l <= h_target:
                        hist_wins += 1
                        hist_r_multiples.append(rr)
                        break
                    elif t_s >= "15:15":
                        hist_eod += 1
                        r_eod = (h_entry - b_c) / max(h_stop - h_entry, 0.01)
                        hist_r_multiples.append(round(r_eod, 2))
                        break

    if not intraday_returns:
        return {"error": "Failed to extract intraday returns from historical candles."}

    # -----------------------------------------------------------------
    # 2. 10,000-SESSION MONTE CARLO BOOTSTRAP (EMPIRICAL RESAMPLING)
    # -----------------------------------------------------------------
    bars_to_close = 48  # ~4 hours of 5-minute bars
    mc_target_hits = 0
    mc_stop_hits = 0
    mc_eod_closes = 0
    mc_final_r = []

    risk_dist = abs(entry_px - stop_px)
    random.seed(42)

    for _ in range(iterations):
        sim_px = entry_px
        outcome_found = False

        for _ in range(bars_to_close):
            up_ret, dn_ret, cl_ret = random.choice(intraday_returns)
            bar_high = sim_px * (1.0 + up_ret)
            bar_low = sim_px * (1.0 + dn_ret)
            sim_px = sim_px * (1.0 + cl_ret)

            if side == "LONG":
                if bar_low <= stop_px:
                    mc_stop_hits += 1
                    mc_final_r.append(-1.0)
                    outcome_found = True
                    break
                elif bar_high >= target_px:
                    mc_target_hits += 1
                    mc_final_r.append(rr)
                    outcome_found = True
                    break
            else:
                if bar_high >= stop_px:
                    mc_stop_hits += 1
                    mc_final_r.append(-1.0)
                    outcome_found = True
                    break
                elif bar_low <= target_px:
                    mc_target_hits += 1
                    mc_final_r.append(rr)
                    outcome_found = True
                    break

        if not outcome_found:
            mc_eod_closes += 1
            eod_r = (
                ((sim_px - entry_px) / risk_dist)
                if side == "LONG"
                else ((entry_px - sim_px) / risk_dist)
            )
            mc_final_r.append(eod_r)

    mc_win_pct = round((mc_target_hits / iterations) * 100.0, 1)
    mc_loss_pct = round((mc_stop_hits / iterations) * 100.0, 1)
    mc_eod_pct = round((mc_eod_closes / iterations) * 100.0, 1)
    mc_expected_r = round(sum(mc_final_r) / iterations, 3)

    hist_win_pct = (
        round((hist_wins / hist_trades) * 100.0, 1) if hist_trades > 0 else 0.0
    )
    hist_avg_r = (
        round(sum(hist_r_multiples) / len(hist_r_multiples), 2)
        if hist_r_multiples
        else 0.0
    )

    report = {
        "symbol": symbol,
        "side": side,
        "sessions_analyzed": len(sessions),
        "total_5m_bars_sampled": len(intraday_returns),
        "monte_carlo_10k": {
            "iterations": iterations,
            "target_hit_first_pct": mc_win_pct,
            "stop_hit_first_pct": mc_loss_pct,
            "open_at_315pm_pct": mc_eod_pct,
            "expected_value_R": mc_expected_r,
            "edge_verdict": (
                "POSITIVE EDGE"
                if mc_expected_r > 0.05
                else ("NEUTRAL / COIN FLIP" if mc_expected_r >= -0.05 else "NEGATIVE EDGE — SKIP")
            )
        },
        "historical_60d_backtest": {
            "total_occurrences": hist_trades,
            "target_hits": hist_wins,
            "stop_hits": hist_losses,
            "eod_exits": hist_eod,
            "historical_win_rate_pct": hist_win_pct,
            "historical_avg_R": hist_avg_r
        }
    }

    with open(TM_REPORT_FILE, "w") as f:
        json.dump(report, f, indent=2)

    return report