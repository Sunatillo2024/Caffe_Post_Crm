// Session state for the PIN login. The role used for routing always comes
// from the server (`GET /auth/me` or the login response) — never from storage
// fields a user could edit, and every protected call is re-checked server-side.

import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  authApi,
  getSessionToken,
  setSessionToken,
  setUnauthorizedHandler,
  type AuthUser,
  type Role,
} from "../lib/api";

import { t } from "../i18n";

export const homePath = (role?: Role | null): string =>
  role === "admin" ? "/admin/dashboard" : "/dashboard";

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  busy: boolean;
  error: string | null;
  login: (pin: string) => Promise<AuthUser>;
  logout: () => Promise<void>;
  clearError: () => void;
}

const AuthCtx = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Any 401 outside the login call means the session expired or was revoked:
  // clear it once, and the route guards send the user back to /login.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setSessionToken(null);
      setUser(null);
      setError(t("auth.sessionExpired"));
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  // Restore the session on reload: the token is validated by the server.
  useEffect(() => {
    let alive = true;
    if (!getSessionToken()) {
      setLoading(false);
      return;
    }
    authApi.me().then(
      (me) => {
        if (alive) {
          setUser(me);
          setLoading(false);
        }
      },
      () => {
        if (alive) {
          setSessionToken(null);
          setUser(null);
          setLoading(false);
        }
      },
    );
    return () => {
      alive = false;
    };
  }, []);

  const login = useCallback(async (pin: string) => {
    setBusy(true);
    setError(null);
    try {
      const result = await authApi.login(pin);
      setSessionToken(result.access_token);
      setUser(result.user);
      return result.user;
    } catch (err) {
      let message = t("auth.loginFailed");
      if (err instanceof ApiError) {
        if (err.code === "INVALID_PIN") message = t("login.wrongPin");
        else if (err.code === "ACCOUNT_INACTIVE") message = t("auth.accountDisabled");
        else if (err.code === "TOO_MANY_ATTEMPTS") message = t("login.locked");
        else {
          // Keep the transport/server detail visible: on the PIN screen this is
          // the only place that reports why the login call failed.
          message = err.message;
          if (err.status > 0) message = `${message} (HTTP ${err.status} ${err.code})`;
        }
      }
      setError(message);
      throw err;
    } finally {
      setBusy(false);
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // The local session is cleared regardless; the server expiry is a backstop.
    } finally {
      setSessionToken(null);
      setUser(null);
    }
  }, []);

  const clearError = useCallback(() => setError(null), []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, loading, busy, error, login, logout, clearError }),
    [user, loading, busy, error, login, logout, clearError],
  );

  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthCtx);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
