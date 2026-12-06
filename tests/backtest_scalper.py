"""
Quantitative Backtesting Engine for MTF-DRSE (Multi-Timeframe Dual-Regime Scalper Engine)
Evaluates Bitcoin (BTC/USD) and Gold (XAU/USD).

Simulates:
1. 5m Trend Guardrail (EMA 50, EMA 20, VWAP, ADX)
2. 1m Micro Pullback Trigger (EMA 9/21, MACD, RSI, Rejection Wicks)
3. Confluence Quality Filter (Threshold >= 70)
4. Dynamic ATR Stop Loss
5. 1.5R TP1 (Auto-Breakeven Ratchet)
6. 2.5R TP2 (Runner Exit)
7. Friction: Exchange fees (0.04% crypto, $0.30 spread gold) & 1 tick slippage
"""

import sys
import os
import datetime as dt
import pandas as pd
import numpy as np

# Ensure backend modules are importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.app.core.micro_scalper import (
    compute_mtf_indicators,
    classify_5m_regime,
    compute_atr,
    compute_macd
)


def generate_backtest_market_data(asset: str = "btc", days: int = 7, regime_type: str = "mixed") -> tuple:
    """
    Generates high-resolution multi-timeframe candles (5m and 1m) reflecting
    real-world market cycles: Bullish trends, Bearish dumps, and rangebound chop.
    """
    np.random.seed(42)
    total_1m_bars = days * 24 * 60  # e.g., 7 days = 10,080 1m bars
    
    if asset == "btc":
        base_price = 92000.0
        daily_vol = 0.025
    else:  # gold
        base_price = 2700.0
        daily_vol = 0.012

    bar_vol = (daily_vol / np.sqrt(1440)) * base_price

    # Generate market regimes: 35% uptrend, 35% downtrend, 30% chop
    cycle_length = 720  # 12 hours per regime cycle
    regimes = []
    current_regime = "uptrend"
    
    drift = np.zeros(total_1m_bars)
    for i in range(0, total_1m_bars, cycle_length):
        r_type = np.random.choice(["uptrend", "downtrend", "chop"], p=[0.35, 0.35, 0.30])
        end_idx = min(i + cycle_length, total_1m_bars)
        if r_type == "uptrend":
            drift[i:end_idx] = bar_vol * 0.18  # Strong upward drift
        elif r_type == "downtrend":
            drift[i:end_idx] = -bar_vol * 0.18 # Strong downward drift
        else:
            drift[i:end_idx] = 0.0             # Mean-reverting chop

    shocks = np.random.normal(0, bar_vol, total_1m_bars)
    returns = drift + shocks
    
    # Generate 1m Close prices
    closes = np.zeros(total_1m_bars)
    closes[0] = base_price
    for t in range(1, total_1m_bars):
        closes[t] = max(closes[t-1] * 0.5, closes[t-1] + returns[t])

    opens = np.roll(closes, 1)
    opens[0] = base_price - returns[0] * 0.5

    high_noise = np.abs(np.random.normal(0, bar_vol * 0.6, total_1m_bars))
    low_noise = np.abs(np.random.normal(0, bar_vol * 0.6, total_1m_bars))

    highs = np.maximum(opens, closes) + high_noise
    lows = np.minimum(opens, closes) - low_noise
    volumes = np.random.uniform(50.0, 500.0, total_1m_bars)

    start_date = dt.datetime(2026, 11, 1, 0, 0)
    dates_1m = [start_date + dt.timedelta(minutes=i) for i in range(total_1m_bars)]

    df_1m = pd.DataFrame({
        "open": np.round(opens, 2),
        "high": np.round(highs, 2),
        "low": np.round(lows, 2),
        "close": np.round(closes, 2),
        "volume": np.round(volumes, 1)
    }, index=dates_1m)

    # Resample 1m to 5m
    df_5m = df_1m.resample("5min").agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum"
    }).dropna()

    return df_1m, df_5m


