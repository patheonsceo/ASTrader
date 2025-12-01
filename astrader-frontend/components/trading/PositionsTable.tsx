'use client';

import { useState, useEffect } from 'react';
import { toast } from 'sonner';
import {
  getPositions,
  closePosition,
  updatePosition,
  formatCurrency,
  formatPercentage,
  type Position,
  type PositionType,
} from '@/lib/api/trading';
import { usePosition } from '@/hooks/useWebSocket';
import { X, Edit2, TrendingUp, TrendingDown } from 'lucide-react';
import { Button } from '@/components/ui/button';

interface PositionsTableProps {
  positionType?: PositionType;
  onPositionClosed?: () => void;
}

/**
 * Positions table component with real-time P&L updates
 *
 * Features:
 * - Live P&L updates via WebSocket
 * - Close position (square off)
 * - Modify SL/TP
 * - Filter by position type
 * - Color-coded profit/loss
 * - Auto-refresh
 *
 * @example
 * ```tsx
 * <PositionsTable positionType="INTRADAY" onPositionClosed={() => refetch()} />
 * ```
 */
export function PositionsTable({ positionType, onPositionClosed }: PositionsTableProps) {
  const [positions, setPositions] = useState<Position[]>([]);
  const [loading, setLoading] = useState(true);
  const [editingPosition, setEditingPosition] = useState<string | null>(null);
  const [slValue, setSlValue] = useState<number>(0);
  const [tpValue, setTpValue] = useState<number>(0);

  // Load positions
  const loadPositions = async () => {
    setLoading(true);
    const result = await getPositions(positionType);

    if (result.success && result.data) {
      setPositions(result.data);
    } else {
      toast.error('Failed to load positions', {
        description: result.error,
      });
    }

    setLoading(false);
  };

  useEffect(() => {
    loadPositions();

    // Auto-refresh every 30 seconds
    const interval = setInterval(loadPositions, 30000);
    return () => clearInterval(interval);
  }, [positionType]);

  // Handle close position
  const handleClose = async (positionId: string, symbol: string) => {
    const confirmed = window.confirm(
      `Are you sure you want to close your position in ${symbol}?`
    );

    if (!confirmed) return;

    const result = await closePosition(positionId);

    if (result.success) {
      toast.success('Position closed successfully', {
        description: `Squared off ${symbol}`,
      });
      loadPositions();
      onPositionClosed?.();
    } else {
      toast.error('Failed to close position', {
        description: result.error,
      });
    }
  };

  // Handle update SL/TP
  const handleUpdate = async (positionId: string) => {
    const result = await updatePosition(positionId, {
      stop_loss: slValue > 0 ? slValue : undefined,
      take_profit: tpValue > 0 ? tpValue : undefined,
    });

    if (result.success) {
      toast.success('Position updated successfully');
      loadPositions();
      setEditingPosition(null);
    } else {
      toast.error('Failed to update position', {
        description: result.error,
      });
    }
  };

  // Start editing
  const startEdit = (position: Position) => {
    setEditingPosition(position.position_id);
    setSlValue(position.stop_loss || 0);
    setTpValue(position.take_profit || 0);
  };

  if (loading) {
    return (
      <div className="bg-slate-800 rounded-lg p-6">
        <div className="animate-pulse space-y-4">
          <div className="h-10 bg-slate-700 rounded" />
          <div className="h-10 bg-slate-700 rounded" />
          <div className="h-10 bg-slate-700 rounded" />
        </div>
      </div>
    );
  }

  if (positions.length === 0) {
    return (
      <div className="bg-slate-800 rounded-lg p-8 text-center">
        <p className="text-slate-400">No open positions</p>
      </div>
    );
  }

  // Calculate totals
  const totalPnL = positions.reduce((sum, pos) => sum + pos.pnl, 0);
  const totalMargin = positions.reduce((sum, pos) => sum + pos.margin_used, 0);

  return (
    <div className="bg-slate-800 rounded-lg overflow-hidden">
      {/* Summary */}
      <div className="bg-slate-900 px-6 py-4 flex justify-between items-center border-b border-slate-700">
        <div>
          <h3 className="text-lg font-semibold text-white">
            Open Positions ({positions.length})
          </h3>
        </div>
        <div className="flex gap-6">
          <div>
            <p className="text-xs text-slate-400">Total P&L</p>
            <p
              className={`text-lg font-semibold ${
                totalPnL >= 0 ? 'text-green-400' : 'text-red-400'
              }`}
            >
              {formatCurrency(totalPnL)}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-400">Margin Used</p>
            <p className="text-lg font-semibold text-white">{formatCurrency(totalMargin)}</p>
          </div>
        </div>
      </div>

      {/* Table */}
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr className="bg-slate-900/50 border-b border-slate-700">
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Symbol
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Qty
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Avg Price
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Current
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                P&L
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                SL / TP
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Type
              </th>
              <th className="px-6 py-3 text-right text-xs font-medium text-slate-400 uppercase">
                Actions
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-700">
            {positions.map((position) => (
              <PositionRow
                key={position.position_id}
                position={position}
                isEditing={editingPosition === position.position_id}
                slValue={slValue}
                tpValue={tpValue}
                onSlChange={setSlValue}
                onTpChange={setTpValue}
                onEdit={startEdit}
                onSave={handleUpdate}
                onCancel={() => setEditingPosition(null)}
                onClose={handleClose}
              />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/**
 * Individual position row with live P&L updates
 */
function PositionRow({
  position,
  isEditing,
  slValue,
  tpValue,
  onSlChange,
  onTpChange,
  onEdit,
  onSave,
  onCancel,
  onClose,
}: {
  position: Position;
  isEditing: boolean;
  slValue: number;
  tpValue: number;
  onSlChange: (value: number) => void;
  onTpChange: (value: number) => void;
  onEdit: (position: Position) => void;
  onSave: (positionId: string) => void;
  onCancel: () => void;
  onClose: (positionId: string, symbol: string) => void;
}) {
  // Get live position updates from WebSocket
  const livePosition = usePosition(position.symbol);

  // Use live data if available, otherwise use API data
  const displayData = livePosition || position;
  const isProfitable = displayData.pnl >= 0;

  return (
    <tr className="hover:bg-slate-700/50 transition-colors">
      {/* Symbol */}
      <td className="px-6 py-4 whitespace-nowrap">
        <div className="flex items-center gap-2">
          <span className="font-semibold text-white">{position.symbol}</span>
          {displayData.quantity > 0 ? (
            <TrendingUp className="w-4 h-4 text-green-400" />
          ) : (
            <TrendingDown className="w-4 h-4 text-red-400" />
          )}
        </div>
      </td>

      {/* Quantity */}
      <td className="px-6 py-4 whitespace-nowrap">
        <span className={displayData.quantity > 0 ? 'text-green-400' : 'text-red-400'}>
          {Math.abs(displayData.quantity)}
        </span>
      </td>

      {/* Avg Price */}
      <td className="px-6 py-4 whitespace-nowrap text-slate-300">
        {formatCurrency(displayData.avg_price, 2)}
      </td>

      {/* Current Price */}
      <td className="px-6 py-4 whitespace-nowrap text-white font-semibold">
        {formatCurrency(displayData.current_price, 2)}
      </td>

      {/* P&L */}
      <td className="px-6 py-4 whitespace-nowrap">
        <div className={isProfitable ? 'text-green-400' : 'text-red-400'}>
          <div className="font-semibold">{formatCurrency(displayData.pnl)}</div>
          <div className="text-xs">{formatPercentage(displayData.pnl_percentage)}</div>
        </div>
      </td>

      {/* SL/TP */}
      <td className="px-6 py-4 whitespace-nowrap">
        {isEditing ? (
          <div className="space-y-1">
            <input
              type="number"
              step="0.01"
              value={slValue}
              onChange={(e) => onSlChange(parseFloat(e.target.value) || 0)}
              placeholder="SL"
              className="w-20 bg-slate-900 text-white text-xs rounded px-2 py-1 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
            <input
              type="number"
              step="0.01"
              value={tpValue}
              onChange={(e) => onTpChange(parseFloat(e.target.value) || 0)}
              placeholder="TP"
              className="w-20 bg-slate-900 text-white text-xs rounded px-2 py-1 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>
        ) : (
          <div className="text-xs text-slate-400">
            {position.stop_loss && <div>SL: {formatCurrency(position.stop_loss, 2)}</div>}
            {position.take_profit && <div>TP: {formatCurrency(position.take_profit, 2)}</div>}
            {!position.stop_loss && !position.take_profit && <div>—</div>}
          </div>
        )}
      </td>

      {/* Type */}
      <td className="px-6 py-4 whitespace-nowrap">
        <span
          className={`px-2 py-1 text-xs rounded ${
            position.position_type === 'INTRADAY'
              ? 'bg-blue-500/20 text-blue-400'
              : 'bg-purple-500/20 text-purple-400'
          }`}
        >
          {position.position_type === 'INTRADAY' ? 'Intraday' : 'Carry Fwd'}
        </span>
      </td>

      {/* Actions */}
      <td className="px-6 py-4 whitespace-nowrap text-right">
        {isEditing ? (
          <div className="flex justify-end gap-2">
            <Button
              size="sm"
              onClick={() => onSave(position.position_id)}
              className="bg-green-600 hover:bg-green-700"
            >
              Save
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={onCancel}
              className="border-slate-600 hover:bg-slate-700"
            >
              Cancel
            </Button>
          </div>
        ) : (
          <div className="flex justify-end gap-2">
            <button
              onClick={() => onEdit(position)}
              className="p-1.5 text-slate-400 hover:text-blue-400 hover:bg-slate-700 rounded transition-colors"
              title="Edit SL/TP"
            >
              <Edit2 className="w-4 h-4" />
            </button>
            <button
              onClick={() => onClose(position.position_id, position.symbol)}
              className="p-1.5 text-slate-400 hover:text-red-400 hover:bg-slate-700 rounded transition-colors"
              title="Close position"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        )}
      </td>
    </tr>
  );
}

export default PositionsTable;
