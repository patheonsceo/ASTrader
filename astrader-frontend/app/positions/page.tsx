'use client';

import { useEffect, useState } from 'react';
import { useWebSocket } from '@/hooks/useWebSocket';
import { getPositions, getWalletBalance, formatCurrency, type Position } from '@/lib/api/trading';
import PositionsTable from '@/components/trading/PositionsTable';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { TrendingUp, TrendingDown, Wallet, DollarSign } from 'lucide-react';

/**
 * Positions page - View all open positions
 *
 * Features:
 * - All positions across symbols
 * - Filter by Intraday/Carry Forward
 * - Real-time P&L via WebSocket
 * - Portfolio summary
 * - Auto-subscribe to position symbols
 */
export default function PositionsPage() {
  const [positions, setPositions] = useState<Position[]>([]);
  const [balance, setBalance] = useState<{
    available_balance: number;
    margin_used: number;
    available_margin: number;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);

  // Connect to WebSocket
  const { subscribe, unsubscribe, isConnected } = useWebSocket({
    autoConnect: true,
  });

  // Load positions and balance
  useEffect(() => {
    loadData();
  }, [refreshKey]);

  // Subscribe to all position symbols
  useEffect(() => {
    if (isConnected && positions.length > 0) {
      // Subscribe to all symbols
      positions.forEach((pos) => subscribe(pos.symbol));

      // Cleanup: unsubscribe on unmount
      return () => {
        positions.forEach((pos) => unsubscribe(pos.symbol));
      };
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isConnected, positions]);

  const loadData = async () => {
    setLoading(true);

    // Load positions
    const positionsResult = await getPositions();
    if (positionsResult.success && positionsResult.data) {
      setPositions(positionsResult.data);
    }

    // Load balance
    const balanceResult = await getWalletBalance();
    if (balanceResult.success && balanceResult.data) {
      setBalance(balanceResult.data);
    }

    setLoading(false);
  };

  const handlePositionClosed = () => {
    setRefreshKey((prev) => prev + 1);
  };

  // Calculate portfolio stats
  const intradayPositions = positions.filter((p) => p.position_type === 'INTRADAY');
  const carryForwardPositions = positions.filter((p) => p.position_type === 'CARRY_FORWARD');

  const totalPnL = positions.reduce((sum, pos) => sum + pos.pnl, 0);
  const totalMargin = positions.reduce((sum, pos) => sum + pos.margin_used, 0);
  const profitableCount = positions.filter((p) => p.pnl > 0).length;
  const losingCount = positions.filter((p) => p.pnl < 0).length;

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-900 p-6">
        <div className="max-w-7xl mx-auto">
          <div className="animate-pulse space-y-6">
            <div className="h-12 bg-slate-800 rounded" />
            <div className="grid grid-cols-4 gap-6">
              <div className="h-32 bg-slate-800 rounded" />
              <div className="h-32 bg-slate-800 rounded" />
              <div className="h-32 bg-slate-800 rounded" />
              <div className="h-32 bg-slate-800 rounded" />
            </div>
            <div className="h-96 bg-slate-800 rounded" />
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-900 p-6">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-white">Positions</h1>
            <p className="text-slate-400 mt-1">
              {positions.length} open position{positions.length !== 1 ? 's' : ''}
            </p>
          </div>

          {/* Connection status */}
          <div className="flex items-center gap-2">
            <div
              className={`w-2 h-2 rounded-full ${isConnected ? 'bg-green-500' : 'bg-red-500'}`}
            />
            <span className="text-sm text-slate-400">
              {isConnected ? 'Live Updates' : 'Disconnected'}
            </span>
          </div>
        </div>

        {/* Portfolio Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {/* Total P&L */}
          <div className="bg-slate-800 rounded-lg p-6">
            <div className="flex items-center justify-between mb-2">
              <p className="text-sm text-slate-400">Total P&L</p>
              {totalPnL >= 0 ? (
                <TrendingUp className="w-5 h-5 text-green-400" />
              ) : (
                <TrendingDown className="w-5 h-5 text-red-400" />
              )}
            </div>
            <p
              className={`text-2xl font-bold ${
                totalPnL >= 0 ? 'text-green-400' : 'text-red-400'
              }`}
            >
              {formatCurrency(totalPnL)}
            </p>
            <p className="text-xs text-slate-500 mt-1">
              {profitableCount} profitable • {losingCount} losing
            </p>
          </div>

          {/* Margin Used */}
          <div className="bg-slate-800 rounded-lg p-6">
            <div className="flex items-center justify-between mb-2">
              <p className="text-sm text-slate-400">Margin Used</p>
              <Wallet className="w-5 h-5 text-blue-400" />
            </div>
            <p className="text-2xl font-bold text-white">{formatCurrency(totalMargin)}</p>
            {balance && (
              <p className="text-xs text-slate-500 mt-1">
                {((totalMargin / (balance.available_margin + totalMargin)) * 100).toFixed(1)}% of
                total
              </p>
            )}
          </div>

          {/* Available Margin */}
          <div className="bg-slate-800 rounded-lg p-6">
            <div className="flex items-center justify-between mb-2">
              <p className="text-sm text-slate-400">Available Margin</p>
              <DollarSign className="w-5 h-5 text-green-400" />
            </div>
            <p className="text-2xl font-bold text-white">
              {balance ? formatCurrency(balance.available_margin) : '—'}
            </p>
            <p className="text-xs text-slate-500 mt-1">Available for trading</p>
          </div>

          {/* Total Balance */}
          <div className="bg-slate-800 rounded-lg p-6">
            <div className="flex items-center justify-between mb-2">
              <p className="text-sm text-slate-400">Total Balance</p>
              <Wallet className="w-5 h-5 text-purple-400" />
            </div>
            <p className="text-2xl font-bold text-white">
              {balance ? formatCurrency(balance.available_balance) : '—'}
            </p>
            <p className="text-xs text-slate-500 mt-1">Wallet balance</p>
          </div>
        </div>

        {/* Positions Tables */}
        {positions.length === 0 ? (
          <div className="bg-slate-800 rounded-lg p-12 text-center">
            <TrendingUp className="w-16 h-16 text-slate-600 mx-auto mb-4" />
            <h3 className="text-xl font-semibold text-white mb-2">No Open Positions</h3>
            <p className="text-slate-400 mb-6">
              Start trading to see your positions here with real-time P&L updates.
            </p>
            <a
              href="/trade"
              className="inline-flex items-center gap-2 px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors"
            >
              Browse Markets
            </a>
          </div>
        ) : (
          <Tabs defaultValue="all" className="w-full">
            <TabsList className="bg-slate-800 border-b border-slate-700">
              <TabsTrigger
                value="all"
                className="data-[state=active]:bg-slate-700 data-[state=active]:text-white"
              >
                All Positions ({positions.length})
              </TabsTrigger>
              <TabsTrigger
                value="intraday"
                className="data-[state=active]:bg-slate-700 data-[state=active]:text-white"
              >
                Intraday ({intradayPositions.length})
              </TabsTrigger>
              <TabsTrigger
                value="carry_forward"
                className="data-[state=active]:bg-slate-700 data-[state=active]:text-white"
              >
                Carry Forward ({carryForwardPositions.length})
              </TabsTrigger>
            </TabsList>

            <TabsContent value="all" className="mt-6">
              <PositionsTable key={`all-${refreshKey}`} onPositionClosed={handlePositionClosed} />
            </TabsContent>

            <TabsContent value="intraday" className="mt-6">
              <PositionsTable
                key={`intraday-${refreshKey}`}
                positionType="INTRADAY"
                onPositionClosed={handlePositionClosed}
              />
            </TabsContent>

            <TabsContent value="carry_forward" className="mt-6">
              <PositionsTable
                key={`carry-${refreshKey}`}
                positionType="CARRY_FORWARD"
                onPositionClosed={handlePositionClosed}
              />
            </TabsContent>
          </Tabs>
        )}
      </div>
    </div>
  );
}
