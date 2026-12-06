"""
Phase 4: Automated Intraday Pattern Scanner for NSE Equities.
Scans the entire intraday session (from 09:30 onwards) for confirmed:
1. 15-Minute Opening Range Breakouts (ORBs)
2. VWAP Pullback Reclaims / Rejections
Outputs actionable setups to trader/scanner_candidates.json.
"""

import os
import json
import datetime as dt
import pandas as pd
import numpy as np
import yfinance as yf

STATE_DIR = "trader"
CANDIDATES_FILE = os.path.join(STATE_DIR, "scanner_candidates.json")

from nse_market_intelligence import (
    fetch_nse_market_intelligence,
    get_in_play_universe,
    FULL_FO_UNIVERSE
)

# High-liquidity NSE F&O universe (institutional tier)
CORE_UNIVERSE = [
    "LT", "BHARTIARTL", "JSWSTEEL", "BAJFINANCE", "INFY",
    "RELIANCE", "ICICIBANK", "M&M", "MARUTI", "TITAN",
    "AXISBANK", "SUNPHARMA"
]

SCAN_UNIVERSE = [
    "RELIANCE", "HDFCBANK", "ICICIBANK", "SBIN", "BHARTIARTL",
    "INFY", "TCS", "LT", "TITAN", "M&M", "MARUTI",
    "TATASTEEL", "HINDALCO", "JSWSTEEL", "COALINDIA",
    "SUNPHARMA", "DRREDDY", "CIPLA", "TRENT", "BEL",
    "HAL", "BAJFINANCE", "AXISBANK", "KOTAKBANK"
]

