// Controlled notification manager.
//
// - at most 3 visible; the rest wait in a FIFO queue
// - identical notifications are deduplicated (a counter instead of new cards)
// - success 3 s / error 6 s / critical until dismissed
// - the dismissal timer pauses while hovered or focused and is cleared on
//   dismiss/unmount (each toast owns its timer)
// - success and error use separate ARIA live regions
//
// The API context is stable, so pushing a toast does not re-render every page.

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { t } from "../i18n";
import { AlertCircle, CheckCircle2, X } from "lucide-react";

export type ToastKind = "success" | "error" | "critical";

export interface ToastItem {
  id: number;
  kind: ToastKind;
  text: string;
  count: number;
  /** Bumped on a duplicate so the visible toast restarts its timer. */
  nonce: number;
}

interface ToastApi {
  toast: (kind: ToastKind, text: string) => void;
  dismiss: (id: number) => void;
}

const MAX_VISIBLE = 3;
const DURATIONS: Record<ToastKind, number | null> = {
  success: 3000,
  error: 6000,
  critical: null,
};

const ApiCtx = createContext<ToastApi | null>(null);
const ListCtx = createContext<ToastItem[]>([]);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const nextId = useRef(1);

  const dismiss = useCallback((id: number) => {
    setItems((list) => list.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback((kind: ToastKind, text: string) => {
    setItems((list) => {
      const existing = list.find((t) => t.kind === kind && t.text === text);
      if (existing) {
        return list.map((t) =>
          t.id === existing.id ? { ...t, count: t.count + 1, nonce: t.nonce + 1 } : t,
        );
      }
      return [
        ...list,
        { id: nextId.current++, kind, text, count: 1, nonce: 0 },
      ];
    });
  }, []);

  const api = useMemo<ToastApi>(() => ({ toast, dismiss }), [toast, dismiss]);

  return (
    <ApiCtx.Provider value={api}>
      <ListCtx.Provider value={items}>{children}</ListCtx.Provider>
    </ApiCtx.Provider>
  );
}

export function useToast(): ToastApi {
  const ctx = useContext(ApiCtx);
  if (!ctx) throw new Error("useToast must be used within ToastProvider");
  return ctx;
}

function ToastCard({ item, onDismiss }: { item: ToastItem; onDismiss: (id: number) => void }) {
  const [paused, setPaused] = useState(false);
  const duration = DURATIONS[item.kind];

  // Timer lives with the card: it is cleared on unmount, on manual dismiss and
  // while the notification is hovered/focused.
  useEffect(() => {
    if (duration === null || paused) return;
    const timer = window.setTimeout(() => onDismiss(item.id), duration);
    return () => window.clearTimeout(timer);
  }, [duration, paused, item.id, item.nonce, onDismiss]);

  const Icon = item.kind === "success" ? CheckCircle2 : AlertCircle;

  return (
    <div
      className={`toast toast--${item.kind}`}
      role={item.kind === "success" ? "status" : "alert"}
      tabIndex={0}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      <Icon size={18} className="toast__icon" />
      <span className="toast__text">
        {item.text}
        {item.count > 1 && <span className="toast__count">×{item.count}</span>}
      </span>
      <button
        type="button"
        className="toast__close"
        aria-label={t("toast.close")}
        onClick={() => onDismiss(item.id)}
      >
        <X size={14} />
      </button>
      {duration !== null && (
        <span
          key={item.nonce}
          className="toast__progress"
          style={{
            animationDuration: `${duration}ms`,
            animationPlayState: paused ? "paused" : "running",
          }}
        />
      )}
    </div>
  );
}

/** Rendered once by the app shell. */
export function Toaster() {
  const items = useContext(ListCtx);
  const { dismiss } = useToast();
  const visible = items.slice(0, MAX_VISIBLE);

  return (
    <div className="toasts" aria-label="Bildirishnomalar">
      {visible.map((item) => (
        <ToastCard key={item.id} item={item} onDismiss={dismiss} />
      ))}
    </div>
  );
}
