import React, { useState } from 'react';
import { BarChart2, ExternalLink, RefreshCw } from 'lucide-react';

interface TradingViewChartProps {
  symbol: string;
  defaultInterval?: string;
  height?: number;
  title?: string;
}

const TIMEFRAMES = [
  { label: '1m', value: '1' },
  { label: '5m', value: '5' },
  { label: '15m', value: '15' },
  { label: '30m', value: '30' },
  { label: '1H', value: '60' },
  { label: '4H', value: '240' },
  { label: '12H', value: '720' },
  { label: '1D', value: 'D' },
  { label: '1W', value: 'W' },
  { label: '1M', value: 'M' },
];

export const TradingViewChart: React.FC<TradingViewChartProps> = ({
  symbol,
  defaultInterval = '5',
  height = 520,
  title,
}) => {
  const [interval, setInterval] = useState<string>(defaultInterval);
  const [reloadKey, setReloadKey] = useState<number>(0);

  // Construct official high-performance TradingView widget iframe URL
  const params = new URLSearchParams({
    frameElementId: `tradingview_embed_${symbol.replace(/[^a-zA-Z0-9]/g, '_')}`,
    symbol: symbol,
    interval: interval,
    hidesidetoolbar: '0',
    symboledit: '1',
    saveimage: '1',
    toolbarbg: '0b0e14',
    studies: '["STD;Bollinger_Bands", "STD;VWAP"]',
    theme: 'dark',
    style: '1', // 1 = Candlesticks
    timezone: 'Asia/Kolkata',
    withdateranges: '1',
    showpopupbutton: '1',
    popupwidth: '1000',
    popupheight: '650',
    locale: 'en',
  });

  const iframeSrc = `https://s.tradingview.com/widgetembed/?${params.toString()}`;

  const handleRefresh = () => {
    setReloadKey((prev) => prev + 1);
  };

  return (
    <div className="w-full rounded-xl bg-dark-900 border border-dark-700/80 overflow-hidden shadow-2xl flex flex-col">
      {/* Chart Top Control Bar */}
      <div className="px-4 py-2 bg-dark-850/90 border-b border-dark-700/80 flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
        {/* Left Symbol Info */}
        <div className="flex items-center space-x-2.5">
          <span className="h-2 w-2 rounded-full bg-trade-bull animate-pulse"></span>
          <span className="font-bold text-white tracking-wider flex items-center gap-1.5">
            <BarChart2 className="w-4 h-4 text-trade-accent" />
            {title || symbol}
          </span>
          <span className="text-[10px] text-slate-400 bg-dark-800 px-2 py-0.5 rounded border border-dark-700">
            TradingView Live (IST 09:15-15:15 / 24x7)
          </span>
        </div>

        {/* Timeframe Selector Pills (1m, 5m, 15m, 30m, 1H, 4H, 12H, 1D, 1W, 1M) */}
        <div className="flex items-center space-x-1 bg-dark-950/90 p-0.5 rounded-lg border border-dark-700/80 overflow-x-auto no-scrollbar">
          {TIMEFRAMES.map((tf) => (
            <button
              key={tf.value}
              onClick={() => setInterval(tf.value)}
              className={`px-2 py-0.5 rounded text-[11px] font-bold transition-all whitespace-nowrap ${
                interval === tf.value
                  ? 'bg-trade-accent text-white shadow-md shadow-blue-500/20'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-dark-850'
              }`}
            >
              {tf.label}
            </button>
          ))}
        </div>

        {/* Action Controls */}
        <div className="flex items-center space-x-2 text-[11px] text-slate-400">
          <button
            onClick={handleRefresh}
            className="p-1 hover:text-white rounded bg-dark-800 border border-dark-700"
            title="Reload Chart"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
          <a
            href={`https://www.tradingview.com/chart/?symbol=${encodeURIComponent(symbol)}`}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 hover:text-white text-slate-400 px-2 py-0.5 rounded bg-dark-800 border border-dark-700"
            title="Open in Full TradingView"
          >
            <ExternalLink className="w-3 h-3" /> Pop-out
          </a>
        </div>
      </div>

      {/* Embedded Chart Iframe */}
      <div className="w-full relative bg-dark-950" style={{ height: `${height}px`, minHeight: '450px' }}>
        <iframe
          key={`${symbol}-${interval}-${reloadKey}`}
          src={iframeSrc}
          title={`TradingView Chart - ${symbol}`}
          style={{ width: '100%', height: '100%', border: 'none' }}
          allow="clipboard-write"
          loading="lazy"
        />
      </div>
    </div>
  );
};
