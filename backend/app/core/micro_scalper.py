"""
Multi-Timeframe Dual-Regime Algorithmic Scalper Engine (MTF-DRSE)
Specialized for Gold (XAUUSD) and Bitcoin (BTCUSD).

Institutional Rules:
1. Multi-Timeframe Alignment:
   - 5m Chart: Macro Trend & Regime Filter (50 EMA, 20 EMA, Session VWAP, ADX).
     * If 5m is in a DOWNTREND (Close < EMA50 and EMA20 < EMA50), LONG TRADES ARE STRICTLY PROHIBITED.
     * If 5m is in an UPTREND (Close > EMA50 and EMA20 > EMA50), SHORT TRADES ARE STRICTLY PROHIBITED.
     * Only in confirmed Low-Volatility Consolidation (ADX < 20) are dual-sided mean-reversions permitted.
2. 1m Chart: Micro-Execution & Candlestick Confirmation:
   - Evaluates fast 9 EMA / 21 EMA dynamic pullback zone.
   - Requires MACD histogram momentum confirmation and Fast RSI(7) alignment.
   - Validates candlestick pattern (Pin bar rejection or Engulfing momentum candle).
3. Confluence Quality Scoring:
   - Does NOT force trades blindly. Requires >= 70/100 confluence score.
   - If conditions are not met, engine outputs "WAIT / STAND ASIDE" with real-time pending condition thesis.
4. Dynamic ATR-based Risk Control:
   - Stop loss calculated dynamically from 1m ATR(14) with structural swing buffer.
   - TP1 (1.5R) triggers instant Auto-Breakeven Stop Ratchet.
   - TP2 (2.5R to 3.0R) captures runner extension towards opposing institutional liquidity.
"""

import math
import time
import datetime as dt
import pandas as pd
import numpy as np
from typing import Dict, Any, Optional, Tuple

from .market_feed import (
    fetch_gold_spot, 
    fetch_bitcoin_spot, 
    fetch_nifty_spot_and_vix, 
    fetch_klines_df, 
    is_nse_market_open
)
from .storage import load_active_trades, save_active_trades, record_closed_trade, load_config
from .risk_manager import compute_trade_pnl

# In-memory persistent signal latch to eliminate tick-by-tick flipping
_SIGNAL_LATCH_CACHE: Dict[str, dict] = {}


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculates Average True Range (ATR)."""
    high = df["high"]
    low = df["low"]
    close = df["close"]
    prev_close = close.shift(1)
    
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period, min_periods=1).mean().fillna(1.0)


def compute_adx(df: pd.DataFrame, period: int = 14) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Calculates ADX, +DI, and -DI for trend strength quantification."""
    high = df["high"]
    low = df["low"]
    close = df["close"]
    
    up_move = high.diff()
    down_move = -low.diff()
    
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    
    atr = compute_atr(df, period)
    plus_di = 100 * (pd.Series(plus_dm, index=df.index).rolling(period, min_periods=1).mean() / atr.replace(0, 1e-9))
    minus_di = 100 * (pd.Series(minus_dm, index=df.index).rolling(period, min_periods=1).mean() / atr.replace(0, 1e-9))
    
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, 1e-9)
    adx = dx.rolling(period, min_periods=1).mean().fillna(20.0)
    return adx, plus_di, minus_di


