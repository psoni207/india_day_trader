"""
AI Hedge Fund — Multi-Agent LLM Reasoning & Risk Debate Engine.
Inspired by virattt/ai-hedge-fund architecture.

Orchestrates an institutional investment committee:
1. Analytical Agents: Market Analyst, Fundamental Analyst, Technical Analyst, Sentiment Analyst.
2. Legendary Investor Personas: Warren Buffett, Charlie Munger, Cathie Wood, Michael Burry.
3. Risk Manager: Deterministic risk sizing, VaR, loss budget enforcement (NSE MIS / XM 1000:1).
4. Portfolio Manager (CIO): Arbitrates debate, synthesizes consensus, emits final BUY/SELL/HOLD decision.

Supports dual execution:
- Offline / Zero-API-Key Deterministic Quantitative Reasoning Engine (works out-of-the-box).
- Live LLM Multi-Agent Debate via OpenAI, Anthropic, Gemini, Groq, or local Ollama.
"""

import os
import json
import math
import datetime as dt
import pandas as pd
import numpy as np
import requests
import yfinance as yf

from regime_guard import check_market_regime
from fundamentals_nse import check_stock_fundamentals
from catalyst_guard import check_stock_catalysts
from smart_money import fetch_smart_money_activity
from risk_engine import calc_zerodha_charges, evaluate_and_size_trade
from crypto_signals import (
    fetch_live_crypto_ticker,
    fetch_crypto_klines,
    calculate_indicators as calculate_crypto_indicators
)
from crypto_tracker import (
    calculate_xm_margin,
    calculate_resilient_sizing,
    open_crypto_trade,
    load_crypto_config
)
from live_tracker import execute_trade_proposal, is_nse_market_open, load_executed_orders

STATE_DIR = "trader"
HEDGE_FUND_CONFIG_FILE = os.path.join(STATE_DIR, "ai_hedge_fund_config.json")
HEDGE_FUND_STATE_FILE = os.path.join(STATE_DIR, "ai_hedge_fund_state.json")
HEDGE_FUND_HISTORY_FILE = os.path.join(STATE_DIR, "ai_hedge_fund_history.json")

DEFAULT_CONFIG = {
    "llm_provider": "heuristic",  # "heuristic", "openai", "anthropic", "gemini", "groq", "ollama"
    "api_key": "",
    "model_name": "gpt-4o-mini",
    "ollama_endpoint": "http://localhost:11434",
    "active_personas": ["Warren Buffett", "Charlie Munger", "Cathie Wood", "Michael Burry"],
    "portfolio_capital": 100000.0,
    "max_loss_trade": 500.0,
    "leverage_mult": 1.5,
    "min_conviction_threshold": 60.0
}


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def load_hedge_fund_config() -> dict:
    ensure_state_dir()
    if os.path.exists(HEDGE_FUND_CONFIG_FILE):
        try:
            with open(HEDGE_FUND_CONFIG_FILE, "r") as f:
                cfg = json.load(f)
                merged = DEFAULT_CONFIG.copy()
                merged.update(cfg)
                return merged
        except Exception:
            return DEFAULT_CONFIG.copy()
    return DEFAULT_CONFIG.copy()


def save_hedge_fund_config(cfg: dict) -> None:
    ensure_state_dir()
    with open(HEDGE_FUND_CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)


def load_latest_committee_state() -> dict:
    ensure_state_dir()
    if os.path.exists(HEDGE_FUND_STATE_FILE):
        try:
            with open(HEDGE_FUND_STATE_FILE, "r") as f:
                data = json.load(f)
                # Strict Indian NSE Equity isolation: purge any legacy crypto payload
                if data.get("asset_class") == "CRYPTO_CFD" or "USD" in data.get("symbol", ""):
                    return {}
                return data
        except Exception:
            return {}
    return {}


def save_committee_state(state: dict) -> None:
    ensure_state_dir()
    with open(HEDGE_FUND_STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)

    # Append to permanent history
    hist = []
    if os.path.exists(HEDGE_FUND_HISTORY_FILE):
        try:
            with open(HEDGE_FUND_HISTORY_FILE, "r") as f:
                hist = json.load(f)
        except Exception:
            hist = []
    hist.append({
        "timestamp": state.get("timestamp"),
        "symbol": state.get("symbol"),
        "asset_class": state.get("asset_class"),
        "action": state.get("decision", {}).get("action"),
        "conviction": state.get("decision", {}).get("conviction_pct"),
        "net_score": state.get("decision", {}).get("net_score"),
        "entry_px": state.get("decision", {}).get("entry_px"),
        "allocated_capital": state.get("decision", {}).get("allocated_capital")
    })
    with open(HEDGE_FUND_HISTORY_FILE, "w") as f:
        json.dump(hist[-100:], f, indent=2)


# =====================================================================
# DATA INGESTION & DOSSIER COMPILER
# =====================================================================

