"""
Extended Backtesting & Strategy Optimization Engine for Indian Equities (NSE).
Supports:
1. Single-Stock Deep Dive: Replay any target NSE equity with full trade journal and stock-specific parameters.
2. Universe Portfolio Replay: Multi-stock simulation with daily trade caps and institutional conviction ranking.
3. 7-Stage Pipeline Alignment: Broad market regime guard (NIFTY 50 trend alignment), dual-setup support (15m ORB + VWAP Pullbacks), and tradability diagnosis.
Outputs state to trader/backtest_results.json.
"""

import os
import json
import datetime as dt
import pandas as pd
import numpy as np
import yfinance as yf
from risk_engine import calc_zerodha_charges
from scanner_nse import SCAN_UNIVERSE, CORE_UNIVERSE

STATE_DIR = "trader"
BACKTEST_FILE = os.path.join(STATE_DIR, "backtest_results.json")


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def diagnose_stock_tradability(summary: dict, target_symbol: str) -> dict:
    """
    Evaluates whether an individual NSE stock is quantitatively suited for
    intraday momentum breakout trading vs rangebound mean-reversion.
    """
    win_rate = summary.get("win_rate_pct", 0.0)
    profit_factor = summary.get("profit_factor", 0.0)
    expectancy = summary.get("expectancy_R", 0.0)
    net_pnl = summary.get("total_net_pnl", 0.0)
    gross_pnl = summary.get("total_gross_pnl", 0.0)
    fees_paid = summary.get("total_fees_paid", 0.0)
    total_trades = summary.get("total_trades", 0)

    if net_pnl > 0 and profit_factor >= 1.15 and expectancy >= 0.03:
        grade = "GRADE A: HIGH-MOMENTUM BREAKOUT CANDIDATE"
        badge = "🟢 POSITIVE EXPECTANCY"
        badge_color = "GREEN"
        analysis = (
            f"{target_symbol} demonstrates clean intraday momentum with positive post-fee expectancy "
            f"(+{expectancy:.2f} R, PF: {profit_factor:.2f}, Win Rate: {win_rate}%). When a 15m breakout occurs, "
            f"continuation is strong enough to easily absorb statutory Zerodha friction (₹{fees_paid:,.0f})."
        )
        recommendation = "✅ EXCELLENT MOMENTUM FIT: Highly recommended for live 15m breakout & VWAP pullback execution."
    elif gross_pnl > 0 and net_pnl <= 0:
        grade = "GRADE B: SELECTIVE / FEE-SENSITIVE CANDIDATE"
        badge = "🟡 FEE SENSITIVE"
        badge_color = "ORANGE"
        analysis = (
            f"{target_symbol} generated profitable raw price action (Gross P&L: +₹{gross_pnl:,.0f}), "
            f"but statutory charges (₹{fees_paid:,.0f}) dragged net returns negative (Net: -₹{abs(net_pnl):,.0f}). "
            f"Because total risk is hard-capped to ₹500, small percentage moves result in high statutory fee drag."
        )
        recommendation = (
            f"⚠️ CONDITIONAL TRADING ONLY: Trade {target_symbol} only on exceptional volume surges (RVOL >= 1.4x) "
            f"with strict Nifty regime alignment, or target higher R:R (>= 2.0R) to overcome statutory drag."
        )
    else:
        grade = "GRADE C: RANGEBOUND / MEAN-REVERTING STOCK"
        badge = "🔴 NEGATIVE ORB EXPECTANCY"
        badge_color = "RED"
        analysis = (
            f"{target_symbol} is an institutional bellwether or rangebound stock with high false-breakout rates (Win Rate: {win_rate}%). "
            f"In quantitative finance, testing pure ORB breakouts on this stock yields negative expectancy. "
            f"Institutional option writers actively fade opening breakouts in consolidation."
        )
        recommendation = (
            f"🚫 DO NOT FORCE BREAKOUT TRADES: In the 7-stage live desk, Stage 6 (Time Machine EV Gate) "
            f"deliberately skips {target_symbol}. Favor high-momentum F&O leaders (e.g. TATASTEEL, INFY, BEL, DIXON, TRENT) "
            f"or wait for multi-day structural catalyst breakouts."
        )

    return {
        "grade": grade,
        "badge": badge,
        "badge_color": badge_color,
        "analysis": analysis,
        "recommendation": recommendation
    }


