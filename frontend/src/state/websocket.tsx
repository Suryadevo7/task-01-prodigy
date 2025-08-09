import React, { createContext, useContext, useEffect, useRef } from 'react';
import { WS_URL } from '../api/config';
import { useAuth } from './auth';

interface WebSocketContextValue {
  send: (msg: any) => void;
  addListener: (listener: (data: any) => void) => () => void;
}

const WSContext = createContext<WebSocketContextValue>({} as any);

export function WebSocketProvider({ children }: { children: React.ReactNode }) {
  const { token } = useAuth();
  const listeners = useRef<((data: any) => void)[]>([]);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!token) return;
    const ws = new WebSocket(`${WS_URL}?token=${token}`);
    wsRef.current = ws;
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        listeners.current.forEach((l) => l(data));
      } catch {}
    };
    ws.onclose = () => {
      wsRef.current = null;
    };
    return () => {
      ws.close();
    };
  }, [token]);

  const send = (msg: any) => {
    if (wsRef.current && wsRef.current.readyState === 1) {
      wsRef.current.send(JSON.stringify(msg));
    }
  };

  const addListener = (listener: (data: any) => void) => {
    listeners.current.push(listener);
    return () => {
      listeners.current = listeners.current.filter((l) => l !== listener);
    };
  };

  return (
    <WSContext.Provider value={{ send, addListener }}>{children}</WSContext.Provider>
  );
}

export const useWS = () => useContext(WSContext);