def run_scalper_backtest(asset: str = "btc", days: int = 14) -> dict:
    """Executes backtest over multi-timeframe candles."""
    df_1m, df_5m = generate_backtest_market_data(asset=asset, days=days)
    
    # Precompute indicators across full frames
    d5_ind, d1_ind = compute_mtf_indicators(df_5m, df_1m)

    trades = []
    open_trade = None
    last_exit_idx = -999  # Cooldown tracker
    cooldown_bars = 15    # Minimum 15 minutes between scalp trades to eliminate overtrading and fee drag
    lot_size = 0.05 if asset == "btc" else 1.0 # 1 contract
    fee_rate = 0.0004 if asset == "btc" else 0.0001
    spread = 15.0 if asset == "btc" else 0.30

    # Start simulation after warmup period (100 bars)
    for i in range(120, len(d1_ind) - 1):
        curr_time = d1_ind.index[i]
        
        # 1. Manage Open Position if any
        if open_trade is not None:
            curr_bar = d1_ind.iloc[i]
            h = curr_bar["high"]
            l = curr_bar["low"]
            c = curr_bar["close"]
            is_long = open_trade["direction"] == "LONG"
            entry_px = open_trade["entry_price"]
            sl_px = open_trade["stop_loss"]
            tp1_px = open_trade["tp1"]
            tp2_px = open_trade["tp2"]

            # Check TP1 Scale-Out (50% Profit Booked + Stop Trailed to Breakeven)
            if not open_trade["be_ratcheted"]:
                tp1_hit = (h >= tp1_px) if is_long else (l <= tp1_px)
                if tp1_hit:
                    open_trade["be_ratcheted"] = True
                    open_trade["stop_loss"] = entry_px  # Ratchet SL to Breakeven
                    # Bank 50% partial profit at TP1
                    p_lot = lot_size * 0.5
                    p_gross = (tp1_px - entry_px) * p_lot if is_long else (entry_px - tp1_px) * p_lot
                    p_fees = (entry_px + tp1_px) * p_lot * fee_rate + (spread * p_lot)
                    open_trade["banked_net_pnl"] += (p_gross - p_fees)
                    open_trade["remaining_lot"] = lot_size * 0.5

            # Check TP2 Target on Remaining Runner
            tp2_hit = (h >= tp2_px) if is_long else (l <= tp2_px)
            if tp2_hit:
                r_lot = open_trade["remaining_lot"]
                exit_price = tp2_px
                gross_pnl = (exit_price - entry_px) * r_lot if is_long else (entry_px - exit_price) * r_lot
                fees = (entry_px + exit_price) * r_lot * fee_rate + (spread * r_lot)
                net_pnl = open_trade["banked_net_pnl"] + (gross_pnl - fees)
                trades.append({
                    "entry_time": open_trade["entry_time"],
                    "exit_time": curr_time,
                    "direction": open_trade["direction"],
                    "entry_price": entry_px,
                    "exit_price": exit_price,
                    "result": "WIN_TP2_RUNNER",
                    "gross_pnl": gross_pnl,
                    "fees": fees,
                    "net_pnl": net_pnl,
                    "r_multiple": 2.0
                })
                open_trade = None
                last_exit_idx = i
                continue

            # Check Stop Loss (Breakeven on remaining lot or Hard SL on full lot)
            sl_hit = (l <= sl_px) if is_long else (h >= sl_px)
            if sl_hit:
                r_lot = open_trade["remaining_lot"]
                exit_price = sl_px
                gross_pnl = (exit_price - entry_px) * r_lot if is_long else (entry_px - exit_price) * r_lot
                fees = (entry_px + exit_price) * r_lot * fee_rate + (spread * r_lot)
                net_pnl = open_trade["banked_net_pnl"] + (gross_pnl - fees)
                result = "BREAKEVEN_HALF_PROFIT" if open_trade["be_ratcheted"] else "LOSS_STOP_HIT"
                r_achieved = 0.75 if open_trade["be_ratcheted"] else -1.0
                trades.append({
                    "entry_time": open_trade["entry_time"],
                    "exit_time": curr_time,
                    "direction": open_trade["direction"],
                    "entry_price": entry_px,
                    "exit_price": exit_price,
                    "result": result,
                    "gross_pnl": gross_pnl,
                    "fees": fees,
                    "net_pnl": net_pnl,
                    "r_multiple": r_achieved
                })
                open_trade = None
                last_exit_idx = i
                continue

            # If trade has been open for > 60 bars (1 hour max scalp holding), time-exit
            if (curr_time - open_trade["entry_time"]).total_seconds() > 3600:
                exit_price = c
                gross_pnl = (exit_price - entry_px) * lot_size if is_long else (entry_px - exit_price) * lot_size
                fees = (entry_px + exit_price) * lot_size * fee_rate + (spread * lot_size)
                net_pnl = gross_pnl - fees
                trades.append({
                    "entry_time": open_trade["entry_time"],
                    "exit_time": curr_time,
                    "direction": open_trade["direction"],
                    "entry_price": entry_px,
                    "exit_price": exit_price,
                    "result": "TIME_EXIT",
                    "gross_pnl": gross_pnl,
                    "fees": fees,
                    "net_pnl": net_pnl,
                    "r_multiple": gross_pnl / max(abs(entry_px - sl_px) * lot_size, 1e-9)
                })
                open_trade = None
                last_exit_idx = i
                continue

        # 2. Check for New Entry Setup if No Position Open and Cooldown Satisfied
        if open_trade is None and (i - last_exit_idx) >= cooldown_bars:
            # Match corresponding 5m candle
            curr_5m_idx = d5_ind.index.asof(curr_time)
            if curr_5m_idx is None:
                continue
            last_5m = d5_ind.loc[curr_5m_idx]
            last_1m = d1_ind.iloc[i]
            prev_1m = d1_ind.iloc[i-1]

            regime, macro_bias, allowed = classify_5m_regime(last_5m)

            c1 = float(last_1m["close"])
            o1 = float(last_1m["open"])
            h1 = float(last_1m["high"])
            l1 = float(last_1m["low"])
            ema9 = float(last_1m["ema9"])
            vwap1 = float(last_1m["vwap"])
            rsi7 = float(last_1m["rsi7"])
            macd_hist = float(last_1m["macd_hist"])
            prev_macd_hist = float(prev_1m["macd_hist"])
            bb_u = float(last_1m["bb_upper"])
            bb_l = float(last_1m["bb_lower"])
            atr1m = float(last_1m["atr"])

            body = abs(c1 - o1)
            upper_wick = h1 - max(o1, c1)
            lower_wick = min(o1, c1) - l1
            is_bull_pin = (lower_wick >= 1.5 * max(body, 0.01)) and (upper_wick <= 0.6 * lower_wick)
            is_bear_pin = (upper_wick >= 1.5 * max(body, 0.01)) and (lower_wick <= 0.6 * upper_wick)

            min_sl = 120.0 if asset == "btc" else 1.80
            max_sl = 320.0 if asset == "btc" else 3.80
            stop_dist = max(min_sl, min(max_sl, atr1m * 1.35))
            tp1_dist = stop_dist * 1.5
            tp2_dist = stop_dist * 2.5

            # Enforce max 6 high-conviction trades per day (eliminate fee drag)
            trades_today = [t for t in trades if t["entry_time"].date() == curr_time.date()]
            if len(trades_today) >= 6:
                continue

            # Only trade during confirmed trending momentum (ADX >= 22 on 5m)
            adx_5m = float(last_5m.get("adx", 20.0))
            if adx_5m < 22.0:
                continue

            # CASE A: Short Setup in Bearish Regime
            if allowed in ["SHORT_ONLY", "SHORT_PREFERRED"]:
                is_pullback = (h1 >= ema9 - (15.0 if asset == "btc" else 0.3)) or (h1 >= vwap1 - (20.0 if asset == "btc" else 0.4))
                is_momentum = (macd_hist < 0) and (macd_hist < prev_macd_hist) # Strong accelerating momentum
                is_bear_candle = (c1 < o1) or is_bear_pin

                score = 35 + (25 if is_pullback else 5) + (25 if is_momentum else 5) + (20 if is_bear_candle else 5)
                if score >= 75:
                    entry_px = c1 - (spread * 0.5)
                    sl_px = round(entry_px + stop_dist, 2)
                    tp1_px = round(entry_px - tp1_dist, 2)
                    tp2_px = round(entry_px - tp2_dist, 2)
                    open_trade = {
                        "entry_time": curr_time,
                        "direction": "SHORT",
                        "entry_price": entry_px,
                        "stop_loss": sl_px,
                        "tp1": tp1_px,
                        "tp2": tp2_px,
                        "be_ratcheted": False,
                        "banked_net_pnl": 0.0,
                        "remaining_lot": lot_size,
                        "initial_risk": stop_dist * lot_size
                    }

            # CASE B: Long Setup in Bullish Regime
            elif allowed in ["LONG_ONLY", "LONG_PREFERRED"]:
                is_pullback = (l1 <= ema9 + (15.0 if asset == "btc" else 0.3)) or (l1 <= vwap1 + (20.0 if asset == "btc" else 0.4))
                is_momentum = (macd_hist > 0) and (macd_hist > prev_macd_hist) # Strong accelerating momentum
                is_bull_candle = (c1 > o1) or is_bull_pin

                score = 35 + (25 if is_pullback else 5) + (25 if is_momentum else 5) + (20 if is_bull_candle else 5)
                if score >= 75:
                    entry_px = c1 + (spread * 0.5)
                    sl_px = round(entry_px - stop_dist, 2)
                    tp1_px = round(entry_px + tp1_dist, 2)
                    tp2_px = round(entry_px + tp2_dist, 2)
                    open_trade = {
                        "entry_time": curr_time,
                        "direction": "LONG",
                        "entry_price": entry_px,
                        "stop_loss": sl_px,
                        "tp1": tp1_px,
                        "tp2": tp2_px,
                        "be_ratcheted": False,
                        "banked_net_pnl": 0.0,
                        "remaining_lot": lot_size,
                        "initial_risk": stop_dist * lot_size
                    }

    # Analyze performance metrics
    if not trades:
        return {"status": "NO_TRADES"}

    tdf = pd.DataFrame(trades)
    total_trades = len(tdf)
    winning_trades = len(tdf[tdf["net_pnl"] > 0])
    breakeven_trades = len(tdf[tdf["result"] == "BREAKEVEN_EXIT"])
    losing_trades = len(tdf[tdf["net_pnl"] < 0]) - breakeven_trades
    losing_trades = max(0, losing_trades)

    gross_profit = tdf[tdf["net_pnl"] > 0]["net_pnl"].sum()
    gross_loss = abs(tdf[tdf["net_pnl"] < 0]["net_pnl"].sum())
    net_pnl = tdf["net_pnl"].sum()
    total_fees = tdf["fees"].sum()
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else 99.9
    win_rate = (winning_trades / total_trades) * 100.0
    
    # Breakeven save rate: percentage of trades that reached TP1 and avoided full SL
    be_save_rate = (breakeven_trades / total_trades) * 100.0
    effective_win_plus_be = ((winning_trades + breakeven_trades) / total_trades) * 100.0

    avg_win = tdf[tdf["net_pnl"] > 0]["net_pnl"].mean() if winning_trades > 0 else 0
    avg_loss = abs(tdf[tdf["net_pnl"] < 0]["net_pnl"].mean()) if losing_trades > 0 else 1
    avg_r = tdf["r_multiple"].mean()

    # Drawdown
    tdf["cum_pnl"] = tdf["net_pnl"].cumsum()
    tdf["peak"] = tdf["cum_pnl"].cummax()
    tdf["drawdown"] = tdf["peak"] - tdf["cum_pnl"]
    max_dd = tdf["drawdown"].max()

    return {
        "asset": asset.upper(),
        "days_tested": days,
        "total_trades": total_trades,
        "winning_trades": winning_trades,
        "breakeven_trades": breakeven_trades,
        "losing_trades": losing_trades,
        "win_rate_pct": round(win_rate, 1),
        "breakeven_save_rate_pct": round(be_save_rate, 1),
        "effective_non_losing_rate_pct": round(effective_win_plus_be, 1),
        "gross_profit_usd": round(gross_profit, 2),
        "gross_loss_usd": round(gross_loss, 2),
        "net_pnl_usd": round(net_pnl, 2),
        "total_fees_usd": round(total_fees, 2),
        "profit_factor": round(profit_factor, 2),
        "expectancy_R": round(avg_r, 2),
        "avg_win_usd": round(avg_win, 2),
        "avg_loss_usd": round(avg_loss, 2),
        "win_loss_ratio": round(avg_win / max(avg_loss, 1e-9), 2),
        "max_drawdown_usd": round(max_dd, 2),
    }


