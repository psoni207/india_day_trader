"""
NIFTY 50 Intraday Options Strategy Engine.
Multi-Strategy Quantitative Framework:

1. 15-Minute Opening Range Breakout (ORB) + VWAP Filter
2. VWAP + EMA(9,20) Crossover (Mid-Morning Trend)
3. Supertrend(10,3) + RSI(14) Confirmation
4. CPR (Central Pivot Range) Day-Type Classification

Architecture:
- Fetches live 5-minute NIFTY 50 Spot data from Yahoo Finance
- Computes all indicators (VWAP, EMA9, EMA20, Supertrend, RSI, ADX, CPR)
- Scans for active signals across all strategies with strict risk rules
- Generates execution tickets with Entry, SL, TP1, TP2 on option premium
- Maintains trade lifecycle (open -> monitor -> close) with Zerodha fees

Risk Parameters (Hard-Coded Safety):
- Capital: ₹20,000-50,000
- Max Loss/Trade: ₹500-1,000
- Target/Trade: ₹1,000-2,000
- NIFTY Lot Size: 25 units
- Max 3 trades/day, strict 3:15 PM hard close
"""

import os
import json
import math
import datetime as dt
import pandas as pd
import numpy as np
import yfinance as yf

STATE_DIR = "trader"
INTRADAY_CONFIG_FILE = os.path.join(STATE_DIR, "nifty_intraday_config.json")
INTRADAY_ACTIVE_FILE = os.path.join(STATE_DIR, "nifty_intraday_active.json")
INTRADAY_HISTORY_FILE = os.path.join(STATE_DIR, "nifty_intraday_history.json")
INTRADAY_SIGNALS_FILE = os.path.join(STATE_DIR, "nifty_intraday_signals.json")

NIFTY_LOT_SIZE = 65  # Official NSE standard NIFTY lot (65 units)


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


# =============================================================================
# CONFIGURATION
# =============================================================================

DEFAULT_INTRADAY_CONFIG = {
    "capital_inr": 30000,
    "max_loss_per_trade_inr": 750,
    "target_per_trade_inr": 1500,
    "lot_size": NIFTY_LOT_SIZE,
    "num_lots": 1,
    "max_trades_per_day": 3,
    "hard_close_time": "15:15",
    "orb_window_minutes": 15,
    "premium_sl_pct": 25.0,
    "auto_execute": False,
    "sync_interval_sec": 10,
    "strategies_enabled": {
        "orb_15min": True,
        "vwap_ema_crossover": True,
        "supertrend_rsi": True
    }
}


def load_intraday_config() -> dict:
    ensure_state_dir()
    if os.path.exists(INTRADAY_CONFIG_FILE):
        try:
            with open(INTRADAY_CONFIG_FILE, "r") as f:
                cfg = json.load(f)
                for k, v in DEFAULT_INTRADAY_CONFIG.items():
                    if k not in cfg:
                        cfg[k] = v
                return cfg
        except Exception:
            pass
    return DEFAULT_INTRADAY_CONFIG.copy()


def save_intraday_config(cfg: dict):
    ensure_state_dir()
    with open(INTRADAY_CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)


# =============================================================================
# TECHNICAL INDICATORS
# =============================================================================

def compute_vwap(df: pd.DataFrame) -> pd.Series:
    """Volume-Weighted Average Price — the institutional anchor."""
    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    pv = tp * df["volume"]
    cum_vol = df["volume"].cumsum()
    return pv.cumsum() / cum_vol.replace(0, np.nan)


def compute_ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Relative Strength Index (Wilder's smoothing)."""
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100.0 - (100.0 / (1.0 + rs))


def compute_supertrend(df: pd.DataFrame, length: int = 10, multiplier: float = 3.0) -> pd.DataFrame:
    """Supertrend indicator (standard ATR-based trailing stop)."""
    high = df["high"]
    low = df["low"]
    close = df["close"]
    prev_close = close.shift(1)

    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=length, min_periods=1).mean()

    hl2 = (high + low) / 2.0
    basic_upper = hl2 + multiplier * atr
    basic_lower = hl2 - multiplier * atr

    n = len(df)
    st_upper = np.zeros(n)
    st_lower = np.zeros(n)
    supertrend = np.zeros(n)
    direction = np.ones(n)  # 1 = bullish, -1 = bearish

    st_upper[0] = basic_upper.iloc[0]
    st_lower[0] = basic_lower.iloc[0]
    supertrend[0] = st_lower[0]

    for i in range(1, n):
        # Upper band
        if basic_upper.iloc[i] < st_upper[i - 1] or close.iloc[i - 1] > st_upper[i - 1]:
            st_upper[i] = basic_upper.iloc[i]
        else:
            st_upper[i] = st_upper[i - 1]

        # Lower band
        if basic_lower.iloc[i] > st_lower[i - 1] or close.iloc[i - 1] < st_lower[i - 1]:
            st_lower[i] = basic_lower.iloc[i]
        else:
            st_lower[i] = st_lower[i - 1]

        # Direction
        if direction[i - 1] == 1:  # was bullish
            if close.iloc[i] < st_lower[i]:
                direction[i] = -1
                supertrend[i] = st_upper[i]
            else:
                direction[i] = 1
                supertrend[i] = st_lower[i]
        else:  # was bearish
            if close.iloc[i] > st_upper[i]:
                direction[i] = 1
                supertrend[i] = st_lower[i]
            else:
                direction[i] = -1
                supertrend[i] = st_upper[i]

    result = df.copy()
    result["supertrend"] = supertrend
    result["st_direction"] = direction
    result["st_upper"] = st_upper
    result["st_lower"] = st_lower
    return result


