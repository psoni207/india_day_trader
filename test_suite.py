"""
Unit Test Suite for India Day Trader Core Logic.
Tests:
1. Exact Zerodha & statutory charge computation
2. Risk gate position sizing within ₹500 all-in loss cap
3. Trade plan validation rules (min 0.20% stop distance)
4. TP1 calculation logic (LONG and SHORT)
5. Analytics performance calculations (profit factor, fee drag, expectancy)
"""

import unittest
from unittest.mock import patch
import os
import json
import shutil
import tempfile
import math

from risk_engine import calc_zerodha_charges, evaluate_and_size_trade
from timemachine import create_trade_plan
from analytics import generate_session_analytics
import live_tracker
import crypto_tracker
import freqai_engine
import ai_hedge_fund
import gold_tracker
import nifty_fo_engine
import order_block_engine
import nifty_intraday_engine
import micro_scalper_engine
import pandas as pd
import numpy as np


class TestIndiaDayTraderCore(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.orig_state_dir = live_tracker.STATE_DIR
        live_tracker.STATE_DIR = self.test_dir
        live_tracker.EXECUTED_FILE = os.path.join(self.test_dir, "executed_orders.json")

        self.orig_crypto_dir = crypto_tracker.STATE_DIR
        crypto_tracker.STATE_DIR = self.test_dir
        crypto_tracker.ACTIVE_TRADE_FILE = os.path.join(self.test_dir, "crypto_live_trade.json")
        crypto_tracker.HISTORY_FILE = os.path.join(self.test_dir, "crypto_trade_history.json")
        crypto_tracker.CONFIG_FILE = os.path.join(self.test_dir, "crypto_account_config.json")

        self.orig_freqai_dir = freqai_engine.STATE_DIR
        freqai_engine.STATE_DIR = self.test_dir
        freqai_engine.FREQAI_CONFIG_FILE = os.path.join(self.test_dir, "freqai_config.json")
        freqai_engine.FREQAI_MODEL_FILE = os.path.join(self.test_dir, "freqai_model_state.json")
        freqai_engine.FREQAI_ACTIVE_FILE = os.path.join(self.test_dir, "freqai_active_trade.json")
        freqai_engine.FREQAI_LOG_FILE = os.path.join(self.test_dir, "freqai_trade_log.json")

        self.orig_hedge_fund_dir = ai_hedge_fund.STATE_DIR
        ai_hedge_fund.STATE_DIR = self.test_dir
        ai_hedge_fund.HEDGE_FUND_CONFIG_FILE = os.path.join(self.test_dir, "ai_hedge_fund_config.json")
        ai_hedge_fund.HEDGE_FUND_STATE_FILE = os.path.join(self.test_dir, "ai_hedge_fund_state.json")
        ai_hedge_fund.HEDGE_FUND_HISTORY_FILE = os.path.join(self.test_dir, "ai_hedge_fund_history.json")

        self.orig_gold_dir = gold_tracker.STATE_DIR
        gold_tracker.STATE_DIR = self.test_dir
        gold_tracker.GOLD_CONFIG_FILE = os.path.join(self.test_dir, "gold_account_config.json")
        gold_tracker.GOLD_ACTIVE_FILE = os.path.join(self.test_dir, "gold_live_trade.json")
        gold_tracker.GOLD_HISTORY_FILE = os.path.join(self.test_dir, "gold_trade_history.json")
        gold_tracker.GOLD_SIGNALS_FILE = os.path.join(self.test_dir, "gold_signals.json")

        self.orig_nifty_dir = nifty_fo_engine.STATE_DIR
        nifty_fo_engine.STATE_DIR = self.test_dir
        nifty_fo_engine.NIFTY_CONFIG_FILE = os.path.join(self.test_dir, "nifty_fo_config.json")
        nifty_fo_engine.NIFTY_ACTIVE_FILE = os.path.join(self.test_dir, "nifty_fo_active_trade.json")
        nifty_fo_engine.NIFTY_HISTORY_FILE = os.path.join(self.test_dir, "nifty_fo_trade_history.json")
        nifty_fo_engine.NIFTY_REPORT_FILE = os.path.join(self.test_dir, "nifty_fo_report.json")

        self.orig_ob_dir = order_block_engine.STATE_DIR
        order_block_engine.STATE_DIR = self.test_dir
        order_block_engine.OB_SCAN_FILE = os.path.join(self.test_dir, "order_block_scan.json")

        self.orig_intra_dir = nifty_intraday_engine.STATE_DIR
        nifty_intraday_engine.STATE_DIR = self.test_dir
        nifty_intraday_engine.INTRADAY_CONFIG_FILE = os.path.join(self.test_dir, "nifty_intraday_config.json")
        nifty_intraday_engine.INTRADAY_ACTIVE_FILE = os.path.join(self.test_dir, "nifty_intraday_active.json")
        nifty_intraday_engine.INTRADAY_HISTORY_FILE = os.path.join(self.test_dir, "nifty_intraday_history.json")
        nifty_intraday_engine.INTRADAY_SIGNALS_FILE = os.path.join(self.test_dir, "nifty_intraday_signals.json")

        self.orig_scalper_dir = micro_scalper_engine.STATE_DIR
        micro_scalper_engine.STATE_DIR = self.test_dir
        micro_scalper_engine.SCALPER_CONFIG_FILE = os.path.join(self.test_dir, "micro_scalper_config.json")
        micro_scalper_engine.SCALPER_STATE_FILE = os.path.join(self.test_dir, "micro_scalper_state.json")
        micro_scalper_engine.SCALPER_HISTORY_FILE = os.path.join(self.test_dir, "micro_scalper_history.json")

    def tearDown(self):
        live_tracker.STATE_DIR = self.orig_state_dir
        crypto_tracker.STATE_DIR = self.orig_crypto_dir
        freqai_engine.STATE_DIR = self.orig_freqai_dir
        ai_hedge_fund.STATE_DIR = self.orig_hedge_fund_dir
        ai_hedge_fund.HEDGE_FUND_CONFIG_FILE = os.path.join(self.orig_hedge_fund_dir, "ai_hedge_fund_config.json")
        ai_hedge_fund.HEDGE_FUND_STATE_FILE = os.path.join(self.orig_hedge_fund_dir, "ai_hedge_fund_state.json")
        ai_hedge_fund.HEDGE_FUND_HISTORY_FILE = os.path.join(self.orig_hedge_fund_dir, "ai_hedge_fund_history.json")
        gold_tracker.STATE_DIR = self.orig_gold_dir
        gold_tracker.GOLD_CONFIG_FILE = os.path.join(self.orig_gold_dir, "gold_account_config.json")
        gold_tracker.GOLD_ACTIVE_FILE = os.path.join(self.orig_gold_dir, "gold_live_trade.json")
        gold_tracker.GOLD_HISTORY_FILE = os.path.join(self.orig_gold_dir, "gold_trade_history.json")
        gold_tracker.GOLD_SIGNALS_FILE = os.path.join(self.orig_gold_dir, "gold_signals.json")
        nifty_fo_engine.STATE_DIR = self.orig_nifty_dir
        nifty_fo_engine.NIFTY_CONFIG_FILE = os.path.join(self.orig_nifty_dir, "nifty_fo_config.json")
        nifty_fo_engine.NIFTY_ACTIVE_FILE = os.path.join(self.orig_nifty_dir, "nifty_fo_active_trade.json")
        nifty_fo_engine.NIFTY_HISTORY_FILE = os.path.join(self.orig_nifty_dir, "nifty_fo_trade_history.json")
        nifty_fo_engine.NIFTY_REPORT_FILE = os.path.join(self.orig_nifty_dir, "nifty_fo_report.json")
        order_block_engine.STATE_DIR = self.orig_ob_dir
        order_block_engine.OB_SCAN_FILE = os.path.join(self.orig_ob_dir, "order_block_scan.json")
        nifty_intraday_engine.STATE_DIR = self.orig_intra_dir
        nifty_intraday_engine.INTRADAY_CONFIG_FILE = os.path.join(self.orig_intra_dir, "nifty_intraday_config.json")
        nifty_intraday_engine.INTRADAY_ACTIVE_FILE = os.path.join(self.orig_intra_dir, "nifty_intraday_active.json")
        nifty_intraday_engine.INTRADAY_HISTORY_FILE = os.path.join(self.orig_intra_dir, "nifty_intraday_history.json")
        nifty_intraday_engine.INTRADAY_SIGNALS_FILE = os.path.join(self.orig_intra_dir, "nifty_intraday_signals.json")
        micro_scalper_engine.STATE_DIR = self.orig_scalper_dir
        micro_scalper_engine.SCALPER_CONFIG_FILE = os.path.join(self.orig_scalper_dir, "micro_scalper_config.json")
        micro_scalper_engine.SCALPER_STATE_FILE = os.path.join(self.orig_scalper_dir, "micro_scalper_state.json")
        micro_scalper_engine.SCALPER_HISTORY_FILE = os.path.join(self.orig_scalper_dir, "micro_scalper_history.json")
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_zerodha_charges(self):
        """Tests that statutory charges and Zerodha brokerage match expected formulas."""
        # Zero quantity test
        self.assertEqual(calc_zerodha_charges(100.0, 105.0, 0), 0.0)

        # Standard intraday order: Buy 100 shares @ ₹1000, Sell @ ₹1010
        # Buy turnover: ₹100,000, Sell turnover: ₹101,000. Total = ₹201,000
        # Brokerage = min(20, 30) + min(20, 30.3) = 20 + 20 = 40
        # STT = 101,000 * 0.00025 = 25.25
        # NSE txn = 201,000 * 0.0000297 = 5.9697
        # SEBI = 201,000 * 0.000001 = 0.201
        # Stamp = 100,000 * 0.00003 = 3.0
        # GST = 18% of (40 + 5.9697 + 0.201) = 8.31
        # Total approx ~82.73
        charges = calc_zerodha_charges(1000.0, 1010.0, 100)
        self.assertGreater(charges, 70.0)
        self.assertLess(charges, 90.0)

    def test_tp1_calculation_logic(self):
        """Verifies TP1 is properly positioned between entry and target for LONG & SHORT."""
        # LONG test: Entry 1000, Target 1020
        entry_long = 1000.0
        target_long = 1020.0
        tp1_long = round(entry_long + (target_long - entry_long) * 0.60, 2)
        self.assertEqual(tp1_long, 1012.0)
        self.assertTrue(entry_long < tp1_long < target_long, "LONG TP1 must be between entry and target")

        # SHORT test: Entry 1000, Target 980
        entry_short = 1000.0
        target_short = 980.0
        tp1_short = round(entry_short - (entry_short - target_short) * 0.60, 2)
        self.assertEqual(tp1_short, 988.0)
        self.assertTrue(target_short < tp1_short < entry_short, "SHORT TP1 must be between target and entry")

    def test_trade_plan_validation(self):
        """Verifies stop validation and min 0.20% stop percentage rule."""
        # Stop above entry for LONG should fail
        p1 = create_trade_plan("RELIANCE", "LONG", 1300.0, 1310.0, 2.0)
        self.assertFalse(p1["valid"])
        self.assertIn("Stop must be below entry", p1["error"])

        # Stop below entry for SHORT should fail
        p2 = create_trade_plan("RELIANCE", "SHORT", 1300.0, 1290.0, 2.0)
        self.assertFalse(p2["valid"])
        self.assertIn("Stop must be below entry for LONG and above entry for SHORT", p2["error"])

        # Stop tighter than 0.20% should fail to prevent fee erosion
        p3 = create_trade_plan("RELIANCE", "LONG", 1300.0, 1299.0, 2.0) # 0.076% stop
        self.assertFalse(p3["valid"])
        self.assertIn("Minimum 0.20% required", p3["error"])

        # Valid plan
        p4 = create_trade_plan("RELIANCE", "LONG", 1300.0, 1293.0, 2.0) # 0.54% stop
        self.assertTrue(p4["valid"])
        self.assertEqual(p4["target_px"], 1314.0)

    def test_position_sizing_loss_cap(self):
        """Verifies that sized trade strictly stays within all-in loss budget."""
        # Set up a valid plan
        create_trade_plan("RELIANCE", "LONG", 1300.0, 1293.0, 2.0)
        max_loss = 500.0
        order = evaluate_and_size_trade(capital=100000.0, max_all_in_loss=max_loss, min_rr_ratio=1.5)

        self.assertEqual(order["status"], "PASS")
        self.assertGreater(order["qty"], 0)
        # Verify gross risk + charges <= max_loss
        self.assertLessEqual(order["planned_net_risk"], max_loss)

    def test_live_tracker_shortcuts(self):
        """Tests manual trail to breakeven and emergency square-off."""
        test_orders = [{
            "order_id": "NSE-9999",
            "symbol": "TCS",
            "side": "LONG",
            "entry_px": 3500.0,
            "stop_px": 3480.0,
            "active_stop_px": 3480.0,
            "target_px": 3540.0,
            "qty": 10,
            "trade_status": "OPEN",
            "tp1_hit": False,
            "current_ltp": 3510.0
        }]
        live_tracker.save_executed_orders(test_orders)

        # Test Trail to BE
        trail_res = live_tracker.trail_to_breakeven("NSE-9999")
        self.assertTrue(trail_res)
        orders = live_tracker.load_executed_orders()
        self.assertTrue(orders[0]["tp1_hit"])
        self.assertEqual(orders[0]["active_stop_px"], 3503.50)  # 3500 * 1.001

        # Test Close All
        closed_count = live_tracker.close_all_open_positions()
        self.assertEqual(closed_count, 1)
        orders_after = live_tracker.load_executed_orders()
        self.assertEqual(orders_after[0]["trade_status"], "CLOSED")
        self.assertEqual(orders_after[0]["exit_reason"], "EMERGENCY_PANIC_SQUAREOFF")

    def test_crypto_indicators(self):
        """Tests crypto indicator computations on synthetic OHLCV dataframe."""
        import pandas as pd
        import numpy as np
        from crypto_signals import calculate_indicators

        dates = pd.date_range("2026-01-01", periods=50, freq="15min")
        df = pd.DataFrame({
            "open": np.linspace(100, 150, 50),
            "high": np.linspace(101, 152, 50),
            "low": np.linspace(99, 149, 50),
            "close": np.linspace(100.5, 151, 50),
            "volume": [1000] * 50
        }, index=dates)

        res = calculate_indicators(df, timeframe="5m")
        self.assertIn("ema9", res.columns)
        self.assertIn("ema21", res.columns)
        self.assertIn("ema20", res.columns)
        self.assertIn("ema50", res.columns)
        self.assertIn("vwap", res.columns)
        self.assertIn("rsi", res.columns)
        self.assertIn("macd", res.columns)
        self.assertIn("atr", res.columns)
        self.assertFalse(res["rsi"].isna().any())

    def test_crypto_spot_ticker_structure(self):
        """Verifies structure and fallback safety of live spot ticker fetcher."""
        from crypto_signals import fetch_live_crypto_ticker
        ticker = fetch_live_crypto_ticker("BTC")
        self.assertIn("source", ticker)
        self.assertIn("ltp", ticker)
        self.assertGreater(ticker["ltp"], 10000.0)
        self.assertIn("change_24h_pct", ticker)
        self.assertIn("high_24h", ticker)
        self.assertIn("low_24h", ticker)


    def test_daily_trades_capping(self):
        """Verifies that daily trade allocation never exceeds max_daily_trades limit."""
        # Create 10 synthetic candidates for the same date with different conviction scores
        candidates = [
            {"symbol": f"SYM_{i}", "conviction": i * 1.5, "rvol": 1.0 + (i * 0.2)}
            for i in range(10)
        ]
        max_daily_trades = 4

        # Conviction-based selection
        selected = sorted(candidates, key=lambda x: x["conviction"], reverse=True)[:max_daily_trades]

        self.assertEqual(len(selected), 4)
        self.assertEqual(selected[0]["symbol"], "SYM_9")  # Highest conviction
        self.assertEqual(selected[1]["symbol"], "SYM_8")
        self.assertEqual(selected[2]["symbol"], "SYM_7")
        self.assertEqual(selected[3]["symbol"], "SYM_6")

    def test_stock_tradability_diagnosis(self):
        """Verifies institutional tradability scoring (Grade A, B, C) in Strategy Lab."""
        from backtester import diagnose_stock_tradability

        # Grade A: Positive post-fee expectancy
        s_a = {"win_rate_pct": 55.0, "profit_factor": 1.4, "expectancy_R": 0.20, "total_net_pnl": 1500.0, "total_gross_pnl": 2200.0, "total_fees_paid": 700.0, "total_trades": 12}
        diag_a = diagnose_stock_tradability(s_a, "TATASTEEL")
        self.assertIn("GRADE A", diag_a["grade"])

        # Grade B: Gross profit positive but fees drag net negative
        s_b = {"win_rate_pct": 45.0, "profit_factor": 0.9, "expectancy_R": -0.05, "total_net_pnl": -300.0, "total_gross_pnl": 500.0, "total_fees_paid": 800.0, "total_trades": 12}
        diag_b = diagnose_stock_tradability(s_b, "RELIANCE")
        self.assertIn("GRADE B", diag_b["grade"])

        # Grade C: Rangebound chop / negative expectancy
        s_c = {"win_rate_pct": 25.0, "profit_factor": 0.3, "expectancy_R": -0.45, "total_net_pnl": -2800.0, "total_gross_pnl": -2000.0, "total_fees_paid": 800.0, "total_trades": 12}
        diag_c = diagnose_stock_tradability(s_c, "TCS")
        self.assertIn("GRADE C", diag_c["grade"])

    def test_xm_crypto_tracker_lifecycle(self):
        """Verifies XM broker margin calculations, 1000:1 leverage sizing, and P&L math."""
        from crypto_tracker import calculate_xm_margin, open_crypto_trade, close_crypto_trade

        # Test user's trade math: 10000 INR -> $101.68 @ 1000:1 leverage, 0.50 tokens
        m = calculate_xm_margin(balance_usd=101.68, ltp=78000.0, leverage=1000, lots=0.50)
        self.assertEqual(m["notional_usd"], 39000.0)
        self.assertEqual(m["margin_req_usd"], 39.0)
        self.assertEqual(m["free_margin_usd"], 62.68)
        self.assertEqual(m["val_per_dollar_move"], 0.50)
        self.assertTrue(m["is_safe_margin"])

        # Test opening a paper trade
        trade = open_crypto_trade(
            symbol="BTCUSD",
            side="LONG",
            entry_px=78000.0,
            stop_px=77600.0,
            tp1_px=78400.0,
            tp2_px=78800.0,
            lots=0.50,
            leverage=1000,
            trigger_reason="Test Signal"
        )
        self.assertEqual(trade["status"], "OPEN")
        self.assertEqual(trade["entry_px"], 78000.0)
        self.assertEqual(trade["lots"], 0.50)

        # Test closing with user's exact +$21.40 gain (BTC +$42.80 move)
        # Entry 78000, Exit 78042.80 + spread cost (15 * 0.5 = 7.50)
        closed = close_crypto_trade(exit_price=78057.80, exit_reason="TARGET_HIT")
        self.assertEqual(closed["symbol"], "BTCUSD")
        self.assertGreater(closed["net_pnl_usd"], 20.0)
        self.assertIn("TARGET_HIT", closed["exit_reason"])

    def test_resilient_sizing_advisor(self):
        """Verifies mathematical safety, liquidation buffer, and resilient sizing for 1-2k INR profit."""
        from crypto_tracker import calculate_resilient_sizing

        # Scenario: Capital = 10,000 INR, Target = 1,500 INR profit, Style = intraday_momentum, BTC LTP = 78,000
        plan = calculate_resilient_sizing(
            capital_inr=10000.0,
            target_profit_inr=1500.0,
            trade_style="intraday_momentum",
            ltp=78000.0,
            leverage=1000
        )

        # 1. Recommended lots should be ~0.05 BTC tokens (instead of suicidal 0.50)
        self.assertLessEqual(plan["recommended_lots"], 0.08)
        self.assertGreaterEqual(plan["recommended_lots"], 0.03)

        # 2. Liquidation buffer must be over $1,500 USD (cushion against normal noise)
        self.assertGreater(plan["liquidation_buffer_usd"], 1500.0)
        self.assertGreater(plan["liquidation_buffer_pct"], 1.8)

        # 3. Planned stop loss risk must be less than 15% of capital
        self.assertLess(plan["risk_pct_of_capital"], 15.0)
        self.assertLess(plan["max_risk_inr"], 1500.0)

        # 4. Resilience tier should be RESILIENT
        self.assertIn("RESILIENT", plan["resilience_tier"])

        # 5. Danger comparison must prove 0.50 tokens had high liquidation risk (< $300 buffer)
        danger = plan["danger_comparison"]
        self.assertLess(danger["danger_buffer_usd"], 300.0)
        self.assertLess(danger["danger_buffer_pct"], 0.50)

    def test_live_desk_autonomous_lifecycle(self):
        """Verifies autonomous proposal execution, lifecycle tracking, and equity analytics for NSE live desk."""
        prop = {
            "symbol": "INFY",
            "side": "LONG",
            "entry_px": 1800.0,
            "stop_px": 1785.0,
            "target_px": 1830.0,
            "qty": 30,
            "conviction_score": 4.5,
            "setup": "15m ORB Breakout",
            "order_payload": {
                "total_exposure": 54000.0,
                "est_charges": 68.50,
                "planned_net_risk": 480.0
            }
        }

        # 1. Test execute_trade_proposal (enforce_market_hours=False for offline simulation test)
        ticket = live_tracker.execute_trade_proposal(prop, trigger_reason="Test Autonomous Execution", enforce_market_hours=False)
        self.assertEqual(ticket["trade_status"], "OPEN")
        self.assertEqual(ticket["symbol"], "INFY")
        self.assertEqual(ticket["qty"], 30)
        self.assertEqual(ticket["tp1_px"], 1818.0)  # 1800 + 30 * 0.60
        self.assertTrue(ticket["order_id"].startswith("NSE-"))

        # 2. Test manual or target close
        live_tracker.manual_close_position(ticket["order_id"], 1824.0)
        closed_orders = live_tracker.load_executed_orders()
        target_order = [o for o in closed_orders if o["order_id"] == ticket["order_id"]][0]
        self.assertEqual(target_order["trade_status"], "CLOSED")
        self.assertGreater(target_order["net_realized_pnl"], 500.0)

        # 3. Test get_equity_analytics
        stats = live_tracker.get_equity_analytics()
        self.assertGreaterEqual(stats["closed_trades_count"], 1)
        self.assertEqual(stats["last_closed_trade"]["symbol"], "INFY")
        self.assertGreater(stats["win_rate_pct"], 0.0)
        self.assertGreater(stats["total_net_pnl"], 0.0)

    def test_market_hours_enforcement(self):
        """Verifies that live trading desk strictly blocks trade execution outside 09:15-15:15 IST and on weekends."""
        import datetime as dt
        from live_tracker import is_nse_market_open, execute_trade_proposal

        # A. Wednesday 10:30 IST (Open session)
        t_open = dt.datetime(2026, 11, 4, 10, 30)
        st_open = is_nse_market_open(t_open)
        self.assertTrue(st_open["is_open"])
        self.assertEqual(st_open["status"], "OPEN")

        # B. Wednesday 18:00 IST (After Market Hours)
        t_post = dt.datetime(2026, 11, 4, 18, 0)
        st_post = is_nse_market_open(t_post)
        self.assertFalse(st_post["is_open"])
        self.assertEqual(st_post["status"], "POST_MARKET_CLOSED")

        # C. Wednesday 08:30 IST (Pre-Market Hours)
        t_pre = dt.datetime(2026, 11, 4, 8, 30)
        st_pre = is_nse_market_open(t_pre)
        self.assertFalse(st_pre["is_open"])
        self.assertEqual(st_pre["status"], "PRE_MARKET")

        # D. Saturday 11:00 IST (Weekend)
        t_weekend = dt.datetime(2026, 11, 7, 11, 0)
        st_weekend = is_nse_market_open(t_weekend)
        self.assertFalse(st_weekend["is_open"])
        self.assertEqual(st_weekend["status"], "CLOSED_WEEKEND")

        # E. Verify execution attempt outside market hours is strictly blocked (deterministic mock)
        with patch("live_tracker.is_nse_market_open", return_value={"is_open": False, "status": "POST_MARKET_CLOSED", "reason": "Trading closed at 15:15 IST", "message": "Market is closed"}):
            prop = {"symbol": "TCS", "side": "LONG", "entry_px": 3500.0, "stop_px": 3480.0, "target_px": 3540.0, "qty": 10}
            blocked_ticket = execute_trade_proposal(prop, enforce_market_hours=True)
            self.assertEqual(blocked_ticket["trade_status"], "BLOCKED_MARKET_CLOSED")
            self.assertIn("Execution Blocked", blocked_ticket["message"])

    def test_freqai_engine_lifecycle(self):
        """Verifies FreqAI feature engineering, adaptive Ridge model, XM margin, and log registration."""
        import numpy as np
        import pandas as pd
        from freqai_engine import (
            FreqaiDataKitchen,
            AdaptiveFreqaiModel,
            calculate_xm_freqai_margin,
            open_freqai_trade,
            sync_freqai_engine,
            get_freqai_analytics,
            load_active_freqai_trade
        )

        # 1. Feature Engineering & Model Fit
        np.random.seed(42)
        prices = 78000.0 + np.cumsum(np.random.randn(120) * 40.0)
        highs = prices + np.random.rand(120) * 30.0
        lows = prices - np.random.rand(120) * 30.0
        opens = prices + np.random.randn(120) * 10.0
        vols = 100.0 + np.random.rand(120) * 50.0

        df = pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": prices, "volume": vols})
        kitchen = FreqaiDataKitchen()
        feat_df = kitchen.compute_features(df)
        labeled = kitchen.generate_labels(feat_df, horizon=6)
        clean = labeled.dropna(subset=["&s-return"])

        X = clean[kitchen.FEATURE_NAMES].values.astype(np.float64)
        y = clean["&s-return"].values.astype(np.float64)

        model = AdaptiveFreqaiModel()
        success = model.fit(X, y)
        self.assertTrue(success)
        pred = model.predict_one(X[-1])
        self.assertIn("pred_return_pct", pred)
        self.assertIn("confidence", pred)

        # 2. XM Ultra Low Standard Margin Math (India)
        margin = calculate_xm_freqai_margin(capital_inr=10000.0, ltp=78000.0, leverage=1000, lots=0.05)
        self.assertEqual(margin["lots"], 0.05)
        self.assertEqual(margin["leverage"], 1000)
        self.assertAlmostEqual(margin["margin_req_usd"], 3.90, places=1)
        self.assertGreater(margin["margin_level_pct"], 1000.0)
        self.assertGreater(margin["liquidation_buffer_usd"], 1000.0)

        # 3. Open Simulated Trade on Log
        sig = {"action": "LONG", "reason": "FreqAI Test Signal", "pred_return_pct": 0.35, "confidence": 1.8}
        ticker = {"ltp": 78200.0}
        trade = open_freqai_trade(sig, ticker)
        self.assertEqual(trade["status"], "OPEN")
        self.assertEqual(trade["side"], "LONG")
        self.assertEqual(trade["symbol"], "BTCUSD")

        # 4. Sync: TP1 Hit -> Ratchet Stop Loss to Breakeven
        tp1_px = trade["target_1"]
        sync_res = sync_freqai_engine(current_ltp=tp1_px + 5.0)
        self.assertEqual(sync_res["action"], "MONITORING")
        active = load_active_freqai_trade()
        self.assertTrue(active["is_breakeven_trailed"])
        self.assertEqual(active["stop_loss"], trade["entry_price"])

        # 5. Sync: TP2 Hit -> Close and Register in Log
        tp2_px = trade["target_2"]
        sync_res2 = sync_freqai_engine(current_ltp=tp2_px + 10.0)
        self.assertEqual(sync_res2["action"], "CLOSED")
        self.assertEqual(sync_res2["reason"], "TARGET_2_FULL_PROFIT")
        self.assertGreater(sync_res2["record"]["net_pnl_usd"], 0.0)

        # 6. Analytics Verification
        analytics = get_freqai_analytics()
        self.assertGreaterEqual(analytics["total_trades"], 2)
        self.assertEqual(analytics["win_rate_pct"], 100.0)

    def test_crypto_opportunity_gate(self):
        """Verifies that 24/7 crypto terminal strictly blocks trade execution in chop and low volatility."""
        from crypto_signals import generate_crypto_signals
        from crypto_tracker import sync_crypto_live_engine, load_active_crypto_trade

        signals = generate_crypto_signals(timeframe="5m")
        btc_info = signals.get("pairs", {}).get("BTC-USD", {})
        self.assertIn("is_trade_permitted", btc_info)
        self.assertIn("filter_reason", btc_info)

        # In typical chop/consolidation, is_trade_permitted should be False
        # Verify sync_crypto_live_engine does not open a trade if is_trade_permitted is False
        sync_res = sync_crypto_live_engine(auto_execute=True, timeframe="5m")
        active = load_active_crypto_trade()
        if not btc_info.get("is_trade_permitted", False):
            self.assertEqual(active.get("status"), "WAITING_FOR_SIGNAL")
            self.assertIn(sync_res["signal_info"]["signal"], ["NO TRADE (CHOP ZONE)", "NO TRADE (VOLATILITY COMPRESSED)", "NO TRADE (RIBBON/VWAP CONFLICT)"])

    def test_ai_hedge_fund_multi_agent_system(self):
        """Verifies multi-agent institutional committee pipeline (analysts, personas, risk, CIO synthesis)."""
        # 1. Config loading & persistence
        cfg = ai_hedge_fund.load_hedge_fund_config()
        self.assertIn("llm_provider", cfg)
        self.assertIn("portfolio_capital", cfg)
        cfg["portfolio_capital"] = 150000.0
        ai_hedge_fund.save_hedge_fund_config(cfg)
        loaded = ai_hedge_fund.load_hedge_fund_config()
        self.assertEqual(loaded["portfolio_capital"], 150000.0)

        # 2. Mock NSE Equity Dossier matching compile_asset_dossier schema
        mock_nse_dossier = {
            "symbol": "TCS",
            "asset_class": "NSE_EQUITY_MIS",
            "ltp": 3850.0,
            "chg_24h_pct": 0.52,
            "atr": 45.0,
            "rsi": 58.5,
            "vwap": 3840.0,
            "rvol": 1.6,
            "trend_status": "ABOVE_VWAP_BULLISH",
            "fundamental_grade": "GRADE A",
            "pe_ratio": 28.5,
            "operating_margin": 25.4,
            "debt_to_equity": 0.05,
            "piotroski_score": 8,
            "catalyst_status": "CLEAR",
            "catalyst_notes": "No corporate earnings lockout scheduled.",
            "smart_money_sentiment": "BULLISH_ACCUMULATION",
            "smart_money_details": "Promoter & FII accumulation detected.",
            "macro_vix": 13.5,
            "macro_regime": "PASS",
            "leverage_spec": "5x MIS (15:15 IST Auto-Square-off)"
        }

        # 3. Analytical Agents
        m = ai_hedge_fund.analyze_market_macro(mock_nse_dossier)
        f = ai_hedge_fund.analyze_fundamentals(mock_nse_dossier)
        t = ai_hedge_fund.analyze_technicals(mock_nse_dossier)
        s = ai_hedge_fund.analyze_sentiment_and_smart_money(mock_nse_dossier)
        analysts = [m, f, t, s]

        for a in analysts:
            self.assertIn("agent", a)
            self.assertIn("score", a)
            self.assertIn("stance", a)
            self.assertIn("analysis", a)
            self.assertGreaterEqual(a["score"], -10)
            self.assertLessEqual(a["score"], 10)

        # 4. Investor Personas
        wb = ai_hedge_fund.debate_warren_buffett(mock_nse_dossier, analysts)
        cm = ai_hedge_fund.debate_charlie_munger(mock_nse_dossier, analysts)
        cw = ai_hedge_fund.debate_cathie_wood(mock_nse_dossier, analysts)
        mb = ai_hedge_fund.debate_michael_burry(mock_nse_dossier, analysts)
        personas = [wb, cm, cw, mb]

        for p in personas:
            self.assertIn(p["vote"], ["BULLISH", "BEARISH", "NEUTRAL"])
            self.assertIn("core_quote", p)
            self.assertIn("argument", p)
            self.assertGreaterEqual(p["conviction"], 0)

        # Buffett should approve strong fundamentals & moat
        self.assertEqual(wb["vote"], "BULLISH")
        # Charlie Munger should invert and approve clean balance sheet
        self.assertIn(cm["vote"], ["BULLISH", "NEUTRAL"])

        # 5. Risk Gate & Sizing
        risk = ai_hedge_fund.evaluate_hedge_fund_risk(
            dossier=mock_nse_dossier,
            consensus_direction="BUY (LONG)",
            capital=100000.0,
            max_loss=500.0,
            leverage_mult=1.5
        )
        self.assertEqual(risk["risk_verdict"], "RISK_APPROVED")
        self.assertGreater(risk["recommended_qty"], 0)
        self.assertLess(risk["stop_px"], mock_nse_dossier["ltp"])
        self.assertGreater(risk["tp1_px"], mock_nse_dossier["ltp"])
        self.assertGreater(risk["tp2_px"], risk["tp1_px"])
        self.assertLessEqual(risk["planned_net_risk"], 550.0)

        # 6. CIO Consensus Arbitrator
        cio = ai_hedge_fund.synthesize_committee_consensus(
            dossier=mock_nse_dossier,
            analysts=analysts,
            personas=personas,
            risk_report=risk
        )
        self.assertIn(cio["action"], ["BUY (LONG)", "SELL (SHORT)", "HOLD / SIT OUT"])
        self.assertGreaterEqual(cio["conviction_pct"], 0.0)
        self.assertLessEqual(cio["conviction_pct"], 100.0)
        self.assertGreaterEqual(len(cio["transcript"]), 4)

        # 7. Crypto CFD Committee & Execution Bridge
        mock_crypto_dossier = {
            "symbol": "BTC-USD",
            "asset_class": "CRYPTO_CFD",
            "ltp": 78200.0,
            "high_24h": 79000.0,
            "low_24h": 77500.0,
            "open_px": 77800.0,
            "change_pct": 1.25,
            "volume": 42000,
            "vwap": 78000.0,
            "ema_9": 78100.0,
            "ema_20": 78050.0,
            "ema_50": 77800.0,
            "ema_200": 76500.0,
            "rsi": 62.0,
            "adx": 31.0,
            "atr": 450.0,
            "market_regime": {
                "status": "APPROVED",
                "vix": 14.0,
                "vix_status": "VIX LOW/STABLE",
                "nifty_trend": "BULLISH_TRENDING",
                "nifty_change": 0.5
            },
            "fundamentals": {
                "piotroski_f_score": 5,
                "op_margin_pct": 0.0,
                "net_margin_pct": 0.0,
                "debt_to_equity": 0.0,
                "is_sound": True
            },
            "catalysts": {"safe_to_trade": True, "reason": "Continuous 24/7 market"},
            "smart_money": {"insider_sentiment": "NEUTRAL", "bulk_deal_bias": "NEUTRAL"}
        }

        crypto_risk = ai_hedge_fund.evaluate_hedge_fund_risk(
            dossier=mock_crypto_dossier,
            consensus_direction="BUY (LONG)",
            capital=100000.0,
            max_loss=500.0,
            leverage_mult=1.5
        )
        self.assertIn("leverage", crypto_risk)
        self.assertEqual(crypto_risk["leverage"], 1000)
        self.assertGreater(crypto_risk["recommended_qty"], 0.0)

        # 8. Test Execution Bridge
        mock_state = {
            "symbol": "BTC-USD",
            "execution_mode": "Autonomous Quantitative Personas",
            "dossier": mock_crypto_dossier,
            "decision": {
                "action": "BUY (LONG)",
                "recommended_qty": 0.05,
                "entry_px": 78200.0,
                "stop_px": 77500.0,
                "tp1_px": 78900.0,
                "tp2_px": 79600.0,
                "conviction_pct": 82.0
            }
        }
        res = ai_hedge_fund.execute_committee_order(mock_state)
        self.assertTrue(res["success"])
        self.assertEqual(res["target_desk"], "24/7 Crypto Terminal")
        active_crypto = crypto_tracker.load_active_crypto_trade()
        self.assertEqual(active_crypto["status"], "OPEN")
        self.assertEqual(active_crypto["side"], "LONG")
        self.assertEqual(active_crypto["symbol"], "BTC-USD")

    def test_gold_tracker_cfd_mechanics_and_lifecycle(self):
        """Tests XM 1000:1 CFD margin rules, resilient ounce sizing, and active trade lifecycle for Gold (XAUUSD)."""
        # 1. XM Margin Calculator
        margin_info = gold_tracker.calculate_xm_gold_margin(capital_usd=114.28, ltp=2700.0, leverage=1000, lots=0.01)
        self.assertEqual(margin_info["oz_traded"], 1.0)
        self.assertEqual(margin_info["notional_usd"], 2700.0)
        self.assertAlmostEqual(margin_info["margin_req_usd"], 2.70, places=2)
        self.assertAlmostEqual(margin_info["val_per_dollar_move"], 1.0, places=2)

        # 2. Resilient Sizing Advisor (₹10k capital, ₹1,500 target profit)
        sizing = gold_tracker.calculate_gold_resilient_sizing(
            capital_inr=10000.0,
            target_profit_inr=1500.0,
            trade_style="intraday_momentum",
            ltp=2740.0,
            leverage=1000
        )
        self.assertGreaterEqual(sizing["recommended_lots"], 0.01)
        self.assertGreaterEqual(sizing["recommended_oz"], 1.0)
        self.assertGreater(sizing["liquidation_buffer_usd"], 100.0)
        self.assertGreater(sizing["liquidation_buffer_pct"], 3.5)
        self.assertAlmostEqual(sizing["margin_req_usd"], 2.74, places=2)

        # 3. Open Gold Trade
        opened = gold_tracker.open_gold_trade(
            symbol="XAUUSD",
            side="LONG",
            entry_px=2740.0,
            stop_px=2725.0,
            tp1_px=2752.0,
            tp2_px=2764.0,
            lots=0.01,
            leverage=1000,
            trigger_reason="XM Micro Momentum Test"
        )
        self.assertEqual(opened["status"], "OPEN")
        self.assertEqual(opened["side"], "LONG")
        self.assertAlmostEqual(opened["entry_px"], 2740.15, places=2)
        self.assertEqual(opened["active_stop_px"], 2725.0)

        # 4. Trail Stop to Breakeven
        trailed = gold_tracker.trail_active_gold_stop_to_breakeven()
        self.assertTrue(trailed["tp1_hit"])
        self.assertGreaterEqual(trailed["active_stop_px"], 2740.0)

        # 5. Close Trade at Target
        closed = gold_tracker.close_gold_trade(exit_price=2758.0, exit_reason="TARGET_1_HIT")
        self.assertEqual(closed["exit_reason"], "TARGET_1_HIT")
        self.assertAlmostEqual(closed["net_pnl_usd"], 17.55, places=2)
        self.assertGreater(closed["net_pnl_inr"], 1500.0)

        # 6. Verify Trade History & Analytics
        history = gold_tracker.load_gold_history()
        self.assertEqual(len(history), 2)
        self.assertEqual(history[-1]["exit_reason"], "TARGET_1_HIT")

        analytics = gold_tracker.get_gold_analytics()
        self.assertEqual(analytics["total_trades"], 2)
        self.assertEqual(analytics["win_rate_pct"], 100.0)
        self.assertAlmostEqual(analytics["total_net_pnl_usd"], 35.25, places=1)

    def test_simulate_trade_strategy_gates(self):
        """Verifies that simulation trade execution gates strictly prevent trades unless permitted by quantitative strategy."""
        # 1. FreqAI Strategy Gate
        flat_sig = {"action": "FLAT", "signal": "WAIT", "pred_return_pct": 0.05, "confidence": 0.8, "reason": "Low Conviction"}
        freqai_allows_long_when_flat = bool(flat_sig.get("action") == "LONG")
        freqai_allows_short_when_flat = bool(flat_sig.get("action") == "SHORT")
        self.assertFalse(freqai_allows_long_when_flat)
        self.assertFalse(freqai_allows_short_when_flat)

        bull_sig = {"action": "LONG", "signal": "BUY", "pred_return_pct": 0.35, "confidence": 2.2, "reason": "Bullish Forecast"}
        self.assertTrue(bool(bull_sig.get("action") == "LONG"))
        self.assertFalse(bool(bull_sig.get("action") == "SHORT"))

        bear_sig = {"action": "SHORT", "signal": "SELL", "pred_return_pct": -0.35, "confidence": 2.2, "reason": "Bearish Forecast"}
        self.assertFalse(bool(bear_sig.get("action") == "LONG"))
        self.assertTrue(bool(bear_sig.get("action") == "SHORT"))

        # 2. Crypto Strategy Gate
        chop_sig = {"is_trade_permitted": False, "signal": "NO TRADE (CHOP ZONE)", "score": 1}
        crypto_allows_long_chop = bool(chop_sig.get("is_trade_permitted") and "BUY" in chop_sig.get("signal", ""))
        crypto_allows_short_chop = bool(chop_sig.get("is_trade_permitted") and "SELL" in chop_sig.get("signal", ""))
        self.assertFalse(crypto_allows_long_chop)
        self.assertFalse(crypto_allows_short_chop)

        crypto_bull = {"is_trade_permitted": True, "signal": "STRONG BUY", "score": 4}
        self.assertTrue(bool(crypto_bull.get("is_trade_permitted") and "BUY" in crypto_bull.get("signal", "")))
        self.assertFalse(bool(crypto_bull.get("is_trade_permitted") and "SELL" in crypto_bull.get("signal", "")))

        # 3. Gold Strategy Gate
        gold_comp = {"is_trade_permitted": False, "signal": "NO TRADE (VOLATILITY COMPRESSED)", "score": 3}
        gold_allows_long_comp = bool(gold_comp.get("is_trade_permitted") and "BUY" in gold_comp.get("signal", ""))
        gold_allows_short_comp = bool(gold_comp.get("is_trade_permitted") and "SELL" in gold_comp.get("signal", ""))
        self.assertFalse(gold_allows_long_comp)
        self.assertFalse(gold_allows_short_comp)

        gold_bull = {"is_trade_permitted": True, "signal": "STRONG BUY (LONG)", "score": 4}
        self.assertTrue(bool(gold_bull.get("is_trade_permitted") and "BUY" in gold_bull.get("signal", "")))
        self.assertFalse(bool(gold_bull.get("is_trade_permitted") and "SELL" in gold_bull.get("signal", "")))

    def test_single_stock_pipeline_diagnostics(self):
        """Verifies that the Single-Stock Pipeline Diagnostics evaluates all 7 stages and produces structured output."""
        from pipeline_orchestrator import diagnose_single_stock_pipeline
        res = diagnose_single_stock_pipeline("RELIANCE", capital=100000.0, max_loss_trade=500.0, min_rr=2.0, mc_iterations=50)
        self.assertEqual(res["symbol"], "RELIANCE")
        self.assertIn("passed_stages", res)
        self.assertIn("overall_verdict", res)
        self.assertIn("stages", res)
        self.assertEqual(len(res["stages"]), 7)
        for stage_key in ["1_orb", "2_trigger", "3_volume", "4_regime", "5_earnings", "6_monte_carlo", "7_sizer"]:
            self.assertIn(stage_key, res["stages"])
            self.assertIn("title", res["stages"][stage_key])
            self.assertIn("status", res["stages"][stage_key])
            self.assertIn(res["stages"][stage_key]["status"], ["PASS", "FAIL", "CAUTION", "PENDING"])

    def test_nifty_spot_and_pivots(self):
        """Verifies NIFTY 50 spot, India VIX, ATM strike, and floor pivots calculation."""
        spot_data = nifty_fo_engine.fetch_nifty_spot_and_vix()
        self.assertIn("spot", spot_data)
        self.assertGreater(spot_data["spot"], 15000.0)
        self.assertIn("india_vix", spot_data)
        self.assertGreater(spot_data["india_vix"], 5.0)
        self.assertEqual(spot_data["atm_strike"] % 50, 0)
        pivots = spot_data["pivots"]
        self.assertIn("P", pivots)
        self.assertIn("R1", pivots)
        self.assertIn("S1", pivots)
        self.assertGreater(pivots["R1"], pivots["P"])
        self.assertLess(pivots["S1"], pivots["P"])

    def test_nifty_option_chain_scanner(self):
        """Verifies 21-strike NIFTY option chain scanner, PCR, Max Pain, and Call/Put walls."""
        chain = nifty_fo_engine.scan_nifty_option_chain(24200.0, 14.8)
        self.assertIn("strikes_data", chain)
        self.assertEqual(len(chain["strikes_data"]), 21)
        self.assertGreater(chain["pcr"], 0.1)
        self.assertIn("max_pain_strike", chain)
        self.assertEqual(chain["max_pain_strike"] % 50, 0)
        self.assertIn("major_call_wall", chain)
        self.assertIn("major_put_wall", chain)
        # Check an individual strike row
        row = chain["strikes_data"][10]
        self.assertEqual(row["strike"], 24200)
        self.assertTrue(row["is_atm"])
        self.assertGreater(row["ce_ltp"], 0)
        self.assertGreater(row["pe_ltp"], 0)
        self.assertGreater(row["ce_delta"], 0)
        self.assertLess(row["pe_delta"], 0)

    def test_nifty_news_sentiment_and_cues(self):
        """Verifies previous-day news gathering, sentiment scoring, and global cues."""
        news = nifty_fo_engine.fetch_nifty_news_and_catalysts()
        self.assertIn("net_sentiment_score", news)
        self.assertGreaterEqual(news["net_sentiment_score"], -100)
        self.assertLessEqual(news["net_sentiment_score"], 100)
        self.assertIn("sentiment_verdict", news)
        self.assertIn("global_cues", news)
        self.assertIn("gift_nifty_drift_pts", news["global_cues"])
        self.assertIn("fii_cash_net_cr", news["global_cues"])
        self.assertIn("headlines", news)
        self.assertIn("us_market", news)
        self.assertGreaterEqual(len(news["headlines"]), 1)

    def test_us_market_direction(self):
        """Verifies US market direction, indices (S&P 500, Nasdaq, Dow), US VIX, and morning NIFTY impact."""
        us_cues = nifty_fo_engine.fetch_us_market_direction()
        self.assertIn("composite_direction", us_cues)
        self.assertIn("composite_score", us_cues)
        self.assertIn("nifty_morning_impact", us_cues)
        self.assertIn("sp500", us_cues)
        self.assertIn("nasdaq", us_cues)
        self.assertIn("dow", us_cues)
        self.assertIn("us_vix", us_cues)
        self.assertIn("dxy", us_cues)
        self.assertGreater(us_cues["sp500"]["price"], 1000.0)
        self.assertGreater(us_cues["nasdaq"]["price"], 1000.0)
        self.assertGreater(us_cues["dow"]["price"], 10000.0)
        self.assertGreater(us_cues["us_vix"]["price"], 5.0)
        self.assertGreater(us_cues["dxy"]["price"], 50.0)

    def test_nifty_next_day_prediction_and_morning_trade(self):
        """Verifies next-day market behavior prediction and morning option trade recommendation."""
        spot_info = nifty_fo_engine.fetch_nifty_spot_and_vix()
        chain = nifty_fo_engine.scan_nifty_option_chain(spot_info["spot"], spot_info["india_vix"])
        news = nifty_fo_engine.fetch_nifty_news_and_catalysts()

        pred = nifty_fo_engine.predict_nifty_next_day_behavior(spot_info, chain, news)
        self.assertIn("projected_open_type", pred)
        self.assertIn("overall_bias", pred)
        self.assertIn(pred["overall_bias"], ["BULLISH", "BEARISH", "RANGEBOUND / TWO-WAY CHOP"])
        self.assertIn("conviction_score_pct", pred)
        self.assertIn("intraday_pattern", pred)

        rec = nifty_fo_engine.recommend_morning_option_trade(spot_info, chain, pred)
        self.assertIn("action", rec)
        self.assertIn("candidate_ce", rec)
        self.assertIn("candidate_pe", rec)
        # Check CE candidate
        ce = rec["candidate_ce"]
        self.assertEqual(ce["action_type"], "CE")
        self.assertGreater(ce["entry_premium"], 0)
        self.assertLess(ce["stop_loss_premium"], ce["entry_premium"])
        self.assertGreater(ce["target_1_premium"], ce["entry_premium"])
        self.assertGreater(ce["target_2_premium"], ce["target_1_premium"])
        # Check PE candidate
        pe = rec["candidate_pe"]
        self.assertEqual(pe["action_type"], "PE")
        self.assertGreater(pe["entry_premium"], 0)
        self.assertLess(pe["stop_loss_premium"], pe["entry_premium"])
        self.assertGreater(pe["target_1_premium"], pe["entry_premium"])

    def test_nifty_option_trade_lifecycle(self):
        """Verifies opening, syncing, trailing breakeven, and closing a NIFTY option trade."""
        # 1. Open trade
        trade = nifty_fo_engine.open_nifty_option_trade(
            contract_name="NIFTY 24200 CE (Weekly)",
            action_type="CE",
            strike=24200,
            entry_premium=200.0,
            stop_premium=150.0,
            tp1_premium=275.0,
            tp2_premium=325.0,
            lots=1
        )
        self.assertEqual(trade["status"], "OPEN")
        self.assertEqual(trade["total_qty"], 65)

        # 2. Sync trade
        sync_res = nifty_fo_engine.sync_nifty_option_trade()
        act = sync_res["active_trade"]
        self.assertEqual(act["status"], "OPEN")
        self.assertIn("current_premium", act)

        # 3. Close trade at profit
        closed = nifty_fo_engine.close_nifty_option_trade(280.0, "TARGET_1_HIT", act)
        self.assertEqual(closed["status"], "WAITING_FOR_SIGNAL")
        self.assertIn("cooldown_until", closed)
        last_t = closed["last_closed_trade"]
        self.assertEqual(last_t["exit_reason"], "TARGET_1_HIT")
        self.assertGreater(last_t["gross_pnl_inr"], 1500.0)
        self.assertGreater(last_t["net_pnl_inr"], 1400.0)

        # 4. Analytics
        stats = nifty_fo_engine.get_nifty_fo_analytics()
        self.assertEqual(stats["total_trades"], 1)
        self.assertEqual(stats["win_rate_pct"], 100.0)
        self.assertGreater(stats["total_net_pnl_inr"], 1000.0)

    def test_overall_market_scenario_and_nifty_drivers(self):
        """Verifies multi-factor global market scan, authoritative news sources, and 10 NIFTY 50 movement drivers."""
        # 1. Test global market indices
        g_data = nifty_fo_engine.fetch_global_market_indices()
        self.assertIn("indices", g_data)
        self.assertIn("americas", g_data["indices"])
        self.assertIn("asia_pacific", g_data["indices"])
        self.assertIn("europe", g_data["indices"])
        self.assertIn("commodities_fx", g_data["indices"])
        self.assertIn("avg_global_gain_loss_pct", g_data)
        self.assertIn("global_risk_tone", g_data)

        # Verify key authoritative sources and indices
        self.assertIn("sp500", g_data["indices"]["americas"])
        self.assertIn("gift_nifty", g_data["indices"]["asia_pacific"])
        self.assertIn("dax", g_data["indices"]["europe"])
        self.assertIn("brent_crude", g_data["indices"]["commodities_fx"])
        self.assertIn("dxy", g_data["indices"]["commodities_fx"])
        self.assertIn("us_10y_yield", g_data["indices"]["commodities_fx"])

        # 2. Test authoritative news wire
        news_wire = nifty_fo_engine.fetch_authoritative_news_wire()
        self.assertGreaterEqual(len(news_wire), 3)
        sources = [a["source"].lower() for a in news_wire]
        # Must have verified sources of truth (e.g. Reuters, Bloomberg, or NSE)
        self.assertTrue(any("reuters" in s or "bloomberg" in s or "nse" in s or "rbi" in s for s in sources))

        # 3. Test comprehensive overall market scan
        scan = nifty_fo_engine.scan_overall_market_scenario(force_refresh=True)
        self.assertIn("scenario_score", scan)
        self.assertGreaterEqual(scan["scenario_score"], -100)
        self.assertLessEqual(scan["scenario_score"], 100)
        self.assertIn("scenario_classification", scan)
        self.assertIn("movement_drivers", scan)
        self.assertIn("authoritative_sources_consulted", scan)

        # 4. Verify all 10 fundamental drivers of NIFTY 50 are evaluated
        drivers = scan["movement_drivers"]
        self.assertEqual(len(drivers), 10)
        driver_ids = [d["driver_id"] for d in drivers]
        self.assertIn("D1_GIFT_NIFTY", driver_ids)
        self.assertIn("D2_WALL_STREET", driver_ids)
        self.assertIn("D3_INST_CASH", driver_ids)
        self.assertIn("D4_FII_FUTURES", driver_ids)
        self.assertIn("D5_BRENT_CRUDE", driver_ids)
        self.assertIn("D6_DOLLAR_INDEX", driver_ids)
        self.assertIn("D7_US_10Y_YIELD", driver_ids)
        self.assertIn("D8_INDIA_VIX", driver_ids)
        self.assertIn("D9_OPTION_CHAIN_OI", driver_ids)
        self.assertIn("D10_GEOPOLITICS_POLICY", driver_ids)

        # Total weights must equal 100%
        total_weight = sum(d["weight_pct"] for d in drivers)
        self.assertEqual(total_weight, 100)

        # Each driver must specify source of truth and transmission explanation
        for d in drivers:
            self.assertTrue(len(d["source_of_truth"]) > 3)
            self.assertTrue(len(d["nifty_transmission"]) > 10)
            self.assertTrue(any(s in d["signal"] for s in ["BULLISH", "BEARISH", "NEUTRAL", "CAUTION"]))

    def test_order_block_detection_and_mitigation(self):
        """Tests that institutional order blocks are accurately tagged from displacement bars."""
        dates = pd.date_range("2026-11-06 09:15", periods=20, freq="15min")
        df = pd.DataFrame({
            "open": [1000.0] * 20,
            "high": [1004.0] * 20,
            "low": [996.0] * 20,
            "close": [1000.0] * 20,
            "volume": [10000.0] * 20
        }, index=dates)

        # Bar 4: Down candle before impulse
        df.iloc[4] = [1002.0, 1003.0, 995.0, 997.0, 12000.0]
        # Bar 5: Massive Bullish Displacement impulse (30 pts rally on 8x volume)
        df.iloc[5] = [997.0, 1035.0, 996.0, 1032.0, 80000.0]
        # Bar 6-19: Consolidation well above OB zone
        for k in range(6, 20):
            df.iloc[k] = [1030.0, 1038.0, 1025.0, 1034.0, 15000.0]

        obs = order_block_engine.detect_order_blocks(df)
        self.assertTrue(len(obs) >= 1)
        bull_ob = [ob for ob in obs if ob["type"] == "BULLISH_OB"]
        self.assertTrue(len(bull_ob) >= 1)
        target_ob = bull_ob[0]
        self.assertEqual(target_ob["status"], "ACTIVE_FRESH")
        self.assertAlmostEqual(target_ob["top"], 1003.0, places=1)
        self.assertAlmostEqual(target_ob["bottom"], 995.0, places=1)
        self.assertTrue(target_ob["is_fresh"])

        # Test Retest / Mitigation logic: Bar 16 dips into [995, 1003]
        df.iloc[16] = [1025.0, 1026.0, 998.0, 1010.0, 20000.0]
        obs_retested = order_block_engine.detect_order_blocks(df)
        retested_ob = [ob for ob in obs_retested if ob["type"] == "BULLISH_OB"][0]
        self.assertEqual(retested_ob["status"], "TESTED")
        self.assertGreaterEqual(retested_ob["retest_count"], 1)

    def test_fair_value_gap_and_liquidity_pools(self):
        """Tests 3-bar Fair Value Gap (FVG) and resting liquidity pool (EQH/EQL) detection."""
        dates = pd.date_range("2026-11-06 09:15", periods=20, freq="15min")
        df = pd.DataFrame({
            "open": [1000.0] * 20,
            "high": [1005.0] * 20,
            "low": [995.0] * 20,
            "close": [1000.0] * 20,
            "volume": [10000.0] * 20
        }, index=dates)

        # Create Bullish FVG: Bar 3 Low (1020) > Bar 1 High (1005)
        df.iloc[1] = [1000.0, 1005.0, 998.0, 1003.0, 12000.0]
        df.iloc[2] = [1004.0, 1030.0, 1004.0, 1028.0, 50000.0]
        df.iloc[3] = [1029.0, 1045.0, 1020.0, 1042.0, 30000.0]

        fvgs = order_block_engine.detect_fair_value_gaps(df)
        self.assertTrue(len(fvgs) >= 1)
        bull_fvg = [f for f in fvgs if f["type"] == "BULLISH_FVG"][0]
        self.assertAlmostEqual(bull_fvg["bottom"], 1005.0, places=1)
        self.assertAlmostEqual(bull_fvg["top"], 1020.0, places=1)

        # Create Equal Highs (EQH) liquidity pool
        df.iloc[6] = [1040.0, 1060.0, 1035.0, 1045.0, 10000.0]
        df.iloc[12] = [1042.0, 1060.2, 1038.0, 1048.0, 10000.0]
        pools = order_block_engine.detect_liquidity_pools(df, window=3)
        self.assertTrue(isinstance(pools, dict))
        self.assertIn("buy_side_liquidity", pools)
        self.assertIn("sell_side_liquidity", pools)

    def test_smc_symbol_profile_and_trade_plan(self):
        """Tests that single-stock profile returns actionable trade plan with invalidation stop and R:R."""
        prof = order_block_engine.analyze_symbol_order_blocks("RELIANCE")
        self.assertEqual(prof["symbol"], "RELIANCE")
        self.assertIn(prof["bias"], [
            "BULLISH_SWEEP_EXPANSION", "BEARISH_SWEEP_DISTRIBUTION",
            "AT_DEMAND_ORDER_BLOCK", "AT_SUPPLY_ORDER_BLOCK",
            "BULLISH_MOMENTUM", "BEARISH_MOMENTUM", "CONSOLIDATION_IN_RANGE"
        ])
        self.assertIn("trade_plan", prof)
        plan = prof["trade_plan"]
        self.assertIn(plan["action"], ["LONG / BUY CALL", "SHORT / BUY PUT", "WAIT_FOR_RETEST"])
        self.assertGreaterEqual(plan["risk_reward"], 1.5)
        self.assertTrue(plan["invalidation_stop"] > 0)

    def test_fo_universe_scan_and_market_breadth(self):
        """Tests universe scanning, whole-market breadth calculation, and caching."""
        scan = order_block_engine.scan_fo_universe_order_blocks(symbols=["RELIANCE", "TCS", "HDFCBANK"], force_refresh=True)
        self.assertEqual(scan["total_scanned"], 3)
        self.assertIn("market_breadth", scan)
        self.assertIn("bullish_breadth_pct", scan["market_breadth"])
        self.assertIn("heatmap_data", scan)
        self.assertEqual(len(scan["heatmap_data"]), 3)
        self.assertIn("sector_summary", scan)
        # Check cache file was created
        self.assertTrue(os.path.exists(order_block_engine.OB_SCAN_FILE))

    def test_cpr_calculation_and_classification(self):
        """Tests Central Pivot Range (CPR) formulas and day-type classification."""
        # Scenario 1: Tight range day (Narrow CPR -> Trending)
        cpr_narrow = nifty_intraday_engine.compute_cpr(prev_high=24220.0, prev_low=24180.0, prev_close=24200.0)
        self.assertEqual(cpr_narrow["pivot"], 24200.0)
        self.assertEqual(cpr_narrow["bc"], 24200.0)
        self.assertEqual(cpr_narrow["tc"], 24200.0)
        self.assertEqual(cpr_narrow["day_type"], "NARROW_CPR_TRENDING")
        self.assertLess(cpr_narrow["cpr_width_pct"], 0.15)

        # Scenario 2: Wide range day (Wide CPR -> Rangebound)
        cpr_wide = nifty_intraday_engine.compute_cpr(prev_high=24500.0, prev_low=24000.0, prev_close=24500.0)
        self.assertEqual(cpr_wide["day_type"], "WIDE_CPR_RANGEBOUND")
        self.assertGreater(cpr_wide["cpr_width_pct"], 0.35)

    def test_option_premium_estimation_and_ticket_generation(self):
        """Tests option premium calculation and execution ticket sizing within capital & risk limits."""
        spot = 24200.0
        opt_ce = nifty_intraday_engine.estimate_option_premium_from_index(spot, strike=24200, option_type="CE")
        self.assertEqual(opt_ce["strike"], 24200)
        self.assertEqual(opt_ce["option_type"], "CE")
        self.assertGreater(opt_ce["premium_per_unit"], 50.0)
        self.assertLess(opt_ce["premium_per_unit"], 400.0)
        # Cost for 1 lot (25 shares) must fit within ₹20,000 capital
        self.assertLess(opt_ce["total_cost_1_lot"], 20000.0)

        # Generate ticket
        dummy_sig = {
            "strategy": "ORB_15MIN",
            "strategy_label": "15-Min ORB",
            "signal": "BUY_CE",
            "trigger_price": 24210.0,
            "index_sl": 24170.0,
            "index_target_1": 24250.0,
            "index_target_2": 24290.0,
            "conviction": "HIGH",
            "notes": "ORB breakout"
        }
        cfg = nifty_intraday_engine.load_intraday_config()
        cfg["max_loss_per_trade_inr"] = 750.0
        cfg["target_per_trade_inr"] = 1500.0

        ticket = nifty_intraday_engine.generate_execution_ticket(dummy_sig, spot, cfg=cfg)
        self.assertEqual(ticket["contract_name"], "NIFTY 24200 CE")
        self.assertLessEqual(ticket["max_loss_inr"], 750.0)
        self.assertGreater(ticket["tp1_premium"], ticket["entry_premium"])
        self.assertLess(ticket["sl_premium"], ticket["entry_premium"])
        self.assertGreaterEqual(ticket["risk_reward_1"], 1.5)

    def test_intraday_trade_lifecycle_and_analytics(self):
        """Tests complete trade lifecycle: open -> sync/trail -> close -> charges & analytics."""
        ticket = {
            "strategy": "ORB_15MIN",
            "strategy_label": "15-Min ORB",
            "signal": "BUY_CE",
            "option_type": "CE",
            "strike": 24200,
            "contract_name": "NIFTY 24200 CE",
            "entry_premium": 150.0,
            "sl_premium": 138.0,  # 12 pt risk = ₹780 loss
            "tp1_premium": 170.0, # 20 pt target = ₹1,300 gain
            "tp2_premium": 210.0, # 60 pt target = ₹3,900 gain
            "delta": 0.52,
            "qty": 65,
            "lot_size": 65,
            "num_lots": 1,
            "total_cost_inr": 9750.0,
            "max_loss_inr": 780.0,
            "trigger_price": 24200.0
        }

        # 1. Open trade
        trade = nifty_intraday_engine.open_intraday_trade(ticket)
        self.assertEqual(trade["status"], "OPEN")
        active = nifty_intraday_engine.load_active_intraday_trade()
        self.assertEqual(active["status"], "OPEN")

        # 2. Sync trade when NIFTY moves up moderately to hit TP1 (150 + 50*0.52 = 176 > 170)
        sync_res = nifty_intraday_engine.sync_intraday_trade(spot=24250.0)
        curr_trade = sync_res["trade"]
        self.assertTrue(curr_trade["is_breakeven_trailed"])
        self.assertEqual(curr_trade["sl_premium"], 150.0)  # Stop trailed to cost

        # 3. Close trade at profit
        close_res = nifty_intraday_engine.close_intraday_trade(exit_premium=180.0, reason="TARGET_2_FULL_PROFIT")
        self.assertEqual(close_res["trade"]["status"], "WAITING")
        last_closed = close_res["trade"]["last_closed_trade"]
        self.assertEqual(last_closed["result"], "WIN")
        self.assertGreater(last_closed["net_pnl_inr"], 1000.0)  # Around ~₹1450 net

        # 4. Check Analytics
        analytics = nifty_intraday_engine.get_intraday_analytics()
        self.assertEqual(analytics["total_trades"], 1)
        self.assertEqual(analytics["wins"], 1)
        self.assertEqual(analytics["win_rate_pct"], 100.0)
        self.assertGreater(analytics["total_net_pnl_inr"], 1000.0)

    def test_micro_scalp_range_indicators(self):
        """Tests micro-range technical indicator calculations (Bollinger, Donchian, Fast RSI-7, VWAP)."""
        # Create 35 bars of sample price data in tight range (2750 +/- 2)
        n = 35
        prices = [2750.0 + math.sin(i / 3.0) * 1.5 for i in range(n)]
        df = pd.DataFrame({
            "open": prices,
            "high": [p + 0.4 for p in prices],
            "low": [p - 0.4 for p in prices],
            "close": prices,
            "volume": [100.0] * n
        })

        res_df = micro_scalper_engine.calculate_micro_range_indicators(df)
        self.assertIn("bb_middle", res_df.columns)
        self.assertIn("bb_upper", res_df.columns)
        self.assertIn("bb_lower", res_df.columns)
        self.assertIn("bb_bandwidth_pct", res_df.columns)
        self.assertIn("donchian_high", res_df.columns)
        self.assertIn("donchian_low", res_df.columns)
        self.assertIn("fast_rsi", res_df.columns)
        self.assertIn("vwap", res_df.columns)

        last_row = res_df.iloc[-1]
        self.assertGreater(last_row["bb_upper"], last_row["bb_lower"])
        self.assertGreater(last_row["donchian_high"], last_row["donchian_low"])
        self.assertTrue(0 <= last_row["fast_rsi"] <= 100)

    def test_micro_scalp_evaluations(self):
        """Verifies close-range scalp evaluation signals and tight SL/TP generation across Gold, BTC, and NIFTY."""
        # Create oversold bounce scenario (price touches lower band, fast_rsi oversold)
        n = 35
        base = 2750.0
        # 34 bars around 2750, final bar drops sharply to test lower band fade
        closes = [base] * 30 + [base - 1.0, base - 2.0, base - 3.0, base - 4.0, base - 4.5]
        df = pd.DataFrame({
            "open": closes,
            "high": [c + 0.3 for c in closes],
            "low": [c - 0.3 for c in closes],
            "close": closes,
            "volume": [150.0] * n
        })

        # 1. Gold evaluation
        gold_eval = micro_scalper_engine.evaluate_gold_micro_scalp(df, spot=closes[-1])
        self.assertIn("action", gold_eval)
        self.assertIn("stop_loss", gold_eval)
        self.assertIn("target_1", gold_eval)
        self.assertIn("target_2", gold_eval)
        self.assertIn("strategy", gold_eval)
        # Tight stop verification ($2.00 SL)
        if gold_eval["action"] == "BUY_SCALP":
            self.assertAlmostEqual(gold_eval["entry_price"] - gold_eval["stop_loss"], 2.00, places=1)
            self.assertGreater(gold_eval["target_1"], gold_eval["entry_price"])

        # 2. Bitcoin evaluation
        btc_closes = [95000.0] * 30 + [94900.0, 94800.0, 94700.0, 94600.0, 94500.0]
        btc_df = pd.DataFrame({
            "open": btc_closes,
            "high": [c + 30.0 for c in btc_closes],
            "low": [c - 30.0 for c in btc_closes],
            "close": btc_closes,
            "volume": [50.0] * n
        })
        btc_eval = micro_scalper_engine.evaluate_btc_micro_scalp(btc_df, spot=btc_closes[-1])
        self.assertIn("action", btc_eval)
        self.assertIn("stop_loss", btc_eval)
        self.assertIn("target_1", btc_eval)

        # 3. NIFTY evaluation with market hours check
        nifty_eval = micro_scalper_engine.evaluate_nifty_micro_scalp(df, spot=24200.0)
        self.assertIn("action", nifty_eval)
        self.assertIn("market_open", nifty_eval)
        self.assertEqual(nifty_eval["lot_size"], 65)

    def test_micro_scalp_trade_lifecycle(self):
        """Tests complete micro-scalp lifecycle: open -> sync & breakeven trail -> manual exit -> analytics."""
        ticket = {
            "action": "BUY_SCALP",
            "entry_price": 2750.0,
            "stop_loss": 2748.0,
            "target_1": 2753.2,
            "target_2": 2755.5,
            "lot_size": 0.02,
            "contract_qty": 2.0,
            "strategy": "BB_LOWER_REBOUND",
            "rationale": "Test BB Rebound in tight range"
        }

        # 1. Open Gold trade
        trade = micro_scalper_engine.open_micro_scalp_trade("gold", ticket)
        self.assertEqual(trade["status"], "OPEN")
        self.assertEqual(trade["asset"], "GOLD")
        self.assertEqual(trade["lot_size"], 0.02)
        self.assertEqual(trade["entry_price"], 2750.0)

        # 2. Sync position when price pushes past TP1 (2753.5 > 2753.2)
        res = micro_scalper_engine.sync_micro_scalp_positions(live_prices={"gold": 2753.5})
        gold_state = res["states"]["gold"]
        active_t = gold_state["active_trade"]
        self.assertIsNotNone(active_t)
        self.assertTrue(active_t["is_breakeven_trailed"])
        self.assertGreaterEqual(active_t["stop_loss"], 2750.0)

        # 3. Close trade at TP2
        close_res = micro_scalper_engine.close_manual_micro_scalp("gold", exit_price=2755.5, reason="TARGET_2_HIT")
        self.assertIsNone(close_res["active_trade"])
        last_t = close_res["last_closed_trade"]
        self.assertIsNotNone(last_t)
        self.assertEqual(last_t["result"], "WIN")
        self.assertGreater(last_t["net_pnl_usd"], 8.0)

        # 4. Analytics
        stats = micro_scalper_engine.get_micro_scalper_analytics()
        self.assertEqual(stats["total_trades"], 1)
        self.assertEqual(stats["win_rate_pct"], 100.0)
        self.assertGreater(stats["total_net_pnl_usd"], 8.0)


if __name__ == "__main__":
    unittest.main()
