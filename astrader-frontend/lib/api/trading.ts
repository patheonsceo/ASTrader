'use client';

import { createClient } from '@/lib/supabase/client';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

// Types
export interface Instrument {
  symbol: string;
  name: string;
  exchange: string;
  token: string;
  lot_size: number;
  tick_size: number;
  multiplier: number;
  intraday_margin_percentage: number;
  carry_forward_margin_percentage: number;
  last_price?: number;
}

export interface WatchlistItem {
  symbol: string;
  name: string;
  exchange: string;
  last_price?: number;
  change?: number;
  change_percentage?: number;
}

export type OrderType = 'MARKET' | 'LIMIT' | 'STOP';
export type OrderSide = 'BUY' | 'SELL';
export type PositionType = 'INTRADAY' | 'CARRY_FORWARD';
export type OrderStatus = 'pending' | 'open' | 'filled' | 'cancelled' | 'rejected';

export interface PlaceOrderRequest {
  symbol: string;
  order_type: OrderType;
  side: OrderSide;
  quantity: number;
  price?: number;
  position_type: PositionType;
  stop_loss?: number;
  take_profit?: number;
}

export interface Order {
  order_id: string;
  user_id: string;
  symbol: string;
  order_type: OrderType;
  side: OrderSide;
  quantity: number;
  filled_quantity: number;
  remaining_quantity: number;
  price: number;
  filled_price: number;
  position_type: PositionType;
  status: OrderStatus;
  stop_loss?: number;
  take_profit?: number;
  created_at: string;
  updated_at: string;
  filled_at?: string;
  cancelled_at?: string;
}

export interface Position {
  position_id: string;
  user_id: string;
  symbol: string;
  quantity: number;
  avg_price: number;
  current_price: number;
  pnl: number;
  pnl_percentage: number;
  position_type: PositionType;
  margin_used: number;
  stop_loss?: number;
  take_profit?: number;
  created_at: string;
  updated_at: string;
}

export interface ApiResponse<T> {
  success: boolean;
  data?: T;
  error?: string;
  message?: string;
}

/**
 * Get authentication headers with Supabase JWT token
 */
async function getAuthHeaders(): Promise<HeadersInit> {
  const supabase = createClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();

  const headers: HeadersInit = {
    'Content-Type': 'application/json',
  };

  if (session?.access_token) {
    headers['Authorization'] = `Bearer ${session.access_token}`;
  }

  return headers;
}

/**
 * Generic API request wrapper
 */
async function apiRequest<T>(
  endpoint: string,
  options?: RequestInit
): Promise<ApiResponse<T>> {
  try {
    const headers = await getAuthHeaders();

    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      ...options,
      headers: {
        ...headers,
        ...options?.headers,
      },
    });

    const data = await response.json();

    if (!response.ok) {
      return {
        success: false,
        error: data.detail || data.message || `HTTP ${response.status}: ${response.statusText}`,
      };
    }

    return {
      success: true,
      data: data,
    };
  } catch (error) {
    console.error('API request failed:', error);
    return {
      success: false,
      error: error instanceof Error ? error.message : 'Network error',
    };
  }
}

// ==================== Market API ====================

/**
 * Get all available trading instruments
 */
export async function getInstruments(): Promise<ApiResponse<Instrument[]>> {
  return apiRequest<Instrument[]>('/market/instruments');
}

/**
 * Get current price for a symbol
 */
export async function getPrice(symbol: string): Promise<ApiResponse<{ symbol: string; ltp: number }>> {
  return apiRequest<{ symbol: string; ltp: number }>(`/market/price/${symbol}`);
}

/**
 * Get candle data for charting
 */
export async function getCandles(
  symbol: string,
  interval: string = '1m',
  fromDate?: string,
  toDate?: string
): Promise<ApiResponse<any[]>> {
  const params = new URLSearchParams({
    interval,
    ...(fromDate && { from_date: fromDate }),
    ...(toDate && { to_date: toDate }),
  });

  return apiRequest<any[]>(`/market/candles/${symbol}?${params}`);
}

// ==================== Watchlist API ====================

/**
 * Get user's watchlist
 */
export async function getWatchlist(): Promise<ApiResponse<WatchlistItem[]>> {
  return apiRequest<WatchlistItem[]>('/watchlist');
}

/**
 * Add symbol to watchlist
 */
export async function addToWatchlist(symbol: string): Promise<ApiResponse<{ message: string }>> {
  return apiRequest<{ message: string }>('/watchlist', {
    method: 'POST',
    body: JSON.stringify({ symbol }),
  });
}

/**
 * Remove symbol from watchlist
 */
export async function removeFromWatchlist(symbol: string): Promise<ApiResponse<{ message: string }>> {
  return apiRequest<{ message: string }>(`/watchlist/${symbol}`, {
    method: 'DELETE',
  });
}

// ==================== Orders API ====================

/**
 * Place a new order
 */
