'use client';

import { useEffect, useState } from 'react';
import { useMarketData } from '@/hooks/useWebSocket';
import { formatCurrency, formatPercentage } from '@/lib/api/trading';
import { ArrowUp, ArrowDown, Minus } from 'lucide-react';

interface PriceDisplayProps {
  symbol: string;
  showDetails?: boolean;
  size?: 'sm' | 'md' | 'lg';
}

/**
 * Real-time price display component with change indicators
 *
 * Features:
 * - Live price updates via WebSocket
 * - Change amount and percentage
 * - Color-coded indicators (green/red)
 * - OHLC data display (optional)
 * - Multiple sizes
 * - Price flash animation on change
 *
 * @example
 * ```tsx
 * <PriceDisplay symbol="GOLD" showDetails size="lg" />
 * ```
 */
export function PriceDisplay({ symbol, showDetails = false, size = 'md' }: PriceDisplayProps) {
  const tick = useMarketData(symbol);
  const [prevPrice, setPrevPrice] = useState<number | null>(null);
  const [priceFlash, setPriceFlash] = useState<'up' | 'down' | null>(null);

  // Calculate change from open price
  const change = tick && tick.open ? tick.ltp - tick.open : 0;
  const changePercentage = tick && tick.open && tick.open !== 0 ? (change / tick.open) * 100 : 0;

  // Determine trend
  const trend = change > 0 ? 'up' : change < 0 ? 'down' : 'neutral';

  // Flash animation on price change
  useEffect(() => {
    if (tick && prevPrice !== null && tick.ltp !== prevPrice) {
      setPriceFlash(tick.ltp > prevPrice ? 'up' : 'down');

      const timer = setTimeout(() => {
        setPriceFlash(null);
      }, 300);

      return () => clearTimeout(timer);
    }

    if (tick) {
      setPrevPrice(tick.ltp);
    }
  }, [tick?.ltp]);

  // Size variants
  const sizeClasses = {
    sm: {
      price: 'text-2xl',
      change: 'text-sm',
      label: 'text-xs',
      ohlc: 'text-xs',
    },
    md: {
      price: 'text-4xl',
      change: 'text-base',
      label: 'text-sm',
      ohlc: 'text-sm',
    },
    lg: {
      price: 'text-5xl',
      change: 'text-lg',
      label: 'text-base',
      ohlc: 'text-base',
    },
  };

  const classes = sizeClasses[size];

  if (!tick) {
    return (
      <div className="animate-pulse">
        <div className="h-12 bg-slate-700 rounded mb-2" />
        <div className="h-6 bg-slate-700 rounded w-32" />
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Main price display */}
      <div className="flex items-baseline gap-3">
        <div
          className={`font-bold ${classes.price} transition-colors duration-300 ${
            priceFlash === 'up'
              ? 'text-green-400'
              : priceFlash === 'down'
              ? 'text-red-400'
              : 'text-white'
          }`}
        >
          {formatCurrency(tick.ltp, 2)}
        </div>

        {/* Change indicator */}
        <div
          className={`flex items-center gap-1 px-3 py-1 rounded-md ${classes.change} font-medium ${
            trend === 'up'
              ? 'bg-green-500/20 text-green-400'
              : trend === 'down'
              ? 'bg-red-500/20 text-red-400'
              : 'bg-slate-500/20 text-slate-400'
          }`}
        >
          {trend === 'up' ? (
            <ArrowUp className="w-4 h-4" />
          ) : trend === 'down' ? (
            <ArrowDown className="w-4 h-4" />
          ) : (
            <Minus className="w-4 h-4" />
          )}
          <span>{formatCurrency(Math.abs(change), 2)}</span>
          <span>({formatPercentage(changePercentage)})</span>
        </div>
      </div>

      {/* OHLC details */}
      {showDetails && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div>
            <div className={`text-slate-400 ${classes.label} mb-1`}>Open</div>
            <div className={`font-semibold ${classes.ohlc}`}>
              {tick.open ? formatCurrency(tick.open, 2) : '—'}
            </div>
          </div>

          <div>
            <div className={`text-slate-400 ${classes.label} mb-1`}>High</div>
            <div className={`font-semibold text-green-400 ${classes.ohlc}`}>
              {tick.high ? formatCurrency(tick.high, 2) : '—'}
            </div>
          </div>

          <div>
            <div className={`text-slate-400 ${classes.label} mb-1`}>Low</div>
            <div className={`font-semibold text-red-400 ${classes.ohlc}`}>
              {tick.low ? formatCurrency(tick.low, 2) : '—'}
            </div>
          </div>

          <div>
            <div className={`text-slate-400 ${classes.label} mb-1`}>Prev Close</div>
            <div className={`font-semibold ${classes.ohlc}`}>
              {tick.close ? formatCurrency(tick.close, 2) : '—'}
            </div>
          </div>

          {tick.volume && (
            <div className="col-span-2 md:col-span-4">
              <div className={`text-slate-400 ${classes.label} mb-1`}>Volume</div>
              <div className={`font-semibold ${classes.ohlc}`}>
                {new Intl.NumberFormat('en-IN').format(tick.volume)}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Timestamp */}
      <div className="text-xs text-slate-500">
        Last updated: {new Date(tick.timestamp).toLocaleTimeString()}
      </div>
    </div>
  );
}

/**
 * Compact price ticker for watchlists and tables
 */
export function PriceTicker({ symbol, showChange = true }: { symbol: string; showChange?: boolean }) {
  const tick = useMarketData(symbol);

  if (!tick) {
    return <span className="text-slate-400">—</span>;
  }

  const change = tick.open ? tick.ltp - tick.open : 0;
  const changePercentage = tick.open && tick.open !== 0 ? (change / tick.open) * 100 : 0;
  const trend = change > 0 ? 'up' : change < 0 ? 'down' : 'neutral';

  return (
    <div className="flex items-center gap-2">
      <span className="font-semibold">{formatCurrency(tick.ltp, 2)}</span>
      {showChange && (
        <span
          className={`text-xs ${
            trend === 'up'
              ? 'text-green-400'
              : trend === 'down'
              ? 'text-red-400'
              : 'text-slate-400'
          }`}
        >
          {formatPercentage(changePercentage)}
        </span>
      )}
    </div>
  );
}

export default PriceDisplay;
