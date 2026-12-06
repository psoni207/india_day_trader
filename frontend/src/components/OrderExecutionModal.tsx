import React, { useState } from 'react';
import { X, ShieldAlert, CheckCircle2, TrendingUp, TrendingDown } from 'lucide-react';
import { executeOrder } from '../services/api';

interface OrderModalProps {
  isOpen: boolean;
  onClose: () => void;
  defaultData: {
    symbol: string;
    strategyName: string;
    direction: 'LONG' | 'SHORT';
    quantity: number;
    entryPrice: number;
    slPrice: number;
    tpPrice: number;
    optionStrike?: string;
    optionType?: string;
    riskInr?: number;
    estProfitInr?: number;
  } | null;
  onOrderExecuted: () => void;
}

export const OrderExecutionModal: React.FC<OrderModalProps> = ({
  isOpen,
  onClose,
  defaultData,
  onOrderExecuted,
}) => {
  if (!isOpen || !defaultData) return null;

  const [quantity, setQuantity] = useState<number>(defaultData.quantity || 1);
  const [entryPrice, setEntryPrice] = useState<number>(defaultData.entryPrice || 0);
  const [slPrice, setSlPrice] = useState<number>(defaultData.slPrice || 0);
  const [tpPrice, setTpPrice] = useState<number>(defaultData.tpPrice || 0);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  const isLong = defaultData.direction === 'LONG';
  const riskPerUnit = Math.abs(entryPrice - slPrice);
  const rewardPerUnit = Math.abs(tpPrice - entryPrice);
  const rrRatio = riskPerUnit > 0 ? (rewardPerUnit / riskPerUnit).toFixed(2) : '1:2';

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      await executeOrder({
        symbol: defaultData.symbol,
        strategy_name: defaultData.strategyName,
        direction: defaultData.direction,
        quantity: quantity,
        entry_price: entryPrice,
        sl_price: slPrice,
        tp_price: tpPrice,
        option_strike: defaultData.optionStrike,
        option_type: defaultData.optionType,
      });
      onOrderExecuted();
      onClose();
    } catch (err: any) {
      alert(`Order Execution Failed: ${err.response?.data?.detail || err.message}`);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm animate-fade-in p-4">
      <div className="w-full max-w-md bg-dark-900 border border-dark-700 rounded-2xl shadow-2xl p-6 relative">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-slate-400 hover:text-white p-1 rounded-lg bg-dark-850 border border-dark-700"
        >
          <X className="w-4 h-4" />
        </button>

        {/* Modal Header */}
        <div className="flex items-center space-x-3 mb-5">
          <div className={`p-2.5 rounded-xl border ${isLong ? 'bg-emerald-950/60 border-emerald-700/60 text-emerald-400' : 'bg-red-950/60 border-red-700/60 text-red-400'}`}>
            {isLong ? <TrendingUp className="w-5 h-5" /> : <TrendingDown className="w-5 h-5" />}
          </div>
          <div>
            <h3 className="font-bold text-base text-white">Execute Institutional Setup</h3>
            <p className="text-xs font-mono text-slate-400">{defaultData.strategyName}</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Symbol & Direction Details */}
          <div className="p-3 bg-dark-850 rounded-xl border border-dark-700 flex items-center justify-between">
            <div>
              <span className="text-xs text-slate-400 font-mono">ASSET / CONTRACT</span>
              <div className="font-bold text-white text-sm">{defaultData.symbol}</div>
              {defaultData.optionStrike && (
                <div className="text-[11px] font-mono text-amber-400 font-semibold">
                  Strike: {defaultData.optionStrike} {defaultData.optionType}
                </div>
              )}
            </div>
            <div className={`text-xs font-mono font-extrabold px-3 py-1 rounded-md border ${
              isLong ? 'bg-emerald-950 text-emerald-400 border-emerald-700' : 'bg-red-950 text-red-400 border-red-700'
            }`}>
              {defaultData.direction}
            </div>
          </div>

          {/* Quantity Input */}
          <div>
            <div className="flex justify-between text-xs font-mono mb-1">
              <label className="text-slate-300">Position Quantity / Lots</label>
              {defaultData.symbol.includes('NIFTY') && (
                <span className="text-slate-400 text-[11px]">(NSE Standard: 65 units / 1 lot)</span>
              )}
            </div>
            <input
              type="number"
              step="any"
              min="0.00001"
              value={quantity}
              onChange={(e) => setQuantity(Number(e.target.value))}
              className="w-full px-3 py-2 bg-dark-950 border border-dark-700 rounded-lg text-white font-mono text-sm focus:outline-none focus:border-blue-500"
            />
          </div>

          {/* Pricing Grid */}
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="text-[11px] font-mono text-slate-400 block mb-1">Entry Price</label>
              <input
                type="number"
                step="any"
                value={entryPrice}
                onChange={(e) => setEntryPrice(Number(e.target.value))}
                className="w-full px-2.5 py-1.5 bg-dark-950 border border-dark-700 rounded-lg text-white font-mono text-xs focus:outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="text-[11px] font-mono text-red-400 block mb-1">Stop Loss</label>
              <input
                type="number"
                step="any"
                value={slPrice}
                onChange={(e) => setSlPrice(Number(e.target.value))}
                className="w-full px-2.5 py-1.5 bg-dark-950 border border-dark-700 rounded-lg text-red-400 font-mono text-xs focus:outline-none focus:border-red-500"
              />
            </div>
            <div>
              <label className="text-[11px] font-mono text-emerald-400 block mb-1">Target TP</label>
              <input
                type="number"
                step="any"
                value={tpPrice}
                onChange={(e) => setTpPrice(Number(e.target.value))}
                className="w-full px-2.5 py-1.5 bg-dark-950 border border-dark-700 rounded-lg text-emerald-400 font-mono text-xs focus:outline-none focus:border-emerald-500"
              />
            </div>
          </div>

          {/* Institutional Risk Assessment Box */}
          <div className="p-3 bg-dark-950/70 border border-dark-700/80 rounded-xl space-y-1.5 font-mono text-xs">
            <div className="flex justify-between text-slate-400">
              <span>Risk Per Unit:</span>
              <span className="text-red-400 font-semibold">{riskPerUnit.toFixed(2)} pts</span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Reward Per Unit:</span>
              <span className="text-emerald-400 font-semibold">{rewardPerUnit.toFixed(2)} pts</span>
            </div>
            <div className="flex justify-between text-slate-400 pt-1 border-t border-dark-800">
              <span>Risk:Reward Ratio:</span>
              <span className="text-blue-400 font-bold">1:{rrRatio}</span>
            </div>
            {defaultData.riskInr && (
              <div className="flex justify-between text-slate-400">
                <span>Max INR Risk:</span>
                <span className="text-amber-400 font-bold">₹{defaultData.riskInr * (quantity / (defaultData.quantity || 1))}</span>
              </div>
            )}
          </div>

          {/* Submit Button */}
          <button
            type="submit"
            disabled={isSubmitting}
            className={`w-full py-3 rounded-xl font-mono font-bold text-sm tracking-wider uppercase transition-all shadow-lg ${
              isLong
                ? 'bg-emerald-500 hover:bg-emerald-600 text-dark-950 shadow-emerald-500/20'
                : 'bg-red-500 hover:bg-red-600 text-white shadow-red-500/20'
            }`}
          >
            {isSubmitting ? 'Transmitting Order...' : `CONFIRM ${defaultData.direction} ORDER`}
          </button>
        </form>
      </div>
    </div>
  );
};
