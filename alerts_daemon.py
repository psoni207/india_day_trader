"""Phase 10: Real-Time Alerts & Notification Daemon (alerts.py equivalent).

Can be run as a background service via:
    python alerts_daemon.py
Monitors trader/scanner_candidates.json and trader/executed_orders.json.
Dispatches macOS native notifications and optional Telegram webhooks.
"""

import datetime as dt
import json
import os
import subprocess
import time
import urllib.parse
import requests
from live_tracker import sync_active_positions
from crypto_signals import generate_crypto_signals, CRYPTO_FILE

STATE_DIR = "trader"
CANDIDATES_FILE = os.path.join(STATE_DIR, "scanner_candidates.json")
EXECUTED_FILE = os.path.join(STATE_DIR, "executed_orders.json")

# Optional Telegram Credentials (read from env or set strings directly)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# In-memory deduplication set to prevent notification storms
NOTIFIED_EVENTS = set()


def send_macos_notification(title: str, subtitle: str, message: str):
    """Fires native macOS banner notification using osascript."""
    apple_script = f'''
    display notification "{message}" with title "{title}" subtitle "{subtitle}" sound name "Glass"
    '''
    try:
        subprocess.run(["osascript", "-e", apple_script], check=False)
    except Exception:
        pass


def send_telegram_alert(message: str):
    """Sends notification to Telegram chat if credentials exist."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "Markdown"}
    try:
        requests.post(url, json=payload, timeout=4)
    except Exception:
        pass


def notify_user(title: str, subtitle: str, message: str):
    """Dispatches alert to all configured channels and prints to terminal."""
    timestamp = dt.datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] 🔔 {title} | {subtitle} -> {message}")
    send_macos_notification(title, subtitle, message)
    send_telegram_alert(f"*{title}*\n_{subtitle}_\n{message}")


def run_daemon_cycle():
    """Runs a single pass of candidate and position alert checks."""
    now_str = dt.datetime.now().strftime("%H:%M")

    # 1. Square-Off Warning at 15:10 IST
    if now_str == "15:10" and "WARN_1510" not in NOTIFIED_EVENTS:
        notify_user("⏰ INTRADAY CLOSE WARNING", "15:10 IST Checkpoint", "5 minutes remaining before mandatory 15:15 IST MIS square-off.")
        NOTIFIED_EVENTS.add("WARN_1510")

    # 2. Check Scanner Candidates for New Breakouts
    if os.path.exists(CANDIDATES_FILE):
        try:
            with open(CANDIDATES_FILE, "r") as f:
                cands = json.load(f)
            for c in cands:
                event_id = f"SCAN_{c['symbol']}_{c['setup']}_{c['bar_time']}"
                if event_id not in NOTIFIED_EVENTS:
                    notify_user(
                        f"🎯 BREAKOUT: {c['symbol']}",
                        f"{c['setup']} @ ₹{c['entry_px']}",
                        f"Stop: ₹{c['stop_px']} | Target: ₹{c['target_px']} | Trigger: {c['bar_time']}"
                    )
                    NOTIFIED_EVENTS.add(event_id)
        except Exception:
            pass

    # 3. Synchronize Active Orders and Check Lifecycle Triggers
    sync_res = sync_active_positions()
    for update_msg in sync_res.get("updates", []):
        if update_msg not in NOTIFIED_EVENTS:
            notify_user("⚡ POSITION UPDATE", "Order Execution / Stop Move", update_msg)
            NOTIFIED_EVENTS.add(update_msg)

    # 4. Check Crypto 24/7 Market Signals (BTC & ETH)
    if os.path.exists(CRYPTO_FILE):
        try:
            with open(CRYPTO_FILE, "r") as f:
                c_data = json.load(f)
            for sym, pair_info in c_data.get("pairs", {}).items():
                sig = pair_info.get("signal", "NEUTRAL")
                if sig in ("STRONG BUY", "STRONG SELL"):
                    c_event_id = f"CRYPTO_{sym}_{sig}_{pair_info['price_usd']}"
                    if c_event_id not in NOTIFIED_EVENTS:
                        tp = pair_info.get("trade_plan", {})
                        notify_user(
                            f"🪙 CRYPTO ALERT: {pair_info['display_name']}",
                            f"{sig} @ ${pair_info['price_usd']:,.2f}",
                            f"Stop: ${tp.get('stop_px', 0):,.2f} | TP1: ${tp.get('target_1', 0):,.2f} | TP2: ${tp.get('target_2', 0):,.2f}"
                        )
                        NOTIFIED_EVENTS.add(c_event_id)
        except Exception:
            pass


def main():
    print("=" * 60)
    print("🚀 India Day Trader — Background Notification Daemon Active")
    print("Listening for 5m setups, TP1 breakeven ratchets, and 15:15 EOD exits...")
    print("=" * 60)

    while True:
        try:
            run_daemon_cycle()
        except KeyboardInterrupt:
            print("\nShutting down alerts daemon.")
            break
        except Exception as e:
            print(f"Daemon exception: {e}")

        time.sleep(30)


if __name__ == "__main__":
    main()