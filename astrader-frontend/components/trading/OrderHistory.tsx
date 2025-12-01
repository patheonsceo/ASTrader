'use client';

import { useState, useEffect } from 'react';
import { toast } from 'sonner';
import {
  getOrders,
  cancelOrder,
  formatCurrency,
  type Order,
  type OrderStatus,
} from '@/lib/api/trading';
import { X, Clock, CheckCircle, XCircle, AlertCircle } from 'lucide-react';
import { Button } from '@/components/ui/button';

interface OrderHistoryProps {
  statusFilter?: OrderStatus;
  limit?: number;
  onOrderCancelled?: () => void;
}

/**
 * Order history component with filtering and status indicators
 *
 * Features:
 * - View all orders or filter by status
 * - Cancel pending/open orders
 * - Status badges with icons
 * - Filled vs remaining quantity
 * - Auto-refresh
 *
 * @example
 * ```tsx
 * <OrderHistory statusFilter="open" limit={10} onOrderCancelled={() => refetch()} />
 * ```
 */
export function OrderHistory({ statusFilter, limit, onOrderCancelled }: OrderHistoryProps) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedStatus, setSelectedStatus] = useState<OrderStatus | undefined>(statusFilter);

  // Load orders
  const loadOrders = async () => {
    setLoading(true);
    const result = await getOrders(selectedStatus);

    if (result.success && result.data) {
      let ordersData = result.data;

      // Apply limit if specified
      if (limit) {
        ordersData = ordersData.slice(0, limit);
      }

      setOrders(ordersData);
    } else {
      toast.error('Failed to load orders', {
        description: result.error,
      });
    }

    setLoading(false);
  };

  useEffect(() => {
    loadOrders();

    // Auto-refresh every 10 seconds for pending/open orders
    const interval = setInterval(loadOrders, 10000);
    return () => clearInterval(interval);
  }, [selectedStatus, limit]);

  // Handle cancel order
  const handleCancel = async (orderId: string, symbol: string) => {
    const confirmed = window.confirm(`Are you sure you want to cancel this ${symbol} order?`);

    if (!confirmed) return;

    const result = await cancelOrder(orderId);

    if (result.success) {
      toast.success('Order cancelled successfully', {
        description: `Cancelled ${symbol} order`,
      });
      loadOrders();
      onOrderCancelled?.();
    } else {
      toast.error('Failed to cancel order', {
        description: result.error,
      });
    }
  };

  // Status filter options
  const statusOptions: Array<{ value: OrderStatus | 'all'; label: string }> = [
    { value: 'all', label: 'All' },
    { value: 'pending', label: 'Pending' },
    { value: 'open', label: 'Open' },
    { value: 'filled', label: 'Filled' },
    { value: 'cancelled', label: 'Cancelled' },
    { value: 'rejected', label: 'Rejected' },
  ];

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

  if (orders.length === 0) {
    return (
      <div className="bg-slate-800 rounded-lg p-8 text-center">
        <p className="text-slate-400">
          {selectedStatus ? `No ${selectedStatus} orders` : 'No orders found'}
        </p>
      </div>
    );
  }

  return (
    <div className="bg-slate-800 rounded-lg overflow-hidden">
      {/* Header with filter */}
      <div className="bg-slate-900 px-6 py-4 flex justify-between items-center border-b border-slate-700">
        <h3 className="text-lg font-semibold text-white">Orders ({orders.length})</h3>

        {/* Status filter */}
        <select
          value={selectedStatus || 'all'}
          onChange={(e) =>
            setSelectedStatus(e.target.value === 'all' ? undefined : (e.target.value as OrderStatus))
          }
          className="bg-slate-700 text-white rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          {statusOptions.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      {/* Table */}
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr className="bg-slate-900/50 border-b border-slate-700">
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Time
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Symbol
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Type
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Side
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Qty
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Price
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">
                Status
              </th>
              <th className="px-6 py-3 text-right text-xs font-medium text-slate-400 uppercase">
                Actions
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-700">
            {orders.map((order) => (
              <OrderRow
                key={order.order_id}
                order={order}
                onCancel={handleCancel}
              />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/**
 * Individual order row
 */
function OrderRow({
  order,
  onCancel,
}: {
  order: Order;
  onCancel: (orderId: string, symbol: string) => void;
}) {
  const canCancel = order.status === 'pending' || order.status === 'open';

  // Status icon and color
  const getStatusInfo = (status: OrderStatus) => {
    switch (status) {
      case 'pending':
        return {
          icon: Clock,
          color: 'text-yellow-400 bg-yellow-500/20',
          label: 'Pending',
        };
      case 'open':
        return {
          icon: AlertCircle,
          color: 'text-blue-400 bg-blue-500/20',
          label: 'Open',
        };
      case 'filled':
        return {
          icon: CheckCircle,
          color: 'text-green-400 bg-green-500/20',
          label: 'Filled',
        };
      case 'cancelled':
        return {
          icon: XCircle,
          color: 'text-slate-400 bg-slate-500/20',
          label: 'Cancelled',
        };
      case 'rejected':
        return {
          icon: XCircle,
          color: 'text-red-400 bg-red-500/20',
          label: 'Rejected',
        };
      default:
        return {
          icon: AlertCircle,
          color: 'text-slate-400 bg-slate-500/20',
          label: status,
        };
    }
  };

  const statusInfo = getStatusInfo(order.status);
  const StatusIcon = statusInfo.icon;

  // Format timestamps
  const formatTime = (timestamp: string) => {
    const date = new Date(timestamp);
    return date.toLocaleString('en-IN', {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  return (
    <tr className="hover:bg-slate-700/50 transition-colors">
      {/* Time */}
      <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-300">
        {formatTime(order.created_at)}
      </td>

      {/* Symbol */}
      <td className="px-6 py-4 whitespace-nowrap">
        <span className="font-semibold text-white">{order.symbol}</span>
      </td>

      {/* Type */}
      <td className="px-6 py-4 whitespace-nowrap">
        <span className="text-sm text-slate-300">{order.order_type}</span>
      </td>

      {/* Side */}
      <td className="px-6 py-4 whitespace-nowrap">
        <span
          className={`px-2 py-1 text-xs rounded font-medium ${
            order.side === 'BUY'
              ? 'bg-green-500/20 text-green-400'
              : 'bg-red-500/20 text-red-400'
          }`}
        >
          {order.side}
        </span>
      </td>

      {/* Quantity */}
      <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-300">
        {order.filled_quantity > 0 ? (
          <div>
            <span className="text-green-400 font-medium">{order.filled_quantity}</span>
            <span className="text-slate-500"> / </span>
            <span>{order.quantity}</span>
          </div>
        ) : (
          <span>{order.quantity}</span>
        )}
      </td>

      {/* Price */}
      <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-300">
        {order.order_type === 'MARKET' ? (
          <span className="text-slate-400">Market</span>
        ) : (
          <div>
            <div>{formatCurrency(order.price, 2)}</div>
            {order.filled_price > 0 && order.filled_price !== order.price && (
              <div className="text-xs text-slate-500">
                Filled: {formatCurrency(order.filled_price, 2)}
              </div>
            )}
          </div>
        )}
      </td>

      {/* Status */}
      <td className="px-6 py-4 whitespace-nowrap">
        <div className={`inline-flex items-center gap-1.5 px-2 py-1 rounded ${statusInfo.color}`}>
          <StatusIcon className="w-3.5 h-3.5" />
          <span className="text-xs font-medium">{statusInfo.label}</span>
        </div>
      </td>

      {/* Actions */}
      <td className="px-6 py-4 whitespace-nowrap text-right">
        {canCancel ? (
          <button
            onClick={() => onCancel(order.order_id, order.symbol)}
            className="inline-flex items-center gap-1 px-3 py-1.5 text-sm text-red-400 hover:text-red-300 hover:bg-slate-700 rounded transition-colors"
          >
            <X className="w-4 h-4" />
            Cancel
          </button>
        ) : (
          <span className="text-sm text-slate-500">—</span>
        )}
      </td>
    </tr>
  );
}

export default OrderHistory;