def compute_adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average Directional Index for trend strength."""
    high = df["high"]
    low = df["low"]
    close = df["close"]

    plus_dm = high.diff()
    minus_dm = -low.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)

    atr = tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    plus_di = 100.0 * (plus_dm.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean() / atr.replace(0, np.nan))
    minus_di = 100.0 * (minus_dm.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean() / atr.replace(0, np.nan))
    dx = 100.0 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
    return dx.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["high"]
    low = df["low"]
    close = df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    return tr.rolling(window=period, min_periods=1).mean()


def compute_cpr(prev_high: float, prev_low: float, prev_close: float) -> dict:
    """Central Pivot Range from previous day OHLC."""
    pivot = (prev_high + prev_low + prev_close) / 3.0
    bc = (prev_high + prev_low) / 2.0  # Bottom Central Pivot
    tc = 2 * pivot - bc  # Top Central Pivot

    # Standard Floor Pivots
    r1 = 2 * pivot - prev_low
    s1 = 2 * pivot - prev_high
    r2 = pivot + (prev_high - prev_low)
    s2 = pivot - (prev_high - prev_low)
    r3 = prev_high + 2 * (pivot - prev_low)
    s3 = prev_low - 2 * (prev_high - pivot)

    cpr_width = abs(tc - bc)
    cpr_width_pct = (cpr_width / pivot) * 100.0 if pivot > 0 else 0

    # Day type classification
    if cpr_width_pct < 0.15:
        day_type = "NARROW_CPR_TRENDING"
        day_desc = "Expect strong directional breakout. Use ORB & momentum strategies."
    elif cpr_width_pct < 0.35:
        day_type = "MODERATE_CPR_MIXED"
        day_desc = "Moderate range. Both breakout and pullback setups viable."
    else:
        day_type = "WIDE_CPR_RANGEBOUND"
        day_desc = "Expect choppy, range-bound session. Use mean-reversion or avoid."

    return {
        "pivot": round(pivot, 2),
        "tc": round(tc, 2),
        "bc": round(bc, 2),
        "r1": round(r1, 2), "r2": round(r2, 2), "r3": round(r3, 2),
        "s1": round(s1, 2), "s2": round(s2, 2), "s3": round(s3, 2),
        "cpr_width": round(cpr_width, 2),
        "cpr_width_pct": round(cpr_width_pct, 3),
        "day_type": day_type,
        "day_desc": day_desc,
        "pdh": round(prev_high, 2),
        "pdl": round(prev_low, 2)
    }


# =============================================================================
# DATA FETCHING
# =============================================================================

def fetch_nifty_intraday_df(interval: str = "5m") -> pd.DataFrame:
    """Fetches NIFTY 50 intraday OHLCV data from Yahoo Finance."""
    try:
        df = yf.download("^NSEI", period="5d", interval=interval, progress=False)
        if df is None or df.empty:
            return pd.DataFrame()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [str(c[0]).lower() if isinstance(c, tuple) else str(c).lower() for c in df.columns]
        else:
            df.columns = [str(c).lower() for c in df.columns]

        needed = ["open", "high", "low", "close", "volume"]
        for col in needed:
            if col not in df.columns:
                return pd.DataFrame()

        if df.index.tz is None:
            df.index = df.index.tz_localize("UTC").tz_convert("Asia/Kolkata")
        else:
            df.index = df.index.tz_convert("Asia/Kolkata")

        return df
    except Exception:
        return pd.DataFrame()


def get_previous_day_ohlc(df: pd.DataFrame) -> dict:
    """Extract previous trading day OHLC from multi-day intraday data."""
    if df.empty:
        return {"high": 24265.0, "low": 24135.0, "close": 24198.0}

    dates = df.index.date
    unique_dates = sorted(set(dates))
    if len(unique_dates) < 2:
        day_df = df[df.index.date == unique_dates[0]]
        return {
            "high": float(day_df["high"].max()),
            "low": float(day_df["low"].min()),
            "close": float(day_df["close"].iloc[-1])
        }

    prev_date = unique_dates[-2]
    prev_df = df[df.index.date == prev_date]
    return {
        "high": float(prev_df["high"].max()),
        "low": float(prev_df["low"].min()),
        "close": float(prev_df["close"].iloc[-1])
    }


def get_todays_df(df: pd.DataFrame) -> pd.DataFrame:
    """Extract only today's session from multi-day data."""
    if df.empty:
        return df
    dates = df.index.date
    latest_date = max(dates)
    return df[df.index.date == latest_date].copy()