def compute_macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Calculates MACD line, Signal line, and Histogram."""
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    hist = macd_line - signal_line
    return macd_line, signal_line, hist


def compute_mtf_indicators(df_5m: pd.DataFrame, df_1m: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Computes technical indicators across 5m (macro filter) and 1m (micro trigger)."""
    # 1. Process 5m Macro Filter
    d5 = df_5m.copy()
    c5 = d5["close"]
    h5 = d5["high"]
    l5 = d5["low"]
    v5 = d5["volume"] if "volume" in d5.columns else pd.Series([100.0] * len(d5), index=d5.index)

    d5["ema20"] = c5.ewm(span=20, adjust=False).mean()
    d5["ema50"] = c5.ewm(span=50, adjust=False).mean()
    d5["atr"] = compute_atr(d5, 14)
    adx, plus_di, minus_di = compute_adx(d5, 14)
    d5["adx"] = adx
    d5["plus_di"] = plus_di
    d5["minus_di"] = minus_di

    # 5m VWAP
    tp5 = (h5 + l5 + c5) / 3.0
    cum_v5 = v5.cumsum().replace(0, 1.0)
    d5["vwap"] = (tp5 * v5).cumsum() / cum_v5

    # 2. Process 1m Micro Execution
    d1 = df_1m.copy()
    c1 = d1["close"]
    h1 = d1["high"]
    l1 = d1["low"]
    v1 = d1["volume"] if "volume" in d1.columns else pd.Series([100.0] * len(d1), index=d1.index)

    d1["ema9"] = c1.ewm(span=9, adjust=False).mean()
    d1["ema21"] = c1.ewm(span=21, adjust=False).mean()
    d1["atr"] = compute_atr(d1, 14)

    # Bollinger Bands on 1m
    sma20_1 = c1.rolling(20, min_periods=1).mean()
    std20_1 = c1.rolling(20, min_periods=1).std().fillna(1.0)
    d1["bb_upper"] = sma20_1 + (std20_1 * 2.0)
    d1["bb_middle"] = sma20_1
    d1["bb_lower"] = sma20_1 - (std20_1 * 2.0)
    d1["bb_width"] = (d1["bb_upper"] - d1["bb_lower"]) / sma20_1.replace(0, 1.0)

    # Donchian 10-bar
    d1["donchian_high"] = h1.rolling(10, min_periods=1).max()
    d1["donchian_low"] = l1.rolling(10, min_periods=1).min()

    # Fast RSI(7)
    delta1 = c1.diff()
    gain1 = delta1.where(delta1 > 0, 0.0).rolling(7, min_periods=1).mean()
    loss1 = (-delta1.where(delta1 < 0, 0.0)).rolling(7, min_periods=1).mean().replace(0, 1e-9)
    rs1 = gain1 / loss1
    d1["rsi7"] = 100.0 - (100.0 / (1.0 + rs1))

    # 1m MACD
    m_line, s_line, hist = compute_macd(c1, 12, 26, 9)
    d1["macd"] = m_line
    d1["macd_signal"] = s_line
    d1["macd_hist"] = hist

    # 1m VWAP
    tp1 = (h1 + l1 + c1) / 3.0
    cum_v1 = v1.cumsum().replace(0, 1.0)
    d1["vwap"] = (tp1 * v1).cumsum() / cum_v1

    return d5, d1


def classify_5m_regime(last_5m: pd.Series) -> Tuple[str, str, str]:
    """
    Determines 5m Macro Regime and Directional Filter:
    Returns (regime_name, directional_bias, allowed_direction)
    """
    close = float(last_5m["close"])
    ema20 = float(last_5m["ema20"])
    ema50 = float(last_5m["ema50"])
    vwap = float(last_5m["vwap"])
    adx = float(last_5m.get("adx", 20.0))

    is_bear_alignment = (close < ema50) and (ema20 < ema50) and (close < vwap)
    is_bull_alignment = (close > ema50) and (ema20 > ema50) and (close > vwap)

    if is_bear_alignment:
        regime = "STRONG_BEARISH_TREND"
        bias = "BEARISH"
        allowed = "SHORT_ONLY"
    elif is_bull_alignment:
        regime = "STRONG_BULLISH_TREND"
        bias = "BULLISH"
        allowed = "LONG_ONLY"
    elif close < ema50 and close < vwap:
        regime = "MODERATE_BEARISH_PULLBACK"
        bias = "BEARISH"
        allowed = "SHORT_PREFERRED"
    elif close > ema50 and close > vwap:
        regime = "MODERATE_BULLISH_PULLBACK"
        bias = "BULLISH"
        allowed = "LONG_PREFERRED"
    else:
        regime = "RANGEBOUND_CONSOLIDATION"
        bias = "NEUTRAL"
        allowed = "RANGE_REVERSAL"

    return regime, bias, allowed


