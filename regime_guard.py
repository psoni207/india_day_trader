"""Phase 9: Macro Regime & Volatility Guard for Indian Equities.

Evaluates India VIX and NIFTY benchmark trends to prevent taking
breakouts against broad market order flow.
Outputs state to trader/regime_report.json.
"""

import datetime as dt
import json
import os
import pandas as pd
import yfinance as yf

STATE_DIR = "trader"
REGIME_FILE = os.path.join(STATE_DIR, "regime_report.json")


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def _safe_get_ticker_df(raw_data, ticker: str) -> pd.DataFrame:
    """Safely extracts a ticker DataFrame from a MultiIndex or flat yfinance download."""
    if raw_data is None or not isinstance(raw_data, pd.DataFrame) or raw_data.empty:
        return pd.DataFrame()
    try:
        if isinstance(raw_data.columns, pd.MultiIndex):
            level_0 = raw_data.columns.get_level_values(0)
            if ticker in level_0:
                res = raw_data[ticker].dropna().copy()
                if not res.empty:
                    return res
            clean_t = ticker.upper().replace("^", "")
            for val in level_0:
                if clean_t in str(val).upper():
                    res = raw_data[val].dropna().copy()
                    if not res.empty:
                        return res
        elif ticker in raw_data.columns:
            return raw_data[ticker].dropna().copy()
    except Exception:
        pass
    return pd.DataFrame()


def check_market_regime(candidate_side: str = "LONG") -> dict:
    """Evaluates India VIX and NIFTY 50 intraday trend alignment.

    Issues a verdict of PASS, CAUTION, or BLOCK.
    Gracefully falls back to daily data or nominal baselines if yfinance drops any index.
    """
    ensure_state_dir()
    tickers = ["^INDIAVIX", "^NSEI", "^NSEBANK"]

    raw = None
    try:
        raw = yf.download(tickers, period="5d", interval="5m", group_by="ticker", progress=False)
    except Exception:
        raw = None

    # 1. Evaluate India VIX
    vix_df = _safe_get_ticker_df(raw, "^INDIAVIX")
    if vix_df.empty:
        try:
            vix_raw = yf.download("^INDIAVIX", period="5d", interval="1d", progress=False)
            if not vix_raw.empty:
                vix_df = vix_raw.dropna()
        except Exception:
            pass

    col_close = "Close" if "Close" in vix_df.columns else ("close" if "close" in vix_df.columns else None)
    if not vix_df.empty and col_close:
        vix_val = float(vix_df[col_close].iloc[-1])
        vix_prev = float(vix_df[col_close].iloc[-2]) if len(vix_df) > 1 else vix_val
        vix_change = round(((vix_val - vix_prev) / vix_prev) * 100, 2) if vix_prev > 0 else 0.0
    else:
        vix_val = 14.5
        vix_change = 0.0

    # 2. Evaluate NIFTY 50 Intraday Structure
    nifty_df = _safe_get_ticker_df(raw, "^NSEI")
    if nifty_df.empty:
        try:
            nifty_raw = yf.download("^NSEI", period="5d", interval="1d", progress=False)
            if not nifty_raw.empty:
                nifty_df = nifty_raw.dropna()
        except Exception:
            pass

    col_n_close = "Close" if "Close" in nifty_df.columns else ("close" if "close" in nifty_df.columns else None)
    col_n_open = "Open" if "Open" in nifty_df.columns else ("open" if "open" in nifty_df.columns else None)

    if not nifty_df.empty and col_n_close:
        nifty_c = float(nifty_df[col_n_close].iloc[-1])
        nifty_day_open = float(nifty_df[col_n_open].iloc[0]) if col_n_open else nifty_c
        nifty_pct = round(((nifty_c - nifty_day_open) / nifty_day_open) * 100, 2) if nifty_day_open > 0 else 0.0
        nifty_ema20 = float(nifty_df[col_n_close].ewm(span=20, adjust=False).mean().iloc[-1]) if len(nifty_df) >= 20 else nifty_c
        nifty_trend = "BULLISH" if nifty_c >= nifty_ema20 else "BEARISH"
    else:
        nifty_c = 24500.0
        nifty_pct = 0.0
        nifty_trend = "NEUTRAL"

    # 3. Evaluate BANK NIFTY Structure
    bn_df = _safe_get_ticker_df(raw, "^NSEBANK")
    col_bn_close = "Close" if "Close" in bn_df.columns else ("close" if "close" in bn_df.columns else None)
    col_bn_open = "Open" if "Open" in bn_df.columns else ("open" if "open" in bn_df.columns else None)

    if not bn_df.empty and col_bn_close:
        bn_c = float(bn_df[col_bn_close].iloc[-1])
        bn_open = float(bn_df[col_bn_open].iloc[0]) if col_bn_open else bn_c
        bn_pct = round(((bn_c - bn_open) / bn_open) * 100, 2) if bn_open > 0 else 0.0
    else:
        bn_c = 51000.0
        bn_pct = 0.0

    # 4. Synthesize Regime Safety Verdict
    verdict = "PASS"
    flags = []

    # VIX Rules
    if vix_val >= 22.0:
        verdict = "BLOCK"
        flags.append(f"India VIX elevated at {vix_val:.2f} (>22.0). Extreme whipsaw risk.")
    elif vix_val >= 18.0:
        verdict = "CAUTION"
        flags.append(f"India VIX moderately high at {vix_val:.2f}. Reduce position exposure.")

    # Directional Conflict Check
    if candidate_side.upper() == "LONG":
        if nifty_pct < -0.85 and nifty_trend == "BEARISH":
            verdict = "BLOCK"
            flags.append(f"Market drag: NIFTY down {nifty_pct}% below intraday EMA20. Longs suppressed.")
        elif nifty_pct < -0.30:
            if verdict != "BLOCK":
                verdict = "CAUTION"
            flags.append(f"NIFTY is negative ({nifty_pct}%). Long breakout probabilities degraded.")
    elif candidate_side.upper() == "SHORT":
        if nifty_pct > 0.85 and nifty_trend == "BULLISH":
            verdict = "BLOCK"
            flags.append(f"Market tailwind: NIFTY up +{nifty_pct}% above intraday EMA20. Shorts suppressed.")
        elif nifty_pct > 0.30:
            if verdict != "BLOCK":
                verdict = "CAUTION"
            flags.append(f"NIFTY is positive (+{nifty_pct}%). Short breakout probabilities degraded.")

    reason = " | ".join(flags) if flags else f"Market aligned: NIFTY {nifty_pct:+,.2f}%, VIX {vix_val:.2f}."

    report = {
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "candidate_side": candidate_side.upper(),
        "verdict": verdict,
        "is_safe": verdict != "BLOCK",
        "reason": reason,
        "metrics": {
            "India VIX": round(vix_val, 2),
            "VIX Change (%)": f"{vix_change:+,.2f}%",
            "NIFTY 50 (LTP)": round(nifty_c, 2),
            "NIFTY Day Change (%)": f"{nifty_pct:+,.2f}%",
            "NIFTY Trend": nifty_trend,
            "BANK NIFTY Day Change (%)": f"{bn_pct:+,.2f}%"
        }
    }

    with open(REGIME_FILE, "w") as f:
        json.dump(report, f, indent=2)

    return report


if __name__ == "__main__":
    res = check_market_regime()
    print(json.dumps(res, indent=2))