def compile_asset_dossier(symbol: str) -> dict:
    """
    Ingests 360-degree technical, fundamental, catalyst, smart-money,
    and macro data for an NSE stock or Crypto asset.
    """
    sym = symbol.strip().upper()
    is_crypto = sym.startswith("BTC") or sym.startswith("ETH") or "USD" in sym or sym in ("SOL", "DOGE", "XRP")

    if is_crypto:
        raise ValueError(f"AI Hedge Fund & Safety Committee is strictly restricted to Indian NSE Equities. Symbol '{symbol}' is not permitted.")

    # NSE Equity
    clean_sym = sym.replace(".NS", "")
    ticker_ns = f"{clean_sym}.NS"

    # 1. Fetch live quotes & daily history
    ltp = 1000.0
    chg_pct = 0.0
    vwap_val = 1000.0
    atr_val = 15.0
    rsi_val = 52.0
    rvol = 1.2
    ema20 = 1000.0
    ema50 = 1000.0
    ema200 = 1000.0

    try:
        t = yf.Ticker(ticker_ns)
        hist = t.history(period="10d", interval="1d")
        if not hist.empty:
            ltp = float(hist["Close"].iloc[-1])
            prev_close = float(hist["Close"].iloc[-2]) if len(hist) > 1 else ltp
            chg_pct = round(((ltp - prev_close) / prev_close) * 100.0, 2)

            # Calculate ATR
            tr_list = []
            for i in range(1, len(hist)):
                h = hist["High"].iloc[i]
                l = hist["Low"].iloc[i]
                c_prev = hist["Close"].iloc[i - 1]
                tr_list.append(max(h - l, abs(h - c_prev), abs(l - c_prev)))
            if tr_list:
                atr_val = round(float(np.mean(tr_list[-5:])), 2)

            vol_mean = hist["Volume"].mean()
            if vol_mean > 0:
                rvol = round(float(hist["Volume"].iloc[-1] / vol_mean), 2)

        # Intraday 5m for VWAP & RSI
        df_intra = yf.download(ticker_ns, period="1d", interval="5m", progress=False)
        if not df_intra.empty and len(df_intra) >= 5:
            if isinstance(df_intra.columns, pd.MultiIndex):
                df_intra.columns = [c[0].lower() for c in df_intra.columns]
            else:
                df_intra.columns = [str(c).lower() for c in df_intra.columns]

            c_series = df_intra["close"]
            v_series = df_intra["volume"]
            tp = (df_intra["high"] + df_intra["low"] + c_series) / 3.0
            pv = tp * v_series
            if v_series.sum() > 0:
                vwap_val = round(float(pv.cumsum().iloc[-1] / v_series.cumsum().iloc[-1]), 2)

            delta = c_series.diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss.replace(0, np.nan)
            rsi_s = 100 - (100 / (1 + rs))
            if not rsi_s.dropna().empty:
                rsi_val = round(float(rsi_s.dropna().iloc[-1]), 1)
    except Exception:
        pass

    # 2. Guard reports
    fund_res = check_stock_fundamentals(clean_sym)
    cat_res = check_stock_catalysts(clean_sym)
    sm_res = fetch_smart_money_activity(clean_sym)
    reg_res = check_market_regime("LONG")

    f_metrics = fund_res.get("metrics", {})
    r_metrics = reg_res.get("metrics", {})

    return {
        "symbol": clean_sym,
        "asset_class": "NSE_EQUITY_MIS",
        "ltp": round(ltp, 2),
        "chg_24h_pct": chg_pct,
        "atr": atr_val,
        "rsi": rsi_val,
        "vwap": vwap_val,
        "rvol": rvol,
        "trend_status": "ABOVE_VWAP_BULLISH" if ltp >= vwap_val else "BELOW_VWAP_BEARISH",
        "fundamental_grade": fund_res.get("grade", "GRADE B"),
        "pe_ratio": f_metrics.get("pe_ratio", "N/A"),
        "operating_margin": f_metrics.get("operating_margin_pct", "N/A"),
        "debt_to_equity": f_metrics.get("debt_to_equity", "N/A"),
        "piotroski_score": f_metrics.get("piotroski_f_score", "N/A"),
        "catalyst_status": cat_res.get("verdict", "CLEAR"),
        "catalyst_notes": cat_res.get("summary", "No corporate earnings lockout scheduled."),
        "smart_money_sentiment": sm_res.get("sentiment", "NEUTRAL"),
        "smart_money_details": sm_res.get("assessment", "Normal retail and institutional trading mix."),
        "macro_vix": r_metrics.get("India VIX", 14.5),
        "macro_regime": reg_res.get("verdict", "PASS"),
        "leverage_spec": "5x MIS (15:15 IST Auto-Square-off)"
    }


# =====================================================================
# SPECIALIZED ANALYSTS (HEURISTIC QUANTITATIVE REASONING)
# =====================================================================

def analyze_market_macro(dossier: dict) -> dict:
    """Evaluates macro tide: VIX, regime, broad market risk."""
    vix = dossier.get("macro_vix", 14.5)
    regime = dossier.get("macro_regime", "PASS")
    
    score = 0
    if isinstance(vix, (int, float)):
        if vix < 13.0:
            score += 3
            vix_note = f"India VIX at {vix:.1f} signals quiet institutional liquidity and low systemic crash risk."
        elif vix <= 18.0:
            score += 1
            vix_note = f"India VIX at {vix:.1f} is in the normal trading band. Breakouts follow through cleanly."
        else:
            score -= 4
            vix_note = f"India VIX elevated at {vix:.1f}! High macro volatility risks sharp intraday reversals."
    else:
        vix_note = "Macro volatility benign."

    if regime == "PASS":
        score += 3
        reg_note = "NIFTY 50 broad market trend aligns with candidate direction."
    elif regime == "CAUTION":
        score -= 1
        reg_note = "Broad market trend is indecisive / diverging."
    else:
        score -= 5
        reg_note = "Broad market in sharp liquidation. Non-essential long breakouts blocked."

    return {
        "agent": "Market / Macro Analyst",
        "score": max(-10, min(10, score)),
        "stance": "BULLISH" if score > 1 else ("BEARISH" if score < -1 else "NEUTRAL"),
        "analysis": f"{vix_note} {reg_note}"
    }


def analyze_fundamentals(dossier: dict) -> dict:
    """Evaluates valuation, balance sheet health, Piotroski score."""
    if dossier.get("asset_class") == "CRYPTO_CFD":
        return {
            "agent": "Fundamental Analyst",
            "score": 2,
            "stance": "NEUTRAL",
            "analysis": "Crypto CFD is a zero-coupon digital asset. Valuation driven by spot network effects and ETF institutional inflows."
        }

    grade = dossier.get("fundamental_grade", "GRADE B")
    p_score = dossier.get("piotroski_score")
    pe = dossier.get("pe_ratio")
    op_margin = dossier.get("operating_margin")
    debt_eq = dossier.get("debt_to_equity")

    score = 0
    thesis = []

    if "GRADE A" in str(grade):
        score += 4
        thesis.append("Top-tier balance sheet solvency.")
    elif "GRADE C" in str(grade):
        score -= 4
        thesis.append("High debt / thin margin solvency drag.")

    if isinstance(p_score, (int, float)):
        if p_score >= 7:
            score += 3
            thesis.append(f"Piotroski F-Score ({p_score}/9) reflects stellar earnings quality and expanding asset turns.")
        elif p_score <= 3:
            score -= 3
            thesis.append(f"Piotroski F-Score ({p_score}/9) indicates deteriorating working capital.")

    if isinstance(op_margin, (int, float)):
        if op_margin > 15.0:
            score += 2
            thesis.append(f"Operating margin of {op_margin:.1f}% indicates pricing power.")
        elif op_margin < 5.0:
            score -= 2
            thesis.append(f"Compressed operating margin ({op_margin:.1f}%) leaves narrow margin of error.")

    if isinstance(debt_eq, (int, float)):
        if debt_eq < 0.5:
            score += 2
            thesis.append(f"Conservative leverage (Debt/Eq {debt_eq:.2f}).")
        elif debt_eq > 1.8:
            score -= 3
            thesis.append(f"High debt load (Debt/Eq {debt_eq:.2f}).")

    return {
        "agent": "Fundamental Analyst",
        "score": max(-10, min(10, score)),
        "stance": "BULLISH" if score > 1 else ("BEARISH" if score < -1 else "NEUTRAL"),
        "analysis": " ".join(thesis) if thesis else "Fundamentals meet baseline institutional criteria."
    }


