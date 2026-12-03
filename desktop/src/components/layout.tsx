// App frame — sidebar navigation + topbar. Navigation is role-aware and Russian.
import { NavLink, Link, useNavigate } from "react-router-dom";
import {
  Armchair, ShoppingBasket, Boxes, Wallet, BarChart3, Settings, Coffee,
  Wifi, WifiOff, LogOut, LayoutDashboard, UtensilsCrossed, Building2,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Badge } from "./ui";
import { useApi } from "../lib/useApi";
import { api } from "../lib/api";
import { useConnection } from "../lib/connection";
import { useAuth } from "../auth/AuthContext";
import { t } from "../i18n";

/** Wall clock in the business timezone (Asia/Bishkek), independent of the PC's TZ. */
function useBusinessClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  // Convert to the business timezone via Intl, then read local parts.
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Bishkek",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      weekday: "short",
      hour12: false,
    })
      .formatToParts(now)
      .map((part) => [part.type, part.value]),
  );
  const months = t("date.months").split(",");
  const weekdays = t("date.weekdaysShort").split(",");
  const month = months[Number(parts.month) - 1] ?? "";
  const weekdaySource = new Date(`${parts.year}-${parts.month}-${parts.day}T12:00:00`);
  const weekday = weekdays[weekdaySource.getDay()] ?? "";
  return {
    time: `${parts.hour}:${parts.minute}`,
    date: `${weekday}, ${Number(parts.day)} ${month}`,
  };
}

export function ConnectionBanner() {
  const { state, refresh } = useConnection();
  if (state === "online") return null;
  return (
    <div className={`conn-banner conn-banner--${state}`} role="status">
      {state === "checking" ? <Wifi size={14} /> : <WifiOff size={14} />}
      <span>
        {state === "checking" ? t("conn.checking") : t("conn.offline")}
      </span>
      {state === "offline" && (
        <button type="button" className="link" onClick={refresh}>
          {t("conn.recheck")}
        </button>
      )}
    </div>
  );
}

type NavItem = { to: string; label: string; icon: typeof Coffee; end?: boolean };

// Built on demand: labels must follow the current UI language, not the
// language that happened to be active when the module was imported.
const ownerNav = (): NavItem[] => [
  { to: "/pos", label: t("nav.cash"), icon: ShoppingBasket },
  { to: "/tables", label: t("nav.orders"), icon: Armchair },
  { to: "/products", label: t("nav.menu"), icon: UtensilsCrossed },
  { to: "/inventory", label: t("nav.stock"), icon: Boxes },
  { to: "/cash", label: t("nav.finance"), icon: Wallet },
  { to: "/reports", label: t("nav.reports"), icon: BarChart3 },
  { to: "/settings", label: t("nav.settings"), icon: Settings },
];

const adminNav = (): NavItem[] => [
  { to: "/admin/dashboard", label: t("nav.admin"), icon: LayoutDashboard, end: true },
  { to: "/admin/dashboard", label: t("admin.cafes"), icon: Building2 },
];

