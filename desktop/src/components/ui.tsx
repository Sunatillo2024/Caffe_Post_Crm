// CafePOS component library — Phase 2 design system implementation.
import React, { useEffect, useRef } from "react";
import { X, Minus, Plus, Inbox, Search } from "lucide-react";
import { t } from "../i18n";

/* ---------- Buttons ---------- */

type BtnVariant = "primary" | "secondary" | "ghost" | "danger" | "danger-soft";
export function Btn({
  variant = "secondary",
  size,
  block,
  className = "",
  children,
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant; size?: "sm" | "lg"; block?: boolean }) {
  const cls = ["btn", `btn--${variant}`, size ? `btn--${size}` : "", block ? "btn--block" : "", className].join(" ");
  return (
    <button className={cls} {...rest}>
      {children}
    </button>
  );
}

/* ---------- Badge ---------- */

export function Badge({ tone = "neutral", dot, children }: { tone?: "success" | "danger" | "warning" | "info" | "neutral" | "accent"; dot?: string; children: React.ReactNode }) {
  return (
    <span className={`badge badge--${tone}`}>
      {dot !== undefined && <span className="badge__dot" style={{ background: dot }} />}
      {children}
    </span>
  );
}

/* ---------- Card ---------- */

export function Card({ title, sub, actions, bodyClass = "", children, head = true }: { title?: React.ReactNode; sub?: React.ReactNode; actions?: React.ReactNode; bodyClass?: string; children: React.ReactNode; head?: boolean }) {
  return (
    <div className="card">
      {head && (title || actions) && (
        <div className="card__head">
          <div>
            {title && <div className="card__title">{title}</div>}
            {sub && <div className="card__sub">{sub}</div>}
          </div>
          <div style={{ marginLeft: "auto", display: "flex", gap: 8, alignItems: "center" }}>{actions}</div>
        </div>
      )}
      <div className={`card__body ${bodyClass}`}>{children}</div>
    </div>
  );
}

/* ---------- Fields ---------- */

export function Field({ label, hint, error, children, required }: { label: string; hint?: string; error?: string; children: React.ReactNode; required?: boolean }) {
  return (
    <div className="field">
      <label className="field__label">
        {label} {required && <span style={{ color: "var(--danger)" }}>*</span>}
      </label>
      {children}
      {hint && !error && <span className="field__hint">{hint}</span>}
      {error && <span className="field__error">{error}</span>}
    </div>
  );
}

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }>(({ invalid, className = "", ...rest }, ref) => (
  <input ref={ref} className={`input ${invalid ? "input--invalid" : ""} ${className}`} {...rest} />
));
Input.displayName = "Input";

export function Select({ invalid, className = "", children, ...rest }: React.SelectHTMLAttributes<HTMLSelectElement> & { invalid?: boolean }) {
  return (
    <select className={`select ${invalid ? "select--invalid" : ""} ${className}`} {...rest}>
      {children}
    </select>
  );
}

export function Textarea({ className = "", ...rest }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={`textarea ${className}`} {...rest} />;
}

export function SearchBox({ lg, ...rest }: React.InputHTMLAttributes<HTMLInputElement> & { lg?: boolean }) {
  return (
    <div className={`searchbox ${lg ? "searchbox--lg" : ""}`}>
      <Search size={16} className="searchbox__icon" />
      <Input {...rest} />
    </div>
  );
}

/* ---------- Stepper ---------- */

export function Stepper({ value, onDec, onInc, decDisabled }: { value: string; onDec: () => void; onInc: () => void; decDisabled?: boolean }) {
  return (
    <div className="stepper">
      <button className="stepper__btn" onClick={onDec} disabled={decDisabled} aria-label="Kamaytirish">
        <Minus size={14} />
      </button>
      <span className="stepper__val num">{value}</span>
      <button className="stepper__btn" onClick={onInc} aria-label="Ko'paytirish">
        <Plus size={14} />
      </button>
    </div>
  );
}

/* ---------- Tabs ---------- */

export function Tabs({ items, value, onChange }: { items: { id: string; label: string }[]; value: string; onChange: (id: string) => void }) {
  return (
    <div className="tabs">
      {items.map((t) => (
        <button key={t.id} className="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

/* ---------- Modal ---------- */

const FOCUSABLE =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Modal({ title, onClose, children, foot, lg }: { title: React.ReactNode; onClose: () => void; children: React.ReactNode; foot?: React.ReactNode; lg?: boolean }) {
  const dialogRef = useRef<HTMLDivElement>(null);
  // Callers usually pass an inline arrow, which is a new function on every
  // render. Keep it in a ref so the mount effect below never re-runs (a re-run
  // would steal focus out of the field the user is typing in).
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const node = dialogRef.current;
    const focusables = () =>
      Array.from(node?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? []).filter(
        (el) => el.offsetParent !== null,
      );

    // Move focus into the dialog: prefer the first field of the form, so a
    // modal opened to type something is ready for typing.
    if (node && !node.contains(document.activeElement)) {
      const firstField = node.querySelector<HTMLElement>(
        ".modal__body input:not([disabled]), .modal__body textarea:not([disabled]), .modal__body select:not([disabled])",
      );
      (firstField ?? focusables()[0])?.focus();
    }

    const h = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        closeRef.current();
        return;
      }
      if (e.key !== "Tab" || !node) return;
      const list = focusables();
      if (list.length === 0) {
        e.preventDefault();
        return;
      }
      const first = list[0];
      const last = list[list.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };

    window.addEventListener("keydown", h);
    return () => {
      window.removeEventListener("keydown", h);
      previous?.focus?.();
    };
    // Mount-only: closing is routed through closeRef above.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        ref={dialogRef}
        className={`modal ${lg ? "modal--lg" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={typeof title === "string" ? title : undefined}
      >
        <div className="modal__head">
          <div className="modal__title">{title}</div>
          <button className="btn btn--ghost btn--sm modal__close" onClick={onClose} aria-label={t("common.close")}>
            <X size={16} />
          </button>
        </div>
        <div className="modal__body">{children}</div>
        {foot && <div className="modal__foot">{foot}</div>}
      </div>
    </div>
  );
}

/* ---------- Empty state ---------- */

export function Empty({ icon = <Inbox size={22} />, title, text }: { icon?: React.ReactNode; title: string; text?: string }) {
  return (
    <div className="empty">
      <div className="empty__icon">{icon}</div>
      <div className="empty__title">{title}</div>
      {text && <div style={{ fontSize: 13 }}>{text}</div>}
    </div>
  );
}

/* ---------- Kbd ---------- */

export function Kbd({ children }: { children: React.ReactNode }) {
  return <span className="kbd">{children}</span>;
}

/* ---------- Money text ---------- */

import { formatMoney } from "../lib/format";

export function Money({ minor, className = "", bold }: { minor: number; className?: string; bold?: boolean }) {
  return (
    <span className={`num ${className}`} style={bold ? { fontWeight: 700 } : undefined}>
      {formatMoney(minor)}
    </span>
  );
}