def analyze_technicals(dossier: dict) -> dict:
    """Evaluates VWAP, momentum (RSI), moving average alignment, volume surges."""
    ltp = dossier.get("ltp", 1.0)
    vwap = dossier.get("vwap", ltp)
    rsi = dossier.get("rsi", 50.0)
    rvol = dossier.get("rvol", 1.0)
    trend = dossier.get("trend_status", "NEUTRAL")

    score = 0
    bullets = []

    # VWAP relationship
    if ltp >= vwap:
        pct_above = ((ltp - vwap) / vwap) * 100.0
        score += 3
        bullets.append(f"Trading +{pct_above:.2f}% above intraday VWAP (bulls in institutional control).")
    else:
        pct_below = ((vwap - ltp) / vwap) * 100.0
        score -= 3
        bullets.append(f"Trading -{pct_below:.2f}% below VWAP (bearish institutional distribution).")

    # Momentum (RSI)
    if 52.0 <= rsi <= 68.0:
        score += 3
        bullets.append(f"RSI at {rsi:.1f} shows pristine bullish momentum with ample room before overbought.")
    elif rsi > 72.0:
        score -= 2
        bullets.append(f"RSI at {rsi:.1f} is overextended (overbought exhaustion risk).")
    elif 32.0 <= rsi <= 48.0:
        score -= 2
        bullets.append(f"RSI at {rsi:.1f} indicates bearish downward momentum.")
    elif rsi < 28.0:
        score += 1
        bullets.append(f"RSI at {rsi:.1f} is severely oversold (potential mean-reversion snap).")

    # Volume Surge (RVOL)
    if rvol >= 1.5:
        score += 3
        bullets.append(f"Volume surge at {rvol:.2f}x average confirms institutional participation.")
    elif rvol < 0.9:
        score -= 2
        bullets.append(f"Low relative volume ({rvol:.2f}x) suggests lack of institutional follow-through.")

    if "STRONG_BULLISH" in trend:
        score += 2
        bullets.append("9/21/50 EMA moving average ribbon fully aligned bullish.")
    elif "STRONG_BEARISH" in trend:
        score -= 2
        bullets.append("9/21/50 EMA ribbon aligned bearish.")

    return {
        "agent": "Technical Analyst",
        "score": max(-10, min(10, score)),
        "stance": "BULLISH" if score > 1 else ("BEARISH" if score < -1 else "NEUTRAL"),
        "analysis": " ".join(bullets)
    }


def analyze_sentiment_and_smart_money(dossier: dict) -> dict:
    """Evaluates SEBI PIT insider filings, news catalysts, and institutional accumulation."""
    sm_sent = dossier.get("smart_money_sentiment", "NEUTRAL")
    cat_status = dossier.get("catalyst_status", "CLEAR")
    cat_notes = dossier.get("catalyst_notes", "")

    score = 0
    obs = []

    if "BULLISH" in sm_sent or "ACCUMULATION" in sm_sent:
        score += 4
        obs.append("Smart Money tracking flags clear institutional accumulation and promoter buying.")
    elif "BEARISH" in sm_sent or "DISTRIBUTION" in sm_sent:
        score -= 4
        obs.append("Smart Money tracking detects promoter / institutional selling pressure.")
    else:
        obs.append("Smart Money flows are balanced.")

    if cat_status == "BLOCK_EARNINGS":
        score -= 6
        obs.append("CRITICAL: Earnings release / board meeting scheduled within 48h. Extreme gap risk.")
    elif cat_status == "CLEAR":
        score += 2
        obs.append(f"Catalyst radar clear. {cat_notes}")

    return {
        "agent": "Sentiment & Smart Money Analyst",
        "score": max(-10, min(10, score)),
        "stance": "BULLISH" if score > 1 else ("BEARISH" if score < -1 else "NEUTRAL"),
        "analysis": " ".join(obs)
    }


# =====================================================================
# LEGENDARY INVESTOR PERSONAS (THE INVESTMENT COMMITTEE DEBATE)
# =====================================================================

def debate_warren_buffett(dossier: dict, analysts: list) -> dict:
    """Warren Buffett: Moat, solvency, durable economics, long-term discipline."""
    sym = dossier.get("symbol")
    op_margin = dossier.get("operating_margin")
    debt_eq = dossier.get("debt_to_equity")
    p_score = dossier.get("piotroski_score")
    is_crypto = dossier.get("asset_class") == "CRYPTO_CFD"

    if is_crypto:
        return {
            "persona": "Warren Buffett",
            "role": "Chairman & Value Anchor",
            "badge": "badge-short",
            "vote": "BEARISH",
            "conviction": 85,
            "core_quote": "Price is what you pay, value is what you get. Cryptocurrencies produce nothing.",
            "argument": (
                f"Bitcoin has no intrinsic productive capability; it doesn't deliver a dividend, earnings, or cash flows. "
                f"While traders speculate on {sym} at ${dossier.get('ltp', 0):,.2f}, I remain outside my circle of competence here. "
                f"I prefer businesses that produce tangible goods with unbreakable economic moats."
            )
        }

    # Evaluate equity
    is_solid = ("GRADE A" in str(dossier.get("fundamental_grade"))) or (isinstance(p_score, (int, float)) and p_score >= 6)
    is_low_debt = isinstance(debt_eq, (int, float)) and debt_eq < 0.8
    is_profitable = isinstance(op_margin, (int, float)) and op_margin > 12.0

    if is_solid and is_low_debt and is_profitable:
        vote = "BULLISH"
        conviction = 78
        badge = "badge-long"
        quote = "We look for businesses with durable competitive advantages run by able and honest managers."
        arg = (
            f"I like what I see in {sym}'s balance sheet. Operating margins of {op_margin}% and low debt-to-equity ({debt_eq}) "
            f"indicate a genuine economic moat. At ₹{dossier.get('ltp', 0):,.2f}, the business has the staying power to weather temporary economic storms."
        )
    elif not is_solid and (isinstance(debt_eq, (int, float)) and debt_eq > 1.5):
        vote = "BEARISH"
        conviction = 82
        badge = "badge-short"
        quote = "When you combine high leverage and uncertain earnings, you are playing Russian roulette."
        arg = (
            f"I cannot endorse {sym}. A debt-to-equity ratio of {debt_eq} creates unnecessary fragility. "
            f"When a company carries heavy debt obligations, even a small economic downturn puts the equity at severe risk."
        )
    else:
        vote = "NEUTRAL"
        conviction = 55
        badge = "badge-neutral"
        quote = "The stock market is a no-called-strike game. You don't have to swing at everything."
        arg = (
            f"{sym} appears fairly priced at ₹{dossier.get('ltp', 0):,.2f}, but does not offer the fat margin of safety "
            f"that Berkshire requires. I am content to sit on cash and wait for a truly fat pitch."
        )

    return {
        "persona": "Warren Buffett",
        "role": "Chairman & Value Anchor",
        "badge": badge,
        "vote": vote,
        "conviction": conviction,
        "core_quote": quote,
        "argument": arg
    }