export function Sidebar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const connection = useConnection();
  const shift = useApi(
    () => (user?.role === "cafe_owner" ? api.shifts.current() : Promise.resolve(null)),
    [user?.role],
  );
  const telegram = useApi(
    () => (user?.role === "cafe_owner" ? api.telegram.settings() : Promise.resolve(null)),
    [user?.role],
  );

  // Keep the shift indicator in step with the register without a full reload.
  useEffect(() => {
    const timer = window.setInterval(shift.reload, 60_000);
    return () => window.clearInterval(timer);
  }, [shift.reload]);
  const nav = user?.role === "admin" ? adminNav() : ownerNav();
  const brandTo = user?.role === "admin" ? "/admin/dashboard" : "/dashboard";

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const shiftOpen = shift.data?.status === "open";
  const shiftLabel = shift.data
    ? `${shiftOpen ? t("nav.shiftOpen") : t("nav.shiftClosed")}${shiftOpen ? ` · ${shift.data.opened_at.slice(11, 16)}` : ""}`
    : shift.loading
      ? t("nav.shiftChecking")
      : t("nav.shiftClosed");
  const serverLabel =
    connection.state === "online"
      ? t("nav.serverOnline")
      : connection.state === "offline"
        ? t("nav.serverOffline")
        : t("nav.serverChecking");
  const telegramLabel = telegram.data
    ? telegram.data.enabled && telegram.data.token_set
      ? t("nav.telegramOn")
      : t("nav.telegramOff")
    : t("nav.telegramUnset");

  return (
    <aside className="sidebar">
      <Link to={brandTo} className="sidebar__brand" style={{ textDecoration: "none" }}>
        <div className="sidebar__logo">
          <Coffee size={19} />
        </div>
        <div>
          <div className="sidebar__brand-name">{t("common.appName")}</div>
          <div className="sidebar__brand-sub">{t("common.tagline")}</div>
        </div>
      </Link>
      <nav className="sidebar__nav">
        {nav.map((n, index) => (
          <NavLink key={`${n.to}-${index}`} to={n.to} end={n.end} className="nav-item" title={n.label}>
            <n.icon size={19} strokeWidth={1.9} />
            <span className="nav-item__label">{n.label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="sidebar__footer">
        {user && (
          <div className="sidebar__user">
            <div>
              <div className="sidebar__user-name">{user.username}</div>
              <div className="sidebar__user-role">
                {user.role === "admin" ? t("nav.roleAdmin") : t("nav.roleOwner")}
              </div>
            </div>
            <button className="sidebar__logout" onClick={() => void handleLogout()} title={t("nav.logout")} aria-label={t("nav.logout")}>
              <LogOut size={15} />
            </button>
          </div>
        )}
        {user?.role !== "admin" && (
          <>
            <div className="sidebar__shift">
              <span className="sidebar__shift-dot" style={{ background: shiftOpen ? "var(--success)" : "var(--warning)" }} />
              <span>{shiftLabel}</span>
            </div>
            <div className="sidebar__shift" title={connection.lastCheck ? t("layout.lastCheck", { time: connection.lastCheck.toLocaleTimeString() }) : undefined}>
              <span
                className="sidebar__shift-dot"
                style={{ background: connection.state === "online" ? "var(--success)" : "var(--danger)" }}
              />
              <span>{serverLabel}</span>
            </div>
            <div className="sidebar__shift">
              <span
                className="sidebar__shift-dot"
                style={{ background: telegram.data?.enabled && telegram.data?.token_set ? "var(--success)" : "var(--charcoal-400)" }}
              />
              <span>{telegramLabel}</span>
            </div>
          </>
        )}
        <div className="sidebar__version">CafePOS v1.0.0</div>
      </div>
    </aside>
  );
}

export function Topbar({ title, crumb, actions }: { title: React.ReactNode; crumb?: string; actions?: React.ReactNode }) {
  const { state } = useConnection();
  const clock = useBusinessClock();
  return (
    <header className="topbar">
      {crumb && <span className="topbar__crumb">{crumb}</span>}
      <h1 className="topbar__title">{title}</h1>
      <div className="topbar__spacer" />
      {actions}
      <div
        className={`topbar__conn ${state === "offline" ? "topbar__conn--off" : ""}`}
        title={t("layout.connectionTitle")}
      >
        {state === "online" ? <Wifi size={14} /> : <WifiOff size={14} />}
        {state === "online" ? t("nav.serverOnline") : state === "offline" ? t("layout.serverOffline") : t("layout.checking")}
      </div>
      <div className="topbar__clock">
        <div className="topbar__time num">{clock.time}</div>
        <div className="topbar__date">{clock.date}</div>
      </div>
    </header>
  );
}

export function PageHead({ title, sub, actions }: { title: string; sub?: string; actions?: React.ReactNode }) {
  return (
    <div className="page-head">
      <div>
        <h2 className="page-head__title">{title}</h2>
        {sub && <div className="page-head__sub">{sub}</div>}
      </div>
      <div className="page-head__actions">{actions}</div>
    </div>
  );
}

export function ConnBadge({ online }: { online: boolean }) {
  return online ? (
    <Badge tone="success" dot="var(--success)">{t("nav.telegramOn")}</Badge>
  ) : (
    <Badge tone="warning" dot="var(--warning)">{t("nav.telegramOff")}</Badge>
  );
}
