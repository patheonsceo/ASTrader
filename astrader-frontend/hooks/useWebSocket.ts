'use client';

import { useEffect, useRef, useCallback } from 'react';
import { create } from 'zustand';

// WebSocket message types
export enum MessageType {
  SUBSCRIBE = 'subscribe',
  UNSUBSCRIBE = 'unsubscribe',
  MARKET_DATA = 'market_data',
  POSITION_UPDATE = 'position_update',
  ORDER_UPDATE = 'order_update',
  HEARTBEAT = 'heartbeat',
  ERROR = 'error',
  INFO = 'info',
}

// Market tick data interface
export interface MarketTick {
  symbol: string;
  ltp: number;
  open?: number;
  high?: number;
  low?: number;
  close?: number;
  volume?: number;
  timestamp: string;
}

// Position update interface
export interface PositionUpdate {
  symbol: string;
  quantity: number;
  avg_price: number;
  current_price: number;
  pnl: number;
  pnl_percentage: number;
}

// Order update interface
export interface OrderUpdate {
  order_id: string;
  symbol: string;
  status: 'pending' | 'open' | 'filled' | 'cancelled' | 'rejected';
  filled_quantity: number;
  remaining_quantity: number;
}

// WebSocket store state
interface WebSocketStore {
  isConnected: boolean;
  isConnecting: boolean;
  error: string | null;
  lastHeartbeat: number | null;
  marketData: Record<string, MarketTick>;
  positions: Record<string, PositionUpdate>;
  subscriptions: Set<string>;
  setConnected: (connected: boolean) => void;
  setConnecting: (connecting: boolean) => void;
  setError: (error: string | null) => void;
  setLastHeartbeat: (timestamp: number) => void;
  updateMarketData: (symbol: string, data: MarketTick) => void;
  updatePosition: (symbol: string, data: PositionUpdate) => void;
  addSubscription: (symbol: string) => void;
  removeSubscription: (symbol: string) => void;
  clearSubscriptions: () => void;
}

// Global WebSocket store using zustand
export const useWebSocketStore = create<WebSocketStore>((set) => ({
  isConnected: false,
  isConnecting: false,
  error: null,
  lastHeartbeat: null,
  marketData: {},
  positions: {},
  subscriptions: new Set(),
  setConnected: (connected) => set({ isConnected: connected, isConnecting: false }),
  setConnecting: (connecting) => set({ isConnecting: connecting }),
  setError: (error) => set({ error }),
  setLastHeartbeat: (timestamp) => set({ lastHeartbeat: timestamp }),
  updateMarketData: (symbol, data) =>
    set((state) => ({
      marketData: { ...state.marketData, [symbol]: data },
    })),
  updatePosition: (symbol, data) =>
    set((state) => ({
      positions: { ...state.positions, [symbol]: data },
    })),
  addSubscription: (symbol) =>
    set((state) => ({
      subscriptions: new Set([...state.subscriptions, symbol]),
    })),
  removeSubscription: (symbol) =>
    set((state) => {
      const newSubscriptions = new Set(state.subscriptions);
      newSubscriptions.delete(symbol);
      return { subscriptions: newSubscriptions };
    }),
  clearSubscriptions: () => set({ subscriptions: new Set() }),
}));

// Hook options
export interface UseWebSocketOptions {
  autoConnect?: boolean;
  reconnectInterval?: number;
  maxReconnectAttempts?: number;
  heartbeatInterval?: number;
  onConnect?: () => void;
  onDisconnect?: () => void;
  onError?: (error: string) => void;
  onMarketData?: (data: MarketTick) => void;
  onPositionUpdate?: (data: PositionUpdate) => void;
  onOrderUpdate?: (data: OrderUpdate) => void;
}