def debate_charlie_munger(dossier: dict, analysts: list) -> dict:
    """Charlie Munger: Inversion, fee drag, structural hazards, avoiding stupidity."""
    sym = dossier.get("symbol")
    cat_status = dossier.get("catalyst_status")
    rvol = dossier.get("rvol", 1.0)
    rsi = dossier.get("rsi", 50.0)

    # Charlie inverts
    if cat_status == "BLOCK_EARNINGS":
        return {
            "persona": "Charlie Munger",
            "role": "Vice Chairman & Chief Inversionist",
            "badge": "badge-short",
            "vote": "BEARISH",
            "conviction": 90,
            "core_quote": "Invert, always invert. All I want to know is where I'm going to die so I'll never go there.",
            "argument": (
                f"Entering {sym} right in front of scheduled corporate earnings is pure idiocy. "
                f"You have no edge over the market when an unpredictable headline can gap down 8% against your stop. Pass immediately."
            )
        }

    if rsi > 75.0:
        return {
            "persona": "Charlie Munger",
            "role": "Vice Chairman & Chief Inversionist",
            "badge": "badge-short",
            "vote": "BEARISH",
            "conviction": 80,
            "core_quote": "Acknowledging what you don't know is the dawning of wisdom. Greed is a dreadful compass.",
            "argument": (
                f"{sym} is screamingly overbought with RSI at {rsi:.1f}. Chasing a parabolic move is how amateur retail traders "
                f"transfer their capital to market makers. Never buy at the top of a speculative mania."
            )
        }

    tech_score = next((a["score"] for a in analysts if a["agent"] == "Technical Analyst"), 0)
    fund_score = next((a["score"] for a in analysts if a["agent"] == "Fundamental Analyst"), 0)

    if tech_score >= 3 and fund_score >= 2:
        return {
            "persona": "Charlie Munger",
            "role": "Vice Chairman & Chief Inversionist",
            "badge": "badge-long",
            "vote": "BULLISH",
            "conviction": 74,
            "core_quote": "A great business at a fair price is superior to a fair business at a great price.",
            "argument": (
                f"I have inverted the proposition for {sym}. What could kill us here? Insolvency risk is muted, "
                f"technical momentum is backed by genuine volume ({rvol:.2f}x), and we have a strict ₹500 stop loss. "
                f"The math is rational; this idea earns my blessing."
            )
        }
    else:
        return {
            "persona": "Charlie Munger",
            "role": "Vice Chairman & Chief Inversionist",
            "badge": "badge-neutral",
            "vote": "NEUTRAL",
            "conviction": 60,
            "core_quote": "It is remarkable how much long-term advantage people have gotten by trying to be consistently not stupid.",
            "argument": (
                f"{sym} has too many conflicting signals. Trading fees, statutory STT friction, and uncertain direction "
                f"turn this into a coin toss. If you don't have high conviction, doing nothing is the intelligent decision."
            )
        }


def debate_cathie_wood(dossier: dict, analysts: list) -> dict:
    """Cathie Wood: Disruptive innovation, momentum adoption, aggressive growth."""
    sym = dossier.get("symbol")
    is_crypto = dossier.get("asset_class") == "CRYPTO_CFD"
    rvol = dossier.get("rvol", 1.0)
    rsi = dossier.get("rsi", 50.0)
    ltp = dossier.get("ltp", 1.0)
    vwap = dossier.get("vwap", ltp)

    if is_crypto:
        if ltp >= vwap:
            return {
                "persona": "Cathie Wood",
                "role": "Innovation & Growth Champion",
                "badge": "badge-long",
                "vote": "BULLISH",
                "conviction": 92,
                "core_quote": "Bitcoin is the premier monetary network of the digital age with exponential adoption.",
                "argument": (
                    f"BTC is breaking out above VWAP (${vwap:,.2f})! Global spot ETF institutional flows and layer-2 adoption "
                    f"are creating a supply-side squeeze. Any dip toward ${dossier.get('ema21', ltp):,.2f} is an aggressive accumulation zone."
                )
            }
        else:
            return {
                "persona": "Cathie Wood",
                "role": "Innovation & Growth Champion",
                "badge": "badge-neutral",
                "vote": "NEUTRAL",
                "conviction": 65,
                "core_quote": "Volatility is the price we pay for extraordinary long-term innovation returns.",
                "argument": (
                    f"BTC is temporarily below short-term VWAP (${vwap:,.2f}), signaling tactical consolidation. "
                    f"Long-term thesis remains parabolic, but we should await a clean reclaim before adding leverage."
                )
            }

    # Equity
    if ltp >= vwap and rvol >= 1.25 and rsi >= 50.0:
        return {
            "persona": "Cathie Wood",
            "role": "Innovation & Growth Champion",
            "badge": "badge-long",
            "vote": "BULLISH",
            "conviction": 84,
            "core_quote": "We invest in companies that are changing the world and accelerating adoption curves.",
            "argument": (
                f"{sym} is displaying textbook breakout characteristics! RVOL of {rvol:.2f}x indicates institutions are bidding aggressively "
                f"above VWAP (₹{vwap:.2f}). Traditional valuation models miss the operating leverage. This is an immediate buy."
            )
        }
    elif ltp < vwap:
        return {
            "persona": "Cathie Wood",
            "role": "Innovation & Growth Champion",
            "badge": "badge-short",
            "vote": "BEARISH",
            "conviction": 70,
            "core_quote": "When market participants lose momentum, capital rotates toward superior innovation leaders.",
            "argument": (
                f"{sym} is trapped below its VWAP (₹{vwap:.2f}). Momentum is deteriorating; capital should be deployed into "
                f"stocks exhibiting relative strength rather than bottom-fishing a lagging tape."
            )
        }
    else:
        return {
            "persona": "Cathie Wood",
            "role": "Innovation & Growth Champion",
            "badge": "badge-neutral",
            "vote": "NEUTRAL",
            "conviction": 50,
            "core_quote": "Without conviction in exponential growth, we preserve capital for high-velocity setups.",
            "argument": f"{sym} is consolidating in a neutral range. We require a decisive volume surge to participate."
        }


