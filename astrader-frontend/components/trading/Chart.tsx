'use client';

import { useEffect, useRef, useState } from 'react';
import { createChart, IChartApi, ISeriesApi, CandlestickData, Time, CandlestickSeries } from 'lightweight-charts';
import { useMarketData } from '@/hooks/useWebSocket';
import { getCandles } from '@/lib/api/trading';

interface ChartProps {
  symbol: string;
  height?: number;
  interval?: '1m' | '5m' | '15m' | '1h' | '1d';
}

/**
 * TradingView Lightweight Charts component for displaying real-time candlestick data
 *
 * Features:
 * - Historical candle data from API
 * - Real-time price updates via WebSocket
 * - Multiple timeframe support
 * - Responsive design
 * - Auto-cleanup
 *
 * @example
 * ```tsx
 * <Chart symbol="GOLD" height={400} interval="5m" />
 * ```
 */
export function Chart({ symbol, height = 400, interval = '5m' }: ChartProps) {
  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candlestickSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Get real-time market data from WebSocket
  const marketTick = useMarketData(symbol);

  // Initialize chart and load historical data
  useEffect(() => {
    if (!chartContainerRef.current) return;

    // Create chart instance
    const chart = createChart(chartContainerRef.current, {
      width: chartContainerRef.current.clientWidth,
      height,
      layout: {
        background: { color: '#0f172a' }, // slate-900
        textColor: '#94a3b8', // slate-400
      },
      grid: {
        vertLines: { color: '#1e293b' }, // slate-800
        horzLines: { color: '#1e293b' },
      },
      crosshair: {
        mode: 1, // Normal crosshair
        vertLine: {
          width: 1,
          color: '#475569', // slate-600
          style: 2, // Dashed
        },
        horzLine: {
          width: 1,
          color: '#475569',
          style: 2,
        },
      },
      timeScale: {
        borderColor: '#334155', // slate-700
        timeVisible: true,
        secondsVisible: false,
      },
      rightPriceScale: {
        borderColor: '#334155',
      },
    });

    chartRef.current = chart;

    // Create candlestick series
    const candlestickSeries = chart.addSeries(CandlestickSeries, {
      upColor: '#10b981', // green-500
      downColor: '#ef4444', // red-500
      borderUpColor: '#10b981',
      borderDownColor: '#ef4444',
      wickUpColor: '#10b981',
      wickDownColor: '#ef4444',
    });

    candlestickSeriesRef.current = candlestickSeries;

    // Load historical data
    loadHistoricalData();

    // Handle window resize
    const handleResize = () => {
      if (chartContainerRef.current && chartRef.current) {
        chartRef.current.applyOptions({
          width: chartContainerRef.current.clientWidth,
        });
      }
    };

    window.addEventListener('resize', handleResize);

    // Cleanup
    return () => {
      window.removeEventListener('resize', handleResize);
      if (chartRef.current) {
        chartRef.current.remove();
        chartRef.current = null;
      }
    };
  }, [symbol, interval, height]);

  // Load historical candle data
  const loadHistoricalData = async () => {
    setLoading(true);
    setError(null);

    try {
      // Calculate date range based on interval
      const toDate = new Date();
      const fromDate = new Date();

      switch (interval) {
        case '1m':
          fromDate.setHours(fromDate.getHours() - 6); // Last 6 hours
          break;
        case '5m':
          fromDate.setHours(fromDate.getHours() - 12); // Last 12 hours
          break;
        case '15m':
          fromDate.setDate(fromDate.getDate() - 1); // Last 24 hours
          break;
        case '1h':
          fromDate.setDate(fromDate.getDate() - 3); // Last 3 days
          break;
        case '1d':
          fromDate.setDate(fromDate.getDate() - 90); // Last 90 days
          break;
      }

      const result = await getCandles(
        symbol,
        interval,
        fromDate.toISOString(),
        toDate.toISOString()
      );

      if (result.success && result.data) {
        // Backend returns { candles: [...], symbol, interval, ... }
        const candles = (result.data as any).candles || result.data;

        // Transform API data to Lightweight Charts format
        const candleData: CandlestickData[] = candles.map((candle: any) => ({
          // Backend uses 'time' field (YYYY-MM-DD string), convert to timestamp
          time: candle.time,
          open: candle.open,
          high: candle.high,
          low: candle.low,
          close: candle.close,
        }));

        if (candlestickSeriesRef.current && candleData.length > 0) {
          candlestickSeriesRef.current.setData(candleData);
        }
      } else {
        // If no historical data available, create a single candle from current price
        if (marketTick) {
          const now = Math.floor(Date.now() / 1000) as Time;
          const initialCandle: CandlestickData = {
            time: now,
            open: marketTick.ltp,
            high: marketTick.ltp,
            low: marketTick.ltp,
            close: marketTick.ltp,
          };

          if (candlestickSeriesRef.current) {
            candlestickSeriesRef.current.setData([initialCandle]);
          }
        }
      }

      setLoading(false);
    } catch (err) {
      console.error('Failed to load historical data:', err);
      setError('Failed to load chart data');
      setLoading(false);
    }
  };

  // Update chart with real-time data
  useEffect(() => {
    if (!marketTick || !candlestickSeriesRef.current) return;

    try {
      const now = Math.floor(Date.now() / 1000) as Time;

      // Update the last candle with new price
      const lastCandle: CandlestickData = {
        time: now,
        open: marketTick.open || marketTick.ltp,
        high: marketTick.high || marketTick.ltp,
        low: marketTick.low || marketTick.ltp,
        close: marketTick.ltp,
      };

      candlestickSeriesRef.current.update(lastCandle);
    } catch (err) {
      console.error('Failed to update chart:', err);
    }
  }, [marketTick]);

  // Interval selector
  const intervals: Array<'1m' | '5m' | '15m' | '1h' | '1d'> = ['1m', '5m', '15m', '1h', '1d'];

  if (error) {
    return (
      <div
        className="flex items-center justify-center bg-slate-900 rounded-lg"
        style={{ height: `${height}px` }}
      >
        <div className="text-center">
          <p className="text-red-500 mb-2">{error}</p>
          <button
            onClick={loadHistoricalData}
            className="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="relative">
      {/* Interval selector */}
      <div className="absolute top-2 left-2 z-10 flex gap-1 bg-slate-800/80 rounded p-1">
        {intervals.map((int) => (
          <button
            key={int}
            onClick={() => window.location.reload()} // Simple reload for now, better to use state
            className={`px-3 py-1 text-xs rounded transition-colors ${
              interval === int
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:text-white hover:bg-slate-700'
            }`}
          >
            {int}
          </button>
        ))}
      </div>

      {/* Loading overlay */}
      {loading && (
        <div
          className="absolute inset-0 flex items-center justify-center bg-slate-900/50 z-10 rounded-lg"
          style={{ height: `${height}px` }}
        >
          <div className="flex flex-col items-center gap-2">
            <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
            <p className="text-slate-400 text-sm">Loading chart...</p>
          </div>
        </div>
      )}

      {/* Chart container */}
      <div ref={chartContainerRef} className="rounded-lg overflow-hidden" />
    </div>
  );
}

export default Chart;
