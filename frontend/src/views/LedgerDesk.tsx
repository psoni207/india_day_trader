import React, { useEffect, useState } from 'react';
import { LedgerSummary, ClosedTrade } from '../types';
import { fetchLedger, resetLedger } from '../services/api';
import { 
  FileSpreadsheet, 
  TrendingUp, 
  TrendingDown, 
  Receipt, 
  Percent, 
  Award, 
  RefreshCw, 
  ShieldAlert,
  Trash2
} from 'lucide-react';

export const LedgerDesk: React.FC = () => {
  const [summary, setSummary] = useState<any | null>(null);
  const [trades, setTrades] = useState<any[]>([]);
  const [loading, setLoading] = useState<boolean>(true);

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await fetchLedger();
      setSummary(res.summary || res);
      setTrades(res.trades || (res as any).history || []);
    } catch (e) {
      console.error("Failed to load ledger:", e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const netPnlInr = summary ? Number(summary.net_pnl_inr ?? summary.total_net_pnl_inr ?? 0) : 0;
  const grossPnlInr = summary ? Number(summary.gross_pnl_inr ?? 0) : 0;
  const totalChargesInr = summary ? Number(summary.total_charges_inr ?? 0) : 0;
  const winRate = summary ? Number(summary.win_rate_pct ?? 0) : 0;
  const winCount = summary ? Number(summary.winning_trades ?? summary.wins ?? 0) : 0;
  const lossCount = summary ? Number(summary.losing_trades ?? summary.losses ?? 0) : 0;
  const profitFactor = summary ? Number(summary.profit_factor ?? 0) : 0;
  const expectancy = summary ? Number(summary.expectancy_inr ?? 0) : 0;

  const handleResetLedger = async () => {
    if (window.confirm("Are you sure you want to clear all ledger history and test trades?")) {
      await resetLedger();
      await loadData();
    }
  };

  return (
    <div className="flex-1 p-5 overflow-y-auto space-y-5">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold font-mono text-white flex items-center gap-2">
            <FileSpreadsheet className="w-5 h-5 text-blue-400" />
            UNIFIED TRADE LEDGER & TAX ATTRIBUTION
          </h2>
          <p className="text-xs font-mono text-slate-400">
            Realized performance with exact Zerodha statutory fee deduction (STT, GST, SEBI, Stamp)
          </p>
        </div>
        <div className="flex items-center space-x-2">
          <button
            onClick={handleResetLedger}
            className="p-2 rounded-lg bg-dark-900 hover:bg-red-950/60 text-slate-400 hover:text-red-400 border border-dark-700 hover:border-red-800/60 flex items-center gap-1.5 text-xs font-mono transition-all"
            title="Clear all trade history"
          >
            <Trash2 className="w-4 h-4" /> Reset Ledger
          </button>
          <button
            onClick={loadData}
            className="p-2 rounded-lg bg-dark-900 hover:bg-dark-800 text-slate-400 hover:text-white border border-dark-700 flex items-center gap-1.5 text-xs font-mono"
          >
            <RefreshCw className="w-4 h-4" /> Refresh Ledger
          </button>
        </div>
      </div>

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {/* Net Realized P&L */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>NET REALIZED P&L</span>
            <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded border ${
              netPnlInr >= 0 ? 'bg-emerald-950 text-emerald-400 border-emerald-800' : 'bg-red-950 text-red-400 border-red-800'
            }`}>
              POST TAX
            </span>
          </div>
          <div className={`text-2xl font-bold font-mono mt-1 ${netPnlInr >= 0 ? 'text-trade-bull' : 'text-trade-bear'}`}>
            {netPnlInr >= 0 ? '+' : ''}₹{netPnlInr.toFixed(2)}
          </div>
          <div className="text-xs font-mono text-slate-400 mt-1 flex justify-between">
            <span>Gross: ₹{grossPnlInr.toFixed(2)}</span>
            <span className="text-amber-400">Taxes: ₹{totalChargesInr.toFixed(2)}</span>
          </div>
        </div>

        {/* Win Rate */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>WIN RATE</span>
            <Percent className="w-3.5 h-3.5 text-slate-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-white mt-1">
            {winRate.toFixed(1)}%
          </div>
          <div className="text-xs font-mono text-slate-400 mt-1">
            Wins: <strong className="text-emerald-400">{winCount}</strong> | Losses: <strong className="text-red-400">{lossCount}</strong>
          </div>
        </div>

        {/* Profit Factor */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>PROFIT FACTOR</span>
            <Award className="w-3.5 h-3.5 text-blue-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-blue-400 mt-1">
            {profitFactor.toFixed(2)}
          </div>
          <div className="text-xs font-mono text-slate-400 mt-1">
            Trade Expectancy: <strong className="text-white">₹{expectancy.toFixed(1)}/trade</strong>
          </div>
        </div>

        {/* Statutory Breakdown Summary */}
        <div className="p-4 rounded-xl bg-dark-900 border border-dark-700/80 shadow-lg">
          <div className="flex justify-between items-center text-xs text-slate-400 font-mono">
            <span>TAX DEDUCTION SLIP</span>
            <Receipt className="w-3.5 h-3.5 text-amber-400" />
          </div>
          <div className="text-sm font-bold font-mono text-amber-400 mt-1">
            Zerodha Official Rules
          </div>
          <div className="text-[11px] font-mono text-slate-400 mt-1">
            STT: 0.125% • Brokerage: ₹20/ord • GST: 18%
          </div>
        </div>
      </div>

      {/* Closed Trades History Table */}
      <div className="rounded-xl bg-dark-900 border border-dark-700/80 overflow-hidden shadow-lg">
        <div className="px-4 py-3 border-b border-dark-700/80 bg-dark-850/60 flex items-center justify-between">
          <span className="text-xs font-mono font-bold text-white tracking-wider">
            CLOSED POSITION AUDIT TRAIL ({trades.length})
          </span>
          <span className="text-[10px] font-mono text-slate-400">
            TIME ORDERED (NEWEST FIRST)
          </span>
        </div>

        {trades.length === 0 ? (
          <div className="p-12 text-center text-slate-400 font-mono text-xs">
            No closed trades recorded yet. Once an active position is closed or stopped, it is audited here.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-dark-950 text-slate-400 border-b border-dark-700 text-[11px]">
                <tr>
                  <th className="py-2.5 px-4">ASSET / STRATEGY</th>
                  <th className="py-2.5 px-4">DIR</th>
                  <th className="py-2.5 px-4">QTY</th>
                  <th className="py-2.5 px-4">ENTRY / EXIT</th>
                  <th className="py-2.5 px-4">PTS P&L</th>
                  <th className="py-2.5 px-4">GROSS INR</th>
                  <th className="py-2.5 px-4">FEES</th>
                  <th className="py-2.5 px-4">NET INR</th>
                  <th className="py-2.5 px-4">RESULT</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-dark-700/60">
                {trades.map((t, idx) => {
                  const isWin = t.result === 'WIN';
                  const isLoss = t.result === 'LOSS';
                  const entryPx = Number(t.entry_price ?? 0);
                  const exitPx = Number(t.exit_price ?? 0);
                  const grossPts = Number(t.gross_pnl ?? (exitPx - entryPx));
                  const grossInr = Number(t.gross_pnl_inr ?? 0);
                  const fees = Number(t.charges?.total_charges ?? t.charges_inr ?? 0);
                  const netInr = Number(t.net_pnl_inr ?? (grossInr - fees));
                  const timeStr = t.closed_at || t.exit_time || t.opened_at || '';

                  return (
                    <tr key={t.trade_id || idx} className="hover:bg-dark-850/50 transition-colors">
                      <td className="py-3 px-4">
                        <div className="font-bold text-white">{t.symbol || t.asset?.toUpperCase()}</div>
                        <div className="text-[10px] text-slate-400">{t.strategy || t.strategy_name}</div>
                      </td>
                      <td className="py-3 px-4">
                        <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded border ${
                          (t.direction === 'LONG' || t.signal?.includes('BUY')) 
                            ? 'bg-emerald-950 text-emerald-400 border-emerald-800' 
                            : 'bg-red-950 text-red-400 border-red-800'
                        }`}>
                          {t.direction || (t.signal?.includes('BUY') ? 'LONG' : 'SHORT')}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-slate-300">{t.quantity ?? t.lot_size ?? 1}</td>
                      <td className="py-3 px-4">
                        <div className="text-slate-300">{entryPx.toFixed(2)} → {exitPx.toFixed(2)}</div>
                        <div className="text-[10px] text-slate-400">{timeStr}</div>
                      </td>
                      <td className="py-3 px-4 font-bold">
                        <span className={grossPts >= 0 ? 'text-trade-bull' : 'text-trade-bear'}>
                          {grossPts >= 0 ? '+' : ''}{grossPts.toFixed(2)}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-slate-200">
                        ₹{grossInr.toFixed(1)}
                      </td>
                      <td className="py-3 px-4 text-amber-400" title={`STT: ₹${t.charges?.stt || 0} | Brokerage: ₹${t.charges?.brokerage || 0}`}>
                        -₹{fees.toFixed(1)}
                      </td>
                      <td className="py-3 px-4 font-extrabold text-sm">
                        <span className={netInr >= 0 ? 'text-trade-bull' : 'text-trade-bear'}>
                          {netInr >= 0 ? '+' : ''}₹{netInr.toFixed(1)}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <span className={`text-[10px] font-bold px-2 py-0.5 rounded border ${
                          isWin ? 'bg-emerald-950 text-emerald-400 border-emerald-800' : isLoss ? 'bg-red-950 text-red-400 border-red-800' : 'bg-dark-800 text-slate-400 border-dark-700'
                        }`}>
                          {t.result || (netInr > 0 ? 'WIN' : 'LOSS')}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