def debate_michael_burry(dossier: dict, analysts: list) -> dict:
    """Michael Burry: Contrarian, deep value, detecting bubbles, asymmetric downside."""
    sym = dossier.get("symbol")
    rsi = dossier.get("rsi", 50.0)
    pe = dossier.get("pe_ratio")
    debt_eq = dossier.get("debt_to_equity")
    ltp = dossier.get("ltp", 1.0)
    vwap = dossier.get("vwap", ltp)

    # Burry searches for vulnerabilities
    if rsi >= 70.0:
        return {
            "persona": "Michael Burry",
            "role": "Contrarian & Asymmetric Risk Specialist",
            "badge": "badge-short",
            "vote": "BEARISH",
            "conviction": 88,
            "core_quote": "I look for asymmetric setups where the market is blind to impending mean reversion.",
            "argument": (
                f"{sym} is exhibiting classic exhaustion euphoria with RSI at {rsi:.1f}. "
                f"The crowd is chasing a momentum breakout at ₹{ltp:.2f}, while smart money is quietly distributing into liquidity. "
                f"This offers a high-probability mean-reversion short back toward VWAP (₹{vwap:.2f})."
            )
        }

    if isinstance(pe, (int, float)) and pe > 65.0:
        return {
            "persona": "Michael Burry",
            "role": "Contrarian & Asymmetric Risk Specialist",
            "badge": "badge-short",
            "vote": "BEARISH",
            "conviction": 81,
            "core_quote": "Valuation always matters. Multiples expand in fantasy and contract in reality.",
            "argument": (
                f"{sym} trades at an absurd P/E of {pe:.1f}x with Debt/Equity at {debt_eq}. "
                f"Market optimism has priced in perfection. Any minor earnings miss will trigger a violent re-rating. Stay short or stay away."
            )
        }

    if ltp < vwap and rsi <= 45.0:
        return {
            "persona": "Michael Burry",
            "role": "Contrarian & Asymmetric Risk Specialist",
            "badge": "badge-short",
            "vote": "BEARISH",
            "conviction": 76,
            "core_quote": "The trend has broken; institutions are unwinding inventory.",
            "argument": f"{sym} failed to hold VWAP (₹{vwap:.2f}). Liquidity is drying up on bids; path of least resistance is lower."
        }

    return {
        "persona": "Michael Burry",
        "role": "Contrarian & Asymmetric Risk Specialist",
        "badge": "badge-neutral",
        "vote": "NEUTRAL",
        "conviction": 55,
        "core_quote": "If there is no asymmetric payout structure, I do not gamble.",
        "argument": f"{sym} is currently priced within historical statistical parameters. No extreme mispricing detected."
    }


# =====================================================================
# RISK MANAGEMENT NODE (DETERMINISTIC GUARDRAILS)
# =====================================================================

def evaluate_hedge_fund_risk(dossier: dict, consensus_direction: str, capital: float, max_loss: float, leverage_mult: float) -> dict:
    """
    Computes strict risk-adjusted sizing, stop loss, targets,
    and enforces maximum allowable portfolio exposure.
    """
    ltp = dossier.get("ltp", 1.0)
    atr = dossier.get("atr", max(0.5, ltp * 0.015))
    is_crypto = dossier.get("asset_class") == "CRYPTO_CFD"

    if consensus_direction == "BUY (LONG)":
        side = "LONG"
    elif consensus_direction == "SELL (SHORT)":
        side = "SHORT"
    else:
        side = "FLAT"

    if side == "FLAT":
        return {
            "risk_verdict": "RISK_APPROVED",
            "action": "HOLD / SIT OUT",
            "recommended_qty": 0,
            "allocated_capital": 0.0,
            "entry_px": ltp,
            "stop_px": ltp,
            "tp1_px": ltp,
            "tp2_px": ltp,
            "planned_net_risk": 0.0,
            "risk_notes": "No capital deployed while committee is in HOLD / observation status."
        }

    if is_crypto:
        # XM Crypto sizing: use 0.05 micro-lots or calculate resilient
        res_plan = calculate_resilient_sizing(
            capital_inr=capital,
            target_profit_inr=1500.0,
            trade_style="intraday_momentum",
            ltp=ltp,
            leverage=1000
        )
        lots = res_plan.get("recommended_lots", 0.05)
        sl_dist = res_plan.get("sl_distance_usd", atr * 1.5)
        tp1_dist = res_plan.get("tp1_distance_usd", sl_dist * 1.2)
        tp2_dist = res_plan.get("tp2_distance_usd", sl_dist * 2.0)

        if side == "LONG":
            stop_px = round(ltp - sl_dist, 2)
            tp1_px = round(ltp + tp1_dist, 2)
            tp2_px = round(ltp + tp2_dist, 2)
        else:
            stop_px = round(ltp + sl_dist, 2)
            tp1_px = round(ltp - tp1_dist, 2)
            tp2_px = round(ltp - tp2_dist, 2)

        margin_req = (lots * ltp) / 1000.0
        return {
            "risk_verdict": "RISK_APPROVED",
            "action": side,
            "recommended_qty": lots,
            "leverage": 1000,
            "allocated_capital": round(margin_req, 2),
            "allocated_currency": "USD",
            "entry_px": round(ltp, 2),
            "stop_px": stop_px,
            "tp1_px": tp1_px,
            "tp2_px": tp2_px,
            "planned_net_risk": round(res_plan.get("max_risk_inr", 400.0), 2),
            "risk_reward_ratio": round(tp2_dist / max(1.0, sl_dist), 2),
            "risk_notes": f"XM 1000:1 leverage buffer of ${res_plan.get('liquidation_buffer_usd', 0):,.0f} protects against whipsaws."
        }

    else:
        # Indian NSE Equity: Enforce strict risk engine sizing
        sl_distance = max(ltp * 0.0035, atr * 0.9)  # Minimum 0.35% or 0.9x ATR
        if side == "LONG":
            stop_px = round(ltp - sl_distance, 2)
            target_px = round(ltp + (sl_distance * 2.0), 2)
            tp1_px = round(ltp + (sl_distance * 1.2), 2)
        else:
            stop_px = round(ltp + sl_distance, 2)
            target_px = round(ltp - (sl_distance * 2.0), 2)
            tp1_px = round(ltp - (sl_distance * 1.2), 2)

        max_capital_exposure = capital * leverage_mult
        max_qty_by_capital = math.floor(max_capital_exposure / ltp)
        est_price_risk = max(100.0, max_loss - 100.0)
        qty = min(max_qty_by_capital, math.floor(est_price_risk / sl_distance))

        actual_charges = 0.0
        while qty > 0:
            actual_charges = calc_zerodha_charges(ltp, stop_px, qty)
            total_planned_loss = (sl_distance * qty) + actual_charges
            if total_planned_loss <= max_loss:
                break
            qty -= 1

        if qty >= 1:
            planned_net_risk = round((sl_distance * qty) + actual_charges, 2)
            exposure = round(ltp * qty, 2)
            target_charges = calc_zerodha_charges(ltp, target_px, qty)
            gross_reward = (target_px - ltp if side == "LONG" else ltp - target_px) * qty
            net_reward = gross_reward - target_charges
            rr_ratio = round(net_reward / planned_net_risk, 2) if planned_net_risk > 0 else 2.0

            return {
                "risk_verdict": "RISK_APPROVED",
                "action": side,
                "recommended_qty": qty,
                "allocated_capital": exposure,
                "allocated_currency": "INR",
                "entry_px": round(ltp, 2),
                "stop_px": round(stop_px, 2),
                "tp1_px": round(tp1_px, 2),
                "tp2_px": round(target_px, 2),
                "planned_net_risk": planned_net_risk,
                "est_charges": round(actual_charges, 2),
                "risk_reward_ratio": rr_ratio,
                "risk_notes": f"Sized to strictly cap total post-fee loss at ₹{planned_net_risk:.2f} (includes ₹{actual_charges:.2f} Zerodha fees)."
            }
        else:
            return {
                "risk_verdict": "RISK_REJECTED",
                "action": "HOLD / SIT OUT",
                "recommended_qty": 0,
                "allocated_capital": 0.0,
                "allocated_currency": "INR",
                "entry_px": round(ltp, 2),
                "stop_px": round(stop_px, 2),
                "tp1_px": round(tp1_px, 2),
                "tp2_px": round(target_px, 2),
                "planned_net_risk": 0.0,
                "est_charges": 0.0,
                "risk_reward_ratio": 0.0,
                "risk_notes": f"Stop distance (₹{sl_distance:.2f}) too wide to size even 1 share within the ₹{max_loss:.0f} loss cap."
            }


