'use client';

import { useState, useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import {
  placeOrder,
  getInstruments,
  getWalletBalance,
  calculateMargin,
  formatCurrency,
  type Instrument,
  type OrderType,
  type OrderSide,
  type PositionType,
  type PlaceOrderRequest,
} from '@/lib/api/trading';
import { useMarketData } from '@/hooks/useWebSocket';
import { TrendingUp, TrendingDown, AlertCircle } from 'lucide-react';

interface OrderFormProps {
  symbol: string;
  defaultSide?: OrderSide;
  onOrderPlaced?: () => void;
}

interface OrderFormData {
  order_type: OrderType;
  side: OrderSide;
  quantity: number;
  price: number;
  position_type: PositionType;
  stop_loss: number;
  take_profit: number;
}

/**
 * Order placement form component
 *
 * Features:
 * - Market, Limit, and Stop orders
 * - Buy/Sell toggle
 * - Intraday vs Carry Forward
 * - Stop Loss and Take Profit
 * - Real-time margin calculation
 * - Available balance check
 * - Order validation
 *
 * @example
 * ```tsx
 * <OrderForm symbol="GOLD" defaultSide="BUY" onOrderPlaced={() => refetch()} />
 * ```
 */
export function OrderForm({ symbol, defaultSide = 'BUY', onOrderPlaced }: OrderFormProps) {
  const [instrument, setInstrument] = useState<Instrument | null>(null);
  const [balance, setBalance] = useState<number>(0);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [calculatedMargin, setCalculatedMargin] = useState<number>(0);

  const tick = useMarketData(symbol);

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors },
  } = useForm<OrderFormData>({
    defaultValues: {
      order_type: 'MARKET',
      side: defaultSide,
      quantity: 1,
      price: 0,
      position_type: 'INTRADAY',
      stop_loss: 0,
      take_profit: 0,
    },
  });

  const orderType = watch('order_type');
  const side = watch('side');
  const quantity = watch('quantity');
  const price = watch('price');
  const positionType = watch('position_type');

  // Load instrument data and balance
  useEffect(() => {
    loadInstrument();
    loadBalance();
  }, [symbol]);

  const loadInstrument = async () => {
    const result = await getInstruments();
    if (result.success && result.data) {
      const inst = result.data.find((i) => i.symbol === symbol);
      setInstrument(inst || null);
    }
  };

  const loadBalance = async () => {
    const result = await getWalletBalance();
    if (result.success && result.data) {
      setBalance(result.data.available_margin);
    }
  };

  // Auto-fill price for market orders
  useEffect(() => {
    if (orderType === 'MARKET' && tick) {
      setValue('price', tick.ltp);
    }
  }, [orderType, tick, setValue]);

  // Calculate margin requirement
  useEffect(() => {
    if (instrument && quantity > 0) {
      const orderPrice = orderType === 'MARKET' && tick ? tick.ltp : price;
      if (orderPrice > 0) {
        const margin = calculateMargin(instrument, quantity, orderPrice, positionType);
        setCalculatedMargin(margin);
      }
    }
  }, [instrument, quantity, price, orderType, tick, positionType]);

  // Submit order
  const onSubmit = async (data: OrderFormData) => {
    if (!instrument) {
      toast.error('Instrument data not loaded');
      return;
    }

    // Validate margin
    if (calculatedMargin > balance) {
      toast.error('Insufficient margin', {
        description: `Required: ${formatCurrency(calculatedMargin)}, Available: ${formatCurrency(balance)}`,
      });
      return;
    }

    setIsSubmitting(true);

    try {
      const orderData: PlaceOrderRequest = {
        symbol,
        order_type: data.order_type,
        side: data.side,
        quantity: data.quantity,
        position_type: data.position_type,
        ...(data.order_type !== 'MARKET' && { price: data.price }),
        ...(data.stop_loss > 0 && { stop_loss: data.stop_loss }),
        ...(data.take_profit > 0 && { take_profit: data.take_profit }),
      };

      const result = await placeOrder(orderData);

      if (result.success) {
        toast.success('Order placed successfully!', {
          description: `${data.side} ${data.quantity} lot(s) of ${symbol}`,
        });

        // Reset form
        setValue('quantity', 1);
        setValue('stop_loss', 0);
        setValue('take_profit', 0);

        // Reload balance
        loadBalance();

        // Notify parent
        onOrderPlaced?.();
      } else {
        toast.error('Order failed', {
          description: result.error || 'Failed to place order',
        });
      }
    } catch (error) {
      console.error('Order submission failed:', error);
      toast.error('Order failed', {
        description: error instanceof Error ? error.message : 'Unknown error',
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!instrument) {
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

  const sufficientMargin = calculatedMargin <= balance;

  return (
    <div className="bg-slate-800 rounded-lg p-6">
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        {/* Buy/Sell Toggle */}
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => setValue('side', 'BUY')}
            className={`py-3 rounded-lg font-semibold transition-all ${
              side === 'BUY'
                ? 'bg-green-600 text-white'
                : 'bg-slate-700 text-slate-400 hover:bg-slate-600'
            }`}
          >
            <div className="flex items-center justify-center gap-2">
              <TrendingUp className="w-5 h-5" />
              BUY
            </div>
          </button>

          <button
            type="button"
            onClick={() => setValue('side', 'SELL')}
            className={`py-3 rounded-lg font-semibold transition-all ${
              side === 'SELL'
                ? 'bg-red-600 text-white'
                : 'bg-slate-700 text-slate-400 hover:bg-slate-600'
            }`}
          >
            <div className="flex items-center justify-center gap-2">
              <TrendingDown className="w-5 h-5" />
              SELL
            </div>
          </button>
        </div>

        {/* Order Type */}
        <div>
          <label className="block text-sm font-medium text-slate-300 mb-2">Order Type</label>
          <select
            {...register('order_type')}
            className="w-full bg-slate-700 text-white rounded-lg px-4 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="MARKET">Market</option>
            <option value="LIMIT">Limit</option>
            <option value="STOP">Stop</option>
          </select>
        </div>

        {/* Quantity */}
        <div>
          <label className="block text-sm font-medium text-slate-300 mb-2">
            Quantity (Lots)
            <span className="text-xs text-slate-400 ml-2">
              1 lot = {instrument.lot_size} units
            </span>
          </label>
          <input
            type="number"
            step="1"
            min="1"
            {...register('quantity', {
              required: 'Quantity is required',
              min: { value: 1, message: 'Minimum 1 lot' },
            })}
            className="w-full bg-slate-700 text-white rounded-lg px-4 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          {errors.quantity && (
            <p className="text-red-400 text-sm mt-1">{errors.quantity.message}</p>
          )}
        </div>

        {/* Price (for Limit/Stop orders) */}
        {orderType !== 'MARKET' && (
          <div>
            <label className="block text-sm font-medium text-slate-300 mb-2">Price</label>
            <input
              type="number"
              step="0.01"
              {...register('price', {
                required: orderType !== 'MARKET' ? 'Price is required' : false,
                min: { value: 0.01, message: 'Price must be greater than 0' },
              })}
              className="w-full bg-slate-700 text-white rounded-lg px-4 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            {errors.price && <p className="text-red-400 text-sm mt-1">{errors.price.message}</p>}
          </div>
        )}

        {/* Position Type */}
        <div>
          <label className="block text-sm font-medium text-slate-300 mb-2">Position Type</label>
          <select
            {...register('position_type')}
            className="w-full bg-slate-700 text-white rounded-lg px-4 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="INTRADAY">
              Intraday ({instrument.intraday_margin_percentage}% margin)
            </option>
            <option value="CARRY_FORWARD">
              Carry Forward ({instrument.carry_forward_margin_percentage}% margin)
            </option>
          </select>
        </div>

        {/* Stop Loss */}
        <div>
          <label className="block text-sm font-medium text-slate-300 mb-2">
            Stop Loss (Optional)
          </label>
          <input
            type="number"
            step="0.01"
            {...register('stop_loss')}
            className="w-full bg-slate-700 text-white rounded-lg px-4 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
            placeholder="0.00"
          />
        </div>

        {/* Take Profit */}
        <div>
          <label className="block text-sm font-medium text-slate-300 mb-2">
            Take Profit (Optional)
          </label>
          <input
            type="number"
            step="0.01"
            {...register('take_profit')}
            className="w-full bg-slate-700 text-white rounded-lg px-4 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
            placeholder="0.00"
          />
        </div>

        {/* Margin Info */}
        <div className="bg-slate-900/50 rounded-lg p-4 space-y-2">
          <div className="flex justify-between text-sm">
            <span className="text-slate-400">Required Margin:</span>
            <span className={sufficientMargin ? 'text-white' : 'text-red-400'}>
              {formatCurrency(calculatedMargin)}
            </span>
          </div>
          <div className="flex justify-between text-sm">
            <span className="text-slate-400">Available Margin:</span>
            <span className="text-white">{formatCurrency(balance)}</span>
          </div>

          {!sufficientMargin && (
            <div className="flex items-start gap-2 text-red-400 text-sm mt-2">
              <AlertCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
              <span>Insufficient margin to place this order</span>
            </div>
          )}
        </div>

        {/* Submit Button */}
        <Button
          type="submit"
          disabled={isSubmitting || !sufficientMargin}
          className={`w-full py-3 font-semibold ${
            side === 'BUY'
              ? 'bg-green-600 hover:bg-green-700'
              : 'bg-red-600 hover:bg-red-700'
          } disabled:opacity-50 disabled:cursor-not-allowed`}
        >
          {isSubmitting
            ? 'Placing Order...'
            : `${side} ${quantity} Lot(s) @ ${orderType === 'MARKET' ? 'Market' : formatCurrency(price)}`}
        </Button>
      </form>
    </div>
  );
}

export default OrderForm;