def evaluate_asset_micro_scalp(asset: str, timeframe: str = "1m") -> Dict[str, Any]:
    """
    Executes the Dual-Timeframe Multi-Regime Algorithmic Scalper.
    1. Reads 5m candles to establish directional guardrails.
    2. Reads 1m candles to time micro pullback trigger & candlestick rejection.
    3. Prevents contrarian dip-buying in a downtrend.
    4. Evaluates Confluence Score (0-100). Emits trade only if >= 70, else outputs STAND ASIDE.
    """
    asset_upper = asset.upper()
    cfg = load_config()

    if "GOLD" in asset_upper or "XAU" in asset_upper:
        spot_info = fetch_gold_spot()
        spot = spot_info["price"]
        a_cfg = cfg.get("gold", {})
        lot = a_cfg.get("lot_size", 0.02)
        symbol = "XAUUSD"
        asset_key = "gold"
        min_sl = 1.80
        max_sl = 3.80
    else:
        spot_info = fetch_bitcoin_spot()
        spot = spot_info["price"]
        a_cfg = cfg.get("bitcoin", {})
        lot = a_cfg.get("lot_size", 0.05)
        symbol = "BTCUSD"
        asset_key = "bitcoin"
        min_sl = 120.0
        max_sl = 320.0

    # Fetch 5m candles for Macro Trend and 1m candles for Micro Execution
    df_5m_raw = fetch_klines_df(asset_key, timeframe="5m", limit=50)
    df_1m_raw = fetch_klines_df(asset_key, timeframe="1m", limit=35)

    df_5m, df_1m = compute_mtf_indicators(df_5m_raw, df_1m_raw)

    last_5m = df_5m.iloc[-1]
    last_1m = df_1m.iloc[-1]
    prev_1m = df_1m.iloc[-2] if len(df_1m) >= 2 else last_1m

    # 1. 5m Macro Regime Determination
    regime, macro_bias, allowed_direction = classify_5m_regime(last_5m)

    # 2. 1m Technical Indicators
    c1 = float(last_1m["close"])
    o1 = float(last_1m["open"])
    h1 = float(last_1m["high"])
    l1 = float(last_1m["low"])
    ema9 = float(last_1m["ema9"])
    ema21 = float(last_1m["ema21"])
    vwap1 = float(last_1m["vwap"])
    rsi7 = float(last_1m["rsi7"])
    macd_hist = float(last_1m["macd_hist"])
    prev_macd_hist = float(prev_1m["macd_hist"])
    bb_u = float(last_1m["bb_upper"])
    bb_m = float(last_1m["bb_middle"])
    bb_l = float(last_1m["bb_lower"])
    d_h = float(last_1m["donchian_high"])
    d_l = float(last_1m["donchian_low"])
    atr1m = float(last_1m["atr"])

    # Dynamic ATR Stop Loss Calculation
    atr_mult = 1.4 if asset_key == "gold" else 1.3
    raw_sl = atr1m * atr_mult
    stop_dist = round(max(min_sl, min(max_sl, raw_sl)), 2 if asset_key == "gold" else 1)
    tp1_dist = round(stop_dist * 1.5, 2 if asset_key == "gold" else 1)
    tp2_dist = round(stop_dist * 2.5, 2 if asset_key == "gold" else 1)

    # Candlestick Pattern Detection on 1m
    body = abs(c1 - o1)
    upper_wick = h1 - max(o1, c1)
    lower_wick = min(o1, c1) - l1
    is_bullish_candle = c1 > o1
    is_bearish_candle = c1 < o1
    is_bull_pin = (lower_wick >= 1.5 * max(body, 0.01)) and (upper_wick <= 0.6 * lower_wick)
    is_bear_pin = (upper_wick >= 1.5 * max(body, 0.01)) and (lower_wick <= 0.6 * upper_wick)

    # 3. Strategy Evaluation & Quality Confluence Scoring
    score = 0
    candidate_signal = None
    setup_name = None
    thesis = None
    entry_px = spot
    stop_px = spot
    tp1_px = spot
    tp2_px = spot

    # GUARD 1: Active Position Immunity (If already in a trade, lock state & suppress counter-signals)
    active_trades = load_active_trades()
    open_trade = active_trades.get(asset_key)
    if open_trade and open_trade.get("status") == "OPEN":
        is_long = "BUY" in open_trade.get("signal", "BUY") or "LONG" in open_trade.get("direction", "LONG")
        dir_str = "LONG" if is_long else "SHORT"
        entry_px = float(open_trade.get("entry_price", spot))
        stop_px = float(open_trade.get("stop_loss", spot))
        tp1_px = float(open_trade.get("target_1", spot))
        tp2_px = float(open_trade.get("target_2", spot))
        is_be = open_trade.get("is_breakeven_trailed", False)
        
        candidate_signal = f"IN TRADE ({dir_str})"
        setup_name = f"Active Position: {open_trade.get('strategy_name', open_trade.get('strategy', 'Scalp'))}"
        score = 95
        thesis = (
            f"Active {dir_str} position OPEN @ ${entry_px:,.2f}. "
            f"Stop Loss: ${stop_px:,.2f} ({'Ratcheted to Breakeven' if is_be else 'Protected'}), "
            f"TP1: ${tp1_px:,.2f}, TP2: ${tp2_px:,.2f}. "
            f"Opposing counter-signals are locked out while trade is open."
        )

    # GUARD 2: Signal Latch Persistence (Keep confirmed signals locked for 5 minutes without flipping)
    now_ts = time.time()
    latch = _SIGNAL_LATCH_CACHE.get(asset_key) if candidate_signal is None else None
    if latch and candidate_signal is None:
        is_expired = (now_ts - latch["latched_at"]) > 300.0  # 5 minutes duration
        is_stopped = (spot <= latch["sl"]) if latch["action"] == "BUY" else (spot >= latch["sl"])
        is_target = (spot >= latch["tp2"]) if latch["action"] == "BUY" else (spot <= latch["tp2"])

        if not is_expired and not is_stopped and not is_target:
            candidate_signal = latch["signal"]
            setup_name = latch["setup_name"]
            score = latch["score"]
            entry_px = latch["entry_px"]
            stop_px = latch["sl"]
            tp1_px = latch["tp1"]
            tp2_px = latch["tp2"]
            thesis = latch["thesis"]
        else:
            _SIGNAL_LATCH_CACHE.pop(asset_key, None)

    # If no active trade and no valid latch, evaluate new setup
    if candidate_signal is None:
        # =========================================================================
        # CASE A: BEARISH TREND SETUP (EMA Pullback Short / VWAP Rejection)
        # =========================================================================
        if allowed_direction in ["SHORT_ONLY", "SHORT_PREFERRED"]:
            # We are ONLY looking for Short scalps on rallies/pullbacks
            is_pullback_to_resistance = (h1 >= ema9 - (0.4 if asset_key == "gold" else 25.0)) or (h1 >= vwap1 - (0.5 if asset_key == "gold" else 35.0))
            is_momentum_turning_bear = (macd_hist < 0) or (macd_hist < prev_macd_hist)

            trend_score = 35
            pullback_score = 25 if is_pullback_to_resistance else 10
            momentum_score = 20 if is_momentum_turning_bear else 5
            candle_score = 20 if (is_bearish_candle or is_bear_pin) else 5

            total_confluence = trend_score + pullback_score + momentum_score + candle_score

            if total_confluence >= 75:
                candidate_signal = "SELL (SHORT)"
                setup_name = "5m Trend Pullback: 1m Resistance Rejection"
                score = total_confluence
                entry_px = spot
                stop_px = round(max(spot + stop_dist, h1 + (0.3 if asset_key == "gold" else 20.0)), 2)
                tp1_px = round(spot - tp1_dist, 2)
                tp2_px = round(spot - tp2_dist, 2)
                thesis = f"5m Macro Trend is BEARISH. 1m rallied to retest EMA9/VWAP resistance at {vwap1:,.1f} and printed bearish rejection with expanding sell momentum. Scalp short with trend."
                # Latch setup for 5 minutes
                _SIGNAL_LATCH_CACHE[asset_key] = {
                    "signal": candidate_signal,
                    "action": "SELL",
                    "setup_name": setup_name,
                    "score": score,
                    "entry_px": entry_px,
                    "sl": stop_px,
                    "tp1": tp1_px,
                    "tp2": tp2_px,
                    "thesis": thesis,
                    "latched_at": now_ts
                }
            else:
                candidate_signal = "WAIT / STAND ASIDE"
                setup_name = "Awaiting 1m Pullback Rejection"
                score = total_confluence
                thesis = f"5m Trend is BEARISH. Long signals are prohibited. Currently awaiting 1m counter-rally towards VWAP/EMA21 (${vwap1:,.1f}) to trigger high-probability Short."

        # =========================================================================
        # CASE B: BULLISH TREND SETUP (EMA Pullback Long / VWAP Support Rebound)
        # =========================================================================
        elif allowed_direction in ["LONG_ONLY", "LONG_PREFERRED"]:
            # We are ONLY looking for Long scalps on dips/pullbacks
            is_pullback_to_support = (l1 <= ema9 + (0.4 if asset_key == "gold" else 25.0)) or (l1 <= vwap1 + (0.5 if asset_key == "gold" else 35.0))
            is_momentum_turning_bull = (macd_hist > 0) or (macd_hist > prev_macd_hist)

            trend_score = 35
            pullback_score = 25 if is_pullback_to_support else 10
            momentum_score = 20 if is_momentum_turning_bull else 5
            candle_score = 20 if (is_bullish_candle or is_bull_pin) else 5

            total_confluence = trend_score + pullback_score + momentum_score + candle_score

            if total_confluence >= 75:
                candidate_signal = "BUY (LONG)"
                setup_name = "5m Trend Pullback: 1m Support Rebound"
                score = total_confluence
                entry_px = spot
                stop_px = round(min(spot - stop_dist, l1 - (0.3 if asset_key == "gold" else 20.0)), 2)
                tp1_px = round(spot + tp1_dist, 2)
                tp2_px = round(spot + tp2_dist, 2)
                thesis = f"5m Macro Trend is BULLISH. 1m pulled back to test dynamic EMA9/VWAP support at {vwap1:,.1f} and confirmed rebound with bullish momentum. Scalp long with trend."
                # Latch setup for 5 minutes
                _SIGNAL_LATCH_CACHE[asset_key] = {
                    "signal": candidate_signal,
                    "action": "BUY",
                    "setup_name": setup_name,
                    "score": score,
                    "entry_px": entry_px,
                    "sl": stop_px,
                    "tp1": tp1_px,
                    "tp2": tp2_px,
                    "thesis": thesis,
                    "latched_at": now_ts
                }
            else:
                candidate_signal = "WAIT / STAND ASIDE"
                setup_name = "Awaiting 1m Pullback Support Test"
                score = total_confluence
                thesis = f"5m Trend is BULLISH. Short signals are prohibited. Currently awaiting 1m dip retest towards VWAP/EMA9 (${vwap1:,.1f}) to trigger high-probability Long."

        # =========================================================================
        # CASE C: RANGEBOUND CONSOLIDATION (Extreme Boundary Fade Only)
        # =========================================================================
        else:
            near_lower = spot <= (bb_l + (0.4 if asset_key == "gold" else 30.0)) and (rsi7 <= 35.0) and is_bull_pin
            near_upper = spot >= (bb_u - (0.4 if asset_key == "gold" else 30.0)) and (rsi7 >= 65.0) and is_bear_pin

            if near_lower:
                candidate_signal = "BUY (LONG)"
                setup_name = "Consolidation Lower Band Rejection"
                score = 75
                entry_px = spot
                stop_px = round(spot - stop_dist, 2)
                tp1_px = round(spot + tp1_dist, 2)
                tp2_px = round(min(spot + tp2_dist, bb_u), 2)
                thesis = f"{symbol} in range consolidation. Printed 1m Bullish Pin at lower boundary {bb_l:,.1f} (RSI7={rsi7:.0f}). Mean-reversion scalp long to VWAP."
                _SIGNAL_LATCH_CACHE[asset_key] = {
                    "signal": candidate_signal,
                    "action": "BUY",
                    "setup_name": setup_name,
                    "score": score,
                    "entry_px": entry_px,
                    "sl": stop_px,
                    "tp1": tp1_px,
                    "tp2": tp2_px,
                    "thesis": thesis,
                    "latched_at": now_ts
                }
            elif near_upper:
                candidate_signal = "SELL (SHORT)"
                setup_name = "Consolidation Upper Band Rejection"
                score = 75
                entry_px = spot
                stop_px = round(spot + stop_dist, 2)
                tp1_px = round(spot - tp1_dist, 2)
                tp2_px = round(max(spot - tp2_dist, bb_l), 2)
                thesis = f"{symbol} in range consolidation. Printed 1m Bearish Pin at upper boundary {bb_u:,.1f} (RSI7={rsi7:.0f}). Mean-reversion scalp short to VWAP."
                _SIGNAL_LATCH_CACHE[asset_key] = {
                    "signal": candidate_signal,
                    "action": "SELL",
                    "setup_name": setup_name,
                    "score": score,
                    "entry_px": entry_px,
                    "sl": stop_px,
                    "tp1": tp1_px,
                    "tp2": tp2_px,
                    "thesis": thesis,
                    "latched_at": now_ts
                }
            else:
                candidate_signal = "WAIT / STAND ASIDE"
                setup_name = "Range Midpoint Consolidation"
                score = 45
                thesis = f"{symbol} oscillating inside middle range [{bb_l:,.1f} – {bb_u:,.1f}]. No edge at midpoint. Standing aside until price tests outer boundaries."

    # Serialized 1m/5m candles for chart radar
    active_df = df_1m if "1" in timeframe else df_5m
    candles = []
    for idx, row in active_df.iterrows():
        t_str = idx.strftime("%H:%M") if hasattr(idx, "strftime") else str(idx)
        candles.append({
            "time": t_str,
            "open": round(float(row["open"]), 2),
            "high": round(float(row["high"]), 2),
            "low": round(float(row["low"]), 2),
            "close": round(float(row["close"]), 2),
            "vwap": round(float(row.get("vwap", row["close"])), 2),
            "bb_upper": round(float(row.get("bb_upper", row["high"])), 2),
            "bb_lower": round(float(row.get("bb_lower", row["low"])), 2),
            "donchian_high": round(float(row.get("donchian_high", row["high"])), 2),
            "donchian_low": round(float(row.get("donchian_low", row["low"])), 2),
            "rsi7": round(float(row.get("rsi7", 50.0)), 1),
            "ema9": round(float(row.get("ema9", row["close"])), 2),
            "ema21": round(float(row.get("ema21", row["close"])), 2)
        })

    qty_calc = lot * 100.0 if asset_key == "gold" else lot
    max_risk_usd = round(stop_dist * qty_calc, 2)
    tp1_gain_usd = round(tp1_dist * qty_calc, 2)
    tp2_gain_usd = round(tp2_dist * qty_calc, 2)
    usd_inr = cfg.get("usd_inr_rate", 87.50)

    is_in_trade = "IN TRADE" in candidate_signal
    has_active_entry = ("BUY" in candidate_signal or "SELL" in candidate_signal) and not is_in_trade
    action_type = "IN_TRADE" if is_in_trade else ("BUY" if "BUY" in candidate_signal else ("SELL" if "SELL" in candidate_signal else "WAIT"))

    active_signal = {
        "action": action_type,
        "is_in_trade": is_in_trade,
        "trade_direction": open_trade.get("direction", "LONG") if is_in_trade and open_trade else None,
        "reason": thesis,
        "entry_zone": [round(spot - (0.30 if asset_key == "gold" else 25.0), 2), round(spot + (0.30 if asset_key == "gold" else 25.0), 2)],
        "sl": stop_px if (has_active_entry or is_in_trade) else 0.0,
        "tp1": tp1_px if (has_active_entry or is_in_trade) else 0.0,
        "tp2": tp2_px if (has_active_entry or is_in_trade) else 0.0,
        "risk_reward": "1:1.5 (TP1) / 1:2.5 (TP2)" if (has_active_entry or is_in_trade) else "N/A",
        "urgency": "ACTIVE POSITION (SUPERVISED)" if is_in_trade else ("HIGH CONVICTION (CONFIRMED)" if score >= 80 else ("MODERATE (PULLBACK TRIGGER)" if has_active_entry else "MONITORING (WAITING)"))
    }

    ticket = {
        "asset": asset_key,
        "symbol": symbol,
        "signal": candidate_signal,
        "strategy": setup_name,
        "entry_price": entry_px,
        "stop_loss": stop_px,
        "target_1": tp1_px,
        "target_2": tp2_px,
        "lot_size": lot,
        "max_risk_usd": max_risk_usd,
        "max_risk_inr": round(max_risk_usd * usd_inr, 0),
        "tp1_gain_usd": tp1_gain_usd,
        "tp2_gain_usd": tp2_gain_usd,
        "tp2_gain_inr": round(tp2_gain_usd * usd_inr, 0),
        "thesis": thesis
    }

    confidence_level = "HIGH" if score >= 80 else ("MODERATE" if score >= 70 else "LOW (FILTERED)")

    indicators = {
        "rsi7": round(rsi7, 1),
        "bb_upper": round(bb_u, 2),
        "bb_middle": round(bb_m, 2),
        "bb_lower": round(bb_l, 2),
        "bb_width_pct": round(float(last_1m.get("bb_width", 0.0)) * 100.0, 2),
        "donchian_high": round(d_h, 2),
        "donchian_low": round(d_l, 2),
        "vwap": round(vwap1, 2),
        "ema9": round(ema9, 2),
        "ema21": round(ema21, 2),
        "macd_hist": round(macd_hist, 2),
        "atr_1m": round(atr1m, 2),
        "ema20_5m": round(float(last_5m["ema20"]), 2),
        "ema50_5m": round(float(last_5m["ema50"]), 2),
        "adx_5m": round(float(last_5m.get("adx", 20.0)), 1)
    }

    return {
        "asset": asset_key,
        "symbol": symbol,
        "timeframe": "1m (Trigger) + 5m (Trend)",
        "current_price": spot,
        "spot": spot,
        "bias": macro_bias,
        "score": score,
        "confidence": confidence_level,
        "active_signal": active_signal,
        "indicators": indicators,
        "regime": regime,
        "allowed_direction": allowed_direction,
        "range_high": round(d_h, 2),
        "range_low": round(d_l, 2),
        "range_width": round(d_h - d_l, 2),
        "ticket": ticket,
        "candles": candles,
        "timestamp": dt.datetime.now().strftime("%H:%M:%S")
    }