# Extended liquid universe of active NSE F&O equities (180+ stocks)
POPULAR_NSE_STOCKS = list(dict.fromkeys(
    ["TRENT", "DIXON", "BHARTIARTL", "TATASTEEL", "BEL", "VEDL", "MARUTI", "TITAN",
     "LT", "INFY", "RELIANCE", "TCS", "BAJFINANCE", "ICICIBANK", "HDFCBANK", "SBIN",
     "JSWSTEEL", "M&M", "SUNPHARMA", "AXISBANK", "COALINDIA", "HAL", "DRREDDY", "CIPLA",
     "HINDALCO", "KOTAKBANK", "ADANIENT", "ADANIPORTS", "ZOMATO", "TATAPOWER", "WIPRO",
     "BSE", "IRFC", "PAYTM"] + FULL_FO_UNIVERSE
))


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def scan_intraday_setups(universe: list = None) -> list:
    """
    Scans the session for setups that triggered after 09:30 AM and are
    either currently active or were valid setups in the latest session.
    Accepts an optional custom list of NSE equity symbols.
    """
    ensure_state_dir()
    candidates = []
    if not universe:
        universe = SCAN_UNIVERSE
    clean_syms = [s.strip().upper().replace(".NS", "") for s in universe if s.strip()]
    tickers = [f"{s}.NS" for s in clean_syms]
    if not tickers:
        return []

    # Download recent 5m intraday data
    try:
        raw_data = yf.download(tickers, period="5d", interval="5m", group_by="ticker", progress=False)
    except Exception:
        return []

    for sym in clean_syms:
        tk_key = f"{sym}.NS"
        try:
            if len(clean_syms) == 1:
                if isinstance(raw_data.columns, pd.MultiIndex):
                    if tk_key in raw_data.columns.get_level_values(0):
                        df = raw_data[tk_key].dropna().copy()
                    elif sym in raw_data.columns.get_level_values(0):
                        df = raw_data[sym].dropna().copy()
                    else:
                        df = raw_data.dropna().copy()
                else:
                    df = raw_data.dropna().copy()
            else:
                if tk_key in raw_data:
                    df = raw_data[tk_key].dropna().copy()
                elif sym in raw_data:
                    df = raw_data[sym].dropna().copy()
                else:
                    continue
            if len(df) < 25:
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

            last_date = df["date"].iloc[-1]
            day_df = df[df["date"] == last_date].copy()
            if len(day_df) < 6:
                continue

            # Compute VWAP, EMA20, ATR14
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

            # 9:15–9:30 Opening Range
            orb_bars = day_df[day_df["time_str"].isin(["09:15", "09:20", "09:25"])]
            if len(orb_bars) < 3:
                continue

            orb_high = float(orb_bars["high"].max())
            orb_low = float(orb_bars["low"].min())
            orb_mid = round((orb_high + orb_low) / 2.0, 2)
            current_close = float(day_df["close"].iloc[-1])

            # Scan all completed bars after 09:30 AM
            post_orb_df = day_df[day_df["time_str"] >= "09:30"]

            found_setup = None

            for i in range(1, len(post_orb_df)):
                bar = post_orb_df.iloc[i]
                prev_bar = post_orb_df.iloc[i - 1]

                b_close = float(bar["close"])
                b_vwap = float(bar["vwap"])
                b_ema = float(bar["ema20"])
                b_atr = float(bar["atr"]) if not pd.isna(bar["atr"]) else (b_close * 0.005)
                b_rvol = float(bar["rvol"]) if not pd.isna(bar["rvol"]) else 1.0
                bar_time = bar["time_str"]

                candle_range = max(float(bar["high"]) - float(bar["low"]), 0.01)
                bullish_close = ((b_close - float(bar["low"])) / candle_range) >= 0.60
                bearish_close = ((float(bar["high"]) - b_close) / candle_range) >= 0.60

                # ---------------------------------------------------------
                # 1. 15-Minute ORB Breakout Check (with VWAP & Candle Quality Confirmation)
                # ---------------------------------------------------------
                if (b_close > orb_high and float(prev_bar["close"]) <= orb_high and 
                    b_rvol >= 1.25 and b_close > b_vwap and b_close > b_ema and bullish_close):
                    stop_px = orb_mid
                    risk = b_close - stop_px
                    if (risk / b_close) >= 0.0020:
                        found_setup = {
                            "symbol": sym,
                            "setup": "15m ORB Long",
                            "side": "LONG",
                            "entry_px": round(b_close, 2),
                            "stop_px": round(stop_px, 2),
                            "target_px": round(b_close + (risk * 2.0), 2),
                            "rr_multiple": 2.0,
                            "stop_type": "ORB Midpoint",
                            "rvol": round(b_rvol, 2),
                            "atr": round(b_atr, 2),
                            "bar_time": bar_time,
                            "current_px": round(current_close, 2),
                            "confidence": "HIGH" if b_rvol >= 1.5 else "MEDIUM"
                        }
                        break

                elif (b_close < orb_low and float(prev_bar["close"]) >= orb_low and 
                      b_rvol >= 1.25 and b_close < b_vwap and b_close < b_ema and bearish_close):
                    stop_px = orb_mid
                    risk = stop_px - b_close
                    if (risk / b_close) >= 0.0020:
                        found_setup = {
                            "symbol": sym,
                            "setup": "15m ORB Short",
                            "side": "SHORT",
                            "entry_px": round(b_close, 2),
                            "stop_px": round(stop_px, 2),
                            "target_px": round(b_close - (risk * 2.0), 2),
                            "rr_multiple": 2.0,
                            "stop_type": "ORB Midpoint",
                            "rvol": round(b_rvol, 2),
                            "atr": round(b_atr, 2),
                            "bar_time": bar_time,
                            "current_px": round(current_close, 2),
                            "confidence": "HIGH" if b_rvol >= 1.5 else "MEDIUM"
                        }
                        break

                # ---------------------------------------------------------
                # 2. VWAP Pullback Reclaim / Rejection Check
                # ---------------------------------------------------------
                if not found_setup:
                    recent_lows = day_df["low"].loc[:bar.name].iloc[-6:-1]
                    swing_low_5 = (
                        float(recent_lows.min())
                        if not recent_lows.empty and not pd.isna(recent_lows.min())
                        else float(day_df["low"].loc[:bar.name].min())
                    )
                    recent_highs = day_df["high"].loc[:bar.name].iloc[-6:-1]
                    swing_high_5 = (
                        float(recent_highs.max())
                        if not recent_highs.empty and not pd.isna(recent_highs.max())
                        else float(day_df["high"].loc[:bar.name].max())
                    )

                    # VWAP Pullback Long
                    if (b_close > b_vwap and b_close > b_ema and
                        float(bar["low"]) <= (b_vwap + 0.20 * b_atr) and
                        b_close > float(prev_bar["high"])):
                        stop_px = round(swing_low_5 - (0.25 * b_atr), 2)
                        risk = b_close - stop_px
                        if (risk / b_close) >= 0.0020:
                            found_setup = {
                                "symbol": sym,
                                "setup": "VWAP Pullback Long",
                                "side": "LONG",
                                "entry_px": round(b_close, 2),
                                "stop_px": stop_px,
                                "target_px": round(b_close + (risk * 2.0), 2),
                                "rr_multiple": 2.0,
                                "stop_type": "Swing Low Pivot",
                                "rvol": round(b_rvol, 2),
                                "atr": round(b_atr, 2),
                                "bar_time": bar_time,
                                "current_px": round(current_close, 2),
                                "confidence": "MEDIUM"
                            }
                    # VWAP Pullback Short
                    elif (b_close < b_vwap and b_close < b_ema and
                          float(bar["high"]) >= (b_vwap - 0.20 * b_atr) and
                          b_close < float(prev_bar["low"])):
                        stop_px = round(swing_high_5 + (0.25 * b_atr), 2)
                        risk = stop_px - b_close
                        if (risk / b_close) >= 0.0020:
                            found_setup = {
                                "symbol": sym,
                                "setup": "VWAP Pullback Short",
                                "side": "SHORT",
                                "entry_px": round(b_close, 2),
                                "stop_px": stop_px,
                                "target_px": round(b_close - (risk * 2.0), 2),
                                "rr_multiple": 2.0,
                                "stop_type": "Swing High Pivot",
                                "rvol": round(b_rvol, 2),
                                "atr": round(b_atr, 2),
                                "bar_time": bar_time,
                                "current_px": round(current_close, 2),
                                "confidence": "MEDIUM"
                            }

            if found_setup:
                candidates.append(found_setup)

        except Exception:
            continue

    with open(CANDIDATES_FILE, "w") as f:
        json.dump(candidates, f, indent=2)

    return candidates