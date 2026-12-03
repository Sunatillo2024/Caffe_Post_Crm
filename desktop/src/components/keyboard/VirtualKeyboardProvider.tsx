// Central virtual-keyboard manager.
//
// One provider watches focus for the whole app, decides which keyboard the
// focused field needs, and renders a single keyboard at the bottom of the
// window. Pages keep their existing controlled inputs unchanged.

import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { VirtualKeyboard } from "./VirtualKeyboard";
import { isKeyboardLang, type KeyboardLang } from "./layouts";
import {
  backspaceAtCursor,
  clearField,
  insertAtCursor,
  nextFieldWithinScope,
  resolveKeyboardMode,
  revealField,
  type Field,
  type KeyboardMode,
} from "./keyboardUtils";

const LANG_STORAGE_KEY = "cafepos.vk.lang";

type VisibleMode = Exclude<KeyboardMode, "none">;

interface ActiveField {
  el: Field;
  mode: VisibleMode;
}

interface VirtualKeyboardContextValue {
  visible: boolean;
  hide: () => void;
}

const VirtualKeyboardContext = createContext<VirtualKeyboardContextValue>({
  visible: false,
  hide: () => undefined,
});

function readStoredLang(): KeyboardLang {
  try {
    const stored = window.sessionStorage.getItem(LANG_STORAGE_KEY);
    if (isKeyboardLang(stored)) return stored;
  } catch {
    // storage unavailable — fall back to the default
  }
  return "ru";
}

function isField(target: EventTarget | null): target is Field {
  return target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement;
}