# =====================================================================
# PORTFOLIO MANAGER NODE (CONSENSUS SYNTHESIZER & ARBITRATOR)
# =====================================================================

def synthesize_committee_consensus(dossier: dict, analysts: list, personas: list, risk_report: dict) -> dict:
    """
    Synthesizes analyst scores and legendary persona debates,
    reconciles contradictions, and outputs the final CIO decision.
    """
    sym = dossier.get("symbol")
    total_analyst_score = sum(a["score"] for a in analysts)  # -40 to +40

    # Count persona votes
    bull_votes = [p for p in personas if p["vote"] == "BULLISH"]
    bear_votes = [p for p in personas if p["vote"] == "BEARISH"]
    neut_votes = [p for p in personas if p["vote"] == "NEUTRAL"]

    persona_score = (len(bull_votes) * 15) - (len(bear_votes) * 15)  # -60 to +60
    net_committee_score = total_analyst_score + persona_score  # -100 to +100

    # Adjudication
    if net_committee_score >= 25 and len(bull_votes) >= 2 and len(bear_votes) <= 1:
        raw_decision = "BUY (LONG)"
        conviction = min(96, int(50 + (net_committee_score * 0.46)))
    elif net_committee_score <= -25 and len(bear_votes) >= 2 and len(bull_votes) <= 1:
        raw_decision = "SELL (SHORT)"
        conviction = min(96, int(50 + (abs(net_committee_score) * 0.46)))
    else:
        raw_decision = "HOLD / SIT OUT"
        conviction = max(30, int(100 - abs(net_committee_score)))

    # Re-evaluate with Risk Manager
    final_action = raw_decision
    if risk_report.get("risk_verdict") != "RISK_APPROVED":
        final_action = "HOLD / SIT OUT"
        risk_veto = "Risk Manager vetoed execution due to excessive drawdown or insufficient R:R multiple."
    else:
        risk_veto = None

    # Identify Dissent Overridden
    dissent_text = "No material dissent; committee reached strong consensus."
    if final_action == "BUY (LONG)" and bear_votes:
        dissenters = ", ".join([b["persona"] for b in bear_votes])
        dissent_text = f"Overrode skepticism from {dissenters}: Technical VWAP reclaim and favorable risk-reward outweigh conservative margin concerns."
    elif final_action == "SELL (SHORT)" and bull_votes:
        dissenters = ", ".join([b["persona"] for b in bull_votes])
        dissent_text = f"Overrode bullish thesis from {dissenters}: Overbought technicals and deteriorating fundamental momentum require capital preservation."
    elif final_action == "HOLD / SIT OUT":
        dissent_text = f"Divided committee ({len(bull_votes)} Bullish vs {len(bear_votes)} Bearish). Fiduciary duty mandates sitting out."

    # Generate Executive Summary
    exec_summary = (
        f"The Investment Committee concluded deliberations on {sym} with a Net Conviction Score of {net_committee_score:+d}/100. "
        f"Vote breakdown: {len(bull_votes)} Bullish, {len(bear_votes)} Bearish, {len(neut_votes)} Neutral. "
        f"Final Consensus Action: **{final_action}** (Conviction: {conviction}%). "
    )
    if risk_veto:
        exec_summary += f" [RISK OVERRIDE: {risk_veto}]"

    # Assemble structured transcript
    transcript = []
    
    # Analysts intro
    transcript.append({
        "speaker": "Chief Analyst Desk",
        "role": "Data Ingestion & Multi-Discipline Review",
        "badge": "badge-info",
        "sentiment": "NEUTRAL",
        "text": f"Dossier ready for {sym}. Technical Score: {next((a['score'] for a in analysts if a['agent'] == 'Technical Analyst'), 0):+d}/10, Fundamental Score: {next((a['score'] for a in analysts if a['agent'] == 'Fundamental Analyst'), 0):+d}/10, Macro VIX: {dossier.get('macro_vix')}."
    })

    # Persona debates
    for p in personas:
        transcript.append({
            "speaker": p["persona"],
            "role": p["role"],
            "badge": p["badge"],
            "sentiment": p["vote"],
            "text": f"\"{p['core_quote']}\" — {p['argument']}"
        })

    # Risk Manager
    transcript.append({
        "speaker": "Risk Manager",
        "role": "Quantitative Risk & Position Sizing",
        "badge": "badge-neutral",
        "sentiment": "APPROVED" if risk_report.get("risk_verdict") == "RISK_APPROVED" else "VETOED",
        "text": f"{risk_report.get('risk_notes', '')} Recommendation: {risk_report.get('recommended_qty')} units @ ₹{risk_report.get('entry_px', 0):,.2f} | Stop: ₹{risk_report.get('stop_px', 0):,.2f} | Target: ₹{risk_report.get('tp2_px', 0):,.2f}."
    })

    # Portfolio Manager
    transcript.append({
        "speaker": "Portfolio Manager (CIO)",
        "role": "Investment Committee Chairman & Final Arbitrator",
        "badge": "badge-long" if "BUY" in final_action else ("badge-short" if "SELL" in final_action else "badge-neutral"),
        "sentiment": final_action,
        "text": f"Consensus Order: {final_action}. {dissent_text} Executive Directive: {exec_summary}"
    })

    return {
        "action": final_action,
        "conviction_pct": conviction,
        "net_score": net_committee_score,
        "vote_counts": {
            "bullish": len(bull_votes),
            "bearish": len(bear_votes),
            "neutral": len(neut_votes)
        },
        "entry_px": risk_report.get("entry_px"),
        "stop_px": risk_report.get("stop_px"),
        "tp1_px": risk_report.get("tp1_px"),
        "tp2_px": risk_report.get("tp2_px"),
        "recommended_qty": risk_report.get("recommended_qty"),
        "allocated_capital": risk_report.get("allocated_capital"),
        "allocated_currency": risk_report.get("allocated_currency", "INR"),
        "planned_net_risk": risk_report.get("planned_net_risk"),
        "risk_reward_ratio": risk_report.get("risk_reward_ratio"),
        "dissent_overridden": dissent_text,
        "executive_summary": exec_summary,
        "transcript": transcript
    }


