"""
Phase 7: Institutional "Smart Money" & Insider Tracker for NSE.
Indian equivalent of day-trader-skill's pelosi.py.
Scrapes and parses:
1. SEBI Regulation 7(2) Insider / Promoter Trading disclosures.
2. NSE Bulk Deals & Block Deals (>0.5% equity or institutional block).
Outputs structured institutional flow to trader/smart_money.json.
"""

import os
import json
import urllib.parse
import datetime as dt
import requests

try:
    from curl_cffi import requests as c_requests
    def create_http_session():
        return c_requests.Session(impersonate="chrome")
except ImportError:
    def create_http_session():
        return requests.Session()

STATE_DIR = "trader"
SMART_MONEY_FILE = os.path.join(STATE_DIR, "smart_money.json")


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def fetch_smart_money_activity(symbol: str) -> dict:
    """
    Fetches official NSE insider trades (SEBI PIT) and bulk/block deals
    for the target stock over the last 14 days.
    """
    ensure_state_dir()
    clean_sym = symbol.upper().replace(".NS", "").strip()

    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/"
    }

    session = create_http_session()
    session.headers.update(headers)
    try:
        session.get("https://www.nseindia.com", timeout=4)
    except Exception:
        pass

    insider_trades = []
    bulk_block_deals = []

    # 1. Fetch SEBI PIT Insider / Promoter Trading API (Last 14 Days)
    from_date = (dt.date.today() - dt.timedelta(days=14)).strftime("%d-%m-%Y")
    to_date = dt.date.today().strftime("%d-%m-%Y")

    pit_url = (
        f"https://www.nseindia.com/api/corporates-pit?"
        f"index=equities&symbol={urllib.parse.quote(clean_sym)}&from_date={from_date}&to_date={to_date}"
    )

    try:
        r = session.get(pit_url, timeout=5)
        if r.status_code == 200:
            data = r.json()
            items = data if isinstance(data, list) else (data.get("data", []) if isinstance(data, dict) else [])
            if isinstance(items, list):
                for item in items[:8]:
                    if isinstance(item, dict):
                        person = item.get("acqName", "Insider")
                        category = item.get("personCategory", "Promoter/Director")
                        action = item.get("secAcq", "Acquisition")
                        qty = item.get("secVal", 0)
                        date_str = item.get("date", "")
                        insider_trades.append({
                            "date": date_str,
                            "entity": person,
                            "category": category,
                            "action": "BUY" if "Acqui" in action else "SELL",
                            "value_inr": qty
                        })
    except Exception:
        pass

    # 2. Fetch NSE Bulk Deals Snapshot
    bulk_url = "https://www.nseindia.com/api/snapshot-capital-market-bulk-deals"
    try:
        r_bulk = session.get(bulk_url, timeout=5)
        if r_bulk.status_code == 200:
            bulk_data = r_bulk.json()
            deals = bulk_data if isinstance(bulk_data, list) else (bulk_data.get("data", []) if isinstance(bulk_data, dict) else [])
            if isinstance(deals, list):
                for deal in deals:
                    if isinstance(deal, dict) and deal.get("symbol") == clean_sym:
                        bulk_block_deals.append({
                            "date": deal.get("date", to_date),
                            "client_name": deal.get("clientName", "Institution"),
                            "type": deal.get("buySell", "BUY"),
                            "qty": deal.get("quantityTraded", 0),
                            "trade_price": deal.get("tradePrice", 0.0)
                        })
    except Exception:
        pass

    # 3. Compute Smart Money Net Flow Bias
    net_insider_buys = len([t for t in insider_trades if t["action"] == "BUY"])
    net_insider_sells = len([t for t in insider_trades if t["action"] == "SELL"])

    if net_insider_buys > net_insider_sells:
        sentiment = "BULLISH_ACCUMULATION"
        bias_note = f"Promoter / Insider accumulation detected ({net_insider_buys} Buys vs {net_insider_sells} Sells in 14 days)."
    elif net_insider_sells > net_insider_buys:
        sentiment = "BEARISH_DISTRIBUTION"
        bias_note = f"Promoter / Insider selling detected ({net_insider_sells} Sells vs {net_insider_buys} Buys in 14 days)."
    elif bulk_block_deals:
        sentiment = "INSTITUTIONAL_INTEREST"
        bias_note = f"Bulk/Block institutional deal activity recorded recently."
    else:
        sentiment = "NEUTRAL"
        bias_note = "No major promoter or bulk deal disclosures recorded in the last 14 sessions."

    report = {
        "symbol": clean_sym,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "sentiment": sentiment,
        "bias_note": bias_note,
        "insider_trades": insider_trades,
        "bulk_block_deals": bulk_block_deals
    }

    with open(SMART_MONEY_FILE, "w") as f:
        json.dump(report, f, indent=2)

    return report