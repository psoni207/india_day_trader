"""
Phase 8: Quarterly Fundamentals & Balance Sheet Health Guard for NSE Equities.
Indian equivalent of day-trader-skill's SEC 10-Q XBRL fundamentals parser.
Extracts:
1. Quarterly Operating Margins & YoY Earnings Growth.
2. Solvency & Debt Ratios (Debt/Equity, Interest Coverage).
3. Return on Equity (ROE) & Return on Assets (ROA).
Assigns an Institutional Quality Grade and writes to trader/fundamentals_report.json.
"""

import os
import json
import datetime as dt
import yfinance as yf

STATE_DIR = "trader"
FUNDAMENTALS_FILE = os.path.join(STATE_DIR, "fundamentals_report.json")


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def check_stock_fundamentals(symbol: str) -> dict:
    """
    Extracts quarterly financial ratios and evaluates balance sheet health
    for any target NSE stock.
    """
    ensure_state_dir()
    clean_sym = symbol.upper().replace(".NS", "").strip()
    ticker_str = f"{clean_sym}.NS"

    try:
        tk = yf.Ticker(ticker_str)
        info = tk.info
    except Exception as e:
        return {
            "symbol": clean_sym,
            "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
            "status": "ERROR",
            "grade": "UNKNOWN",
            "summary": f"Could not fetch fundamentals for {clean_sym}: {e}"
        }

    # 1. Extract Core Health Metrics
    mkt_cap = info.get("marketCap", 0) / 1e7  # Converted to ₹ Crores
    operating_margin = round(info.get("operatingMargins", 0.0) * 100, 2)
    profit_margin = round(info.get("profitMargins", 0.0) * 100, 2)
    rev_growth = round(info.get("revenueGrowth", 0.0) * 100, 2)
    earnings_growth = round(info.get("earningsGrowth", 0.0) * 100, 2)
    debt_to_equity = round(info.get("debtToEquity", 0.0), 2)  # In percentage
    roe = round(info.get("returnOnEquity", 0.0) * 100, 2)
    trailing_pe = round(info.get("trailingPE", 0.0), 2)
    forward_pe = round(info.get("forwardPE", 0.0), 2)
    sector = info.get("sector", "Diversified")
    industry = info.get("industry", "General")

    # 2. Evaluate Institutional Solvency Grade
    risk_flags = []
    strengths = []

    # Financial firms (banks/NBFCs) naturally operate with high leverage, evaluate accordingly
    is_financial = "Financial" in sector or "Bank" in industry

    if not is_financial and debt_to_equity > 150.0:
        risk_flags.append(f"High Debt-to-Equity ({debt_to_equity}%)")
    elif not is_financial and debt_to_equity < 50.0 and debt_to_equity > 0:
        strengths.append(f"Low Debt / Strong Balance Sheet ({debt_to_equity}%)")

    if operating_margin < 5.0 and not is_financial:
        risk_flags.append(f"Thin Operating Margins ({operating_margin}%)")
    elif operating_margin >= 18.0:
        strengths.append(f"Robust Operating Margins ({operating_margin}%)")

    if rev_growth < -5.0:
        risk_flags.append(f"Negative Quarterly Revenue Growth ({rev_growth}%)")
    elif rev_growth >= 12.0:
        strengths.append(f"Strong Revenue Momentum (+{rev_growth}%)")

    if roe >= 15.0:
        strengths.append(f"Healthy ROE ({roe}%)")
    elif roe < 5.0 and roe != 0.0:
        risk_flags.append(f"Low Capital Efficiency (ROE {roe}%)")

    # Grade determination
    if len(risk_flags) == 0 and len(strengths) >= 2:
        grade = "GRADE A (INSTITUTIONAL PRIME)"
        verdict_color = "GREEN"
        summary = "Financially solid with strong margins and clean leverage. Excellent fundamental backing."
    elif len(risk_flags) <= 1:
        grade = "GRADE B (SOUND / ACCEPTABLE)"
        verdict_color = "BLUE"
        summary = "Standard corporate fundamentals with acceptable solvency for intraday setups."
    else:
        grade = "GRADE C (SPECULATIVE / DEBT RISK)"
        verdict_color = "RED"
        summary = f"Fundamental headwinds present ({', '.join(risk_flags)}). Trade only with strict risk discipline."

    report = {
        "symbol": clean_sym,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "sector": sector,
        "industry": industry,
        "market_cap_cr": round(mkt_cap, 2),
        "grade": grade,
        "verdict_color": verdict_color,
        "summary": summary,
        "strengths": strengths,
        "risk_flags": risk_flags,
        "metrics": {
            "Operating Margin (%)": f"{operating_margin}%",
            "Net Profit Margin (%)": f"{profit_margin}%",
            "Quarterly Revenue Growth (%)": f"{rev_growth}%",
            "Quarterly Earnings Growth (%)": f"{earnings_growth}%",
            "Debt-to-Equity (%)": f"{debt_to_equity}%"
            if not is_financial
            else "N/A (Bank/NBFC)",
            "Return on Equity (%)": f"{roe}%",
            "Trailing P/E": f"{trailing_pe:.2f}"
            if trailing_pe
            else "N/A",  # Cast to string
            "Forward P/E": f"{forward_pe:.2f}"
            if forward_pe
            else "N/A",  # Cast to string
        },
    }

    with open(FUNDAMENTALS_FILE, "w") as f:
        json.dump(report, f, indent=2)

    return report