# =====================================================================
# LIVE LLM CALLER (OPENAI, ANTHROPIC, GEMINI, GROQ, OLLAMA)
# =====================================================================

def call_live_llm_committee(dossier: dict, analysts: list, config: dict) -> dict:
    """
    Invokes external LLM to generate dynamic persona debate and consensus.
    Falls back cleanly to heuristic reasoning if API call fails or is unconfigured.
    """
    provider = config.get("llm_provider", "heuristic")
    api_key = config.get("api_key", "").strip()

    if provider == "heuristic" or not api_key:
        return {}

    system_prompt = (
        "You are simulating the institutional investment committee from virattt/ai-hedge-fund. "
        "The committee consists of 4 legendary investor personas:\n"
        "1. Warren Buffett (Value, Moat, High ROIC, Circle of Competence)\n"
        "2. Charlie Munger (Inversion, Avoiding Stupidity, Highlighting Hazards & Fee Drag)\n"
        "3. Cathie Wood (Disruptive Innovation, Momentum, Exponential Adoption Curves)\n"
        "4. Michael Burry (Contrarian Short Asymmetry, Bubble Diagnostics, Deep Value)\n"
        "Followed by the Risk Manager and Portfolio Manager (CIO).\n"
        "Respond ONLY with a valid JSON object matching this schema:\n"
        "{\n"
        "  \"buffett_vote\": \"BULLISH\" | \"BEARISH\" | \"NEUTRAL\",\n"
        "  \"buffett_quote\": string,\n"
        "  \"buffett_argument\": string,\n"
        "  \"munger_vote\": \"BULLISH\" | \"BEARISH\" | \"NEUTRAL\",\n"
        "  \"munger_quote\": string,\n"
        "  \"munger_argument\": string,\n"
        "  \"wood_vote\": \"BULLISH\" | \"BEARISH\" | \"NEUTRAL\",\n"
        "  \"wood_quote\": string,\n"
        "  \"wood_argument\": string,\n"
        "  \"burry_vote\": \"BULLISH\" | \"BEARISH\" | \"NEUTRAL\",\n"
        "  \"burry_quote\": string,\n"
        "  \"burry_argument\": string,\n"
        "  \"pm_action\": \"BUY (LONG)\" | \"SELL (SHORT)\" | \"HOLD / SIT OUT\",\n"
        "  \"pm_conviction_pct\": number (0-100),\n"
        "  \"pm_synthesis\": string\n"
        "}"
    )

    user_content = f"Evaluate this live asset dossier and debate the trade:\n\n{json.dumps(dossier, indent=2)}"

    try:
        if provider == "openai" or provider == "groq":
            base_url = "https://api.openai.com/v1/chat/completions" if provider == "openai" else "https://api.groq.com/openai/v1/chat/completions"
            model = config.get("model_name", "gpt-4o-mini" if provider == "openai" else "llama-3.3-70b-versatile")
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                "temperature": 0.3,
                "response_format": {"type": "json_object"}
            }
            resp = requests.post(base_url, headers=headers, json=payload, timeout=25)
            if resp.status_code == 200:
                raw_json = resp.json()["choices"][0]["message"]["content"]
                return json.loads(raw_json)

        elif provider == "anthropic":
            model = config.get("model_name", "claude-3-5-haiku-20241022")
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "max_tokens": 1500,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_content}]
            }
            resp = requests.post("https://api.anthropic.com/v1/messages", headers=headers, json=payload, timeout=25)
            if resp.status_code == 200:
                text = resp.json()["content"][0]["text"]
                return json.loads(text[text.find("{"):text.rfind("}") + 1])

        elif provider == "gemini":
            model = config.get("model_name", "gemini-2.0-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            payload = {
                "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_content}"}]}],
                "generationConfig": {"response_mime_type": "application/json", "temperature": 0.3}
            }
            resp = requests.post(url, json=payload, timeout=25)
            if resp.status_code == 200:
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text)

        elif provider == "ollama":
            endpoint = config.get("ollama_endpoint", "http://localhost:11434").rstrip("/")
            model = config.get("model_name", "llama3")
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                "format": "json",
                "stream": False
            }
            resp = requests.post(f"{endpoint}/api/chat", json=payload, timeout=30)
            if resp.status_code == 200:
                return json.loads(resp.json()["message"]["content"])

    except Exception:
        pass

    return {}


# =====================================================================
# FULL COMMITTEE PIPELINE ORCHESTRATION
# =====================================================================

