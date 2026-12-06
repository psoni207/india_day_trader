import React from 'react';
import { ActiveTrade } from '../types';
import { X, ShieldCheck, LogOut, ArrowUpRight, ArrowDownRight, RefreshCw } from 'lucide-react';
import { trailToBreakeven, closeTrade } from '../services/api';

interface ActivePositionsDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  trades: ActiveTrade[];
  onRefresh: () => void;
}

export const ActivePositionsDrawer: React.FC<ActivePositionsDrawerProps> = ({
  isOpen,
  onClose,
  trades,
  onRefresh,
}) => {
  if (!isOpen) return null;

  const handleTrailBE = async (tradeId: string) => {
    try {
      await trailToBreakeven(tradeId);
      onRefresh();
    } catch (e: any) {
      alert(`Error trailing to BE: ${e.response?.data?.detail || e.message}`);
    }
  };

  const handleClose = async (tradeId: string) => {
    if (confirm("Square off this active position at current market price?")) {
      try {
        await closeTrade(tradeId);
        onRefresh();
      } catch (e: any) {
        alert(`Error closing trade: ${e.response?.data?.detail || e.message}`);
      }
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm animate-fade-in">
      <div className="w-full max-w-xl h-full bg-dark-900 border-l border-dark-700 p-6 flex flex-col justify-between shadow-2xl overflow-y-auto">
        <div>
          {/* Header */}
          <div className="flex items-center justify-between pb-4 border-b border-dark-700/80">
            <div className="flex items-center space-x-3">
              <span className="h-3 w-3 rounded-full bg-trade-bull animate-pulse"></span>
              <h2 className="text-lg font-bold text-white tracking-wide">
                Active Positions ({trades.length})
              </h2>
            </div>
            <div className="flex items-center space-x-2">
              <button
                onClick={onRefresh}
                className="p-2 rounded-lg bg-dark-850 hover:bg-dark-800 text-slate-400 hover:text-white border border-dark-700"
                title="Refresh"
              >
                <RefreshCw className="w-4 h-4" />
              </button>
              <button
                onClick={onClose}
                className="p-2 rounded-lg bg-dark-850 hover:bg-dark-800 text-slate-400 hover:text-white border border-dark-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Trade Cards */}
          <div className="mt-6 space-y-4">
            {trades.length === 0 ? (
              <div className="text-center py-16 px-4 bg-dark-850/50 rounded-2xl border border-dashed border-dark-700">
                <p className="text-slate-400 text-sm font-mono">No active positions running.</p>
                <p className="text-slate-400 text-xs mt-1">
                  Signals are monitored 24/7. Execute a setup from any desk tab.
                </p>
              </div>
            ) : (
              trades.map((t) => {
                const isLong = t.direction === 'LONG';
                const isProfit = (t.unrealized_pnl_inr || 0) >= 0;
                return (
                  <div
                    key={t.trade_id}
                    className="p-4 rounded-xl bg-dark-850 border border-dark-700 hover:border-slate-600 transition-all shadow-md"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-2">
                        <span
                          className={`flex items-center text-xs font-mono font-bold px-2 py-0.5 rounded border ${
                            isLong
                              ? 'bg-emerald-950/80 text-emerald-400 border-emerald-700/60'
                              : 'bg-red-950/80 text-red-400 border-red-700/60'
                          }`}
                        >
                          {isLong ? <ArrowUpRight className="w-3.5 h-3.5 mr-0.5" /> : <ArrowDownRight className="w-3.5 h-3.5 mr-0.5" />}
                          {t.direction}
                        </span>
                        <span className="font-bold text-sm text-white">{t.symbol}</span>
                        <span className="text-xs text-slate-400 font-mono">Qty: {t.quantity}</span>
                      </div>
                      <div className="text-right">
                        <div className={`text-base font-bold font-mono ${isProfit ? 'text-trade-bull' : 'text-trade-bear'}`}>
                          {isProfit ? '+' : ''}₹{(t.unrealized_pnl_inr || 0).toFixed(1)}
                        </div>
                        <div className="text-[11px] text-slate-400 font-mono">
                          {isProfit ? '+' : ''}{(t.unrealized_pnl || 0).toFixed(2)} pts
                        </div>
                      </div>
                    </div>

                    <div className="mt-3 grid grid-cols-4 gap-2 text-xs font-mono bg-dark-900/60 p-2.5 rounded-lg border border-dark-700/60">
                      <div>
                        <div className="text-slate-400 text-[10px]">ENTRY</div>
                        <div className="text-slate-200 font-semibold">{t.entry_price.toFixed(2)}</div>
                      </div>
                      <div>
                        <div className="text-slate-400 text-[10px]">CURRENT</div>
                        <div className="text-white font-bold">{t.current_price.toFixed(2)}</div>
                      </div>
                      <div>
                        <div className="text-slate-400 text-[10px]">STOP LOSS</div>
                        <div className="text-red-400 font-semibold">{t.sl_price.toFixed(2)}</div>
                      </div>
                      <div>
                        <div className="text-slate-400 text-[10px]">TARGET</div>
                        <div className="text-emerald-400 font-semibold">{t.tp_price.toFixed(2)}</div>
                      </div>
                    </div>

                    {/* Actions */}
                    <div className="mt-3.5 flex items-center justify-between pt-2 border-t border-dark-700/50">
                      <div className="flex items-center space-x-2">
                        {t.is_be_trailed ? (
                          <span className="text-[10px] font-mono text-emerald-400 bg-emerald-950/40 border border-emerald-800/40 px-2 py-1 rounded flex items-center gap-1">
                            <ShieldCheck className="w-3 h-3" /> BE PROTECTED
                          </span>
                        ) : (
                          <button
                            onClick={() => handleTrailBE(t.trade_id)}
                            className="text-xs font-mono text-blue-400 hover:text-white bg-blue-950/40 hover:bg-blue-900/50 border border-blue-800/50 px-2.5 py-1 rounded transition-colors flex items-center gap-1"
                          >
                            <ShieldCheck className="w-3 h-3" /> Ratchet to Breakeven
                          </button>
                        )}
                      </div>
                      <button
                        onClick={() => handleClose(t.trade_id)}
                        className="text-xs font-mono font-bold text-red-400 hover:text-white bg-red-950/50 hover:bg-red-800/60 border border-red-700/60 px-3 py-1 rounded transition-colors flex items-center gap-1"
                      >
                        <LogOut className="w-3 h-3" /> Market Exit
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        <div className="pt-4 border-t border-dark-700 text-center">
          <button
            onClick={onClose}
            className="w-full py-2.5 bg-dark-800 hover:bg-dark-700 text-slate-300 font-mono text-xs rounded-xl font-semibold transition-all border border-dark-700"
          >
            Close Drawer
          </button>
        </div>
      </div>
    </div>
  );
};