def run_comprehensive_backtest(
    universe: list = None,
    period: str = "30d",
    capital: float = 100000.0,
    max_risk_per_trade: float = 500.0,
    max_daily_trades: int = 4,
    rr_multiple: float = 1.8,
    rvol_threshold: float = 1.25,
    use_breakeven_at_tp1: bool = True,
    apply_regime_filter: bool = True,
    include_vwap_pullbacks: bool = True,
    min_orb_pct: float = 0.30
) -> dict:
    """
    Simulates the intraday trading strategy over historical 5m bars.
    Supports both single-stock deep dive and multi-stock universe replays.
    Enforces NIFTY 50 broad market regime alignment, exact Zerodha statutory friction,
    and daily trade caps.
    """
    ensure_state_dir()
    if universe is None:
        universe = CORE_UNIVERSE

    clean_universe = [s.strip().upper().replace(".NS", "") for s in universe if s.strip()]
    is_single = len(clean_universe) == 1
    target_symbol = clean_universe[0] if is_single else "Portfolio Universe"
    tickers = [f"{s}.NS" for s in clean_universe]

    # Include NIFTY 50 index in download if regime filter is active
    download_list = list(tickers)
    if apply_regime_filter and "^NSEI" not in download_list:
        download_list.append("^NSEI")

    try:
        raw_data = yf.download(download_list, period=period, interval="5m", group_by="ticker", progress=False)
    except Exception as e:
        return {"status": "ERROR", "message": f"Failed to download historical data: {e}"}

    # Extract Nifty 50 intraday regime if requested
    nifty_dict = {}
    if apply_regime_filter and "^NSEI" in raw_data.columns.get_level_values(0):
        try:
            n_df = raw_data["^NSEI"].dropna().copy()
            if isinstance(n_df.columns, pd.MultiIndex):
                n_df.columns = [c[0].lower() if isinstance(c, tuple) else str(c).lower() for c in n_df.columns]
            else:
                n_df.columns = [str(c).lower() for c in n_df.columns]
            if n_df.index.tz is None:
                n_df.index = n_df.index.tz_localize("Asia/Kolkata")
            else:
                n_df.index = n_df.index.tz_convert("Asia/Kolkata")
            n_df = n_df.between_time("09:15", "15:20").copy()
            n_df["date"] = n_df.index.date
            n_df["time_str"] = n_df.index.strftime("%H:%M")

            for d_val, day_n in n_df.groupby("date"):
                day_n = day_n.copy()
                tp = (day_n["high"] + day_n["low"] + day_n["close"]) / 3.0
                vol = day_n["volume"].replace(0, 1)
                day_n["vwap"] = (tp * vol).cumsum() / vol.cumsum()
                day_n["ema20"] = day_n["close"].ewm(span=20, adjust=False).mean()
                nifty_dict[d_val] = day_n.set_index("time_str")
        except Exception:
            pass

    candidate_signals = []

    for sym in clean_universe:
        ticker_key = f"{sym}.NS"
        try:
            if isinstance(raw_data.columns, pd.MultiIndex):
                if ticker_key in raw_data.columns.get_level_values(0):
                    df = raw_data[ticker_key].dropna().copy()
                elif sym in raw_data.columns.get_level_values(0):
                    df = raw_data[sym].dropna().copy()
                else:
                    df = raw_data.dropna().copy()
            else:
                df = raw_data.dropna().copy()

            if len(df) < 50:
                continue

            if isinstance(df.columns, pd.MultiIndex):
                df.columns = [c[0].lower() if isinstance(c, tuple) else str(c).lower() for c in df.columns]
            else:
                df.columns = [c[0].lower() if isinstance(c, tuple) else str(c).lower() for c in df.columns]
            if df.index.tz is None:
                df.index = df.index.tz_localize("Asia/Kolkata")
            else:
                df.index = df.index.tz_convert("Asia/Kolkata")

            df = df.between_time("09:15", "15:20").copy()
            df["date"] = df.index.date
            df["time_str"] = df.index.strftime("%H:%M")

            # Group by trading date
            for date_val, day_df in df.groupby("date"):
                if len(day_df) < 15:
                    continue

                day_df = day_df.copy()
                day_df["tp"] = (day_df["high"] + day_df["low"] + day_df["close"]) / 3.0
                day_df["pv"] = day_df["tp"] * day_df["volume"]
                day_df["vwap"] = day_df["pv"].cumsum() / day_df["volume"].cumsum().replace(0, np.nan)
                day_df["ema20"] = day_df["close"].ewm(span=20, adjust=False).mean()

                tr = pd.concat([
                    day_df["high"] - day_df["low"],
                    (day_df["high"] - day_df["close"].shift(1)).abs(),
                    (day_df["low"] - day_df["close"].shift(1)).abs()
                ], axis=1).max(axis=1)
                day_df["atr"] = tr.rolling(14, min_periods=3).mean()
                vol_sma = day_df["volume"].rolling(20, min_periods=5).mean()
                day_df["rvol"] = day_df["volume"] / vol_sma.replace(0, np.nan)

                orb_bars = day_df[day_df["time_str"].isin(["09:15", "09:20", "09:25"])]
                post_orb = day_df[day_df["time_str"] >= "09:30"]
                if len(orb_bars) < 3 or len(post_orb) < 3:
                    continue

                orb_h = float(orb_bars["high"].max())
                orb_l = float(orb_bars["low"].min())
                orb_mid = round((orb_h + orb_l) / 2.0, 2)
                if orb_h <= orb_l:
                    continue

                orb_width_pct = (orb_h - orb_l) / orb_mid * 100.0

                for i in range(1, len(post_orb)):
                    bar = post_orb.iloc[i]
                    prev_bar = post_orb.iloc[i - 1]
                    b_time = bar["time_str"]
                    b_close = float(bar["close"])
                    b_high = float(bar["high"])
                    b_low = float(bar["low"])
                    b_vwap = float(bar["vwap"])
                    b_ema = float(bar["ema20"])
                    b_atr = float(bar["atr"]) if not pd.isna(bar["atr"]) else (b_close * 0.005)
                    b_rvol = float(bar["rvol"]) if not pd.isna(bar["rvol"]) else 1.0
                    c_range = max(b_high - b_low, 0.01)

                    if b_time > "13:30":
                        break

                    side = None
                    setup_name = ""
                    stop_px = orb_mid
                    close_ratio = 0.0

                    # 1. 15m ORB Breakout Check (requires min_orb_pct expansion to avoid dead chop)
                    if orb_width_pct >= min_orb_pct and orb_width_pct <= 2.5:
                        if (b_close > orb_h and float(prev_bar["close"]) <= orb_h and 
                            b_rvol >= rvol_threshold and b_close > b_vwap and b_close > b_ema):
                            c_ratio = (b_close - b_low) / c_range
                            if c_ratio >= 0.55:
                                side = "LONG"
                                setup_name = "15m ORB Long"
                                stop_px = orb_mid
                                close_ratio = c_ratio

                        elif (b_close < orb_l and float(prev_bar["close"]) >= orb_l and 
                              b_rvol >= rvol_threshold and b_close < b_vwap and b_close < b_ema):
                            c_ratio = (b_high - b_close) / c_range
                            if c_ratio >= 0.55:
                                side = "SHORT"
                                setup_name = "15m ORB Short"
                                stop_px = orb_mid
                                close_ratio = c_ratio

                    # 2. VWAP Pullback Reclaim Check (if ORB not triggered)
                    if not side and include_vwap_pullbacks and i >= 3:
                        recent_lows = day_df["low"].loc[:bar.name].iloc[-6:-1]
                        swing_low = float(recent_lows.min()) if not recent_lows.empty else float(day_df["low"].loc[:bar.name].min())
                        recent_highs = day_df["high"].loc[:bar.name].iloc[-6:-1]
                        swing_high = float(recent_highs.max()) if not recent_highs.empty else float(day_df["high"].loc[:bar.name].max())

                        if (b_close > b_vwap and b_close > b_ema and b_low <= (b_vwap + 0.20 * b_atr) and b_close > float(prev_bar["high"])):
                            side = "LONG"
                            setup_name = "VWAP Pullback Long"
                            stop_px = round(swing_low - (0.25 * b_atr), 2)
                            close_ratio = 0.60
                        elif (b_close < b_vwap and b_close < b_ema and b_high >= (b_vwap - 0.20 * b_atr) and b_close < float(prev_bar["low"])):
                            side = "SHORT"
                            setup_name = "VWAP Pullback Short"
                            stop_px = round(swing_high + (0.25 * b_atr), 2)
                            close_ratio = 0.60

                    if side:
                        risk_per_sh = abs(b_close - stop_px)
                        if (risk_per_sh / b_close) < 0.0020:
                            continue

                        # 3. Market Regime Gate (NIFTY 50 Intraday Alignment)
                        if apply_regime_filter and date_val in nifty_dict:
                            n_session = nifty_dict[date_val]
                            if b_time in n_session.index:
                                n_c = float(n_session.loc[b_time, "close"])
                                n_vw = float(n_session.loc[b_time, "vwap"])
                                if side == "LONG" and n_c < n_vw:
                                    continue  # Filter Long when broad market is below VWAP
                                elif side == "SHORT" and n_c > n_vw:
                                    continue  # Filter Short when broad market is above VWAP

                        conviction = round(b_rvol * close_ratio * (1.0 + min(b_close, 3000.0) / 3000.0), 3)
                        candidate_signals.append({
                            "symbol": sym,
                            "date": date_val,
                            "date_str": str(date_val),
                            "entry_time": b_time,
                            "side": side,
                            "setup": setup_name,
                            "entry_px": b_close,
                            "stop_px": stop_px,
                            "target_px": round(b_close + (risk_per_sh * rr_multiple), 2) if side == "LONG" else round(b_close - (risk_per_sh * rr_multiple), 2),
                            "tp1_px": round(b_close + (risk_per_sh * 1.0), 2) if side == "LONG" else round(b_close - (risk_per_sh * 1.0), 2),
                            "risk_per_sh": risk_per_sh,
                            "conviction": conviction,
                            "post_bars": post_orb.iloc[i:]
                        })
                        break
        except Exception:
            continue

    if not candidate_signals:
        empty_summary = {
            "total_trades": 0,
            "unique_sessions": 0,
            "avg_trades_per_day": 0,
            "wins": 0,
            "losses": 0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "expectancy_R": 0.0,
            "total_gross_pnl": 0.0,
            "total_fees_paid": 0.0,
            "total_net_pnl": 0.0,
            "fee_drag_pct": "0.0%",
            "max_drawdown_inr": 0.0,
            "avg_win_inr": 0.0,
            "avg_loss_inr": 0.0
        }
        return {
            "status": "NO_TRADES",
            "message": f"No breakout setups triggered for {target_symbol} with current filters.",
            "total_trades": 0,
            "is_single_stock": is_single,
            "target_symbol": target_symbol,
            "summary": empty_summary,
            "stock_tradability_diagnosis": diagnose_stock_tradability(empty_summary, target_symbol),
            "all_trades": [],
            "recent_trades": [],
            "equity_curve": []
        }

    # Group candidate signals by session date
    signals_by_date = {}
    for s in candidate_signals:
        signals_by_date.setdefault(s["date"], []).append(s)

    trades = []
    effective_daily_cap = 1 if is_single else max_daily_trades

    for date_val, d_signals in sorted(signals_by_date.items()):
        selected_trades = sorted(d_signals, key=lambda x: x["conviction"], reverse=True)[:effective_daily_cap]

        for active in selected_trades:
            side = active["side"]
            t_entry = active["entry_px"]
            t_target = active["target_px"]
            t_stop = active["stop_px"]
            t_tp1 = active["tp1_px"]
            t_risk = active["risk_per_sh"]
            post_bars = active["post_bars"]

            exit_price = None
            exit_reason = ""
            tp1_hit = False

            for j in range(1, len(post_bars)):
                b = post_bars.iloc[j]
                b_high = float(b["high"])
                b_low = float(b["low"])
                b_close = float(b["close"])
                b_time = b["time_str"]

                # Breakeven ratchet: at 1.0R move stop to entry + 0.1% to cover Zerodha fees
                if use_breakeven_at_tp1 and not tp1_hit:
                    if side == "LONG" and b_high >= t_tp1:
                        tp1_hit = True
                        t_stop = round(t_entry + (t_risk * 0.1), 2)
                    elif side == "SHORT" and b_low <= t_tp1:
                        tp1_hit = True
                        t_stop = round(t_entry - (t_risk * 0.1), 2)

                if side == "LONG":
                    if b_high >= t_target:
                        exit_price = t_target
                        exit_reason = "TARGET_HIT"
                        break
                    elif b_low <= t_stop:
                        exit_price = t_stop
                        exit_reason = "STOP_LOSS" if not tp1_hit else "PROFIT_LOCKED"
                        break
                    elif b_time >= "15:15":
                        exit_price = b_close
                        exit_reason = "15:15_EOD"
                        break
                else:
                    if b_low <= t_target:
                        exit_price = t_target
                        exit_reason = "TARGET_HIT"
                        break
                    elif b_high >= t_stop:
                        exit_price = t_stop
                        exit_reason = "STOP_LOSS" if not tp1_hit else "PROFIT_LOCKED"
                        break
                    elif b_time >= "15:15":
                        exit_price = b_close
                        exit_reason = "15:15_EOD"
                        break

            if exit_price is not None:
                approx_qty = max(1, int((max_risk_per_trade - 75.0) / max(t_risk, 0.5)))
                gross = (exit_price - t_entry) * approx_qty if side == "LONG" else (t_entry - exit_price) * approx_qty
                fees = calc_zerodha_charges(t_entry, exit_price, approx_qty)
                net = round(gross - fees, 2)
                r_multiple = round(net / max_risk_per_trade, 2)

                trades.append({
                    "symbol": active["symbol"],
                    "date": active["date_str"],
                    "setup": active["setup"],
                    "side": side,
                    "entry_px": t_entry,
                    "exit_px": exit_price,
                    "qty": approx_qty,
                    "conviction": active["conviction"],
                    "entry_time": active["entry_time"],
                    "exit_time": b_time,
                    "exit_reason": exit_reason,
                    "gross_pnl": round(gross, 2),
                    "fees": fees,
                    "net_pnl": net,
                    "realized_R": r_multiple
                })

    if not trades:
        empty_summary = {
            "total_trades": 0,
            "unique_sessions": 0,
            "avg_trades_per_day": 0,
            "wins": 0,
            "losses": 0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "expectancy_R": 0.0,
            "total_gross_pnl": 0.0,
            "total_fees_paid": 0.0,
            "total_net_pnl": 0.0,
            "fee_drag_pct": "0.0%",
            "max_drawdown_inr": 0.0,
            "avg_win_inr": 0.0,
            "avg_loss_inr": 0.0
        }
        return {
            "status": "NO_TRADES",
            "message": f"No breakout trades executed for {target_symbol}.",
            "total_trades": 0,
            "is_single_stock": is_single,
            "target_symbol": target_symbol,
            "summary": empty_summary,
            "stock_tradability_diagnosis": diagnose_stock_tradability(empty_summary, target_symbol),
            "all_trades": [],
            "recent_trades": [],
            "equity_curve": []
        }

    df_t = pd.DataFrame(trades)
    total_trades = len(df_t)
    wins = df_t[df_t["net_pnl"] > 0]
    losses = df_t[df_t["net_pnl"] <= 0]
    win_count = len(wins)
    loss_count = len(losses)
    win_rate = round((win_count / total_trades) * 100, 1)

    total_gross = round(float(df_t["gross_pnl"].sum()), 2)
    total_fees = round(float(df_t["fees"].sum()), 2)
    total_net = round(float(df_t["net_pnl"].sum()), 2)

    gross_profit = float(wins["net_pnl"].sum()) if not wins.empty else 0.0
    gross_loss = abs(float(losses["net_pnl"].sum())) if not losses.empty else 0.0
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (round(gross_profit, 2) if gross_profit > 0 else 0.0)

    avg_win = round(float(wins["net_pnl"].mean()), 2) if not wins.empty else 0.0
    avg_loss = round(float(losses["net_pnl"].mean()), 2) if not losses.empty else 0.0
    expectancy_r = round(float(df_t["realized_R"].mean()), 3)
    fee_drag_pct = round((total_fees / gross_profit) * 100, 1) if gross_profit > 0 else 0.0

    unique_dates = len(df_t["date"].unique())
    avg_trades_day = round(total_trades / max(1, unique_dates), 1)

    # Max Drawdown
    df_t["cum_net"] = df_t["net_pnl"].cumsum()
    df_t["peak"] = df_t["cum_net"].cummax()
    df_t["drawdown"] = df_t["cum_net"] - df_t["peak"]
    max_dd_inr = round(float(df_t["drawdown"].min()), 2)

    # Per-Stock Breakdown
    stock_perf = []
    for s_name, group in df_t.groupby("symbol"):
        s_wins = group[group["net_pnl"] > 0]
        s_net = round(float(group["net_pnl"].sum()), 2)
        stock_perf.append({
            "Symbol": s_name,
            "Trades": len(group),
            "Win Rate %": round((len(s_wins) / len(group)) * 100, 1),
            "Net P&L (₹)": s_net,
            "Gross P&L (₹)": round(float(group["gross_pnl"].sum()), 2),
            "Avg R": round(float(group["realized_R"].mean()), 2),
            "Fees (₹)": round(float(group["fees"].sum()), 2)
        })
    stock_perf = sorted(stock_perf, key=lambda x: x["Net P&L (₹)"], reverse=True)

    # Setup Breakdown
    setup_perf = {}
    for setup_name, group in df_t.groupby("setup"):
        s_wins = group[group["net_pnl"] > 0]
        setup_perf[setup_name] = {
            "trades": len(group),
            "win_rate": f"{round((len(s_wins) / len(group)) * 100, 1)}%",
            "net_pnl": round(float(group["net_pnl"].sum()), 2),
            "avg_R": round(float(group["realized_R"].mean()), 2)
        }

    exit_dist = df_t["exit_reason"].value_counts().to_dict()
    equity_curve = [{"trade_num": idx + 1, "cum_pnl": round(val, 2), "date": trades[idx]["date"]} for idx, val in enumerate(df_t["cum_net"])]

    summary_dict = {
        "total_trades": total_trades,
        "unique_sessions": unique_dates,
        "avg_trades_per_day": avg_trades_day,
        "max_daily_trades_cap": effective_daily_cap,
        "wins": win_count,
        "losses": loss_count,
        "win_rate_pct": win_rate,
        "profit_factor": profit_factor,
        "expectancy_R": expectancy_r,
        "total_gross_pnl": total_gross,
        "total_fees_paid": total_fees,
        "total_net_pnl": total_net,
        "fee_drag_pct": f"{fee_drag_pct}%",
        "max_drawdown_inr": max_dd_inr,
        "avg_win_inr": avg_win,
        "avg_loss_inr": avg_loss
    }

    tradability_diagnosis = diagnose_stock_tradability(summary_dict, target_symbol)

    report = {
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "period": period,
        "is_single_stock": is_single,
        "target_symbol": target_symbol,
        "parameters": {
            "max_daily_trades": effective_daily_cap,
            "rr_multiple": rr_multiple,
            "rvol_threshold": rvol_threshold,
            "use_breakeven_at_tp1": use_breakeven_at_tp1,
            "max_risk_per_trade": max_risk_per_trade,
            "apply_regime_filter": apply_regime_filter,
            "include_vwap_pullbacks": include_vwap_pullbacks,
            "min_orb_pct": min_orb_pct
        },
        "summary": summary_dict,
        "stock_tradability_diagnosis": tradability_diagnosis,
        "stock_rankings": stock_perf,
        "setup_performance": setup_perf,
        "exit_distribution": exit_dist,
        "equity_curve": equity_curve,
        "all_trades": trades,
        "recent_trades": trades[-20:]
    }

    temp_file = os.path.join(STATE_DIR, f"backtest_results.tmp.{os.getpid()}")
    with open(temp_file, "w") as f:
        json.dump(report, f, indent=2)
    os.replace(temp_file, BACKTEST_FILE)

    return report


