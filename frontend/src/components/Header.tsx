import React from 'react';
import { MarketFeedData, ActiveTrade } from '../types';
import { 
  TrendingUp, 
  Clock, 
  Activity, 
  Wifi, 
  Layers 
} from 'lucide-react';

interface HeaderProps {
  marketFeed: MarketFeedData | null;
  activeTrades: ActiveTrade[];
  isConnected: boolean;
  onOpenPositionsDrawer: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  marketFeed,
  activeTrades,
  isConnected,
  onOpenPositionsDrawer,
}) => {
  const tickers = marketFeed?.tickers || {};
  const status = marketFeed?.market_status;
  const tone = marketFeed?.global_tone;

  // Calculate total unrealized P&L
  const totalUnrealizedInr = activeTrades.reduce((acc, t) => acc + (t.unrealized_pnl_inr || 0), 0);

  return (
    <header className="h-14 border-b border-dark-700/80 bg-dark-900/95 backdrop-blur-md px-3 sm:px-4 flex items-center justify-between shrink-0 select-none z-30 gap-2">
      {/* Brand & Market Status */}
      <div className="flex items-center space-x-3 shrink-0">
        <div className="flex items-center space-x-2">
          <div className="h-8 w-8 rounded-lg bg-gradient-to-tr from-trade-bull via-emerald-400 to-trade-accent flex items-center justify-center shadow-lg shadow-emerald-500/10 shrink-0">
            <TrendingUp className="h-4 w-4 text-dark-950 font-bold" />
          </div>
          <div>
            <div className="flex items-center gap-1.5 leading-none">
              <span className="font-extrabold text-sm tracking-wider bg-gradient-to-r from-white via-slate-200 to-slate-400 bg-clip-text text-transparent">
                APEX TRADER
              </span>
              <span className="text-[9px] uppercase font-bold tracking-widest bg-trade-bull/15 text-trade-bull px-1.5 py-0.5 rounded border border-trade-bull/30">
                PRO 2.0
              </span>
            </div>
            <div className="text-[9px] text-slate-400 font-mono mt-0.5">
              <span>INSTITUTIONAL DESK</span>
            </div>
          </div>
        </div>

        {/* Compact NSE Market Session Gate Indicator */}
        <div 
          className="hidden xl:flex items-center px-2 py-1 rounded-md bg-dark-850 border border-dark-700/80 text-[11px] font-mono shrink-0"
          title={status?.message || "NSE Session Hours: 09:15 - 15:15 IST"}
        >
          <Clock className="w-3 h-3 text-slate-400 mr-1.5 shrink-0" />
          {status?.is_open ? (
            <span className="flex items-center text-emerald-400 gap-1.5 font-bold">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-live-dot"></span>
              NSE: LIVE (09:15–15:15)
            </span>
          ) : (
            <span className="flex items-center text-amber-400 gap-1.5 font-semibold">
              <span className="w-2 h-2 rounded-full bg-amber-400"></span>
              NSE: CLOSED (09:15 IST)
            </span>
          )}
        </div>
      </div>

      {/* Mini Ticker Tape - Clean Horizontal Flex With No Overlap */}
      <div className="hidden lg:flex flex-1 items-center space-x-2 overflow-x-auto no-scrollbar mx-2 min-w-0">
        {['NIFTY50', 'BANKNIFTY', 'GOLD', 'BITCOIN', 'INDIA_VIX'].map((sym) => {
          const item = tickers[sym];
          if (!item) return null;
          const isUp = item.change >= 0;
          return (
            <div 
              key={sym} 
              className="flex items-center space-x-1.5 px-2 py-1 rounded-lg bg-dark-850/80 border border-dark-700/60 text-[11px] font-mono shrink-0 whitespace-nowrap"
            >
              <span className="text-slate-400 font-semibold">{item.name}</span>
              <span className="text-white font-bold">{item.formatted}</span>
              <span className={`flex items-center text-[10px] font-semibold ${isUp ? 'text-trade-bull' : 'text-trade-bear'}`}>
                {isUp ? '+' : ''}{item.change_pct.toFixed(2)}%
              </span>
            </div>
          );
        })}
      </div>

      {/* Right Controls: Global Tone & Live Positions Pill */}
      <div className="flex items-center space-x-2 shrink-0">
        {/* Global Tone Pill */}
        {tone && (
          <div className="hidden sm:flex items-center space-x-1 px-2 py-1 rounded-md bg-dark-850 border border-dark-700 text-[11px] font-mono shrink-0">
            <Activity className="w-3 h-3 text-blue-400 shrink-0" />
            <span className="text-slate-400">Global:</span>
            <span className={`font-bold ${tone.tone === 'RISK_ON' ? 'text-emerald-400' : tone.tone === 'RISK_OFF' ? 'text-red-400' : 'text-slate-300'}`}>
              {tone.tone}
            </span>
          </div>
        )}

        {/* Live Positions Button */}
        <button
          onClick={onOpenPositionsDrawer}
          className={`flex items-center space-x-2 px-2.5 py-1 rounded-lg border text-xs font-mono font-bold transition-all shrink-0 ${
            activeTrades.length > 0 
              ? totalUnrealizedInr >= 0
                ? 'bg-emerald-950/40 border-emerald-500/40 text-emerald-400 hover:bg-emerald-900/50 shadow-lg shadow-emerald-950/20'
                : 'bg-red-950/40 border-red-500/40 text-red-400 hover:bg-red-900/50'
              : 'bg-dark-850 border-dark-700 text-slate-300 hover:border-slate-500'
          }`}
        >
          <div className="flex items-center gap-1.5">
            <span className={`w-2 h-2 rounded-full ${activeTrades.length > 0 ? 'bg-emerald-400 animate-pulse' : 'bg-slate-500'}`} />
            <span>POSITIONS ({activeTrades.length})</span>
          </div>
          {activeTrades.length > 0 && (
            <span className="font-extrabold ml-1">
              {totalUnrealizedInr >= 0 ? '+' : ''}₹{totalUnrealizedInr.toFixed(1)}
            </span>
          )}
        </button>

        {/* Connection status indicator */}
        <div 
          title={isConnected ? "WebSocket Live Stream Connected" : "Connecting..."}
          className="flex items-center justify-center p-1.5 rounded-lg bg-dark-850 border border-dark-700 shrink-0"
        >
          <Wifi className={`w-3.5 h-3.5 ${isConnected ? 'text-emerald-400' : 'text-amber-400 animate-pulse'}`} />
        </div>
      </div>
    </header>
  );
};
