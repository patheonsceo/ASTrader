'use client';

import { useEffect, useState } from 'react';
import { getInstruments, type Instrument } from '@/lib/api/trading';
import { PriceTicker } from '@/components/trading/PriceDisplay';
import { useWebSocket } from '@/hooks/useWebSocket';
import { TrendingUp, Search } from 'lucide-react';
import Link from 'next/link';

/**
 * Markets page - Browse all available trading instruments
 *
 * Features:
 * - List of all MCX instruments
 * - Real-time price tickers
 * - Quick access to trading pages
 * - Instrument details
 */
export default function MarketsPage() {
  const [instruments, setInstruments] = useState<Instrument[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');

  // Connect to WebSocket
  const { subscribe, unsubscribe, isConnected } = useWebSocket({
    autoConnect: true,
  });

  // Load instruments
  useEffect(() => {
    loadInstruments();
  }, []);

  // Subscribe to all instrument symbols
  useEffect(() => {
    if (isConnected && instruments.length > 0) {
      instruments.forEach((inst) => subscribe(inst.symbol));

      return () => {
        instruments.forEach((inst) => unsubscribe(inst.symbol));
      };
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isConnected, instruments]);

  const loadInstruments = async () => {
    setLoading(true);
    const result = await getInstruments();

    if (result.success && result.data) {
      setInstruments(result.data);
    }

    setLoading(false);
  };

  // Filter instruments by search query
  const filteredInstruments = instruments.filter(
    (inst) =>
      inst.symbol.toLowerCase().includes(searchQuery.toLowerCase()) ||
      inst.name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-900 p-6">
        <div className="max-w-7xl mx-auto">
          <div className="animate-pulse space-y-6">
            <div className="h-12 bg-slate-800 rounded" />
            <div className="h-10 bg-slate-800 rounded" />
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {[1, 2, 3, 4, 5, 6].map((i) => (
                <div key={i} className="h-48 bg-slate-800 rounded" />
              ))}
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-900 p-6">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold text-white">Markets</h1>
            <p className="text-slate-400 mt-1">
              {instruments.length} instrument{instruments.length !== 1 ? 's' : ''} available
            </p>
          </div>

          {/* Connection status */}
          <div className="flex items-center gap-2">
            <div
              className={`w-2 h-2 rounded-full ${isConnected ? 'bg-green-500' : 'bg-red-500'}`}
            />
            <span className="text-sm text-slate-400">
              {isConnected ? 'Live Prices' : 'Disconnected'}
            </span>
          </div>
        </div>

        {/* Search */}
        <div className="relative">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
          <input
            type="text"
            placeholder="Search instruments..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full bg-slate-800 text-white rounded-lg pl-12 pr-4 py-3 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        {/* Instruments Grid */}
        {filteredInstruments.length === 0 ? (
          <div className="bg-slate-800 rounded-lg p-12 text-center">
            <Search className="w-16 h-16 text-slate-600 mx-auto mb-4" />
            <h3 className="text-xl font-semibold text-white mb-2">No Instruments Found</h3>
            <p className="text-slate-400">
              Try adjusting your search query or browse all instruments
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {filteredInstruments.map((instrument) => (
              <Link
                key={instrument.symbol}
                href={`/trade/${instrument.symbol}`}
                className="bg-slate-800 rounded-lg p-6 hover:bg-slate-700 transition-colors group"
              >
                <div className="flex items-start justify-between mb-4">
                  <div>
                    <h3 className="text-xl font-bold text-white group-hover:text-blue-400 transition-colors">
                      {instrument.name}
                    </h3>
                    <p className="text-sm text-slate-400 mt-1">
                      {instrument.symbol} • {instrument.exchange}
                    </p>
                  </div>
                  <TrendingUp className="w-6 h-6 text-blue-400 group-hover:scale-110 transition-transform" />
                </div>

                {/* Live Price */}
                <div className="mb-4">
                  <PriceTicker symbol={instrument.symbol} showChange />
                </div>

                {/* Instrument Details */}
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <p className="text-slate-500">Lot Size</p>
                    <p className="text-white font-medium">{instrument.lot_size}</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Multiplier</p>
                    <p className="text-white font-medium">{instrument.multiplier}x</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Intraday Margin</p>
                    <p className="text-white font-medium">{instrument.intraday_margin_percentage}%</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Carry Fwd Margin</p>
                    <p className="text-white font-medium">
                      {instrument.carry_forward_margin_percentage}%
                    </p>
                  </div>
                </div>

                {/* Trade Button */}
                <div className="mt-4 pt-4 border-t border-slate-700">
                  <div className="text-center text-blue-400 font-medium group-hover:text-blue-300 transition-colors">
                    Start Trading →
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
