// UI language provider. The chosen language lives in localStorage for instant
// startup and in the backend `language` setting as the shared source of truth.
// Changing it remounts the subtree so every `t()` call re-renders.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, getSessionToken } from "./api";
import { DEFAULT_LOCALE, isLocale, setLocale, type Locale } from "../i18n";

const STORAGE_KEY = "cafepos.locale";

function readStoredLocale(): Locale {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    if (isLocale(value)) return value;
  } catch {
    // storage unavailable — fall through to the default
  }
  return DEFAULT_LOCALE;
}

function rememberLocale(next: Locale): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, next);
  } catch {
    // ignore: the backend setting still persists the choice
  }
}

interface LocaleContextValue {
  locale: Locale;
  /** Apply a language to the running UI (persisting it is the caller's job). */
  setLanguage: (next: Locale) => void;
}

const LocaleContext = createContext<LocaleContextValue>({
  locale: DEFAULT_LOCALE,
  setLanguage: () => undefined,
});

export function LocaleProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(() => {
    const initial = readStoredLocale();
    // Set the module locale before the first render reads t().
    setLocale(initial);
    return initial;
  });

  const localeRef = useRef(locale);
  localeRef.current = locale;

  useEffect(() => {
    setLocale(locale);
    rememberLocale(locale);
  }, [locale]);

  const setLanguage = useCallback((next: Locale) => {
    if (next !== localeRef.current) setLocaleState(next);
  }, []);

  // Adopt the saved setting once a session exists (the endpoint is owner-only).
  useEffect(() => {
    if (!getSessionToken()) return;
    let alive = true;
    api.settings
      .get("language")
      .then((section) => {
        const code = section.code;
        if (alive && isLocale(code) && code !== localeRef.current) setLocaleState(code);
      })
      .catch(() => {
        // keep the locally stored choice if the setting cannot be read
      });
    return () => {
      alive = false;
    };
  }, []);

  const value = useMemo(() => ({ locale, setLanguage }), [locale, setLanguage]);

  return (
    <LocaleContext.Provider value={value}>
      <React.Fragment key={locale}>{children}</React.Fragment>
    </LocaleContext.Provider>
  );
}

export function useLocale(): LocaleContextValue {
  return useContext(LocaleContext);
}

export type { Locale };