export function VirtualKeyboardProvider({ children }: { children: React.ReactNode }) {
  const [active, setActive] = useState<ActiveField | null>(null);
  const [lang, setLangState] = useState<KeyboardLang>(readStoredLang);
  const [shift, setShift] = useState(false);
  const [caps, setCaps] = useState(false);

  const activeRef = useRef<ActiveField | null>(active);
  activeRef.current = active;

  const panelRef = useRef<HTMLDivElement>(null);
  const pathRef = useRef<string | null>(null);
  const location = useLocation();

  // A pointer press must not open the keyboard before the click is delivered:
  // the panel is bottom-docked and can overlay a low field, which would turn
  // the click into a key press. Pointer-driven focus is therefore buffered and
  // shown on click; Tab/programmatic focus opens the keyboard immediately.
  const pointerFocusRef = useRef(false);
  const pendingFieldRef = useRef<Field | null>(null);
  const pendingTimerRef = useRef(0);

  const hide = useCallback(() => {
    setActive(null);
    setShift(false);
    pointerFocusRef.current = false;
    pendingFieldRef.current = null;
    window.clearTimeout(pendingTimerRef.current);
  }, []);

  const revealNow = useCallback(() => {
    const field = activeRef.current?.el ?? null;
    const height = panelRef.current?.offsetHeight ?? 0;
    revealField(field, height + 24);
  }, []);

  const setLang = useCallback((next: KeyboardLang) => {
    setLangState(next);
    try {
      window.sessionStorage.setItem(LANG_STORAGE_KEY, next);
    } catch {
      // ignore: the choice still lasts for this session in memory
    }
  }, []);

  /* ---------- focus / dismiss tracking ---------- */

  useEffect(() => {
    if (typeof document === "undefined") return;

    const showFor = (field: Field) => {
      const mode = resolveKeyboardMode(field);
      if (mode === "none") {
        setActive(null);
        return;
      }
      setActive({ el: field, mode });
    };

    const onFocusIn = (event: FocusEvent) => {
      const target = event.target;
      if (!isField(target)) return;
      // A press is still in flight: wait for its click so the panel cannot
      // swallow it. Without a pointer (Tab, modal auto-focus) show right away.
      if (pointerFocusRef.current && !activeRef.current) {
        pendingFieldRef.current = target;
        return;
      }
      pendingFieldRef.current = null;
      showFor(target);
    };

    const onPointerDown = (event: PointerEvent) => {
      const target = event.target;
      if (target instanceof Element) {
        if (target.closest(".vk")) return;
        const field = target.closest("input, textarea");
        if (isField(field)) {
          pointerFocusRef.current = true;
          window.clearTimeout(pendingTimerRef.current);
          if (activeRef.current) {
            // An open keyboard stays put, so it cannot newly cover the target.
            pendingFieldRef.current = null;
            showFor(field);
          } else {
            pendingFieldRef.current = field;
            // Press-and-drag has no click; show the keyboard soon anyway.
            pendingTimerRef.current = window.setTimeout(() => {
              const pending = pendingFieldRef.current;
              pendingFieldRef.current = null;
              if (pending) showFor(pending);
            }, 250);
          }
          return;
        }
      }
      pointerFocusRef.current = false;
      pendingFieldRef.current = null;
    };

    const onClick = (event: MouseEvent) => {
      pointerFocusRef.current = false;
      window.clearTimeout(pendingTimerRef.current);
      const target = event.target;
      if (!(target instanceof Element)) return;
      if (target.closest(".vk")) return;
      const field = target.closest("input, textarea");
      if (isField(field)) {
        const pending = pendingFieldRef.current;
        pendingFieldRef.current = null;
        // The click has been delivered; opening (and scrolling) now is safe.
        if (pending) showFor(field);
        return;
      }
      pendingFieldRef.current = null;
      hide();
    };

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Tab") {
        // Keyboard navigation is never a click in flight.
        pointerFocusRef.current = false;
        pendingFieldRef.current = null;
        return;
      }
      if (event.key === "Escape" && activeRef.current) {
        event.preventDefault();
        event.stopPropagation();
        hide();
      }
    };

    let focusOutTimer = 0;
    const onFocusOut = () => {
      window.clearTimeout(focusOutTimer);
      focusOutTimer = window.setTimeout(() => {
        const current = activeRef.current;
        if (!current) return;
        if (!current.el.isConnected) {
          setActive(null);
          return;
        }
        // Focus fell to the page (or a closed modal) rather than to a control
        // that is about to handle its own click.
        if (!document.activeElement || document.activeElement === document.body) setActive(null);
      }, 0);
    };

    document.addEventListener("focusin", onFocusIn);
    document.addEventListener("pointerdown", onPointerDown, true);
    document.addEventListener("click", onClick);
    document.addEventListener("keydown", onKeyDown, true);
    document.addEventListener("focusout", onFocusOut);
    return () => {
      window.clearTimeout(focusOutTimer);
      window.clearTimeout(pendingTimerRef.current);
      document.removeEventListener("focusin", onFocusIn);
      document.removeEventListener("pointerdown", onPointerDown, true);
      document.removeEventListener("click", onClick);
      document.removeEventListener("keydown", onKeyDown, true);
      document.removeEventListener("focusout", onFocusOut);
    };
  }, [hide, revealNow]);

  /* ---------- close on navigation ---------- */

  useEffect(() => {
    if (pathRef.current !== null && pathRef.current !== location.pathname) {
      setActive(null);
      setShift(false);
    }
    pathRef.current = location.pathname;
  }, [location.pathname]);

  /* ---------- reserve space and keep the field visible ---------- */

  useEffect(() => {
    if (typeof document === "undefined") return;
    const root = document.documentElement;
    if (!active) {
      root.classList.remove("vk-open");
      root.style.removeProperty("--vk-h");
      return;
    }

    root.classList.add("vk-open");
    const measure = () => {
      const height = panelRef.current?.offsetHeight ?? 0;
      root.style.setProperty("--vk-h", `${height + 24}px`);
      revealField(active.el, height + 24);
    };

    measure();
    const raf = typeof requestAnimationFrame === "function" ? requestAnimationFrame(measure) : 0;
    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(measure) : null;
    if (panelRef.current) observer?.observe(panelRef.current);
    window.addEventListener("resize", measure);

    return () => {
      if (raf) cancelAnimationFrame(raf);
      observer?.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [active]);

  /* ---------- key actions ---------- */

  const handleInsert = useCallback(
    (text: string) => {
      const current = activeRef.current;
      if (!current || !current.el.isConnected) return;
      if (insertAtCursor(current.el, current.mode, text) !== null) {
        setShift((value) => (value && !caps ? false : value));
      }
      revealNow();
    },
    [caps, revealNow],
  );

  const handleBackspace = useCallback(() => {
    const current = activeRef.current;
    if (current?.el.isConnected) backspaceAtCursor(current.el);
  }, []);

  const handleClear = useCallback(() => {
    const current = activeRef.current;
    if (current?.el.isConnected) clearField(current.el);
  }, []);

  const handleEnter = useCallback(() => {
    const current = activeRef.current;
    if (!current) return;
    const next = current.el.isConnected ? nextFieldWithinScope(current.el) : null;
    if (next) {
      next.focus();
      return;
    }
    current.el.blur();
    hide();
  }, [hide]);

  const handleShift = useCallback(() => setShift((value) => !value), []);
  const handleCaps = useCallback(() => setCaps((value) => !value), []);

  const context = useMemo<VirtualKeyboardContextValue>(() => ({ visible: !!active, hide }), [active, hide]);

  return (
    <VirtualKeyboardContext.Provider value={context}>
      {children}
      {active && (
        <VirtualKeyboard
          ref={panelRef}
          mode={active.mode}
          lang={lang}
          shift={shift}
          caps={caps}
          onInsert={handleInsert}
          onBackspace={handleBackspace}
          onClear={handleClear}
          onEnter={handleEnter}
          onHide={hide}
          onLang={setLang}
          onShift={handleShift}
          onCaps={handleCaps}
        />
      )}
    </VirtualKeyboardContext.Provider>
  );
}

export function useVirtualKeyboard(): VirtualKeyboardContextValue {
  return useContext(VirtualKeyboardContext);
}
