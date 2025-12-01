# Frontend Setup Guide - ASTrade Trading Platform

This guide covers setting up the Next.js frontend with TradingView's Lightweight Charts for the ASTrade trading simulation platform.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Project Setup](#project-setup)
3. [Installing Dependencies](#installing-dependencies)
4. [Environment Configuration](#environment-configuration)
5. [WebSocket Integration](#websocket-integration)
6. [Chart Components](#chart-components)
7. [Trading Components](#trading-components)
8. [Complete Example Components](#complete-example-components)

---

## Prerequisites

- Node.js 18+ 
- npm or pnpm
- Running backend server (see backend README)

---

## Project Setup

If starting fresh:

```bash
npx create-next-app@latest astrader-frontend --typescript --tailwind --app --src-dir
cd astrader-frontend
```

---

## Installing Dependencies

```bash
# Core charting library
npm install lightweight-charts

# WebSocket and state management
npm install zustand

# UI components (optional - recommended)
npm install @radix-ui/react-dialog @radix-ui/react-dropdown-menu
npm install lucide-react
npm install class-variance-authority clsx tailwind-merge

# Form handling
npm install react-hook-form @hookform/resolvers zod

# Date handling
npm install date-fns
```

---

## Environment Configuration

Create `.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000/api
NEXT_PUBLIC_WS_URL=ws://localhost:8000/api/ws
```

---

## WebSocket Integration

### Create WebSocket Hook (`hooks/useWebSocket.ts`)

```typescript
'use client';

import { useEffect, useRef, useCallback, useState } from 'react';

interface WebSocketMessage {
  type: string;
  data?: any;
}

interface UseWebSocketOptions {
  url: string;
  token?: string;
  onTick?: (data: any) => void;
  onPositionUpdate?: (data: any) => void;
  onOrderUpdate?: (data: any) => void;
  reconnectAttempts?: number;
  reconnectInterval?: number;
}

export function useWebSocket({
  url,
  token,
  onTick,
  onPositionUpdate,
  onOrderUpdate,
  reconnectAttempts = 5,
  reconnectInterval = 3000,
}: UseWebSocketOptions) {
  const ws = useRef<WebSocket | null>(null);
  const [isConnected, setIsConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const reconnectCount = useRef(0);
  const subscribedSymbols = useRef<Set<string>>(new Set());

  const connect = useCallback(() => {
    try {
      const wsUrl = token ? `${url}?token=${token}` : url;
      ws.current = new WebSocket(wsUrl);

      ws.current.onopen = () => {
        console.log('WebSocket connected');
        setIsConnected(true);
        setError(null);
        reconnectCount.current = 0;

        // Re-subscribe to previous symbols
        if (subscribedSymbols.current.size > 0) {
          ws.current?.send(JSON.stringify({
            type: 'subscribe',
            symbols: Array.from(subscribedSymbols.current)
          }));
        }
      };

      ws.current.onmessage = (event) => {
        try {
          const message: WebSocketMessage = JSON.parse(event.data);

          switch (message.type) {
            case 'tick':
              onTick?.(message.data);
              break;
            case 'position_update':
              onPositionUpdate?.(message.data);
              break;
            case 'order_update':
              onOrderUpdate?.(message.data);
              break;
            case 'position_closed':
              onPositionUpdate?.(message.data);
              break;
            case 'pong':
              // Heartbeat response
              break;
          }
        } catch (e) {
          console.error('Failed to parse WebSocket message:', e);
        }
      };

      ws.current.onclose = () => {
        console.log('WebSocket disconnected');
        setIsConnected(false);

        // Attempt reconnection
        if (reconnectCount.current < reconnectAttempts) {
          reconnectCount.current++;
          setTimeout(connect, reconnectInterval);
        }
      };

      ws.current.onerror = (err) => {
        console.error('WebSocket error:', err);
        setError('Connection error');
      };
    } catch (err) {
      setError('Failed to connect');
    }
  }, [url, token, onTick, onPositionUpdate, onOrderUpdate, reconnectAttempts, reconnectInterval]);

  const disconnect = useCallback(() => {
    ws.current?.close();
    ws.current = null;
    setIsConnected(false);
  }, []);

  const subscribe = useCallback((symbols: string[]) => {
    symbols.forEach(s => subscribedSymbols.current.add(s));

    if (ws.current?.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify({
        type: 'subscribe',
        symbols
      }));
    }
  }, []);

  const unsubscribe = useCallback((symbols: string[]) => {
    symbols.forEach(s => subscribedSymbols.current.delete(s));

    if (ws.current?.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify({
        type: 'unsubscribe',
        symbols
      }));
    }
  }, []);

  useEffect(() => {
    connect();
    return () => disconnect();
  }, [connect, disconnect]);

  return {
    isConnected,
    error,
    subscribe,
    unsubscribe,
    disconnect,
    reconnect: connect
  };
}
```

---

## Chart Components

### TradingView Lightweight Chart (`components/Chart.tsx`)

```typescript
'use client';

import { useEffect, useRef, useState } from 'react';
import {
  createChart,
  IChartApi,
  ISeriesApi,
  CandlestickData,
  LineData,
  Time,
  ColorType,
} from 'lightweight-charts';

interface ChartProps {
  symbol: string;
  data: CandlestickData<Time>[];
  width?: number;
  height?: number;
  onCrosshairMove?: (price: number | null, time: Time | null) => void;
}

export function TradingChart({ 
  symbol, 
  data, 
  width = 800, 
  height = 400,
  onCrosshairMove 
}: ChartProps) {
  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candlestickSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null);

  useEffect(() => {
    if (!chartContainerRef.current) return;

    // Create chart
    const chart = createChart(chartContainerRef.current, {
      width,
      height,
      layout: {
        background: { type: ColorType.Solid, color: '#1a1a2e' },
        textColor: '#d1d4dc',
      },
      grid: {
        vertLines: { color: '#2B2B43' },
        horzLines: { color: '#2B2B43' },
      },
      crosshair: {
        mode: 1, // Normal crosshair
        vertLine: {
          width: 1,
          color: '#758696',
          style: 3,
        },
        horzLine: {
          width: 1,
          color: '#758696',
          style: 3,
        },
      },
      rightPriceScale: {
        borderColor: '#2B2B43',
        scaleMargins: {
          top: 0.1,
          bottom: 0.2,
        },
      },
      timeScale: {
        borderColor: '#2B2B43',
        timeVisible: true,
        secondsVisible: false,
      },
    });

    chartRef.current = chart;

    // Add candlestick series
    const candlestickSeries = chart.addCandlestickSeries({
      upColor: '#26a69a',
      downColor: '#ef5350',
      borderUpColor: '#26a69a',
      borderDownColor: '#ef5350',
      wickUpColor: '#26a69a',
      wickDownColor: '#ef5350',
    });

    candlestickSeriesRef.current = candlestickSeries;

    // Add volume series
    const volumeSeries = chart.addHistogramSeries({
      color: '#26a69a',
      priceFormat: {
        type: 'volume',
      },
      priceScaleId: '',
    });

    volumeSeries.priceScale().applyOptions({
      scaleMargins: {
        top: 0.8,
        bottom: 0,
      },
    });

    volumeSeriesRef.current = volumeSeries;

    // Handle crosshair movement
    chart.subscribeCrosshairMove((param) => {
      if (param.time && param.seriesData.size > 0) {
        const candleData = param.seriesData.get(candlestickSeries);
        if (candleData && 'close' in candleData) {
          onCrosshairMove?.(candleData.close, param.time);
        }
      } else {
        onCrosshairMove?.(null, null);
      }
    });

    // Handle resize
    const handleResize = () => {
      if (chartContainerRef.current) {
        chart.applyOptions({
          width: chartContainerRef.current.clientWidth,
        });
      }
    };

    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
      chart.remove();
    };
  }, [width, height, onCrosshairMove]);

  // Update data when it changes
  useEffect(() => {
    if (candlestickSeriesRef.current && data.length > 0) {
      candlestickSeriesRef.current.setData(data);

      // Set volume data
      if (volumeSeriesRef.current) {
        const volumeData = data.map((candle: any) => ({
          time: candle.time,
          value: candle.volume || 0,
          color: candle.close >= candle.open ? '#26a69a80' : '#ef535080',
        }));
        volumeSeriesRef.current.setData(volumeData);
      }

      // Fit content
      chartRef.current?.timeScale().fitContent();
    }
  }, [data]);

  // Method to update with real-time tick
  const updateTick = (tick: { time: Time; open: number; high: number; low: number; close: number; volume?: number }) => {
    if (candlestickSeriesRef.current) {
      candlestickSeriesRef.current.update(tick);
    }
    if (volumeSeriesRef.current && tick.volume !== undefined) {
      volumeSeriesRef.current.update({
        time: tick.time,
        value: tick.volume,
        color: tick.close >= tick.open ? '#26a69a80' : '#ef535080',
      });
    }
  };

  return (
    <div className="relative">
      <div className="absolute top-2 left-2 z-10 bg-gray-900/80 px-3 py-1 rounded">
        <span className="text-white font-semibold">{symbol}</span>
      </div>
      <div ref={chartContainerRef} />
    </div>
  );
}
```

### Real-Time Price Display (`components/PriceDisplay.tsx`)

```typescript
'use client';

import { useState, useEffect } from 'react';
import { cn } from '@/lib/utils';

interface PriceDisplayProps {
  symbol: string;
  price: number;
  change: number;
  changePercent: number;
  high?: number;
  low?: number;
  volume?: number;
  className?: string;
}

export function PriceDisplay({
  symbol,
  price,
  change,
  changePercent,
  high,
  low,
  volume,
  className
}: PriceDisplayProps) {
  const [prevPrice, setPrevPrice] = useState(price);
  const [flashClass, setFlashClass] = useState('');

  useEffect(() => {
    if (price !== prevPrice) {
      setFlashClass(price > prevPrice ? 'flash-green' : 'flash-red');
      setPrevPrice(price);

      const timeout = setTimeout(() => setFlashClass(''), 300);
      return () => clearTimeout(timeout);
    }
  }, [price, prevPrice]);

  const isPositive = change >= 0;

  return (
    <div className={cn("bg-gray-900 rounded-lg p-4", className)}>
      <div className="flex items-center justify-between mb-2">
        <span className="text-gray-400 text-sm">{symbol}</span>
        <span className={cn(
          "text-xs px-2 py-0.5 rounded",
          isPositive ? "bg-green-500/20 text-green-400" : "bg-red-500/20 text-red-400"
        )}>
          {isPositive ? '▲' : '▼'} {changePercent.toFixed(2)}%
        </span>
      </div>

      <div className={cn("text-3xl font-bold mb-2 transition-colors", flashClass)}>
        ₹{price.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
      </div>

      <div className={cn(
        "text-sm",
        isPositive ? "text-green-400" : "text-red-400"
      )}>
        {isPositive ? '+' : ''}{change.toFixed(2)} ({changePercent.toFixed(2)}%)
      </div>

      {(high || low || volume) && (
        <div className="grid grid-cols-3 gap-2 mt-4 pt-4 border-t border-gray-800">
          {high && (
            <div>
              <div className="text-xs text-gray-500">High</div>
              <div className="text-sm text-gray-300">₹{high.toLocaleString()}</div>
            </div>
          )}
          {low && (
            <div>
              <div className="text-xs text-gray-500">Low</div>
              <div className="text-sm text-gray-300">₹{low.toLocaleString()}</div>
            </div>
          )}
          {volume && (
            <div>
              <div className="text-xs text-gray-500">Volume</div>
              <div className="text-sm text-gray-300">{volume.toLocaleString()}</div>
            </div>
          )}
        </div>
      )}

      <style jsx>{`
        .flash-green {
          color: #22c55e;
        }
        .flash-red {
          color: #ef4444;
        }
      `}</style>
    </div>
  );
}
```

---

## Trading Components

### Order Form (`components/OrderForm.tsx`)

```typescript
'use client';

import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';

const orderSchema = z.object({
  symbol: z.string().min(1),
  orderType: z.enum(['MARKET', 'LIMIT', 'STOP']),
  side: z.enum(['BUY', 'SELL']),
  quantity: z.number().min(1),
  price: z.number().optional(),
  positionType: z.enum(['INTRADAY', 'CARRY_FORWARD']),
  stopLoss: z.number().optional(),
  takeProfit: z.number().optional(),
});

type OrderFormData = z.infer<typeof orderSchema>;

interface OrderFormProps {
  symbol: string;
  currentPrice: number;
  onSubmit: (data: OrderFormData) => Promise<void>;
}

export function OrderForm({ symbol, currentPrice, onSubmit }: OrderFormProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [side, setSide] = useState<'BUY' | 'SELL'>('BUY');

  const { register, handleSubmit, watch, formState: { errors } } = useForm<OrderFormData>({
    resolver: zodResolver(orderSchema),
    defaultValues: {
      symbol,
      orderType: 'MARKET',
      side: 'BUY',
      quantity: 1,
      positionType: 'INTRADAY',
    },
  });

  const orderType = watch('orderType');

  const handleFormSubmit = async (data: OrderFormData) => {
    setIsSubmitting(true);
    try {
      await onSubmit({ ...data, side });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit(handleFormSubmit)} className="bg-gray-900 rounded-lg p-4">
      <h3 className="text-lg font-semibold mb-4">Place Order</h3>

      {/* Buy/Sell Toggle */}
      <div className="grid grid-cols-2 gap-2 mb-4">
        <button
          type="button"
          onClick={() => setSide('BUY')}
          className={`py-3 rounded font-semibold transition ${
            side === 'BUY' 
              ? 'bg-green-500 text-white' 
              : 'bg-gray-800 text-gray-400 hover:bg-gray-700'
          }`}
        >
          BUY
        </button>
        <button
          type="button"
          onClick={() => setSide('SELL')}
          className={`py-3 rounded font-semibold transition ${
            side === 'SELL' 
              ? 'bg-red-500 text-white' 
              : 'bg-gray-800 text-gray-400 hover:bg-gray-700'
          }`}
        >
          SELL
        </button>
      </div>

      {/* Order Type */}
      <div className="mb-4">
        <label className="block text-sm text-gray-400 mb-1">Order Type</label>
        <select
          {...register('orderType')}
          className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-white"
        >
          <option value="MARKET">Market</option>
          <option value="LIMIT">Limit</option>
          <option value="STOP">Stop</option>
        </select>
      </div>

      {/* Quantity */}
      <div className="mb-4">
        <label className="block text-sm text-gray-400 mb-1">Quantity (Lots)</label>
        <input
          type="number"
          {...register('quantity', { valueAsNumber: true })}
          className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-white"
          min={1}
        />
        {errors.quantity && (
          <span className="text-red-400 text-xs">{errors.quantity.message}</span>
        )}
      </div>

      {/* Price (for Limit/Stop orders) */}
      {orderType !== 'MARKET' && (
        <div className="mb-4">
          <label className="block text-sm text-gray-400 mb-1">
            {orderType === 'LIMIT' ? 'Limit Price' : 'Stop Price'}
          </label>
          <input
            type="number"
            step="0.01"
            {...register('price', { valueAsNumber: true })}
            className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-white"
            placeholder={currentPrice.toString()}
          />
        </div>
      )}

      {/* Position Type */}
      <div className="mb-4">
        <label className="block text-sm text-gray-400 mb-1">Position Type</label>
        <select
          {...register('positionType')}
          className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-white"
        >
          <option value="INTRADAY">Intraday (20% margin)</option>
          <option value="CARRY_FORWARD">Carry Forward (50% margin)</option>
        </select>
      </div>

      {/* Stop Loss / Take Profit */}
      <div className="grid grid-cols-2 gap-4 mb-4">
        <div>
          <label className="block text-sm text-gray-400 mb-1">Stop Loss</label>
          <input
            type="number"
            step="0.01"
            {...register('stopLoss', { valueAsNumber: true })}
            className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-white"
            placeholder="Optional"
          />
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">Take Profit</label>
          <input
            type="number"
            step="0.01"
            {...register('takeProfit', { valueAsNumber: true })}
            className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-white"
            placeholder="Optional"
          />
        </div>
      </div>

      {/* Current Price Display */}
      <div className="mb-4 p-3 bg-gray-800 rounded">
        <div className="flex justify-between text-sm">
          <span className="text-gray-400">Current Price</span>
          <span className="text-white font-semibold">
            ₹{currentPrice.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
          </span>
        </div>
      </div>

      {/* Submit Button */}
      <button
        type="submit"
        disabled={isSubmitting}
        className={`w-full py-3 rounded font-semibold transition ${
          side === 'BUY'
            ? 'bg-green-500 hover:bg-green-600 text-white'
            : 'bg-red-500 hover:bg-red-600 text-white'
        } disabled:opacity-50`}
      >
        {isSubmitting ? 'Placing Order...' : `${side} ${symbol}`}
      </button>
    </form>
  );
}
```

### Positions Table (`components/PositionsTable.tsx`)

```typescript
'use client';

import { cn } from '@/lib/utils';

interface Position {
  id: string;
  symbol: string;
  side: 'LONG' | 'SHORT';
  quantity: number;
  entryPrice: number;
  currentPrice: number;
  pnl: number;
  pnlPercent: number;
  positionType: string;
  stopLoss?: number;
  takeProfit?: number;
}

interface PositionsTableProps {
  positions: Position[];
  onClosePosition: (positionId: string) => void;
  onModifyPosition: (positionId: string) => void;
}

export function PositionsTable({ 
  positions, 
  onClosePosition, 
  onModifyPosition 
}: PositionsTableProps) {
  if (positions.length === 0) {
    return (
      <div className="bg-gray-900 rounded-lg p-8 text-center">
        <p className="text-gray-400">No open positions</p>
      </div>
    );
  }

  return (
    <div className="bg-gray-900 rounded-lg overflow-hidden">
      <table className="w-full">
        <thead>
          <tr className="bg-gray-800">
            <th className="px-4 py-3 text-left text-xs text-gray-400 uppercase">Symbol</th>
            <th className="px-4 py-3 text-left text-xs text-gray-400 uppercase">Side</th>
            <th className="px-4 py-3 text-right text-xs text-gray-400 uppercase">Qty</th>
            <th className="px-4 py-3 text-right text-xs text-gray-400 uppercase">Entry</th>
            <th className="px-4 py-3 text-right text-xs text-gray-400 uppercase">Current</th>
            <th className="px-4 py-3 text-right text-xs text-gray-400 uppercase">P&L</th>
            <th className="px-4 py-3 text-right text-xs text-gray-400 uppercase">SL/TP</th>
            <th className="px-4 py-3 text-center text-xs text-gray-400 uppercase">Actions</th>
          </tr>
        </thead>
        <tbody>
          {positions.map((position) => (
            <tr key={position.id} className="border-t border-gray-800 hover:bg-gray-800/50">
              <td className="px-4 py-3">
                <div className="font-semibold text-white">{position.symbol}</div>
                <div className="text-xs text-gray-500">{position.positionType}</div>
              </td>
              <td className="px-4 py-3">
                <span className={cn(
                  "px-2 py-1 rounded text-xs font-semibold",
                  position.side === 'LONG' 
                    ? "bg-green-500/20 text-green-400" 
                    : "bg-red-500/20 text-red-400"
                )}>
                  {position.side}
                </span>
              </td>
              <td className="px-4 py-3 text-right text-white">{position.quantity}</td>
              <td className="px-4 py-3 text-right text-white">
                ₹{position.entryPrice.toLocaleString()}
              </td>
              <td className="px-4 py-3 text-right text-white">
                ₹{position.currentPrice.toLocaleString()}
              </td>
              <td className="px-4 py-3 text-right">
                <div className={cn(
                  "font-semibold",
                  position.pnl >= 0 ? "text-green-400" : "text-red-400"
                )}>
                  {position.pnl >= 0 ? '+' : ''}₹{position.pnl.toLocaleString()}
                </div>
                <div className={cn(
                  "text-xs",
                  position.pnl >= 0 ? "text-green-400" : "text-red-400"
                )}>
                  {position.pnlPercent >= 0 ? '+' : ''}{position.pnlPercent.toFixed(2)}%
                </div>
              </td>
              <td className="px-4 py-3 text-right text-sm">
                {position.stopLoss && (
                  <div className="text-red-400">SL: ₹{position.stopLoss}</div>
                )}
                {position.takeProfit && (
                  <div className="text-green-400">TP: ₹{position.takeProfit}</div>
                )}
              </td>
              <td className="px-4 py-3">
                <div className="flex justify-center gap-2">
                  <button
                    onClick={() => onModifyPosition(position.id)}
                    className="px-3 py-1 text-xs bg-gray-700 hover:bg-gray-600 rounded"
                  >
                    Modify
                  </button>
                  <button
                    onClick={() => onClosePosition(position.id)}
                    className="px-3 py-1 text-xs bg-red-500/20 text-red-400 hover:bg-red-500/30 rounded"
                  >
                    Close
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
```

---

## Complete Example: Trading Page

### `app/trade/[symbol]/page.tsx`

```typescript
'use client';

import { useEffect, useState, useCallback } from 'react';
import { useParams } from 'next/navigation';
import { TradingChart } from '@/components/Chart';
import { PriceDisplay } from '@/components/PriceDisplay';
import { OrderForm } from '@/components/OrderForm';
import { PositionsTable } from '@/components/PositionsTable';
import { useWebSocket } from '@/hooks/useWebSocket';

interface TickData {
  symbol: string;
  ltp: number;
  open: number;
  high: number;
  low: number;
  close: number;
  change: number;
  changePercent: number;
  volume: number;
  timestamp: string;
}

export default function TradePage() {
  const params = useParams();
  const symbol = params.symbol as string;

  const [priceData, setPriceData] = useState<TickData | null>(null);
  const [candleData, setCandleData] = useState<any[]>([]);
  const [positions, setPositions] = useState<any[]>([]);
  const [token, setToken] = useState<string | null>(null);

  // Get auth token
  useEffect(() => {
    const storedToken = localStorage.getItem('accessToken');
    setToken(storedToken);
  }, []);

  // Handle incoming tick data
  const handleTick = useCallback((data: TickData) => {
    if (data.symbol === symbol || data.token === symbol) {
      setPriceData(data);
    }
  }, [symbol]);

  // Handle position updates
  const handlePositionUpdate = useCallback((data: any) => {
    setPositions(prev => {
      const index = prev.findIndex(p => p.id === data.id);
      if (index >= 0) {
        const updated = [...prev];
        updated[index] = data;
        return updated;
      }
      return [...prev, data];
    });
  }, []);

  // WebSocket connection
  const { isConnected, subscribe } = useWebSocket({
    url: process.env.NEXT_PUBLIC_WS_URL!,
    token: token || undefined,
    onTick: handleTick,
    onPositionUpdate: handlePositionUpdate,
  });

  // Subscribe to symbol
  useEffect(() => {
    if (isConnected && symbol) {
      subscribe([`MCX:${symbol}`]);
    }
  }, [isConnected, symbol, subscribe]);

  // Fetch initial data
  useEffect(() => {
    const fetchData = async () => {
      try {
        // Fetch candle data
        const candleRes = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL}/market/candles/${symbol}?interval=ONE_DAY`
        );
        const candleJson = await candleRes.json();
        setCandleData(candleJson.candles || []);

        // Fetch current quote
        const quoteRes = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL}/market/quote/${symbol}`
        );
        const quoteJson = await quoteRes.json();
        setPriceData(quoteJson);

        // Fetch positions if authenticated
        if (token) {
          const posRes = await fetch(
            `${process.env.NEXT_PUBLIC_API_URL}/positions`,
            {
              headers: { Authorization: `Bearer ${token}` }
            }
          );
          const posJson = await posRes.json();
          setPositions(posJson);
        }
      } catch (error) {
        console.error('Failed to fetch data:', error);
      }
    };

    fetchData();
  }, [symbol, token]);

  // Handle order submission
  const handleOrderSubmit = async (orderData: any) => {
    if (!token) {
      alert('Please login to trade');
      return;
    }

    try {
      const response = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/orders`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${token}`,
          },
          body: JSON.stringify(orderData),
        }
      );

      const result = await response.json();

      if (result.status === 'EXECUTED') {
        alert(`Order executed at ₹${result.executedPrice}`);
        // Refresh positions
        const posRes = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL}/positions`,
          { headers: { Authorization: `Bearer ${token}` } }
        );
        setPositions(await posRes.json());
      } else if (result.status === 'REJECTED') {
        alert(`Order rejected: ${result.rejectionReason}`);
      }
    } catch (error) {
      console.error('Order failed:', error);
      alert('Failed to place order');
    }
  };

  // Handle position close
  const handleClosePosition = async (positionId: string) => {
    if (!token) return;

    try {
      const response = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/positions/${positionId}/close`,
        {
          method: 'POST',
          headers: { Authorization: `Bearer ${token}` },
        }
      );

      const result = await response.json();
      alert(`Position closed. P&L: ₹${result.pnl}`);

      // Remove from local state
      setPositions(prev => prev.filter(p => p.id !== positionId));
    } catch (error) {
      console.error('Failed to close position:', error);
    }
  };

  return (
    <div className="min-h-screen bg-gray-950 text-white p-4">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold">{symbol}</h1>
          <div className={`px-3 py-1 rounded ${isConnected ? 'bg-green-500/20 text-green-400' : 'bg-red-500/20 text-red-400'}`}>
            {isConnected ? '● Live' : '○ Disconnected'}
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
          {/* Chart - 3 columns */}
          <div className="lg:col-span-3">
            <TradingChart
              symbol={symbol}
              data={candleData}
              height={500}
            />
          </div>

          {/* Sidebar - 1 column */}
          <div className="space-y-6">
            {/* Price Display */}
            {priceData && (
              <PriceDisplay
                symbol={symbol}
                price={priceData.ltp}
                change={priceData.change}
                changePercent={priceData.changePercent}
                high={priceData.high}
                low={priceData.low}
                volume={priceData.volume}
              />
            )}

            {/* Order Form */}
            <OrderForm
              symbol={symbol}
              currentPrice={priceData?.ltp || 0}
              onSubmit={handleOrderSubmit}
            />
          </div>
        </div>

        {/* Positions */}
        <div className="mt-8">
          <h2 className="text-xl font-semibold mb-4">Open Positions</h2>
          <PositionsTable
            positions={positions}
            onClosePosition={handleClosePosition}
            onModifyPosition={(id) => console.log('Modify', id)}
          />
        </div>
      </div>
    </div>
  );
}
```

---

## API Client Helper

### `lib/api.ts`

```typescript
const API_URL = process.env.NEXT_PUBLIC_API_URL;

export async function apiClient<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const token = typeof window !== 'undefined' 
    ? localStorage.getItem('accessToken') 
    : null;

  const headers: HeadersInit = {
    'Content-Type': 'application/json',
    ...options.headers,
  };

  if (token) {
    (headers as Record<string, string>)['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_URL}${endpoint}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || 'API request failed');
  }

  return response.json();
}

// API methods
export const api = {
  // Market
  getInstruments: () => apiClient<any[]>('/market/instruments'),
  getQuote: (symbol: string) => apiClient<any>(`/market/quote/${symbol}`),
  getCandles: (symbol: string, interval = 'ONE_DAY') => 
    apiClient<any>(`/market/candles/${symbol}?interval=${interval}`),

  // Orders
  placeOrder: (order: any) => apiClient<any>('/orders', {
    method: 'POST',
    body: JSON.stringify(order),
  }),
  getOrders: () => apiClient<any[]>('/orders'),
  cancelOrder: (orderId: string) => apiClient<any>(`/orders/${orderId}`, {
    method: 'DELETE',
  }),

  // Positions
  getPositions: () => apiClient<any[]>('/positions'),
  getPositionsSummary: () => apiClient<any>('/positions/summary'),
  closePosition: (positionId: string) => apiClient<any>(
    `/positions/${positionId}/close`,
    { method: 'POST' }
  ),
  closeAllPositions: (type?: 'profit' | 'loss') => apiClient<any>(
    `/positions/close-all${type ? `?type=${type}` : ''}`,
    { method: 'POST' }
  ),

  // User
  getProfile: () => apiClient<any>('/users/profile'),
  getWalletBalance: () => apiClient<any>('/users/wallet-balance'),
  getTransactions: () => apiClient<any>('/users/transactions'),
};
```

---

## Utility: `cn` function

### `lib/utils.ts`

```typescript
import { type ClassValue, clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
```

---

## Running the Application

### Backend

```bash
cd astrader-backend
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your configuration
uvicorn app.main:app --reload
```

### Frontend

```bash
cd astrader-frontend
npm install
# Create .env.local with API URLs
npm run dev
```

---

## Notes

1. **Simulated vs Live Data**: If AngelOne is not configured, the backend uses simulated prices. The frontend works the same way with both.

2. **Points System**: All trading uses points (1 point = 1 INR deposited). No real trading occurs.

3. **Margin Requirements**:
   
   - Intraday: 20% of position value
   - Carry Forward: 50% of position value

4. **Auto-Square Off**: Intraday positions are automatically closed 5 minutes before market close.

5. **WebSocket Events**:
   
   - `tick`: Real-time price updates
   - `position_update`: P&L changes
   - `position_closed`: When position is closed (manually or by SL/TP)
   - `order_update`: Order status changesgive a brief doc for merging with existing repo
