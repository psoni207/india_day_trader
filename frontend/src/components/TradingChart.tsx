import React, { useEffect, useRef } from 'react';
import { createChart, IChartApi, ISeriesApi, CandlestickData, LineData, ColorType } from 'lightweight-charts';
import { Candle } from '../types';

interface TradingChartProps {
  candles: Candle[];
  vwap?: number;
  ema9?: number;
  ema21?: number;
  bbUpper?: number;
  bbMiddle?: number;
  bbLower?: number;
  entryPrice?: number;
  slPrice?: number;
  tpPrice?: number;
  height?: number;
  symbol: string;
}

export const TradingChart: React.FC<TradingChartProps> = ({
  candles,
  vwap,
  ema9,
  ema21,
  bbUpper,
  bbMiddle,
  bbLower,
  entryPrice,
  slPrice,
  tpPrice,
  height = 420,
  symbol,
}) => {
  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);

  useEffect(() => {
    if (!chartContainerRef.current) return;

    const chart = createChart(chartContainerRef.current, {
      width: chartContainerRef.current.clientWidth,
      height: height,
      layout: {
        background: { type: ColorType.Solid, color: '#0b0e14' },
        textColor: '#94a3b8',
        fontSize: 11,
        fontFamily: 'JetBrains Mono, monospace',
      },
      grid: {
        vertLines: { color: 'rgba(38, 51, 74, 0.4)' },
        horzLines: { color: 'rgba(38, 51, 74, 0.4)' },
      },
      crosshair: {
        vertLine: {
          color: '#64748b',
          width: 1,
          style: 3,
          labelBackgroundColor: '#1e293b',
        },
        horzLine: {
          color: '#64748b',
          width: 1,
          style: 3,
          labelBackgroundColor: '#1e293b',
        },
      },
      timeScale: {
        borderColor: '#26334a',
        timeVisible: true,
        secondsVisible: false,
      },
      rightPriceScale: {
        borderColor: '#26334a',
        autoScale: true,
      },
    });

    const candleSeries = chart.addCandlestickSeries({
      upColor: '#10b981',
      downColor: '#ef4444',
      borderVisible: false,
      wickUpColor: '#10b981',
      wickDownColor: '#ef4444',
    });

    chartRef.current = chart;
    candleSeriesRef.current = candleSeries;

    const handleResize = () => {
      if (chartContainerRef.current && chartRef.current) {
        chartRef.current.applyOptions({
          width: chartContainerRef.current.clientWidth,
        });
      }
    };

    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
      chart.remove();
    };
  }, [height]);

  // Update candle data & overlays
  useEffect(() => {
    if (!candleSeriesRef.current || !candles || candles.length === 0) return;

    // Convert candle data to lightweight-charts format
    const formattedData: CandlestickData[] = candles
      .map((c, index) => {
        let timeVal: any = c.time;
        if (typeof timeVal === 'string') {
          // If ISO string, convert to unix seconds
          timeVal = Math.floor(new Date(timeVal).getTime() / 1000);
        } else if (typeof timeVal === 'number' && timeVal > 10000000000) {
          // In milliseconds
          timeVal = Math.floor(timeVal / 1000);
        }
        if (!timeVal || isNaN(timeVal)) {
          timeVal = Math.floor(Date.now() / 1000) - (candles.length - index) * 60;
        }
        return {
          time: timeVal,
          open: Number(c.open),
          high: Number(c.high),
          low: Number(c.low),
          close: Number(c.close),
        };
      })
      .sort((a, b) => (Number(a.time) - Number(b.time)));

    // Remove duplicates
    const uniqueData: CandlestickData[] = [];
    const seenTimes = new Set();
    for (const item of formattedData) {
      if (!seenTimes.has(item.time)) {
        seenTimes.add(item.time);
        uniqueData.push(item);
      }
    }

    try {
      candleSeriesRef.current.setData(uniqueData);
      chartRef.current?.timeScale().fitContent();
    } catch (err) {
      console.warn("Chart data format fallback", err);
    }
  }, [candles]);

  // Draw active trade markers if entry/SL/TP are passed
  useEffect(() => {
    if (!candleSeriesRef.current) return;

    // Price lines for entry, SL, TP
    const lines: any[] = [];
    if (entryPrice) {
      lines.push(candleSeriesRef.current.createPriceLine({
        price: entryPrice,
        color: '#3b82f6',
        lineWidth: 2,
        lineStyle: 0,
        axisLabelVisible: true,
        title: 'ENTRY',
      }));
    }
    if (slPrice) {
      lines.push(candleSeriesRef.current.createPriceLine({
        price: slPrice,
        color: '#ef4444',
        lineWidth: 2,
        lineStyle: 2,
        axisLabelVisible: true,
        title: 'STOP LOSS',
      }));
    }
    if (tpPrice) {
      lines.push(candleSeriesRef.current.createPriceLine({
        price: tpPrice,
        color: '#10b981',
        lineWidth: 2,
        lineStyle: 2,
        axisLabelVisible: true,
        title: 'TARGET',
      }));
    }

    return () => {
      lines.forEach(l => {
        try {
          candleSeriesRef.current?.removePriceLine(l);
        } catch (e) {}
      });
    };
  }, [entryPrice, slPrice, tpPrice]);

  return (
    <div className="relative w-full rounded-xl bg-dark-900 border border-dark-700/60 overflow-hidden shadow-2xl">
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-dark-700/60 bg-dark-850/80">
        <div className="flex items-center space-x-3">
          <span className="text-xs font-bold text-slate-100 tracking-wider flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-trade-bull animate-pulse"></span>
            {symbol} LIVE CHART
          </span>
          <span className="text-[11px] font-mono text-slate-400 bg-dark-800 px-2 py-0.5 rounded border border-dark-700">
            M1 / M5 Scalp
          </span>
        </div>
        <div className="flex items-center space-x-4 text-[11px] font-mono text-slate-400">
          {vwap && (
            <span className="hidden sm:inline">
              VWAP: <strong className="text-amber-400 font-semibold">{vwap.toFixed(2)}</strong>
            </span>
          )}
          {ema9 && (
            <span className="hidden md:inline">
              EMA9: <strong className="text-blue-400 font-semibold">{ema9.toFixed(2)}</strong>
            </span>
          )}
          {bbUpper && bbLower && (
            <span className="hidden lg:inline text-slate-400">
              BB: [{bbLower.toFixed(1)} - {bbUpper.toFixed(1)}]
            </span>
          )}
        </div>
      </div>
      <div ref={chartContainerRef} className="w-full" style={{ height: `${height}px` }} />
    </div>
  );
};