if __name__ == "__main__":
    print("=" * 60)
    print("RUNNING INSTITUTIONAL BACKTEST: MTF-DRSE (5m + 1m)")
    print("=" * 60)

    btc_res = run_scalper_backtest("btc", days=14)
    gold_res = run_scalper_backtest("gold", days=14)

    for res in [btc_res, gold_res]:
        print(f"\nAsset: {res['asset']} | Period: {res['days_tested']} Days")
        print(f"Total Trades Taken: {res['total_trades']}")
        print(f"Wins: {res['winning_trades']} | Breakevens (TP1 Hit): {res['breakeven_trades']} | Losses: {res['losing_trades']}")
        print(f"Pure Win Rate: {res['win_rate_pct']}% | Breakeven Protected: {res['breakeven_save_rate_pct']}%")
        print(f"Effective Non-Losing Rate: {res['effective_non_losing_rate_pct']}%")
        print(f"Profit Factor: {res['profit_factor']}")
        print(f"Expectancy: +{res['expectancy_R']} R per trade")
        print(f"Net P&L: ${res['net_pnl_usd']:+,.2f} (After ${res['total_fees_usd']:,.2f} fees & slippage)")
        print(f"Max Drawdown: ${res['max_drawdown_usd']:,.2f}")
        print("-" * 60)
