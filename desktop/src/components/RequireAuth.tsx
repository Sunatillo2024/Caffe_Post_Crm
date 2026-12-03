// Route guard: no session → /login; wrong role → the user's own dashboard.
// The server enforces the same rules, so a crafted URL can't read protected data.

import React from "react";
import { Navigate } from "react-router-dom";
import { homePath, useAuth } from "../auth/AuthContext";
import type { Role } from "../lib/api";
import { t } from "../i18n";

export function RequireAuth({ role, children }: { role: Role; children: React.ReactNode }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="page">
        <div className="muted">{t("common.loading")}</div>
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== role) return <Navigate to={homePath(user.role)} replace />;
  return <>{children}</>;
}
