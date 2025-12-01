'use client';

import { use, useEffect, useState } from 'react';
import { useWebSocket } from '@/hooks/useWebSocket';
import { getInstruments, type Instrument } from '@/lib/api/trading';
import Chart from '@/components/trading/Chart';
import PriceDisplay from '@/components/trading/PriceDisplay';
import OrderForm from '@/components/trading/OrderForm';
import PositionsTable from '@/components/trading/PositionsTable';
import OrderHistory from '@/components/trading/OrderHistory';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ArrowLeft } from 'lucide-react';
import Link from 'next/link';

/**
 * Trading page for a specific symbol
 *
 * Features:
 * - Real-time price chart
 * - Live price ticker
 * - Order placement form
 * - Positions table with live P&L
 * - Order history
 * - WebSocket connection for real-time updates
 *
 * @example
 * Navigate to: /trade/GOLD
 */
export default function TradePage({ params }: { params: Promise<{ symbol: string }> }) {
  const { symbol } = use(params);
  const [instrument, setInstrument] = useState<Instrument | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);

  // Connect to WebSocket and subscribe to symbol
  const { subscribe, unsubscribe, isConnected } = useWebSocket({
    autoConnect: true,
    onConnect: () => console.log('WebSocket connected'),
    onError: (error) => console.error('WebSocket error:', error),
  });

  // Load instrument data
  useEffect(() => {
    loadInstrument();
  }, [symbol]);

  // Subscribe to symbol on mount
  useEffect(() => {
    if (isConnected && symbol) {
      subscribe(symbol);
    }

    return () => {
      if (symbol) {
        unsubscribe(symbol);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol, isConnected]);

  const loadInstrument = async () => {
    setLoading(true);
    const result = await getInstruments();

    if (result.success && result.data) {
      const inst = result.data.find((i) => i.symbol === symbol);
      setInstrument(inst || null);
    }

    setLoading(false);
  };

  const handleOrderPlaced = () => {
    // Trigger refresh of positions and orders
    setRefreshKey((prev) => prev + 1);
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-900 p-6">
        <div className="max-w-7xl mx-auto">
          <div className="animate-pulse space-y-6">
            <div className="h-12 bg-slate-800 rounded" />
            <div className="h-96 bg-slate-800 rounded" />
            <div className="grid grid-cols-3 gap-6">
              <div className="h-64 bg-slate-800 rounded" />
              <div className="h-64 bg-slate-800 rounded" />
              <div className="h-64 bg-slate-800 rounded" />
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (!instrument) {
    return (
      <div className="min-h-screen bg-slate-900 p-6">
        <div className="max-w-7xl mx-auto">
          <div className="bg-slate-800 rounded-lg p-8 text-center">
            <h2 className="text-2xl font-bold text-white mb-4">Instrument Not Found</h2>
            <p className="text-slate-400 mb-6">
              The symbol "{symbol}" is not available for trading.
            </p>
            <Link
              href="/trade"
              className="inline-flex items-center gap-2 px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors"
            >
              <ArrowLeft className="w-5 h-5" />
              Back to Markets
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-900">
      {/* Header */}
      <div className="bg-slate-800 border-b border-slate-700">
        <div className="max-w-7xl mx-auto px-6 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <Link
                href="/trade"
                className="p-2 text-slate-400 hover:text-white hover:bg-slate-700 rounded-lg transition-colors"
              >
                <ArrowLeft className="w-5 h-5" />
              </Link>

              <div>
                <h1 className="text-2xl font-bold text-white">{instrument.name}</h1>
                <p className="text-sm text-slate-400">
                  {instrument.exchange} • Lot Size: {instrument.lot_size}
                </p>
              </div>
            </div>

            {/* Connection status */}
            <div className="flex items-center gap-2">
              <div
                className={`w-2 h-2 rounded-full ${
                  isConnected ? 'bg-green-500' : 'bg-red-500'
                }`}
              />
              <span className="text-sm text-slate-400">
                {isConnected ? 'Connected' : 'Disconnected'}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="max-w-7xl mx-auto p-6 space-y-6">
        {/* Price Display */}
        <div className="bg-slate-800 rounded-lg p-6">
          <PriceDisplay symbol={symbol} showDetails size="lg" />
        </div>

        {/* Chart and Order Form */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Chart - 2/3 width */}
          <div className="lg:col-span-2">
            <Chart symbol={symbol} height={500} interval="5m" />
          </div>

          {/* Order Form - 1/3 width */}
          <div>
            <OrderForm symbol={symbol} onOrderPlaced={handleOrderPlaced} />
          </div>
        </div>

        {/* Positions and Orders Tabs */}
        <Tabs defaultValue="positions" className="w-full">
          <TabsList className="bg-slate-800 border-b border-slate-700">
            <TabsTrigger
              value="positions"
              className="data-[state=active]:bg-slate-700 data-[state=active]:text-white"
            >
              Positions
            </TabsTrigger>
            <TabsTrigger
              value="orders"
              className="data-[state=active]:bg-slate-700 data-[state=active]:text-white"
            >
              Orders
            </TabsTrigger>
            <TabsTrigger
              value="info"
              className="data-[state=active]:bg-slate-700 data-[state=active]:text-white"
            >
              Info
            </TabsTrigger>
          </TabsList>

          <TabsContent value="positions" className="mt-6">
            <PositionsTable key={refreshKey} onPositionClosed={handleOrderPlaced} />
          </TabsContent>

          <TabsContent value="orders" className="mt-6">
            <OrderHistory key={refreshKey} onOrderCancelled={handleOrderPlaced} />
          </TabsContent>

          <TabsContent value="info" className="mt-6">
            <div className="bg-slate-800 rounded-lg p-6">
              <h3 className="text-lg font-semibold text-white mb-4">Instrument Details</h3>
              <dl className="grid grid-cols-2 gap-4">
                <div>
                  <dt className="text-sm text-slate-400">Symbol</dt>
                  <dd className="text-white font-medium">{instrument.symbol}</dd>
                </div>
                <div>
                  <dt className="text-sm text-slate-400">Name</dt>
                  <dd className="text-white font-medium">{instrument.name}</dd>
                </div>
                <div>
                  <dt className="text-sm text-slate-400">Exchange</dt>
                  <dd className="text-white font-medium">{instrument.exchange}</dd>
                </div>
                <div>
                  <dt className="text-sm text-slate-400">Token</dt>
                  <dd className="text-white font-medium">{instrument.token}</dd>
                </div>
                <div>
                  <dt className="text-sm text-slate-400">Lot Size</dt>
                  <dd className="text-white font-medium">{instrument.lot_size}</dd>
                </div>
                <div>
                  <dt className="text-sm text-slate-400">Tick Size</dt>
                  <dd className="text-white font-medium">{instrument.tick_size}</dd>
                </div>
                <div>
                  <dt className="text-sm text-slate-400">Multiplier</dt>
                  <dd className="text-white font-medium">{instrument.multiplier}</dd>
                </div>
                <div>
                  <dt className="text-sm text-slate-400">Intraday Margin</dt>
                  <dd className="text-white font-medium">
                    {instrument.intraday_margin_percentage}%
                  </dd>
                </div>
                <div>
                  <dt className="text-sm text-slate-400">Carry Forward Margin</dt>
                  <dd className="text-white font-medium">
                    {instrument.carry_forward_margin_percentage}%
                  </dd>
                </div>
              </dl>
            </div>
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