export async function placeOrder(orderData: PlaceOrderRequest): Promise<ApiResponse<Order>> {
  return apiRequest<Order>('/orders', {
    method: 'POST',
    body: JSON.stringify(orderData),
  });
}

/**
 * Get all orders (optionally filter by status)
 */
export async function getOrders(status?: OrderStatus): Promise<ApiResponse<Order[]>> {
  const params = status ? `?status=${status}` : '';
  return apiRequest<Order[]>(`/orders${params}`);
}

/**
 * Get a specific order by ID
 */
export async function getOrder(orderId: string): Promise<ApiResponse<Order>> {
  return apiRequest<Order>(`/orders/${orderId}`);
}

/**
 * Cancel an order
 */
export async function cancelOrder(orderId: string): Promise<ApiResponse<{ message: string; order: Order }>> {
  return apiRequest<{ message: string; order: Order }>(`/orders/${orderId}/cancel`, {
    method: 'POST',
  });
}

/**
 * Modify an existing order
 */
export async function modifyOrder(
  orderId: string,
  updates: {
    quantity?: number;
    price?: number;
    stop_loss?: number;
    take_profit?: number;
  }
): Promise<ApiResponse<Order>> {
  return apiRequest<Order>(`/orders/${orderId}/modify`, {
    method: 'PUT',
    body: JSON.stringify(updates),
  });
}

// ==================== Positions API ====================

/**
 * Get all positions (optionally filter by position type)
 */
export async function getPositions(positionType?: PositionType): Promise<ApiResponse<Position[]>> {
  const params = positionType ? `?position_type=${positionType}` : '';
  return apiRequest<Position[]>(`/positions${params}`);
}

/**
 * Get a specific position by ID
 */
export async function getPosition(positionId: string): Promise<ApiResponse<Position>> {
  return apiRequest<Position>(`/positions/${positionId}`);
}

/**
 * Get position by symbol
 */
export async function getPositionBySymbol(symbol: string): Promise<ApiResponse<Position>> {
  return apiRequest<Position>(`/positions/symbol/${symbol}`);
}

/**
 * Close a position (square off)
 */
export async function closePosition(positionId: string): Promise<ApiResponse<{ message: string; order: Order }>> {
  return apiRequest<{ message: string; order: Order }>(`/positions/${positionId}/close`, {
    method: 'POST',
  });
}

/**
 * Update SL/TP for a position
 */
export async function updatePosition(
  positionId: string,
  updates: {
    stop_loss?: number;
    take_profit?: number;
  }
): Promise<ApiResponse<Position>> {
  return apiRequest<Position>(`/positions/${positionId}`, {
    method: 'PUT',
    body: JSON.stringify(updates),
  });
}

/**
 * Convert intraday position to carry forward
 */
export async function convertPosition(positionId: string): Promise<ApiResponse<Position>> {
  return apiRequest<Position>(`/positions/${positionId}/convert`, {
    method: 'POST',
  });
}

// ==================== User/Wallet API ====================

/**
 * Get user wallet balance
 */
export async function getWalletBalance(): Promise<
  ApiResponse<{
    available_balance: number;
    total_deposits: number;
    total_withdrawals: number;
    margin_used: number;
    available_margin: number;
  }>
> {
  return apiRequest('/users/wallet-balance');
}

/**
 * Get user profile
 */
export async function getUserProfile(): Promise<
  ApiResponse<{
    user_id: string;
    email: string;
    full_name: string;
    phone?: string;
    created_at: string;
  }>
> {
  return apiRequest('/users/profile');
}

// ==================== Utility Functions ====================

/**
 * Calculate required margin for an order
 */
export function calculateMargin(
  instrument: Instrument,
  quantity: number,
  price: number,
  positionType: PositionType
): number {
  const marginPercentage =
    positionType === 'INTRADAY'
      ? instrument.intraday_margin_percentage
      : instrument.carry_forward_margin_percentage;

  const lotValue = price * quantity * instrument.multiplier;
  return (lotValue * marginPercentage) / 100;
}

/**
 * Calculate P&L for a position
 */
export function calculatePnL(
  side: OrderSide,
  quantity: number,
  avgPrice: number,
  currentPrice: number,
  multiplier: number
): { pnl: number; pnlPercentage: number } {
  const priceDiff = side === 'BUY' ? currentPrice - avgPrice : avgPrice - currentPrice;
  const pnl = priceDiff * quantity * multiplier;
  const pnlPercentage = (priceDiff / avgPrice) * 100;

  return {
    pnl: Number(pnl.toFixed(2)),
    pnlPercentage: Number(pnlPercentage.toFixed(2)),
  };
}

/**
 * Format currency (INR)
 */
export function formatCurrency(amount: number, decimals: number = 2): string {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(amount);
}

/**
 * Format percentage
 */
export function formatPercentage(value: number, decimals: number = 2): string {
  const formatted = value.toFixed(decimals);
  return value >= 0 ? `+${formatted}%` : `${formatted}%`;
}
