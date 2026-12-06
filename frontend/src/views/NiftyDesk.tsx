import React, { useEffect, useState } from 'react';
import { NiftyStrategyData } from '../types';
import { fetchNiftyStrategy } from '../services/api';
import { 
  Zap, 
  Layers, 
  Target, 
  ArrowUpRight, 
  ArrowDownRight, 
  ExternalLink,
  ShieldCheck,
  TrendingUp,
  Activity,
  Percent
} from 'lucide-react';

interface NiftyDeskProps {
  onOpenOrderModal: (data: any) => void;
}

export const NiftyDesk: React.FC<NiftyDeskProps> = ({ onOpenOrderModal }) => {
  const [data, setData] = useState<NiftyStrategyData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const loadData = async () => {
    try {
      const res = await fetchNiftyStrategy();
      setData(res);
    } catch (e) {
      console.error("Failed to load nifty strategy data:", e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 4000);
    return () => clearInterval(interval);
  }, []);

  if (loading || !data) {
    return (
      <div className="flex-1 flex items-center justify-center p-8 text-slate-400 font-mono text-xs">
        <div className="flex items-center gap-2">
          <div className="w-2 h-2 rounded-full bg-emerald-400 animate-ping"></div>
          Calculating NIFTY CPR, 15m ORB & Option Greeks Matrix...
        </div>
      </div>
    );
  }

  const { spot_price, vwap, ema9, ema21, cpr, orb_15m, range_box, active_setups } = data;

  // Calculate ATM Strike (50 pt intervals for NIFTY 50)
  const atmStrike = Math.round(spot_price / 50) * 50;
  const strikes = [
    atmStrike - 100,
    atmStrike - 50,
    atmStrike,
    atmStrike + 50,
    atmStrike + 100,
  ];

  // Helper to approximate intraday option premium
  const estimatePremium = (strike: number, type: 'CE' | 'PE') => {
    const intrinsic = type === 'CE' 
      ? Math.max(0, spot_price - strike) 
      : Math.max(0, strike - spot_price);
    const distFromAtm = Math.abs(spot_price - strike);
    const timeValue = Math.max(25, 115 - distFromAtm * 0.45);
    return Math.max(12, intrinsic + timeValue);
  };

  const getDelta = (strike: number, type: 'CE' | 'PE') => {
    const diff = (spot_price - strike) / 100;
    if (type === 'CE') {
      const d = 0.50 + diff * 0.25;
      return Math.min(0.95, Math.max(0.05, d)).toFixed(2);
    } else {
      const d = -0.50 + diff * 0.25;
      return Math.min(-0.05, Math.max(-0.95, d)).toFixed(2);
    }
  };

  return (
    <div className="flex-1 p-5 overflow-y-auto space-y-5">
      {/* Top NIFTY Strategy Bar */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {/* Spot Price & Lot Size */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>NIFTY 50 SPOT</span>
            <span className="text-[10px] bg-emerald-950/60 text-emerald-400 px-1.5 py-0.5 rounded border border-emerald-800/60 font-bold">
              NSE LOT: 65
            </span>
          </div>
          <div className="text-2xl font-bold font-mono text-emerald-400 mt-1">
            {spot_price.toFixed(2)}
          </div>
          <div className="text-xs font-mono text-slate-400 mt-1 flex justify-between">
            <span>VWAP: <strong className="text-white">{vwap > 0 ? vwap.toFixed(1) : spot_price.toFixed(1)}</strong></span>
            <span>EMA9: <strong className="text-blue-400">{ema9.toFixed(1)}</strong></span>
          </div>
        </div>

        {/* CPR Bias */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>CPR ANALYSIS</span>
            <span className="text-[10px] bg-dark-800 text-slate-300 px-1.5 py-0.5 rounded border border-dark-700">
              {cpr.cpr_type}
            </span>
          </div>
          <div className="text-base font-bold font-mono text-white mt-1 truncate">
            {cpr.intraday_bias}
          </div>
          <div className="text-xs font-mono text-slate-400 mt-1">
            Pivot: <strong className="text-amber-300">{cpr.pivot.toFixed(1)}</strong> | Width: {cpr.range_width_pts.toFixed(1)} pts
          </div>
        </div>

        {/* 15m Opening Range (ORB) */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>15m OPENING RANGE</span>
            <span className="text-[10px] bg-dark-800 text-slate-300 px-1.5 py-0.5 rounded border border-dark-700">
              09:15 - 09:30 IST
            </span>
          </div>
          <div className="text-base font-bold font-mono text-white mt-1">
            {orb_15m.status}
          </div>
          <div className="text-xs font-mono text-slate-400 mt-1 flex justify-between">
            <span>High: <strong className="text-emerald-400">{orb_15m.high.toFixed(1)}</strong></span>
            <span>Low: <strong className="text-red-400">{orb_15m.low.toFixed(1)}</strong></span>
            <span>R: {orb_15m.range_pts.toFixed(1)}</span>
          </div>
        </div>

        {/* Box Compression / Close Range */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>CLOSE-RANGE ENGINE</span>
            <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded border ${
              range_box.is_compressing 
                ? 'bg-amber-950 text-amber-400 border-amber-800' 
                : 'bg-dark-800 text-slate-400 border-dark-700'
            }`}>
              {range_box.is_compressing ? 'COMPRESSION DETECTED' : 'NORMAL SPREAD'}
            </span>
          </div>
          <div className="text-xs font-mono text-slate-200 font-semibold mt-2 line-clamp-1">
            {range_box.tactical_recommendation}
          </div>
          <div className="text-[11px] font-mono text-slate-400 mt-1">
            Box Range: [{range_box.low.toFixed(1)} – {range_box.high.toFixed(1)}] ({range_box.box_height_pts.toFixed(1)} pts)
          </div>
        </div>
      </div>

      {/* External TradingView Direct Launch Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-3 bg-dark-900 rounded-xl border border-dark-700/80 shadow-md">
        <div className="flex items-center space-x-2 text-xs font-mono text-slate-300">
          <Activity className="w-4 h-4 text-emerald-400" />
          <span className="font-bold text-white">NSE Options Trading Matrix</span>
          <span className="text-slate-500">|</span>
          <span className="text-slate-400">NSE contracts require official standalone charts</span>
        </div>
        <div className="flex items-center space-x-2">
          <a
            href="https://in.tradingview.com/chart/?symbol=NSE%3ANIFTY"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-dark-850 hover:bg-dark-800 text-emerald-400 hover:text-emerald-300 border border-emerald-800/60 text-xs font-mono font-bold transition-all"
            title="Open official full NIFTY 50 chart on TradingView"
          >
            <ExternalLink className="w-3.5 h-3.5" /> Open NIFTY 50 Chart ↗
          </a>
          <a
            href="https://in.tradingview.com/chart/?symbol=NSE%3ABANKNIFTY"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-dark-850 hover:bg-dark-800 text-blue-400 hover:text-blue-300 border border-blue-800/60 text-xs font-mono font-bold transition-all"
            title="Open official full BANK NIFTY chart on TradingView"
          >
            <ExternalLink className="w-3.5 h-3.5" /> Open BANK NIFTY Chart ↗
          </a>
        </div>
      </div>

      {/* Live Intraday Option Chain & Greeks Grid */}
      <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg space-y-3">
        <div className="flex items-center justify-between border-b border-dark-700/80 pb-2">
          <div className="flex items-center space-x-2">
            <Percent className="w-4 h-4 text-trade-accent" />
            <span className="text-xs font-bold font-mono text-white">
              INTRADAY OPTION CHAIN MATRIX (LOT: 65)
            </span>
          </div>
          <div className="text-[11px] font-mono text-slate-400">
            ATM Strike: <strong className="text-amber-400">{atmStrike}</strong> | Step: 50 pts
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs border-collapse">
            <thead>
              <tr className="bg-dark-850 text-slate-400 border-b border-dark-700/60">
                <th className="py-2.5 px-3 text-center text-emerald-400 font-bold">CALL (CE) ACTION</th>
                <th className="py-2.5 px-3 text-right text-emerald-400">DELTA</th>
                <th className="py-2.5 px-3 text-right text-emerald-400 font-bold">CE PREMIUM</th>
                <th className="py-2.5 px-4 text-center font-bold text-white bg-dark-800">STRIKE</th>
                <th className="py-2.5 px-3 text-left text-red-400 font-bold">PE PREMIUM</th>
                <th className="py-2.5 px-3 text-left text-red-400">DELTA</th>
                <th className="py-2.5 px-3 text-center text-red-400 font-bold">PUT (PE) ACTION</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-dark-700/50">
              {strikes.map((strk) => {
                const isAtm = strk === atmStrike;
                const cePrem = estimatePremium(strk, 'CE');
                const pePrem = estimatePremium(strk, 'PE');
                const ceDelta = getDelta(strk, 'CE');
                const peDelta = getDelta(strk, 'PE');

                return (
                  <tr 
                    key={strk} 
                    className={`transition-colors hover:bg-dark-800/60 ${isAtm ? 'bg-amber-950/20 font-bold' : ''}`}
                  >
                    {/* CE Buy Button */}
                    <td className="py-2.5 px-3 text-center">
                      <button
                        onClick={() => onOpenOrderModal({
                          symbol: `NIFTY ${strk} CE`,
                          strategyName: 'NIFTY ATM CALL SCALP',
                          direction: 'LONG',
                          quantity: 65,
                          entryPrice: cePrem,
                          slPrice: cePrem - 8,
                          tpPrice: cePrem + 20,
                          optionStrike: strk.toString(),
                          optionType: 'CE',
                          riskInr: 520,
                          estProfitInr: 1300,
                        })}
                        className="px-2.5 py-1 rounded bg-emerald-950 hover:bg-emerald-900 text-emerald-400 border border-emerald-800 text-[11px] font-bold transition-all inline-flex items-center gap-1 shadow-sm"
                      >
                        <Zap className="w-3 h-3" /> BUY CE
                      </button>
                    </td>

                    {/* CE Delta */}
                    <td className="py-2.5 px-3 text-right text-slate-300">
                      +{ceDelta}
                    </td>

                    {/* CE Premium */}
                    <td className="py-2.5 px-3 text-right text-emerald-400 font-bold">
                      ₹{cePrem.toFixed(1)}
                    </td>

                    {/* Strike */}
                    <td className={`py-2.5 px-4 text-center font-bold text-sm bg-dark-800/80 ${
                      isAtm ? 'text-amber-400 border-x border-amber-500/40' : 'text-white'
                    }`}>
                      {strk} {isAtm && <span className="text-[10px] text-amber-300 ml-1">(ATM)</span>}
                    </td>

                    {/* PE Premium */}
                    <td className="py-2.5 px-3 text-left text-red-400 font-bold">
                      ₹{pePrem.toFixed(1)}
                    </td>

                    {/* PE Delta */}
                    <td className="py-2.5 px-3 text-left text-slate-300">
                      {peDelta}
                    </td>

                    {/* PE Buy Button */}
                    <td className="py-2.5 px-3 text-center">
                      <button
                        onClick={() => onOpenOrderModal({
                          symbol: `NIFTY ${strk} PE`,
                          strategyName: 'NIFTY ATM PUT SCALP',
                          direction: 'LONG',
                          quantity: 65,
                          entryPrice: pePrem,
                          slPrice: pePrem - 8,
                          tpPrice: pePrem + 20,
                          optionStrike: strk.toString(),
                          optionType: 'PE',
                          riskInr: 520,
                          estProfitInr: 1300,
                        })}
                        className="px-2.5 py-1 rounded bg-red-950 hover:bg-red-900 text-red-400 border border-red-800 text-[11px] font-bold transition-all inline-flex items-center gap-1 shadow-sm"
                      >
                        <Zap className="w-3 h-3" /> BUY PE
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* CPR Levels Breakdown & Live Intraday Option Setups */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* CPR Matrix Panel */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg space-y-3">
          <div className="flex items-center justify-between border-b border-dark-700/80 pb-2">
            <span className="text-xs font-bold font-mono text-white flex items-center gap-1.5">
              <Layers className="w-4 h-4 text-trade-accent" />
              CPR & INTRADAY PIVOT MATRIX
            </span>
            <span className="text-[10px] font-mono text-slate-400">DAILY CALCULATED</span>
          </div>
          <div className="space-y-1.5 font-mono text-xs">
            <div className="flex justify-between py-1 px-2 rounded bg-dark-850 border border-dark-700/40">
              <span className="text-red-400 font-semibold">Resistance 2 (R2)</span>
              <span className="text-white font-bold">{cpr.r2.toFixed(1)}</span>
            </div>
            <div className="flex justify-between py-1 px-2 rounded bg-dark-850 border border-dark-700/40">
              <span className="text-red-400 font-semibold">Resistance 1 (R1)</span>
              <span className="text-white font-bold">{cpr.r1.toFixed(1)}</span>
            </div>
            <div className="flex justify-between py-1 px-2 rounded bg-dark-800/80 border border-blue-500/30">
              <span className="text-blue-300 font-bold">Top Central (TC)</span>
              <span className="text-blue-300 font-bold">{cpr.tc.toFixed(1)}</span>
            </div>
            <div className="flex justify-between py-1 px-2 rounded bg-dark-800/80 border border-amber-500/30">
              <span className="text-amber-300 font-bold">Pivot Point (PP)</span>
              <span className="text-amber-300 font-bold">{cpr.pivot.toFixed(1)}</span>
            </div>
            <div className="flex justify-between py-1 px-2 rounded bg-dark-800/80 border border-blue-500/30">
              <span className="text-blue-300 font-bold">Bottom Central (BC)</span>
              <span className="text-blue-300 font-bold">{cpr.bc.toFixed(1)}</span>
            </div>
            <div className="flex justify-between py-1 px-2 rounded bg-dark-850 border border-dark-700/40">
              <span className="text-emerald-400 font-semibold">Support 1 (S1)</span>
              <span className="text-white font-bold">{cpr.s1.toFixed(1)}</span>
            </div>
            <div className="flex justify-between py-1 px-2 rounded bg-dark-850 border border-dark-700/40">
              <span className="text-emerald-400 font-semibold">Support 2 (S2)</span>
              <span className="text-white font-bold">{cpr.s2.toFixed(1)}</span>
            </div>
          </div>
        </div>

        {/* Actionable Option Setups (2 Cols) */}
        <div className="lg:col-span-2 p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg space-y-3">
          <div className="flex items-center justify-between border-b border-dark-700/80 pb-2">
            <div className="flex items-center space-x-2">
              <Target className="w-4 h-4 text-emerald-400" />
              <span className="text-xs font-bold font-mono text-white">
                ACTIONABLE INTRADAY OPTION SETUPS
              </span>
            </div>
            <span className="text-[10px] font-mono text-slate-400">
              Target: ₹1k–2k | Max Risk: ₹520 (8 pt SL)
            </span>
          </div>

          <div className="space-y-3">
            {active_setups.length === 0 ? (
              <div className="text-center py-8 text-slate-400 font-mono text-xs">
                No setup meeting strict risk-reward criteria at this second. Awaiting next trigger.
              </div>
            ) : (
              active_setups.map((setup, idx) => {
                const isBuy = setup.action === 'BUY';
                return (
                  <div
                    key={idx}
                    className="p-3.5 rounded-xl bg-dark-850 border border-dark-700 hover:border-slate-500 transition-all space-y-2.5"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-2">
                        <span className={`text-xs font-mono font-bold px-2 py-0.5 rounded border ${
                          isBuy ? 'bg-emerald-950 text-emerald-400 border-emerald-700' : 'bg-red-950 text-red-400 border-red-700'
                        }`}>
                          {setup.action} {setup.strike} {setup.option_type}
                        </span>
                        <span className="text-xs font-bold text-white">{setup.type}</span>
                      </div>
                      <div className="text-xs font-mono font-bold text-white">
                        Est. Premium: ₹{setup.estimated_premium.toFixed(1)}
                      </div>
                    </div>

                    <p className="text-xs text-slate-300 font-mono">
                      {setup.description}
                    </p>

                    <div className="grid grid-cols-4 gap-2 text-xs font-mono bg-dark-900 p-2 rounded-lg border border-dark-700/60">
                      <div>
                        <span className="text-[10px] text-slate-400 block">LOT SIZE</span>
                        <span className="text-white font-bold">{setup.lot_size} units</span>
                      </div>
                      <div>
                        <span className="text-[10px] text-red-400 block">STOP LOSS</span>
                        <span className="text-red-400 font-bold">{setup.sl_points} pts (₹{setup.max_risk_inr})</span>
                      </div>
                      <div>
                        <span className="text-[10px] text-emerald-400 block">TARGET PROFIT</span>
                        <span className="text-emerald-400 font-bold">{setup.tp_points} pts (+₹{setup.est_profit_inr})</span>
                      </div>
                      <div className="flex items-center justify-end">
                        <button
                          onClick={() => onOpenOrderModal({
                            symbol: `NIFTY ${setup.strike} ${setup.option_type}`,
                            strategyName: `NIFTY ${setup.type}`,
                            direction: 'LONG',
                            quantity: setup.lot_size,
                            entryPrice: setup.estimated_premium,
                            slPrice: setup.estimated_premium - setup.sl_points,
                            tpPrice: setup.estimated_premium + setup.tp_points,
                            optionStrike: setup.strike,
                            optionType: setup.option_type,
                            riskInr: setup.max_risk_inr,
                            estProfitInr: setup.est_profit_inr,
                          })}
                          className="px-3 py-1.5 rounded-lg bg-trade-bull hover:bg-trade-bullHover text-dark-950 font-bold text-xs font-mono transition-all shadow-md flex items-center gap-1"
                        >
                          <Zap className="w-3.5 h-3.5" /> Execute
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
