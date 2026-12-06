import React, { useEffect, useState } from 'react';
import { ScalperSetup } from '../types';
import { fetchScalper } from '../services/api';
import { TradingViewChart } from '../components/TradingViewChart';
import { TradingChart } from '../components/TradingChart';
import { Zap, ShieldCheck, TrendingUp, TrendingDown, Activity, BarChart2, Crosshair, PauseCircle, CheckCircle2 } from 'lucide-react';

interface CryptoDeskProps {
  onOpenOrderModal: (data: any) => void;
}

export const CryptoDesk: React.FC<CryptoDeskProps> = ({ onOpenOrderModal }) => {
  const [data, setData] = useState<ScalperSetup | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [chartMode, setChartMode] = useState<'tradingview' | 'radar'>('tradingview');
  const [tvPair, setTvPair] = useState<'BTCUSD' | 'BTCUSDT'>('BTCUSD');

  const loadData = async () => {
    try {
      const res = await fetchScalper('btc');
      setData(res);
    } catch (e) {
      console.error("Failed to load btc scalper data:", e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 3000);
    return () => clearInterval(interval);
  }, []);

  if (loading || !data) {
    return (
      <div className="flex-1 flex items-center justify-center p-8 text-slate-400 font-mono text-xs">
        <div className="flex items-center gap-2">
          <div className="w-2 h-2 rounded-full bg-orange-400 animate-ping"></div>
          Streaming Bitcoin Dual-Timeframe (5m Trend + 1m Trigger) Algorithmic Engine...
        </div>
      </div>
    );
  }

  const { current_price, bias, score, confidence, active_signal, indicators, candles } = data;
  const isBullish = bias === 'BULLISH';
  const isBearish = bias === 'BEARISH';
  const isInTrade = active_signal && (active_signal.action === 'IN_TRADE' || (active_signal as any).is_in_trade);
  const isSignalActive = active_signal && (active_signal.action === 'BUY' || active_signal.action === 'SELL') && !isInTrade;

  return (
    <div className="flex-1 p-5 overflow-y-auto space-y-5">
      {/* Top Bitcoin Matrix: Dual Timeframe Overview */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {/* Spot Price & ATR */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>BITCOIN / USD SPOT</span>
            <span className="text-[10px] bg-orange-950/60 text-orange-400 px-1.5 py-0.5 rounded border border-orange-800/60 font-bold">
              1m ATR: ${indicators.atr_1m ? indicators.atr_1m.toFixed(1) : '150.0'}
            </span>
          </div>
          <div className="text-2xl font-bold font-mono text-orange-400 mt-1">
            ${current_price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
          </div>
          <div className="text-xs font-mono text-slate-400 mt-1 flex justify-between">
            <span>VWAP: <strong className="text-white">${indicators.vwap.toFixed(1)}</strong></span>
            <span>EMA9: <strong className="text-blue-400">${(indicators.ema9 || indicators.vwap).toFixed(1)}</strong></span>
          </div>
        </div>

        {/* 5m Macro Regime & Directional Filter */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>5m MACRO REGIME</span>
            <span className="text-[10px] bg-dark-800 text-slate-300 px-1.5 py-0.5 rounded border border-dark-700">
              Confidence: {confidence}
            </span>
          </div>
          <div className={`text-lg font-bold font-mono mt-1 flex items-center gap-1.5 ${isBullish ? 'text-trade-bull' : isBearish ? 'text-trade-bear' : 'text-slate-300'}`}>
            {isBullish ? <TrendingUp className="w-4 h-4" /> : isBearish ? <TrendingDown className="w-4 h-4" /> : <Activity className="w-4 h-4" />}
            {bias} ({score}/100)
          </div>
          <div className="text-xs font-mono text-slate-400 mt-1">
            Filter: <strong className={isBearish ? 'text-red-400' : isBullish ? 'text-emerald-400' : 'text-amber-400'}>
              {isBearish ? 'SHORTS ONLY (No dip-buying)' : isBullish ? 'LONGS ONLY (No fading)' : 'CONSOLIDATION BOUNDARY'}
            </strong>
          </div>
        </div>

        {/* 1m Micro Momentum (MACD & RSI) */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>1m MICRO MOMENTUM</span>
            <span className="text-[10px] bg-dark-800 text-slate-300 px-1.5 py-0.5 rounded border border-dark-700">
              FAST RSI(7): {indicators.rsi7.toFixed(1)}
            </span>
          </div>
          <div className="text-sm font-bold font-mono text-white mt-1">
            MACD Hist: <span className={(indicators.macd_hist || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}>
              {(indicators.macd_hist || 0) >= 0 ? '+' : ''}{(indicators.macd_hist || 0).toFixed(2)}
            </span>
          </div>
          <div className="text-xs font-mono text-slate-400 mt-1">
            BB Range: [${indicators.bb_lower.toFixed(0)} – ${indicators.bb_upper.toFixed(0)}]
          </div>
        </div>

        {/* 10-Bar Donchian Channel */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>10-BAR DONCHIAN</span>
            <span className="text-[10px] bg-dark-800 text-slate-300 px-1.5 py-0.5 rounded border border-dark-700">
              1m SPREAD
            </span>
          </div>
          <div className="text-xs font-mono text-slate-300 mt-1.5 flex justify-between">
            <span>High: <strong className="text-emerald-400">${indicators.donchian_high.toFixed(1)}</strong></span>
            <span>Low: <strong className="text-red-400">${indicators.donchian_low.toFixed(1)}</strong></span>
          </div>
          <div className="text-[11px] font-mono text-slate-400 mt-1">
            Spread: ${(indicators.donchian_high - indicators.donchian_low).toFixed(1)}
          </div>
        </div>
      </div>

      {/* Chart Engine Switcher */}
      <div className="flex items-center justify-between pb-1">
        <div className="flex items-center space-x-2 bg-dark-900 p-1 rounded-xl border border-dark-700/80">
          <button
            onClick={() => setChartMode('tradingview')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all ${
              chartMode === 'tradingview'
                ? 'bg-blue-600 text-white shadow-md shadow-blue-500/20'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <BarChart2 className="w-3.5 h-3.5" /> TradingView Live (1m-1M)
          </button>
          <button
            onClick={() => setChartMode('radar')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all ${
              chartMode === 'radar'
                ? 'bg-orange-600 text-white shadow-md shadow-orange-500/20'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Crosshair className="w-3.5 h-3.5" /> Micro-Scalp Execution Radar
          </button>
        </div>
        <div className="flex items-center space-x-2 text-xs font-mono text-slate-400">
          <span>Live Feed:</span>
          <div className="inline-flex items-center bg-dark-900 p-0.5 rounded-lg border border-dark-700/80">
            <button
              onClick={() => setTvPair('BTCUSD')}
              className={`px-2 py-0.5 rounded text-[11px] font-bold transition-all ${
                tvPair === 'BTCUSD'
                  ? 'bg-orange-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
              title="Fiat USD Spot (Coinbase)"
            >
              BTC/USD
            </button>
            <button
              onClick={() => setTvPair('BTCUSDT')}
              className={`px-2 py-0.5 rounded text-[11px] font-bold transition-all ${
                tvPair === 'BTCUSDT'
                  ? 'bg-orange-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
              title="TetherUS Spot (Binance)"
            >
              BTC/USDT
            </button>
          </div>
          <strong className="text-orange-400 hidden sm:inline">
            {tvPair === 'BTCUSD' ? 'COINBASE:BTCUSD' : 'BINANCE:BTCUSDT'}
          </strong>
        </div>
      </div>

      {/* Active Chart Display */}
      {chartMode === 'tradingview' ? (
        <TradingViewChart
          symbol={tvPair === 'BTCUSD' ? 'COINBASE:BTCUSD' : 'BINANCE:BTCUSDT'}
          title={tvPair === 'BTCUSD' ? 'BITCOIN (BTC/USD) LIVE CHART' : 'BINANCE BTC/USDT LIVE CHART'}
          defaultInterval="1"
          height={480}
        />
      ) : (
        <TradingChart
          candles={candles}
          vwap={indicators.vwap}
          bbUpper={indicators.bb_upper}
          bbMiddle={indicators.bb_middle}
          bbLower={indicators.bb_lower}
          symbol="BITCOIN (BTC/USD)"
          height={420}
        />
      )}

      {/* Live Scalping Confluence Action Card */}
      <div className="p-5 rounded-xl bg-dark-900 border border-dark-700/80 shadow-xl space-y-3">
        <div className="flex items-center justify-between pb-3 border-b border-dark-700/80">
          <div className="flex items-center space-x-2">
            <Zap className="w-5 h-5 text-orange-400" />
            <h3 className="font-bold text-sm text-white font-mono tracking-wide">
              BTC/USD DUAL-TIMEFRAME SCALP ENGINE
            </h3>
          </div>
          <span className="text-xs font-mono text-orange-400 bg-orange-950/40 px-2 py-0.5 rounded border border-orange-800/40">
            DYNAMIC ATR RISK: 1.5R TP1 (Auto-Breakeven) / 2.5R TP2
          </span>
        </div>

        {isInTrade ? (
          /* Active Trade Lock Card */
          <div className="p-4 bg-dark-850 rounded-xl border border-blue-500/40 font-mono text-xs space-y-3">
            <div className="flex items-center justify-between border-b border-dark-700/60 pb-2">
              <div className="flex items-center gap-2 text-blue-400 font-bold">
                <ShieldCheck className="w-4 h-4 text-trade-accent" />
                <span>ACTIVE POSITION MANAGEMENT MODE</span>
              </div>
              <span className="text-[10px] bg-blue-950/80 text-blue-300 px-2 py-0.5 rounded border border-blue-700">
                LOCKED TO POSITION
              </span>
            </div>
            <p className="text-slate-200 leading-relaxed font-semibold">
              {active_signal.reason}
            </p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-1">
              <div className="p-2.5 rounded-lg bg-dark-900 border border-dark-700">
                <span className="text-[10px] text-slate-400 block">CURRENT SPOT</span>
                <span className="text-white font-bold text-sm">${current_price.toLocaleString()}</span>
              </div>
              <div className="p-2.5 rounded-lg bg-dark-900 border border-dark-700">
                <span className="text-[10px] text-red-400 block">ACTIVE STOP LOSS</span>
                <span className="text-red-400 font-bold text-sm">${active_signal.sl.toFixed(1)}</span>
              </div>
              <div className="p-2.5 rounded-lg bg-dark-900 border border-dark-700">
                <span className="text-[10px] text-emerald-400 block">TARGET 1 / TARGET 2</span>
                <span className="text-emerald-400 font-bold text-sm">${active_signal.tp1.toFixed(1)} / ${active_signal.tp2.toFixed(1)}</span>
              </div>
            </div>
          </div>
        ) : isSignalActive ? (
          <div className="grid grid-cols-1 md:grid-cols-5 gap-4 items-center">
            {/* Signal Details */}
            <div className="p-3 bg-dark-850 rounded-xl border border-dark-700 col-span-2">
              <div className="flex items-center justify-between">
                <span className={`text-xs font-bold font-mono px-2 py-0.5 rounded border ${
                  active_signal.action === 'BUY' 
                    ? 'bg-emerald-950 text-emerald-400 border-emerald-700' 
                    : 'bg-red-950 text-red-400 border-red-700'
                }`}>
                  {active_signal.action} SIGNAL (CONFIRMED)
                </span>
                <span className="text-xs text-orange-400 font-mono font-bold">
                  {active_signal.urgency}
                </span>
              </div>
              <p className="text-xs text-slate-300 font-mono mt-2 leading-relaxed">
                {active_signal.reason}
              </p>
            </div>

            {/* Entry Zone */}
            <div className="p-3 bg-dark-850 rounded-xl border border-dark-700 font-mono text-xs space-y-1">
              <span className="text-[10px] text-slate-400 block">ENTRY ZONE</span>
              <span className="text-white font-bold block">
                ${active_signal.entry_zone[0].toFixed(1)} - ${active_signal.entry_zone[1].toFixed(1)}
              </span>
              <span className="text-emerald-400 text-[10px] font-bold">R:R {active_signal.risk_reward}</span>
            </div>

            {/* Stop Loss & Targets */}
            <div className="p-3 bg-dark-850 rounded-xl border border-dark-700 font-mono text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-[10px] text-red-400">STOP LOSS:</span>
                <span className="text-red-400 font-bold">${active_signal.sl.toFixed(1)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[10px] text-emerald-400">TP1 (BE Ratchet):</span>
                <span className="text-emerald-400 font-bold">${active_signal.tp1.toFixed(1)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[10px] text-emerald-300">TP2 Runner:</span>
                <span className="text-emerald-300 font-bold">${active_signal.tp2.toFixed(1)}</span>
              </div>
            </div>

            {/* Execute Button */}
            <div className="flex justify-center md:justify-end">
              <button
                onClick={() => onOpenOrderModal({
                  symbol: 'BTCUSD',
                  strategyName: 'Bitcoin Dual-Timeframe Scalp',
                  direction: active_signal.action === 'BUY' ? 'LONG' : 'SHORT',
                  quantity: 0.05,
                  entryPrice: current_price,
                  slPrice: active_signal.sl,
                  tpPrice: active_signal.tp1,
                })}
                className="w-full py-3.5 px-4 rounded-xl bg-orange-500 hover:bg-orange-600 text-dark-950 font-mono font-extrabold text-xs uppercase tracking-wider transition-all shadow-lg shadow-orange-500/20 flex items-center justify-center gap-1.5"
              >
                <Zap className="w-4 h-4" /> Execute {active_signal.action}
              </button>
            </div>
          </div>
        ) : (
          /* High Discipline Stand-Aside Card */
          <div className="p-4 bg-dark-850 rounded-xl border border-amber-500/30 font-mono text-xs space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-amber-400 font-bold">
                <PauseCircle className="w-4 h-4" />
                <span>STAND ASIDE (NO BLIND SIGNALS)</span>
              </div>
              <span className="text-[10px] text-slate-400 bg-dark-900 px-2 py-0.5 rounded border border-dark-700">
                Score: {score}/100 (Threshold: 70)
              </span>
            </div>
            <p className="text-slate-300 leading-relaxed">
              {active_signal?.reason || "5m trend and 1m micro-indicators are not yet aligned. Engine avoids forcing low-probability chop trades to protect capital."}
            </p>
            <div className="text-[11px] text-slate-400 flex items-center gap-2 pt-1 border-t border-dark-700/60">
              <CheckCircle2 className="w-3.5 h-3.5 text-blue-400" />
              <span>Background agent continuously monitoring 1m candles for confirmed pullback rejection.</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