/**
 * WebSocket hook for real-time trading data
 *
 * Connects to the backend WebSocket server and handles:
 * - Market data subscriptions
 * - Position updates
 * - Order updates
 * - Auto-reconnection
 * - Heartbeat monitoring
 *
 * @example
 * ```tsx
 * const { subscribe, unsubscribe, isConnected } = useWebSocket({
 *   autoConnect: true,
 *   onMarketData: (tick) => console.log('Market update:', tick),
 * });
 *
 * useEffect(() => {
 *   subscribe('GOLD');
 *   return () => unsubscribe('GOLD');
 * }, []);
 * ```
 */
export function useWebSocket(options: UseWebSocketOptions = {}) {
  const {
    autoConnect = true,
    reconnectInterval = 5000,
    maxReconnectAttempts = 10,
    heartbeatInterval = 30000,
    onConnect,
    onDisconnect,
    onError,
    onMarketData,
    onPositionUpdate,
    onOrderUpdate,
  } = options;

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectAttemptsRef = useRef(0);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const heartbeatTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  const store = useWebSocketStore();

  // Get authentication token from Supabase session
  const getAuthToken = useCallback(async (): Promise<string | null> => {
    try {
      // Import dynamically to avoid SSR issues
      const { createClient } = await import('@/lib/supabase/client');
      const supabase = createClient();
      const { data: { session } } = await supabase.auth.getSession();
      return session?.access_token || null;
    } catch (error) {
      console.error('Failed to get auth token:', error);
      return null;
    }
  }, []);

  // Send heartbeat
  const sendHeartbeat = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: MessageType.HEARTBEAT }));
      store.setLastHeartbeat(Date.now());
    }
  }, [store]);

  // Start heartbeat timer
  const startHeartbeat = useCallback(() => {
    if (heartbeatTimeoutRef.current) {
      clearInterval(heartbeatTimeoutRef.current);
    }
    heartbeatTimeoutRef.current = setInterval(sendHeartbeat, heartbeatInterval);
  }, [sendHeartbeat, heartbeatInterval]);

  // Stop heartbeat timer
  const stopHeartbeat = useCallback(() => {
    if (heartbeatTimeoutRef.current) {
      clearInterval(heartbeatTimeoutRef.current);
      heartbeatTimeoutRef.current = null;
    }
  }, []);

  // Handle incoming WebSocket messages
  const handleMessage = useCallback(
    (event: MessageEvent) => {
      try {
        const message = JSON.parse(event.data);

        switch (message.type) {
          case MessageType.MARKET_DATA:
            if (message.data) {
              store.updateMarketData(message.data.symbol, message.data);
              onMarketData?.(message.data);
            }
            break;

          case MessageType.POSITION_UPDATE:
            if (message.data) {
              store.updatePosition(message.data.symbol, message.data);
              onPositionUpdate?.(message.data);
            }
            break;

          case MessageType.ORDER_UPDATE:
            if (message.data) {
              onOrderUpdate?.(message.data);
            }
            break;

          case MessageType.HEARTBEAT:
            store.setLastHeartbeat(Date.now());
            break;

          case MessageType.ERROR:
            const errorMsg = message.message || 'Unknown WebSocket error';
            console.error('WebSocket error:', errorMsg);
            store.setError(errorMsg);
            onError?.(errorMsg);
            break;

          case MessageType.INFO:
            console.log('WebSocket info:', message.message);
            break;

          default:
            console.warn('Unknown message type:', message.type);
        }
      } catch (error) {
        console.error('Failed to parse WebSocket message:', error);
      }
    },
    [store, onMarketData, onPositionUpdate, onOrderUpdate, onError]
  );

  // Connect to WebSocket
  const connect = useCallback(async () => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      console.log('WebSocket already connected');
      return;
    }

    if (store.isConnecting) {
      console.log('WebSocket connection in progress');
      return;
    }

    store.setConnecting(true);
    store.setError(null);

    try {
      // Get authentication token
      const token = await getAuthToken();

      // Build WebSocket URL
      const wsUrl = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000/api/ws';
      const url = token ? `${wsUrl}?token=${token}` : wsUrl;

      console.log('Connecting to WebSocket:', wsUrl);

      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        console.log('WebSocket connected');
        reconnectAttemptsRef.current = 0;
        store.setConnected(true);
        store.setError(null);
        startHeartbeat();
        onConnect?.();

        // Resubscribe to all symbols
        const subscriptions = Array.from(store.subscriptions);
        if (subscriptions.length > 0) {
          ws.send(
            JSON.stringify({
              type: MessageType.SUBSCRIBE,
              symbols: subscriptions,
            })
          );
        }
      };

      ws.onmessage = handleMessage;

      ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        const errorMsg = 'WebSocket connection error';
        store.setError(errorMsg);
        onError?.(errorMsg);
      };

      ws.onclose = () => {
        console.log('WebSocket disconnected');
        store.setConnected(false);
        stopHeartbeat();
        onDisconnect?.();

        // Attempt reconnection if not max attempts
        if (reconnectAttemptsRef.current < maxReconnectAttempts) {
          reconnectAttemptsRef.current++;
          console.log(
            `Reconnecting... (attempt ${reconnectAttemptsRef.current}/${maxReconnectAttempts})`
          );

          reconnectTimeoutRef.current = setTimeout(() => {
            connect();
          }, reconnectInterval);
        } else {
          const errorMsg = 'Max reconnection attempts reached';
          console.error(errorMsg);
          store.setError(errorMsg);
          onError?.(errorMsg);
        }
      };
    } catch (error) {
      const errorMsg = error instanceof Error ? error.message : 'Failed to connect';
      console.error('WebSocket connection failed:', errorMsg);
      store.setConnecting(false);
      store.setError(errorMsg);
      onError?.(errorMsg);
    }
  }, [
    store,
    getAuthToken,
    handleMessage,
    startHeartbeat,
    stopHeartbeat,
    onConnect,
    onDisconnect,
    onError,
    reconnectInterval,
    maxReconnectAttempts,
  ]);

  // Disconnect from WebSocket
  const disconnect = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }

    stopHeartbeat();

    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    store.setConnected(false);
    store.setConnecting(false);
  }, [store, stopHeartbeat]);

  // Subscribe to symbol
  const subscribe = useCallback(
    (symbol: string) => {
      store.addSubscription(symbol);

      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(
          JSON.stringify({
            type: MessageType.SUBSCRIBE,
            symbols: [symbol],
          })
        );
      }
    },
    [store]
  );

  // Unsubscribe from symbol
  const unsubscribe = useCallback(
    (symbol: string) => {
      store.removeSubscription(symbol);

      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(
          JSON.stringify({
            type: MessageType.UNSUBSCRIBE,
            symbols: [symbol],
          })
        );
      }
    },
    [store]
  );

  // Auto-connect on mount
  useEffect(() => {
    if (autoConnect) {
      connect();
    }

    return () => {
      disconnect();
    };
  }, [autoConnect]); // Only run on mount/unmount

  return {
    isConnected: store.isConnected,
    isConnecting: store.isConnecting,
    error: store.error,
    connect,
    disconnect,
    subscribe,
    unsubscribe,
    marketData: store.marketData,
    positions: store.positions,
  };
}

/**
 * Hook to get market data for a specific symbol
 *
 * @example
 * ```tsx
 * const tick = useMarketData('GOLD');
 * console.log('Gold price:', tick?.ltp);
 * ```
 */
export function useMarketData(symbol: string): MarketTick | null {
  return useWebSocketStore((state) => state.marketData[symbol] || null);
}

/**
 * Hook to get position data for a specific symbol
 *
 * @example
 * ```tsx
 * const position = usePosition('GOLD');
 * console.log('P&L:', position?.pnl);
 * ```
 */
export function usePosition(symbol: string): PositionUpdate | null {
  return useWebSocketStore((state) => state.positions[symbol] || null);
}