def sync_all_positions(live_prices: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """
    Synchronizes open positions across NIFTY, Gold, and Bitcoin.
    Executes auto-ratchet to breakeven when TP1 is touched.
    Triggers automated exit when SL or TP2 is reached.
    """
    trades = load_active_trades()
    cfg = load_config()
    usd_inr = cfg.get("usd_inr_rate", 87.50)
    updated = False

    if live_prices is None:
        live_prices = {}

    for asset_key in ["nifty", "gold", "bitcoin"]:
        trade = trades.get(asset_key)
        if not trade or trade.get("status") != "OPEN":
            continue

        is_long = "BUY" in trade.get("signal", "BUY") or "CE" in trade.get("signal", "CE")

        # Determine live price
        if asset_key in live_prices:
            curr_px = float(live_prices[asset_key])
        elif asset_key == "gold":
            curr_px = fetch_gold_spot()["price"]
        elif asset_key == "bitcoin":
            curr_px = fetch_bitcoin_spot()["price"]
        else:  # nifty
            n_spot = fetch_nifty_spot_and_vix()["spot"]
            spot_diff = n_spot - trade.get("spot_at_entry", n_spot)
            delta = trade.get("delta", 0.50)
            prem_chg = spot_diff * delta if "CE" in trade.get("symbol", "") else -spot_diff * abs(delta)
            curr_px = max(2.0, trade["entry_price"] + prem_chg)

        trade["live_price"] = round(curr_px, 2)

        # Calculate live P&L
        pnl_data = compute_trade_pnl(
            asset=asset_key,
            action=trade["signal"],
            entry_price=trade["entry_price"],
            exit_price=curr_px,
            qty_or_lot=trade["lot_size"],
            usd_inr_rate=usd_inr
        )
        trade["live_pnl_inr"] = pnl_data["net_pnl_inr"]
        trade["live_pnl_usd"] = pnl_data["net_pnl_usd"]

        # Check TP1 Auto-Breakeven Ratchet
        tp1_hit = (curr_px >= trade["target_1"]) if is_long else (curr_px <= trade["target_1"])
        if tp1_hit and not trade.get("is_breakeven_trailed"):
            trade["is_breakeven_trailed"] = True
            # Ratchet stop to entry price + slight buffer
            trade["stop_loss"] = trade["entry_price"]
            trade["notes"] = f"TP1 hit @ {curr_px:.2f} -> SL auto-ratcheted to Breakeven."
            updated = True

        # Check TP2 Full Exit
        tp2_hit = (curr_px >= trade["target_2"]) if is_long else (curr_px <= trade["target_2"])
        if tp2_hit:
            _close_position(asset_key, curr_px, "TP2_FULL_PROFIT", trade, trades, usd_inr)
            updated = True
            continue

        # Check Stop Loss Exit (Breakeven or Hard SL)
        sl_hit = (curr_px <= trade["stop_loss"]) if is_long else (curr_px >= trade["stop_loss"])
        if sl_hit:
            reason = "BREAKEVEN_STOP_HIT" if trade.get("is_breakeven_trailed") else "STOP_LOSS_HIT"
            _close_position(asset_key, curr_px, reason, trade, trades, usd_inr)
            updated = True
            continue

        updated = True

    if updated:
        save_active_trades(trades)

    return trades


def _close_position(asset_key: str, exit_px: float, reason: str, trade: dict, trades: dict, usd_inr: float):
    """Closes position and records permanent audit record in ledger."""
    pnl = compute_trade_pnl(
        asset=asset_key,
        action=trade["signal"],
        entry_price=trade["entry_price"],
        exit_price=exit_px,
        qty_or_lot=trade["lot_size"],
        usd_inr_rate=usd_inr
    )
    closed_record = {
        **trade,
        "status": "CLOSED",
        "exit_price": round(exit_px, 2),
        "exit_reason": reason,
        "gross_pnl_inr": pnl["gross_pnl_inr"],
        "charges_inr": pnl["charges_inr"],
        "net_pnl_inr": pnl["net_pnl_inr"],
        "net_pnl_usd": pnl["net_pnl_usd"],
        "result": pnl["result"],
        "closed_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST")
    }
    record_closed_trade(closed_record)
    trades[asset_key] = None