def run_ai_hedge_fund_pipeline(symbol: str) -> dict:
    """
    Main entry point: Executes end-to-end multi-agent committee reasoning.
    """
    cfg = load_hedge_fund_config()
    capital = float(cfg.get("portfolio_capital", 100000.0))
    max_loss = float(cfg.get("max_loss_trade", 500.0))
    leverage_mult = float(cfg.get("leverage_mult", 1.5))

    # 1. Ingest asset dossier
    dossier = compile_asset_dossier(symbol)

    # 2. Run 4 Analytical Agents
    m_analyst = analyze_market_macro(dossier)
    f_analyst = analyze_fundamentals(dossier)
    t_analyst = analyze_technicals(dossier)
    s_analyst = analyze_sentiment_and_smart_money(dossier)
    analysts = [m_analyst, f_analyst, t_analyst, s_analyst]

    # 3. Check for Live LLM invocation
    llm_resp = call_live_llm_committee(dossier, analysts, cfg)

    # 4. Investor Personas Deliberation
    if llm_resp:
        # Map LLM outputs into structured personas
        p_buffett = {
            "persona": "Warren Buffett",
            "role": "Chairman & Value Anchor",
            "badge": "badge-long" if llm_resp.get("buffett_vote") == "BULLISH" else ("badge-short" if llm_resp.get("buffett_vote") == "BEARISH" else "badge-neutral"),
            "vote": llm_resp.get("buffett_vote", "NEUTRAL"),
            "conviction": 80,
            "core_quote": llm_resp.get("buffett_quote", "Price is what you pay, value is what you get."),
            "argument": llm_resp.get("buffett_argument", "")
        }
        p_munger = {
            "persona": "Charlie Munger",
            "role": "Vice Chairman & Chief Inversionist",
            "badge": "badge-long" if llm_resp.get("munger_vote") == "BULLISH" else ("badge-short" if llm_resp.get("munger_vote") == "BEARISH" else "badge-neutral"),
            "vote": llm_resp.get("munger_vote", "NEUTRAL"),
            "conviction": 80,
            "core_quote": llm_resp.get("munger_quote", "Invert, always invert."),
            "argument": llm_resp.get("munger_argument", "")
        }
        p_wood = {
            "persona": "Cathie Wood",
            "role": "Innovation & Growth Champion",
            "badge": "badge-long" if llm_resp.get("wood_vote") == "BULLISH" else ("badge-short" if llm_resp.get("wood_vote") == "BEARISH" else "badge-neutral"),
            "vote": llm_resp.get("wood_vote", "NEUTRAL"),
            "conviction": 85,
            "core_quote": llm_resp.get("wood_quote", "Exponential growth and adoption curves."),
            "argument": llm_resp.get("wood_argument", "")
        }
        p_burry = {
            "persona": "Michael Burry",
            "role": "Contrarian & Asymmetric Risk Specialist",
            "badge": "badge-long" if llm_resp.get("burry_vote") == "BULLISH" else ("badge-short" if llm_resp.get("burry_vote") == "BEARISH" else "badge-neutral"),
            "vote": llm_resp.get("burry_vote", "NEUTRAL"),
            "conviction": 80,
            "core_quote": llm_resp.get("burry_quote", "Valuation and downside asymmetry always matter."),
            "argument": llm_resp.get("burry_argument", "")
        }
    else:
        # Autonomous Quantitative Personas
        p_buffett = debate_warren_buffett(dossier, analysts)
        p_munger = debate_charlie_munger(dossier, analysts)
        p_wood = debate_cathie_wood(dossier, analysts)
        p_burry = debate_michael_burry(dossier, analysts)

    personas = [p_buffett, p_munger, p_wood, p_burry]

    # Preliminary direction estimation for Risk Manager
    bull_count = sum(1 for p in personas if p["vote"] == "BULLISH")
    bear_count = sum(1 for p in personas if p["vote"] == "BEARISH")
    if bull_count > bear_count:
        prelim_dir = "BUY (LONG)"
    elif bear_count > bull_count:
        prelim_dir = "SELL (SHORT)"
    else:
        prelim_dir = "HOLD / SIT OUT"

    # 5. Risk Management Evaluation
    risk_report = evaluate_hedge_fund_risk(
        dossier=dossier,
        consensus_direction=prelim_dir,
        capital=capital,
        max_loss=max_loss,
        leverage_mult=leverage_mult
    )

    # 6. Portfolio Manager (Consensus Arbitrator & CIO)
    decision = synthesize_committee_consensus(dossier, analysts, personas, risk_report)

    output = {
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "symbol": dossier["symbol"],
        "asset_class": dossier["asset_class"],
        "dossier": dossier,
        "analysts": analysts,
        "personas": personas,
        "risk_report": risk_report,
        "decision": decision,
        "execution_mode": f"Live LLM ({cfg['llm_provider']})" if llm_resp else "Autonomous Quantitative Personas"
    }

    save_committee_state(output)
    return output


# =====================================================================
# EXECUTION BRIDGE (1-CLICK BROKER / MONITOR INTEGRATION)
# =====================================================================

def execute_committee_order(committee_data: dict) -> dict:
    """
    Bridges an approved committee decision directly into the Live Trading Desk
    (for NSE cash equities) or 24/7 Crypto Terminal (for Crypto CFD).
    """
    decision = committee_data.get("decision", {})
    action = decision.get("action")
    if "HOLD" in action or not decision.get("recommended_qty"):
        return {"success": False, "message": "Cannot execute order while committee action is HOLD."}

    dossier = committee_data.get("dossier", {})
    sym = dossier.get("symbol")
    asset_class = dossier.get("asset_class")
    side = "LONG" if "BUY" in action else "SHORT"

    if asset_class == "CRYPTO_CFD":
        # Execute in Crypto Desk
        t = open_crypto_trade(
            symbol=sym,
            side=side,
            entry_px=float(decision["entry_px"]),
            stop_px=float(decision["stop_px"]),
            tp1_px=float(decision["tp1_px"]),
            tp2_px=float(decision["tp2_px"]),
            lots=float(decision["recommended_qty"]),
            leverage=1000,
            trigger_reason=f"AI Hedge Fund Consensus ({decision.get('conviction_pct')}% Conviction | {committee_data.get('execution_mode')})"
        )
        return {
            "success": True,
            "order_id": t.get("trade_id"),
            "target_desk": "24/7 Crypto Terminal",
            "message": f"Position {t.get('trade_id')} opened for {sym} ({t.get('lots')} BTC tokens)!"
        }

    else:
        # Execute in NSE Equity Desk
        prop = {
            "symbol": sym,
            "side": side,
            "entry_px": float(decision["entry_px"]),
            "stop_px": float(decision["stop_px"]),
            "tp1_px": float(decision["tp1_px"]),
            "target_px": float(decision["tp2_px"]),
            "qty": int(decision["recommended_qty"]),
            "planned_net_risk": float(decision.get("planned_net_risk", 500.0)),
            "est_charges": float(decision.get("est_charges", 70.0)),
            "conviction_score": round(decision.get("conviction_pct", 75.0) / 100.0, 2),
            "setup": f"AI Hedge Fund ({decision.get('conviction_pct')}% Conviction)"
        }
        ticket = execute_trade_proposal(
            proposal=prop,
            trigger_reason=f"AI Hedge Fund Committee Directive ({committee_data.get('execution_mode')})",
            enforce_market_hours=True
        )
        if ticket.get("trade_status") == "OPEN":
            return {
                "success": True,
                "order_id": ticket.get("order_id"),
                "target_desk": "Live Trading Desk",
                "message": f"Order {ticket.get('order_id')} registered in Live Tracker for {sym} ({prop['qty']} shares)!"
            }
        else:
            return {
                "success": False,
                "message": ticket.get("message", "Order execution blocked by market hours or safety guards.")
            }
