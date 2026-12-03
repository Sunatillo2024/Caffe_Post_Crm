// Real backend connectivity, shared by the whole shell so health is polled once.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api } from "./api";

export type ConnectionState = "checking" | "online" | "offline";

interface ConnectionValue {
  state: ConnectionState;
  refresh: () => void;
  lastCheck: Date | null;
}

const Ctx = createContext<ConnectionValue | null>(null);

const POLL_MS = 20_000;

export function ConnectionProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<ConnectionState>("checking");
  const [lastCheck, setLastCheck] = useState<Date | null>(null);
  const [tick, setTick] = useState(0);

  const refresh = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    let alive = true;

    const ping = async () => {
      try {
        const health = await api.health();
        if (!alive) return;
        setState(health.status === "ok" ? "online" : "offline");
      } catch {
        if (!alive) return;
        setState("offline");
      } finally {
        if (alive) setLastCheck(new Date());
      }
    };

    void ping();
    const timer = window.setInterval(() => {
      if (!document.hidden) void ping();
    }, POLL_MS);
    const onVisible = () => {
      if (!document.hidden) void ping();
    };
    document.addEventListener("visibilitychange", onVisible);

    return () => {
      alive = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [tick]);

  const value = useMemo(() => ({ state, refresh, lastCheck }), [state, refresh, lastCheck]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useConnection(): ConnectionValue {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useConnection must be used within ConnectionProvider");
  return ctx;
}
