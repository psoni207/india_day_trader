"""
Unified Storage Module for India Day Trader & Global Scalper Platform.
Provides clean, thread-safe persistence for:
- Platform Configurations
- Active Positions (NIFTY, Gold, Bitcoin)
- Executed Trade Ledger & Audit History
"""

import os
import json
import threading
import datetime as dt

DATA_DIR = os.environ.get("TRADING_DATA_DIR") or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data")
os.makedirs(DATA_DIR, exist_ok=True)

STATE_FILE = os.path.join(DATA_DIR, "trading_state.json")
CONFIG_FILE = os.path.join(DATA_DIR, "trading_config.json")
LEDGER_FILE = os.path.join(DATA_DIR, "trade_ledger.json")

_lock = threading.RLock()

DEFAULT_CONFIG = {
    "capital_inr": 35000.0,
    "max_loss_per_trade_inr": 750.0,
    "target_profit_per_trade_inr": 1500.0,
    "daily_max_loss_limit_inr": 1500.0,
    "usd_inr_rate": 87.50,
    "nifty": {
        "enabled": True,
        "lot_size": 65,  # Official NSE lot size
        "num_lots": 1,
        "option_sl_pts": 8.0,
        "option_tp1_pts": 12.0,
        "option_tp2_pts": 20.0,
        "max_trades_per_day": 3
    },
    "gold": {
        "enabled": True,
        "lot_size": 0.02,  # 2 troy oz
        "stop_distance_usd": 2.00,
        "tp1_distance_usd": 3.20,
        "tp2_distance_usd": 5.50
    },
    "bitcoin": {
        "enabled": True,
        "lot_size": 0.05,  # 0.05 BTC
        "stop_distance_usd": 150.0,
        "tp1_distance_usd": 220.0,
        "tp2_distance_usd": 400.0
    }
}


def load_config() -> dict:
    with _lock:
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    cfg = json.load(f)
                    # Merge with default to ensure keys exist
                    merged = DEFAULT_CONFIG.copy()
                    merged.update(cfg)
                    return merged
            except Exception:
                pass
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG.copy()


def save_config(cfg: dict):
    with _lock:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f, indent=2)


def load_active_trades() -> dict:
    """Returns active trades dictionary: {'nifty': {...}, 'gold': {...}, 'bitcoin': {...}}"""
    with _lock:
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r") as f:
                    return json.load(f)
            except Exception:
                pass
        initial_state = {"nifty": None, "gold": None, "bitcoin": None, "last_updated": dt.datetime.now().isoformat()}
        with open(STATE_FILE, "w") as f:
            json.dump(initial_state, f, indent=2)
        return initial_state


def save_active_trades(state: dict):
    with _lock:
        state["last_updated"] = dt.datetime.now().isoformat()
        with open(STATE_FILE, "w") as f:
            json.dump(state, f, indent=2)


def load_trade_ledger() -> list:
    """Returns list of closed trades."""
    with _lock:
        if os.path.exists(LEDGER_FILE):
            try:
                with open(LEDGER_FILE, "r") as f:
                    return json.load(f)
            except Exception:
                pass
        return []


def clear_trade_ledger(asset: str = None) -> list:
    """Clears either the entire ledger or entries for a specific asset."""
    with _lock:
        if not os.path.exists(LEDGER_FILE):
            return []
        if asset is None:
            ledger = []
        else:
            try:
                with open(LEDGER_FILE, "r") as f:
                    old_ledger = json.load(f)
                ledger = [t for t in old_ledger if t.get("asset", "").lower() != asset.lower()]
            except Exception:
                ledger = []
        with open(LEDGER_FILE, "w") as f:
            json.dump(ledger, f, indent=2)
        return ledger


def record_closed_trade(closed_trade: dict):
    """Appends closed trade to permanent audit ledger."""
    with _lock:
        ledger = []
        if os.path.exists(LEDGER_FILE):
            try:
                with open(LEDGER_FILE, "r") as f:
                    ledger = json.load(f)
            except Exception:
                ledger = []
        ledger.append(closed_trade)
        with open(LEDGER_FILE, "w") as f:
            json.dump(ledger, f, indent=2)