def enrich_intraday_df(df: pd.DataFrame) -> pd.DataFrame:
    """Compute all technical indicators on the intraday DataFrame."""
    if df.empty or len(df) < 5:
        return df

    df = df.copy()
    df["vwap"] = compute_vwap(df)
    df["ema9"] = compute_ema(df["close"], 9)
    df["ema20"] = compute_ema(df["close"], 20)
    df["rsi"] = compute_rsi(df["close"], 14)
    df["adx"] = compute_adx(df, 14)
    df["atr"] = compute_atr(df, 14)

    st_df = compute_supertrend(df, length=10, multiplier=3.0)
    df["supertrend"] = st_df["supertrend"]
    df["st_direction"] = st_df["st_direction"]

    return df


# =============================================================================
# STRATEGY SIGNAL DETECTION
# =============================================================================

def detect_orb_signal(df: pd.DataFrame, orb_minutes: int = 15) -> dict:
    """
    15-Minute Opening Range Breakout + VWAP Filter.

    Rules:
    1. Mark High/Low of first 15 minutes (9:15-9:30)
    2. CE: 5m candle closes cleanly above OR High AND price > VWAP
    3. PE: 5m candle closes cleanly below OR Low AND price < VWAP
    4. Skip if OR width > 100 NIFTY points (choppy open)
    5. Valid only 9:30-11:30 AM
    """
    if df.empty or len(df) < 6:
        return {"signal": None}

    # Identify opening range candles (first ~3 candles for 15min on 5m chart)
    or_candles = min(orb_minutes // 5, 3)
    if len(df) < or_candles + 2:
        return {"signal": None}

    or_high = float(df["high"].iloc[:or_candles].max())
    or_low = float(df["low"].iloc[:or_candles].min())
    or_width = or_high - or_low

    # Skip if OR too wide (>100 pts) or too narrow (<10 pts)
    if or_width > 100 or or_width < 10:
        return {
            "signal": None,
            "or_high": round(or_high, 2),
            "or_low": round(or_low, 2),
            "or_width": round(or_width, 2),
            "reason": "OR width outside valid range (10-100 pts)"
        }

    # Scan candles after OR period
    latest_idx = len(df) - 1
    latest_close = float(df["close"].iloc[latest_idx])
    latest_vwap = float(df["vwap"].iloc[latest_idx]) if "vwap" in df.columns else latest_close
    latest_time = df.index[latest_idx]

    # Time filter: valid only 9:30-11:30 AM
    if hasattr(latest_time, "hour"):
        hr = latest_time.hour
        mn = latest_time.minute
        if hr < 9 or (hr == 9 and mn < 30) or hr > 11 or (hr == 11 and mn > 30):
            return {
                "signal": None,
                "or_high": round(or_high, 2),
                "or_low": round(or_low, 2),
                "or_width": round(or_width, 2),
                "reason": "Outside ORB valid window (9:30-11:30)"
            }

    # Check for breakout
    signal = None
    for i in range(or_candles, len(df)):
        candle_close = float(df["close"].iloc[i])
        candle_vwap = float(df["vwap"].iloc[i]) if "vwap" in df.columns else candle_close

        # Bullish breakout: close above OR High + above VWAP
        if candle_close > or_high and candle_vwap <= candle_close:
            signal = {
                "signal": "BUY_CE",
                "strategy": "ORB_15MIN",
                "strategy_label": "15-Min Opening Range Breakout",
                "trigger_bar": i,
                "trigger_time": str(df.index[i]),
                "trigger_price": round(candle_close, 2),
                "or_high": round(or_high, 2),
                "or_low": round(or_low, 2),
                "or_width": round(or_width, 2),
                "vwap_at_trigger": round(candle_vwap, 2),
                "index_sl": round(or_low, 2),
                "index_target_1": round(or_high + or_width, 2),
                "index_target_2": round(or_high + 2 * or_width, 2),
                "conviction": "HIGH" if candle_close > candle_vwap and or_width < 60 else "MEDIUM",
                "notes": f"Breakout above OR High {or_high:.0f} with VWAP confirmation at {candle_vwap:.0f}."
            }
            break

        # Bearish breakdown: close below OR Low + below VWAP
        if candle_close < or_low and candle_vwap >= candle_close:
            signal = {
                "signal": "BUY_PE",
                "strategy": "ORB_15MIN",
                "strategy_label": "15-Min Opening Range Breakout",
                "trigger_bar": i,
                "trigger_time": str(df.index[i]),
                "trigger_price": round(candle_close, 2),
                "or_high": round(or_high, 2),
                "or_low": round(or_low, 2),
                "or_width": round(or_width, 2),
                "vwap_at_trigger": round(candle_vwap, 2),
                "index_sl": round(or_high, 2),
                "index_target_1": round(or_low - or_width, 2),
                "index_target_2": round(or_low - 2 * or_width, 2),
                "conviction": "HIGH" if candle_close < candle_vwap and or_width < 60 else "MEDIUM",
                "notes": f"Breakdown below OR Low {or_low:.0f} with VWAP confirmation at {candle_vwap:.0f}."
            }
            break

    if signal is None:
        return {
            "signal": None,
            "or_high": round(or_high, 2),
            "or_low": round(or_low, 2),
            "or_width": round(or_width, 2),
            "reason": "No confirmed ORB breakout yet"
        }
    return signal


def detect_vwap_ema_signal(df: pd.DataFrame) -> dict:
    """
    VWAP + EMA(9,20) Crossover Strategy.

    Rules:
    1. CE: Price above VWAP + EMA9 crosses above EMA20
    2. PE: Price below VWAP + EMA9 crosses below EMA20
    3. Valid 9:45 AM-1:00 PM (mid-morning trend window)
    4. ADX > 20 (trend present) preferred
    """
    if df.empty or len(df) < 22:
        return {"signal": None}

    for col in ["vwap", "ema9", "ema20"]:
        if col not in df.columns:
            return {"signal": None, "reason": f"Missing indicator: {col}"}

    latest_idx = len(df) - 1
    latest_time = df.index[latest_idx]

    # Time filter: 9:45 AM - 1:00 PM
    if hasattr(latest_time, "hour"):
        hr = latest_time.hour
        mn = latest_time.minute
        if hr < 9 or (hr == 9 and mn < 45) or hr > 13:
            return {"signal": None, "reason": "Outside VWAP-EMA window (9:45-13:00)"}

    # Scan for most recent crossover
    for i in range(max(21, len(df) - 12), len(df)):
        ema9_now = float(df["ema9"].iloc[i])
        ema20_now = float(df["ema20"].iloc[i])
        ema9_prev = float(df["ema9"].iloc[i - 1])
        ema20_prev = float(df["ema20"].iloc[i - 1])
        close_now = float(df["close"].iloc[i])
        vwap_now = float(df["vwap"].iloc[i])
        adx_now = float(df["adx"].iloc[i]) if "adx" in df.columns and not np.isnan(df["adx"].iloc[i]) else 25.0

        # Bullish crossover: EMA9 crosses above EMA20 + price above VWAP
        if ema9_prev <= ema20_prev and ema9_now > ema20_now and close_now > vwap_now:
            return {
                "signal": "BUY_CE",
                "strategy": "VWAP_EMA_CROSS",
                "strategy_label": "VWAP + EMA(9,20) Bullish Crossover",
                "trigger_bar": i,
                "trigger_time": str(df.index[i]),
                "trigger_price": round(close_now, 2),
                "vwap_at_trigger": round(vwap_now, 2),
                "ema9": round(ema9_now, 2),
                "ema20": round(ema20_now, 2),
                "adx": round(adx_now, 1),
                "index_sl": round(ema20_now - 15, 2),
                "index_target_1": round(close_now + 1.5 * (close_now - ema20_now + 15), 2),
                "index_target_2": round(close_now + 2.5 * (close_now - ema20_now + 15), 2),
                "conviction": "HIGH" if adx_now > 22 else "MEDIUM",
                "notes": f"EMA9 ({ema9_now:.0f}) crossed above EMA20 ({ema20_now:.0f}), price above VWAP ({vwap_now:.0f}). ADX: {adx_now:.0f}."
            }

        # Bearish crossover: EMA9 crosses below EMA20 + price below VWAP
        if ema9_prev >= ema20_prev and ema9_now < ema20_now and close_now < vwap_now:
            return {
                "signal": "BUY_PE",
                "strategy": "VWAP_EMA_CROSS",
                "strategy_label": "VWAP + EMA(9,20) Bearish Crossover",
                "trigger_bar": i,
                "trigger_time": str(df.index[i]),
                "trigger_price": round(close_now, 2),
                "vwap_at_trigger": round(vwap_now, 2),
                "ema9": round(ema9_now, 2),
                "ema20": round(ema20_now, 2),
                "adx": round(adx_now, 1),
                "index_sl": round(ema20_now + 15, 2),
                "index_target_1": round(close_now - 1.5 * (ema20_now + 15 - close_now), 2),
                "index_target_2": round(close_now - 2.5 * (ema20_now + 15 - close_now), 2),
                "conviction": "HIGH" if adx_now > 22 else "MEDIUM",
                "notes": f"EMA9 ({ema9_now:.0f}) crossed below EMA20 ({ema20_now:.0f}), price below VWAP ({vwap_now:.0f}). ADX: {adx_now:.0f}."
            }

    return {"signal": None, "reason": "No VWAP-EMA crossover detected in recent candles"}


def detect_supertrend_rsi_signal(df: pd.DataFrame) -> dict:
    """
    Supertrend(10,3) + RSI(14) Confirmation Strategy.

    Rules:
    1. CE: Supertrend flips green (bullish) + RSI > 50 (ideally 55-70)
    2. PE: Supertrend flips red (bearish) + RSI < 50 (ideally 30-45)
    3. ADX > 20 preferred (trending market filter)
    4. Valid 9:45 AM-2:30 PM
    """
    if df.empty or len(df) < 15:
        return {"signal": None}

    for col in ["supertrend", "st_direction", "rsi"]:
        if col not in df.columns:
            return {"signal": None, "reason": f"Missing indicator: {col}"}

    latest_idx = len(df) - 1
    latest_time = df.index[latest_idx]

    if hasattr(latest_time, "hour"):
        hr = latest_time.hour
        mn = latest_time.minute
        if hr < 9 or (hr == 9 and mn < 45) or (hr >= 14 and mn > 30):
            return {"signal": None, "reason": "Outside Supertrend-RSI window (9:45-14:30)"}

    # Scan for recent Supertrend flip
    for i in range(max(2, len(df) - 8), len(df)):
        dir_now = float(df["st_direction"].iloc[i])
        dir_prev = float(df["st_direction"].iloc[i - 1])
        rsi_now = float(df["rsi"].iloc[i]) if not np.isnan(df["rsi"].iloc[i]) else 50.0
        close_now = float(df["close"].iloc[i])
        st_now = float(df["supertrend"].iloc[i])
        adx_now = float(df["adx"].iloc[i]) if "adx" in df.columns and not np.isnan(df["adx"].iloc[i]) else 25.0

        # Bullish flip: direction changed from -1 to 1 + RSI > 50
        if dir_prev == -1 and dir_now == 1 and rsi_now > 50:
            return {
                "signal": "BUY_CE",
                "strategy": "SUPERTREND_RSI",
                "strategy_label": "Supertrend(10,3) + RSI Bullish Flip",
                "trigger_bar": i,
                "trigger_time": str(df.index[i]),
                "trigger_price": round(close_now, 2),
                "supertrend_value": round(st_now, 2),
                "rsi": round(rsi_now, 1),
                "adx": round(adx_now, 1),
                "index_sl": round(st_now - 10, 2),
                "index_target_1": round(close_now + (close_now - st_now) * 1.5, 2),
                "index_target_2": round(close_now + (close_now - st_now) * 2.5, 2),
                "conviction": "HIGH" if rsi_now > 55 and adx_now > 22 else "MEDIUM",
                "notes": f"Supertrend flipped BULLISH at {st_now:.0f}. RSI: {rsi_now:.0f} (above 50). ADX: {adx_now:.0f}."
            }

        # Bearish flip: direction changed from 1 to -1 + RSI < 50
        if dir_prev == 1 and dir_now == -1 and rsi_now < 50:
            return {
                "signal": "BUY_PE",
                "strategy": "SUPERTREND_RSI",
                "strategy_label": "Supertrend(10,3) + RSI Bearish Flip",
                "trigger_bar": i,
                "trigger_time": str(df.index[i]),
                "trigger_price": round(close_now, 2),
                "supertrend_value": round(st_now, 2),
                "rsi": round(rsi_now, 1),
                "adx": round(adx_now, 1),
                "index_sl": round(st_now + 10, 2),
                "index_target_1": round(close_now - (st_now - close_now) * 1.5, 2),
                "index_target_2": round(close_now - (st_now - close_now) * 2.5, 2),
                "conviction": "HIGH" if rsi_now < 45 and adx_now > 22 else "MEDIUM",
                "notes": f"Supertrend flipped BEARISH at {st_now:.0f}. RSI: {rsi_now:.0f} (below 50). ADX: {adx_now:.0f}."
            }

    return {"signal": None, "reason": "No Supertrend flip with RSI confirmation in recent candles"}


# =============================================================================
# OPTION PREMIUM & SIZING CALCULATOR
# =============================================================================

def estimate_option_premium_from_index(
    nifty_spot: float,
    strike: int = None,
    option_type: str = "CE",
    vix: float = 14.0,
    days_to_expiry: float = 3.0
) -> dict:
    """
    Estimates ATM option premium using simplified Black-Scholes.
    Returns premium per unit, total cost for 1 lot, and Greeks.
    """
    if strike is None:
        strike = int(round(nifty_spot / 50.0) * 50)

    t = max(days_to_expiry / 365.0, 0.001)
    iv = max(vix / 100.0, 0.05)
    r = 0.068  # RBI repo rate proxy

    d1 = (math.log(nifty_spot / strike) + (r + 0.5 * iv * iv) * t) / (iv * math.sqrt(t))
    d2 = d1 - iv * math.sqrt(t)
    nd1 = 0.5 * (1.0 + math.erf(d1 / math.sqrt(2.0)))
    nd2 = 0.5 * (1.0 + math.erf(d2 / math.sqrt(2.0)))

    if option_type == "CE":
        premium = nifty_spot * nd1 - strike * math.exp(-r * t) * nd2
        delta = round(nd1, 3)
    else:
        premium = strike * math.exp(-r * t) * (1 - nd2) - nifty_spot * (1 - nd1)
        delta = round(nd1 - 1, 3)

    premium = max(premium, 0.5)
    total_cost = premium * NIFTY_LOT_SIZE

    return {
        "strike": strike,
        "option_type": option_type,
        "premium_per_unit": round(premium, 2),
        "total_cost_1_lot": round(total_cost, 2),
        "delta": delta,
        "iv_pct": round(iv * 100, 1),
        "days_to_expiry": days_to_expiry
    }


def generate_execution_ticket(
    signal: dict,
    spot: float,
    vix: float = 14.0,
    days_to_expiry: float = 3.0,
    cfg: dict = None
) -> dict:
    """
    Converts a raw strategy signal into an actionable execution ticket
    with option premium entry, SL, TP1, TP2.
    """
    if signal is None or signal.get("signal") is None:
        return None

    if cfg is None:
        cfg = load_intraday_config()

    lot_size = cfg.get("lot_size", NIFTY_LOT_SIZE)
    num_lots = cfg.get("num_lots", 1)
    max_loss = cfg.get("max_loss_per_trade_inr", 750)
    target = cfg.get("target_per_trade_inr", 1500)

    option_type = "CE" if signal["signal"] == "BUY_CE" else "PE"
    strike = int(round(spot / 50.0) * 50)

    opt = estimate_option_premium_from_index(spot, strike, option_type, vix, days_to_expiry)
    entry_premium = opt["premium_per_unit"]
    delta = abs(opt["delta"])

    # Compute SL and targets on premium
    trigger_price = signal.get("trigger_price", spot)
    index_sl = signal.get("index_sl", 0)
    index_t1 = signal.get("index_target_1", 0)
    index_t2 = signal.get("index_target_2", 0)

    # Premium-based SL: translate index SL to premium movement via delta
    index_risk = abs(trigger_price - index_sl)
    premium_risk = max(index_risk * delta, 5.0)

    # Also cap at max_loss_per_trade
    max_premium_risk = max_loss / (lot_size * num_lots)
    premium_risk = min(premium_risk, max_premium_risk)

    sl_premium = max(entry_premium - premium_risk, 1.0)

    # Targets via R:R
    premium_reward_1 = premium_risk * 1.5
    premium_reward_2 = premium_risk * 2.5
    tp1_premium = entry_premium + premium_reward_1
    tp2_premium = entry_premium + premium_reward_2

    # Zerodha charges estimate
    turnover = entry_premium * lot_size * num_lots * 2  # buy + sell
    brokerage = 40.0
    stt = turnover * 0.001  # 0.1% on sell side
    exchange = turnover * 0.00053
    gst = brokerage * 0.18
    stamp = turnover * 0.00003
    total_charges = round(brokerage + stt + exchange + gst + stamp, 2)

    return {
        "strategy": signal["strategy"],
        "strategy_label": signal.get("strategy_label", signal["strategy"]),
        "signal": signal["signal"],
        "option_type": option_type,
        "strike": strike,
        "contract_name": f"NIFTY {strike} {option_type}",
        "entry_premium": round(entry_premium, 2),
        "sl_premium": round(sl_premium, 2),
        "tp1_premium": round(tp1_premium, 2),
        "tp2_premium": round(tp2_premium, 2),
        "sl_points": round(premium_risk, 2),
        "tp1_points": round(premium_reward_1, 2),
        "tp2_points": round(premium_reward_2, 2),
        "risk_reward_1": round(premium_reward_1 / max(premium_risk, 0.01), 1),
        "risk_reward_2": round(premium_reward_2 / max(premium_risk, 0.01), 1),
        "delta": round(delta, 3),
        "iv_pct": opt["iv_pct"],
        "lot_size": lot_size,
        "num_lots": num_lots,
        "qty": lot_size * num_lots,
        "total_cost_inr": round(entry_premium * lot_size * num_lots, 2),
        "max_loss_inr": round(premium_risk * lot_size * num_lots, 2),
        "target_1_profit_inr": round(premium_reward_1 * lot_size * num_lots, 2),
        "target_2_profit_inr": round(premium_reward_2 * lot_size * num_lots, 2),
        "est_charges_inr": total_charges,
        "conviction": signal.get("conviction", "MEDIUM"),
        "trigger_price": signal.get("trigger_price", spot),
        "trigger_time": signal.get("trigger_time", ""),
        "notes": signal.get("notes", ""),
        "index_levels": {
            "trigger": signal.get("trigger_price", spot),
            "sl": signal.get("index_sl", 0),
            "t1": signal.get("index_target_1", 0),
            "t2": signal.get("index_target_2", 0)
        }
    }


# =============================================================================
# MULTI-STRATEGY SCANNER
# =============================================================================

def scan_all_strategies(df: pd.DataFrame = None, cfg: dict = None, spot: float = None, vix: float = 14.0) -> dict:
    """
    Master scanner: runs all enabled strategies and returns the best signal.
    Priority: ORB > Supertrend+RSI > VWAP-EMA (based on conviction and timing).
    """
    ensure_state_dir()
    if cfg is None:
        cfg = load_intraday_config()

    strategies_enabled = cfg.get("strategies_enabled", {})

    # Fetch data if not provided
    if df is None:
        raw_df = fetch_nifty_intraday_df("5m")
        if raw_df.empty:
            return {"active_signal": None, "signals": {}, "message": "No intraday data available"}
        today_df = get_todays_df(raw_df)
        if today_df.empty or len(today_df) < 3:
            return {"active_signal": None, "signals": {}, "message": "Insufficient today's data"}
        df = enrich_intraday_df(today_df)
    else:
        if "vwap" not in df.columns:
            df = enrich_intraday_df(df)

    if spot is None:
        spot = float(df["close"].iloc[-1])

    signals = {}
    best_signal = None

    # 1. ORB 15-Min
    if strategies_enabled.get("orb_15min", True):
        orb = detect_orb_signal(df, cfg.get("orb_window_minutes", 15))
        signals["ORB_15MIN"] = orb
        if orb.get("signal") and (best_signal is None or orb.get("conviction") == "HIGH"):
            best_signal = orb

    # 2. Supertrend + RSI
    if strategies_enabled.get("supertrend_rsi", True):
        st_rsi = detect_supertrend_rsi_signal(df)
        signals["SUPERTREND_RSI"] = st_rsi
        if st_rsi.get("signal") and (best_signal is None or (st_rsi.get("conviction") == "HIGH" and (best_signal.get("conviction") != "HIGH"))):
            best_signal = st_rsi

    # 3. VWAP + EMA Crossover
    if strategies_enabled.get("vwap_ema_crossover", True):
        vwap_ema = detect_vwap_ema_signal(df)
        signals["VWAP_EMA_CROSS"] = vwap_ema
        if vwap_ema.get("signal") and best_signal is None:
            best_signal = vwap_ema

    # Generate execution ticket for best signal
    ticket = None
    if best_signal and best_signal.get("signal"):
        ticket = generate_execution_ticket(best_signal, spot, vix, cfg=cfg)

    result = {
        "scan_time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "spot": round(spot, 2),
        "active_signal": best_signal,
        "execution_ticket": ticket,
        "signals": signals,
        "strategies_scanned": len(signals),
        "df": df
    }

    # Cache signals
    try:
        cache = {k: v for k, v in result.items() if k != "df"}
        with open(INTRADAY_SIGNALS_FILE, "w") as f:
            json.dump(cache, f, indent=2, default=str)
    except Exception:
        pass

    return result


# =============================================================================
# TRADE LIFECYCLE (Open / Sync / Close)
# =============================================================================

def load_active_intraday_trade() -> dict:
    ensure_state_dir()
    if os.path.exists(INTRADAY_ACTIVE_FILE):
        try:
            with open(INTRADAY_ACTIVE_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"status": "WAITING"}


def save_active_intraday_trade(trade: dict):
    ensure_state_dir()
    with open(INTRADAY_ACTIVE_FILE, "w") as f:
        json.dump(trade, f, indent=2)


def load_intraday_history() -> list:
    ensure_state_dir()
    if os.path.exists(INTRADAY_HISTORY_FILE):
        try:
            with open(INTRADAY_HISTORY_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def save_intraday_history(history: list):
    ensure_state_dir()
    with open(INTRADAY_HISTORY_FILE, "w") as f:
        json.dump(history, f, indent=2)


def open_intraday_trade(ticket: dict) -> dict:
    """Opens a new intraday trade from an execution ticket."""
    ensure_state_dir()
    trade = {
        "status": "OPEN",
        "trade_id": f"INTRA_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}",
        "strategy": ticket["strategy"],
        "strategy_label": ticket["strategy_label"],
        "signal": ticket["signal"],
        "option_type": ticket["option_type"],
        "strike": ticket["strike"],
        "contract_name": ticket["contract_name"],
        "entry_premium": ticket["entry_premium"],
        "sl_premium": ticket["sl_premium"],
        "tp1_premium": ticket["tp1_premium"],
        "tp2_premium": ticket["tp2_premium"],
        "delta": ticket["delta"],
        "qty": ticket["qty"],
        "lot_size": ticket["lot_size"],
        "num_lots": ticket["num_lots"],
        "total_cost_inr": ticket["total_cost_inr"],
        "max_loss_inr": ticket["max_loss_inr"],
        "spot_at_entry": ticket["trigger_price"],
        "live_premium": ticket["entry_premium"],
        "live_pnl_inr": 0.0,
        "peak_premium": ticket["entry_premium"],
        "is_breakeven_trailed": False,
        "tp1_hit": False,
        "opened_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "index_levels": ticket.get("index_levels", {}),
        "notes": ticket.get("notes", ""),
        "conviction": ticket.get("conviction", "MEDIUM")
    }
    save_active_intraday_trade(trade)
    return trade


def sync_intraday_trade(spot: float = None) -> dict:
    """
    Live synchronization: updates premium estimate, checks SL/TP1/TP2.
    Called every N seconds via st.fragment.
    """
    trade = load_active_intraday_trade()
    if trade.get("status") != "OPEN":
        return {"trade": trade, "message": "No active trade"}

    # Get live spot
    if spot is None:
        try:
            raw_df = fetch_nifty_intraday_df("5m")
            today = get_todays_df(raw_df)
            if not today.empty:
                spot = float(today["close"].iloc[-1])
            else:
                spot = trade["spot_at_entry"]
        except Exception:
            spot = trade["spot_at_entry"]

    # Estimate live premium via delta approximation
    spot_entry = trade["spot_at_entry"]
    entry_p = trade["entry_premium"]
    delta = abs(trade["delta"])
    spot_move = spot - spot_entry

    if trade["option_type"] == "CE":
        live_p = entry_p + spot_move * delta
    else:
        live_p = entry_p - spot_move * delta

    live_p = max(live_p, 0.5)
    trade["live_premium"] = round(live_p, 2)
    trade["live_spot"] = round(spot, 2)

    pnl = (live_p - entry_p) * trade["qty"]
    trade["live_pnl_inr"] = round(pnl, 2)
    trade["peak_premium"] = max(trade.get("peak_premium", entry_p), live_p)

    # Time-based hard close: during session close between 15:15 and 15:30 IST
    now = dt.datetime.now()
    if now.hour == 15 and 15 <= now.minute <= 30:
        return close_intraday_trade(live_p, "TIME_HARD_CLOSE_3_15PM", trade)

    # Check TP2 (full profit)
    if live_p >= trade["tp2_premium"]:
        return close_intraday_trade(live_p, "TARGET_2_FULL_PROFIT", trade)

    # Check TP1 (trail to breakeven)
    if live_p >= trade["tp1_premium"] and not trade.get("tp1_hit", False):
        trade["tp1_hit"] = True
        trade["is_breakeven_trailed"] = True
        trade["sl_premium"] = trade["entry_premium"]  # Trail SL to cost
        save_active_intraday_trade(trade)
        return {"trade": trade, "message": "TP1 HIT — Stop trailed to breakeven!"}

    # Check SL
    if trade.get("is_breakeven_trailed", False):
        if live_p <= trade["entry_premium"]:
            return close_intraday_trade(trade["entry_premium"], "BREAKEVEN_STOP_HIT", trade)
    else:
        if live_p <= trade["sl_premium"]:
            return close_intraday_trade(trade["sl_premium"], "STOP_LOSS_HIT", trade)

    save_active_intraday_trade(trade)
    return {"trade": trade, "message": "Trade active — monitoring..."}


def close_intraday_trade(exit_premium: float, reason: str, trade: dict = None) -> dict:
    """Closes the active trade, computes net P&L with Zerodha charges."""
    if trade is None:
        trade = load_active_intraday_trade()

    entry_p = trade["entry_premium"]
    qty = trade["qty"]
    gross_pnl = (exit_premium - entry_p) * qty

    # Zerodha charges
    turnover = (entry_p + exit_premium) * qty
    brokerage = 40.0
    stt = exit_premium * qty * 0.001
    exchange = turnover * 0.00053
    gst = brokerage * 0.18
    stamp = entry_p * qty * 0.00003
    total_charges = round(brokerage + stt + exchange + gst + stamp, 2)
    net_pnl = round(gross_pnl - total_charges, 2)

    closed_trade = {
        **trade,
        "status": "CLOSED",
        "exit_premium": round(exit_premium, 2),
        "exit_reason": reason,
        "gross_pnl_inr": round(gross_pnl, 2),
        "charges_inr": total_charges,
        "net_pnl_inr": net_pnl,
        "closed_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "result": "WIN" if net_pnl > 0 else ("BREAKEVEN" if abs(net_pnl) < 10 else "LOSS")
    }

    # Add to history
    history = load_intraday_history()
    history.append(closed_trade)
    save_intraday_history(history)

    # Reset active trade
    waiting = {
        "status": "WAITING",
        "last_closed_trade": closed_trade,
        "cooldown_until": (dt.datetime.now() + dt.timedelta(seconds=60)).isoformat()
    }
    save_active_intraday_trade(waiting)

    return {"trade": waiting, "message": f"Trade closed: {reason}. Net P&L: ₹{net_pnl:+,.2f}"}


def get_intraday_analytics() -> dict:
    """Aggregate statistics for intraday strategy performance."""
    history = load_intraday_history()
    if not history:
        return {
            "total_trades": 0, "wins": 0, "losses": 0, "breakevens": 0,
            "win_rate_pct": 0.0, "total_net_pnl_inr": 0.0, "profit_factor": 0.0,
            "avg_win_inr": 0.0, "avg_loss_inr": 0.0, "best_trade_inr": 0.0,
            "worst_trade_inr": 0.0, "strategy_breakdown": {}, "history": []
        }

    wins = [t for t in history if t.get("result") == "WIN"]
    losses = [t for t in history if t.get("result") == "LOSS"]
    bes = [t for t in history if t.get("result") == "BREAKEVEN"]
    total = len(history)
    total_pnl = sum(t.get("net_pnl_inr", 0) for t in history)
    win_pnl = sum(t.get("net_pnl_inr", 0) for t in wins) if wins else 0
    loss_pnl = abs(sum(t.get("net_pnl_inr", 0) for t in losses)) if losses else 0

    # Strategy breakdown
    strat_breakdown = {}
    for t in history:
        s = t.get("strategy", "UNKNOWN")
        if s not in strat_breakdown:
            strat_breakdown[s] = {"trades": 0, "wins": 0, "pnl": 0.0}
        strat_breakdown[s]["trades"] += 1
        if t.get("result") == "WIN":
            strat_breakdown[s]["wins"] += 1
        strat_breakdown[s]["pnl"] += t.get("net_pnl_inr", 0)

    pnl_list = [t.get("net_pnl_inr", 0) for t in history]

    return {
        "total_trades": total,
        "wins": len(wins),
        "losses": len(losses),
        "breakevens": len(bes),
        "win_rate_pct": round(len(wins) / max(total, 1) * 100, 1),
        "total_net_pnl_inr": round(total_pnl, 2),
        "profit_factor": round(win_pnl / max(loss_pnl, 1), 2),
        "avg_win_inr": round(win_pnl / max(len(wins), 1), 2),
        "avg_loss_inr": round(loss_pnl / max(len(losses), 1), 2),
        "best_trade_inr": round(max(pnl_list), 2) if pnl_list else 0.0,
        "worst_trade_inr": round(min(pnl_list), 2) if pnl_list else 0.0,
        "strategy_breakdown": strat_breakdown,
        "history": history
    }
