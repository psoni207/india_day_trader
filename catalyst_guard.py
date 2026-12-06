"""
Phase 5: Catalyst & Earnings Guard for NSE Equities.
Queries SEBI Regulation 30 filings and financial news to verify:
1. Earnings Lockout: Blocks trades if Board Meetings / Results are scheduled today.
2. Catalyst Verification: Detects order wins, approvals, management actions, or penalties.
Outputs state to trader/catalyst_report.json.
"""

import os
import json
import urllib.parse
import datetime as dt
import xml.etree.ElementTree as ET
import requests

try:
    from curl_cffi import requests as c_requests
    def create_http_session():
        return c_requests.Session(impersonate="chrome")
except ImportError:
    def create_http_session():
        return requests.Session()

STATE_DIR = "trader"
REPORT_FILE = os.path.join(STATE_DIR, "catalyst_report.json")

EARNINGS_KEYWORDS = [
    "financial results", "quarterly results", "board meeting",
    "audited results", "unaudited results", "q1", "q2", "q3", "q4"
]

HIGH_IMPACT_CATALYSTS = [
    "order", "contract", "acquisition", "approval", "usfda",
    "joint venture", "expansion", "dividend", "bonus", "patent",
    "upgrade", "record date", "allotment"
]

RISK_FLAGS = [
    "resignation", "penalty", "sebi", "investigation", "probe",
    "default", "fraud", "downgrade", "strike", "search"
]


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def check_stock_catalysts(symbol: str) -> dict:
    """
    Checks SEBI Regulation 30 corporate filings via NSE and Google News RSS.
    Returns structured safety status and catalyst summary.
    """
    ensure_state_dir()
    clean_sym = symbol.upper().replace(".NS", "").strip()
    headlines = []
    has_earnings_risk = False
    positive_catalysts = []
    risk_flags_found = []

    # 1. Fetch NSE Corporate Announcements API (Last 3 days)
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/"
    }

    from_date = (dt.date.today() - dt.timedelta(days=3)).strftime("%d-%m-%Y")
    to_date = dt.date.today().strftime("%d-%m-%Y")
    nse_url = (
        f"https://www.nseindia.com/api/corporate-announcements?"
        f"index=equities&symbol={urllib.parse.quote(clean_sym)}&from_date={from_date}&to_date={to_date}"
    )

    try:
        session = create_http_session()
        session.headers.update(headers)
        session.get("https://www.nseindia.com", timeout=4)
        r = session.get(nse_url, timeout=5)
        if r.status_code == 200:
            raw_json = r.json()
            items = raw_json if isinstance(raw_json, list) else (raw_json.get("data", []) if isinstance(raw_json, dict) else [])
            if isinstance(items, list):
                for item in items[:6]:
                    if isinstance(item, dict):
                        desc = f"{item.get('desc', '')} - {item.get('attchmntText', '')}"
                        headlines.append(f"[NSE Filing] {desc[:90]}")
    except Exception:
        pass

    # 2. Fetch Google News India RSS (Last 24-48 hours)
    q = urllib.parse.quote(f"{clean_sym} NSE share news when:2d")
    rss_url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"

    try:
        r = requests.get(rss_url, timeout=4)
        if r.status_code == 200:
            root = ET.fromstring(r.content)
            for item in root.findall(".//item")[:5]:
                t = item.find("title").text if item.find("title") is not None else ""
                if t:
                    clean_t = t.split(" - ")[0][:80]
                    headlines.append(f"[News] {clean_t}")
    except Exception:
        pass

    # 3. Analyze Text for Earnings Lockout and Catalysts
    combined_corpus = " ".join(headlines).lower()

    for kw in EARNINGS_KEYWORDS:
        if kw in combined_corpus:
            has_earnings_risk = True
            break

    for cat in HIGH_IMPACT_CATALYSTS:
        if cat in combined_corpus:
            positive_catalysts.append(cat.title())

    for rf in RISK_FLAGS:
        if rf in combined_corpus:
            risk_flags_found.append(rf.title())

    # 4. Formulate Verdict
    if has_earnings_risk:
        verdict = "BLOCK_EARNINGS"
        reason = "Earnings / Board meeting announcement detected within 48h. Avoid intraday breakouts due to event-risk."
    elif risk_flags_found:
        verdict = "CAUTION"
        reason = f"Potential regulatory or legal risk keywords detected: {', '.join(set(risk_flags_found))}."
    elif positive_catalysts:
        verdict = "CONFIRMED_CATALYST"
        reason = f"Setup is backed by material catalyst keywords: {', '.join(set(positive_catalysts))}."
    else:
        verdict = "TECHNICAL_FLOW"
        reason = "No major news event found. Move appears to be pure technical order flow."

    report = {
        "symbol": clean_sym,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "verdict": verdict,
        "is_safe_to_trade": verdict != "BLOCK_EARNINGS",
        "reason": reason,
        "headlines_inspected": headlines[:5],
        "positive_catalysts": list(set(positive_catalysts)),
        "risk_flags": list(set(risk_flags_found))
    }

    with open(REPORT_FILE, "w") as f:
        json.dump(report, f, indent=2)

    return report