def run_parameter_optimization(
    universe: list = None,
    period: str = "30d",
    max_daily_grid: list = None,
    rvol_grid: list = None,
    rr_grid: list = None,
    apply_regime_filter: bool = True,
    include_vwap_pullbacks: bool = True
) -> dict:
    """
    Sweeps multiple parameter combinations on a single stock or a stock universe.
    Ranks combinations by Net Realized P&L and Expectancy.
    """
    if universe is None:
        universe = CORE_UNIVERSE

    clean_universe = [s.strip().upper().replace(".NS", "") for s in universe if s.strip()]
    is_single = len(clean_universe) == 1
    target_symbol = clean_universe[0] if is_single else "Portfolio Universe"

    if rvol_grid is None:
        rvol_grid = [1.15, 1.25, 1.40]
    if rr_grid is None:
        rr_grid = [1.6, 1.8, 2.0]
    if max_daily_grid is None:
        max_daily_grid = [1] if is_single else [2, 3]

    leaderboard = []

    for max_d in max_daily_grid:
        for rvol in rvol_grid:
            for rr in rr_grid:
                res = run_comprehensive_backtest(
                    universe=clean_universe,
                    period=period,
                    max_daily_trades=max_d,
                    rr_multiple=rr,
                    rvol_threshold=rvol,
                    use_breakeven_at_tp1=True,
                    apply_regime_filter=apply_regime_filter,
                    include_vwap_pullbacks=include_vwap_pullbacks
                )
                summ = res.get("summary", {})
                if summ.get("total_trades", 0) > 0:
                    leaderboard.append({
                        "Target Stock": target_symbol,
                        "Max Trades/Day": f"{max_d} trades",
                        "RVOL Filter": f"{rvol:.2f}x",
                        "R:R Target": f"{rr:.1f}R",
                        "Trades": summ["total_trades"],
                        "Win Rate %": summ["win_rate_pct"],
                        "Profit Factor": summ["profit_factor"],
                        "Gross P&L (₹)": summ["total_gross_pnl"],
                        "Fees Paid (₹)": summ["total_fees_paid"],
                        "Net P&L (₹)": summ["total_net_pnl"],
                        "Expectancy R": summ["expectancy_R"],
                        "Max Drawdown (₹)": summ["max_drawdown_inr"]
                    })

    leaderboard = sorted(leaderboard, key=lambda x: x["Net P&L (₹)"], reverse=True)
    return {
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "period": period,
        "is_single_stock": is_single,
        "target_symbol": target_symbol,
        "grid_tested": {"max_daily": max_daily_grid, "rvol": rvol_grid, "rr": rr_grid},
        "leaderboard": leaderboard
    }


if __name__ == "__main__":
    res = run_comprehensive_backtest(universe=["BHARTIARTL"], period="30d")
    print(json.dumps(res.get("summary", {}), indent=2))
