import React, { useEffect, useState } from 'react';
import { SMCResponse } from '../types';
import { fetchSMC } from '../services/api';
import { 
  Compass, 
  Layers, 
  ShieldCheck, 
  Target, 
  ExternalLink, 
  TrendingUp, 
  TrendingDown,
  Activity,
  Zap
} from 'lucide-react';

interface SmcDeskProps {
  onOpenOrderModal?: (data: any) => void;
}

export const SmcDesk: React.FC<SmcDeskProps> = ({ onOpenOrderModal }) => {
  const [selectedAsset, setSelectedAsset] = useState<'nifty' | 'gold' | 'btc'>('nifty');
  const [data, setData] = useState<SMCResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const loadData = async (asset: 'nifty' | 'gold' | 'btc') => {
    setLoading(true);
    try {
      const res = await fetchSMC(asset);
      setData(res);
    } catch (e) {
      console.error("Failed to load SMC data:", e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData(selectedAsset);
    const interval = setInterval(() => loadData(selectedAsset), 6000);
    return () => clearInterval(interval);
  }, [selectedAsset]);

  const getTradingViewUrl = (asset: 'nifty' | 'gold' | 'btc') => {
    switch (asset) {
      case 'nifty':
        return 'https://in.tradingview.com/chart/?symbol=NSE%3ANIFTY';
      case 'gold':
        return 'https://www.tradingview.com/chart/?symbol=TVC%3AGOLD';
      case 'btc':
        return 'https://www.tradingview.com/chart/?symbol=COINBASE%3ABTCUSD';
    }
  };

  return (
    <div className="flex-1 p-5 overflow-y-auto space-y-5">
      {/* Asset Selector Tabs & TradingView Launch */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center space-x-2 p-1 bg-dark-900 rounded-xl border border-dark-700/80">
          {(['nifty', 'gold', 'btc'] as const).map((asset) => (
            <button
              key={asset}
              onClick={() => setSelectedAsset(asset)}
              className={`px-4 py-2 rounded-lg font-mono text-xs font-bold transition-all uppercase ${
                selectedAsset === asset
                  ? 'bg-purple-600 text-white shadow-lg shadow-purple-500/20'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {asset === 'nifty' ? 'NIFTY 50' : asset === 'gold' ? 'GOLD (XAU/USD)' : 'BITCOIN (BTC)'}
            </button>
          ))}
        </div>

        <div className="flex items-center space-x-3">
          <a
            href={getTradingViewUrl(selectedAsset)}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-dark-850 hover:bg-dark-800 text-purple-400 hover:text-purple-300 border border-purple-800/60 text-xs font-mono font-bold transition-all"
            title="Open official live chart on TradingView"
          >
            <ExternalLink className="w-3.5 h-3.5" /> View {selectedAsset.toUpperCase()} on TradingView ↗
          </a>
          <div className="text-xs font-mono text-slate-400 hidden sm:flex items-center gap-1.5">
            <Compass className="w-4 h-4 text-purple-400" />
            <span>INSTITUTIONAL LIQUIDITY</span>
          </div>
        </div>
      </div>

      {loading || !data ? (
        <div className="flex-1 flex items-center justify-center p-16 text-slate-400 font-mono text-xs">
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-purple-400 animate-ping"></div>
            Scanning institutional order book & liquidity voids...
          </div>
        </div>
      ) : (
        <>
          {/* Structure Summary Card */}
          <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <span className="text-[10px] text-slate-400 font-mono uppercase block">CURRENT SPOT</span>
              <span className="text-2xl font-mono font-bold text-white mt-1 block">
                {selectedAsset === 'btc' ? `$${data.current_price.toLocaleString()}` : selectedAsset === 'gold' ? `$${data.current_price.toFixed(2)}` : `₹${data.current_price.toFixed(2)}`}
              </span>
            </div>
            <div>
              <span className="text-[10px] text-slate-400 font-mono uppercase block">MARKET STRUCTURE</span>
              <span className={`text-base font-mono font-bold mt-1 flex items-center gap-1 ${data.structure.trend === 'BULLISH' ? 'text-trade-bull' : 'text-trade-bear'}`}>
                {data.structure.trend === 'BULLISH' ? <TrendingUp className="w-4 h-4" /> : <TrendingDown className="w-4 h-4" />}
                {data.structure.trend} BIAS
              </span>
            </div>
            <div>
              <span className="text-[10px] text-slate-400 font-mono uppercase block">BOS / CHOCH CONFIRMATION</span>
              <span className="text-xs font-mono font-bold text-purple-300 mt-1 block">
                {data.structure.bos} / {data.structure.choch}
              </span>
            </div>
            <div>
              <span className="text-[10px] text-slate-400 font-mono uppercase block">MAGNET LIQUIDITY TARGET</span>
              <span className="text-base font-mono font-bold text-amber-400 mt-1 block">
                {selectedAsset === 'btc' ? `$${data.structure.liquidity_target.toLocaleString()}` : selectedAsset === 'gold' ? `$${data.structure.liquidity_target.toFixed(2)}` : `₹${data.structure.liquidity_target.toFixed(2)}`}
              </span>
            </div>
          </div>

          {/* 3 Columns: Order Blocks, FVGs, Liquidity Pools */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {/* Order Blocks */}
            <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg space-y-3">
              <div className="flex items-center justify-between pb-2 border-b border-dark-700/80">
                <span className="text-xs font-bold font-mono text-white flex items-center gap-1.5">
                  <Layers className="w-4 h-4 text-purple-400" />
                  ORDER BLOCKS (OB)
                </span>
                <span className="text-[10px] font-mono text-slate-400">({data.order_blocks.length})</span>
              </div>
              <div className="space-y-2.5">
                {data.order_blocks.map((ob, idx) => {
                  const isDemand = ob.type.includes('DEMAND') || ob.type.includes('BULLISH');
                  return (
                    <div
                      key={idx}
                      className="p-3 rounded-lg bg-dark-850 border border-dark-700/70 space-y-1.5 hover:border-slate-500 transition-all"
                    >
                      <div className="flex items-center justify-between">
                        <span className={`text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border ${
                          isDemand ? 'bg-emerald-950 text-emerald-400 border-emerald-800' : 'bg-red-950 text-red-400 border-red-800'
                        }`}>
                          {ob.type}
                        </span>
                        <span className="text-[10px] font-mono text-slate-400">{ob.timeframe}</span>
                      </div>
                      <div className="text-xs font-mono font-bold text-white">
                        [{ob.price_low.toFixed(2)} – {ob.price_high.toFixed(2)}]
                      </div>
                      <p className="text-[11px] font-mono text-slate-400">
                        {ob.notes}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Fair Value Gaps (FVG) */}
            <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg space-y-3">
              <div className="flex items-center justify-between pb-2 border-b border-dark-700/80">
                <span className="text-xs font-bold font-mono text-white flex items-center gap-1.5">
                  <Target className="w-4 h-4 text-blue-400" />
                  FAIR VALUE GAPS (FVG)
                </span>
                <span className="text-[10px] font-mono text-slate-400">({data.fvgs.length})</span>
              </div>
              <div className="space-y-2.5">
                {data.fvgs.map((fvg, idx) => {
                  const isBull = fvg.type.includes('BULLISH');
                  return (
                    <div
                      key={idx}
                      className="p-3 rounded-lg bg-dark-850 border border-dark-700/70 space-y-1.5 hover:border-slate-500 transition-all"
                    >
                      <div className="flex items-center justify-between">
                        <span className={`text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border ${
                          isBull ? 'bg-blue-950 text-blue-400 border-blue-800' : 'bg-amber-950 text-amber-400 border-amber-800'
                        }`}>
                          {fvg.type}
                        </span>
                        <span className="text-[10px] font-mono text-slate-400">{fvg.timeframe}</span>
                      </div>
                      <div className="text-xs font-mono font-bold text-white">
                        [{fvg.price_low.toFixed(2)} – {fvg.price_high.toFixed(2)}]
                      </div>
                      <p className="text-[11px] font-mono text-slate-400">
                        {fvg.notes}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Liquidity Pools */}
            <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg space-y-3">
              <div className="flex items-center justify-between pb-2 border-b border-dark-700/80">
                <span className="text-xs font-bold font-mono text-white flex items-center gap-1.5">
                  <ShieldCheck className="w-4 h-4 text-amber-400" />
                  LIQUIDITY POOLS (STOPS)
                </span>
                <span className="text-[10px] font-mono text-slate-400">({data.liquidity_pools.length})</span>
              </div>
              <div className="space-y-2.5">
                {data.liquidity_pools.map((pool, idx) => (
                  <div
                    key={idx}
                    className="p-3 rounded-lg bg-dark-850 border border-dark-700/70 space-y-1.5 hover:border-slate-500 transition-all"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border bg-amber-950/80 text-amber-400 border-amber-800">
                        {pool.type}
                      </span>
                      <span className="text-[10px] font-mono text-slate-400">{pool.timeframe}</span>
                    </div>
                    <div className="text-xs font-mono font-bold text-white">
                      [{pool.price_low.toFixed(2)} – {pool.price_high.toFixed(2)}]
                    </div>
                    <p className="text-[11px] font-mono text-slate-400">
                      {pool.notes}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Institutional Setup Recommendation */}
          <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
            <div className="flex items-center justify-between border-b border-dark-700/80 pb-2">
              <div className="flex items-center space-x-2">
                <Activity className="w-4 h-4 text-purple-400" />
                <span className="text-xs font-bold font-mono text-white">
                  INSTITUTIONAL TACTICAL EXECUTION ZONE
                </span>
              </div>
              <span className="text-[10px] font-mono text-slate-400">
                Minimum Risk-Reward: 1:2.5
              </span>
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-between gap-4 p-3 bg-dark-850 rounded-lg border border-dark-700/70">
              <div className="space-y-1">
                <div className="text-xs font-mono font-bold text-white flex items-center gap-2">
                  <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                    data.structure.trend === 'BULLISH' ? 'bg-emerald-950 text-emerald-400 border border-emerald-800' : 'bg-red-950 text-red-400 border border-red-800'
                  }`}>
                    {data.structure.trend === 'BULLISH' ? 'DEMAND ORDER BLOCK BOUNCE' : 'SUPPLY BLOCK MITIGATION'}
                  </span>
                  <span>{selectedAsset.toUpperCase()} Smart Money Invalidation Setup</span>
                </div>
                <div className="text-xs font-mono text-slate-400">
                  Targeting internal liquidity sweep at {selectedAsset === 'btc' ? `$${data.structure.liquidity_target.toLocaleString()}` : `$${data.structure.liquidity_target.toFixed(2)}`}
                </div>
              </div>

              {onOpenOrderModal && (
                <button
                  onClick={() => onOpenOrderModal({
                    symbol: selectedAsset === 'nifty' ? 'NIFTY 50' : selectedAsset === 'gold' ? 'XAU/USD' : 'BTC/USD',
                    strategyName: `SMC ${data.structure.trend} ORDER BLOCK`,
                    direction: data.structure.trend === 'BULLISH' ? 'LONG' : 'SHORT',
                    quantity: selectedAsset === 'nifty' ? 65 : selectedAsset === 'gold' ? 1 : 0.05,
                    entryPrice: data.current_price,
                    slPrice: data.structure.trend === 'BULLISH' ? data.current_price * 0.995 : data.current_price * 1.005,
                    tpPrice: data.structure.liquidity_target,
                  })}
                  className="px-4 py-2 rounded-lg bg-purple-600 hover:bg-purple-500 text-white font-bold text-xs font-mono transition-all shadow-md flex items-center gap-1.5"
                >
                  <Zap className="w-3.5 h-3.5" /> Execute Setup
                </button>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
};
