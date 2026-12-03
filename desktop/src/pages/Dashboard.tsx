import { Link } from "react-router-dom";
import { Armchair, CircleDollarSign, Clock, ReceiptText, TrendingUp, AlertTriangle, ChevronRight } from "lucide-react";
import { Card, Badge, Money, Empty, Btn } from "../components/ui";
import { PageHead } from "../components/layout";
import { useApi } from "../lib/useApi";
import { api } from "../lib/api";
import { formatDate, formatDuration, formatDateTime, formatQty, formatMoney, todayLabel } from "../lib/format";
import { t } from "../i18n";

const minutesSince = (iso: string) => Math.max(1, Math.round((Date.now() - new Date(iso).getTime()) / 60000));

const movementLabel = (): Record<string, string> => ({
  opening: t("cash.mvOpening"),
  payment: t("cash.mvPayment"),
  refund: t("cash.mvRefund"),
  change_given: t("cash.mvChange"),
  expense: t("cash.mvExpense"),
  adjustment_in: t("cash.mvAdjustIn"),
  adjustment_out: t("cash.mvAdjustOut"),
});

export default function Dashboard() {
  const { data, error, loading, reload } = useApi(async () => {
    const dashboard = await api.dashboard.get();
    const today = dashboard.today.business_date;
    const summary = await api.reports.summary(today, today).catch(() => null);
    return { dashboard, summary };
  }, []);

  if (error) {
    return (
      <div className="page">
        <PageHead title={t("dash.title")} sub={todayLabel()} />
        <Card head={false} bodyClass="card__body">
          <Empty title={t("dash.loadFailed")} text={`${error.message}${error.code ? ` (${error.code})` : ""}`} />
          <div className="row" style={{ justifyContent: "center" }}><Btn variant="secondary" onClick={reload}>{t("common.retry")}</Btn></div>
        </Card>
      </div>
    );
  }

  if (loading || !data) {
    return <div className="page"><Card head={false} bodyClass="card__body"><div className="muted">{t("common.loading")}</div></Card></div>;
  }

  const { dashboard: d, summary } = data;
  const cashTotal = summary?.payments_by_method.find((m) => m.kind === "cash")?.amount_minor ?? 0;
  const cardTotal = summary?.payments_by_method.find((m) => m.kind !== "cash")?.amount_minor ?? 0;
  const avgOrder = d.orders_today > 0 ? Math.round(d.today.gross_sales_minor / d.orders_today) : 0;

  const stats = [
    { label: t("dash.todayRevenue"), value: formatMoney(d.today.gross_sales_minor), icon: <CircleDollarSign size={19} />, tone: "var(--accent)", bg: "var(--accent-soft)", foot: formatDate(d.today.business_date) },
    { label: t("dash.ordersToday"), value: String(d.orders_today), icon: <ReceiptText size={19} />, tone: "var(--info)", bg: "var(--info-soft)", foot: `${t("dash.avgOrder")}: ${formatMoney(avgOrder)}` },
    { label: t("dash.cashCard"), value: `${formatMoney(cashTotal)} / ${formatMoney(cardTotal)}`, icon: <TrendingUp size={19} />, tone: "var(--success)", bg: "var(--success-soft)", foot: `${t("common.cash")} / ${t("common.card")}` },
    { label: t("dash.activeShift"), value: d.shift ? t("common.open") : t("dash.noShift"), icon: <Armchair size={19} />, tone: "var(--warning)", bg: "var(--warning-soft)", foot: d.shift ? `${t("dash.expectedCash")}: ${formatMoney(d.expected_balance_minor)}` : t("cash.noShiftText") },
  ];

  return (
    <div className="page">
      <PageHead title={t("dash.title")} sub={`${todayLabel()} · ${t("dash.todayRevenue")}`} />
      <div className="stat-grid">
        {stats.map((s) => (
          <div className="stat-card" key={s.label}>
            <div className="stat-card__label">
              <span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: s.bg, color: s.tone }}>{s.icon}</span>
              <span>{s.label}</span>
            </div>
            <div className="stat-card__value num" style={{ fontSize: 20 }}>{s.value}</div>
            <div style={{ fontSize: 12, color: "var(--text-3)" }}>{s.foot}</div>
          </div>
        ))}
      </div>

      <div className="grid" style={{ gridTemplateColumns: "1fr 1.4fr", marginBottom: 16 }}>
        <Card
          title={t("dash.activeOrders")}
          sub={`${d.active_orders.length}`}
          actions={<Link to="/tables" className="link">{t("tables.title")}</Link>}
          bodyClass="card__body--flush"
        >
          {d.active_orders.length === 0 ? (
            <Empty title={t("dash.emptyOrders")} text={t("dash.emptyOrdersText")} />
          ) : (
            <table className="tbl tbl--sm">
              <tbody>
                {d.active_orders.map((o) => (
                  <tr key={o.id}>
                    <td style={{ width: 44 }}>
                      <Badge tone={o.status === "awaiting_payment" ? "danger" : "accent"}>{o.table_number ?? "—"}</Badge>
                    </td>
                    <td>
                      <div style={{ display: "flex", alignItems: "center", gap: 6, color: "var(--text-2)", fontSize: 13 }}>
                        <Clock size={13} />
                        {formatDuration(minutesSince(o.opened_at))}
                      </div>
                    </td>
                    <td className="muted">{t("tables.items", { n: o.item_count })}</td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 600 }}>
                      <Money minor={o.total_minor} />
                    </td>
                    <td style={{ width: 34 }}>
                      <Link to={`/tables/${o.table_id}`} aria-label={t("common.open")}><ChevronRight size={16} style={{ color: "var(--text-3)" }} /></Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <Card title={t("dash.recentPayments")} sub={d.today.business_date} bodyClass="card__body--flush">
          {d.recent_payments.length === 0 ? (
            <Empty title={t("dash.emptyPayments")} text={t("dash.emptyPaymentsText")} />
          ) : (
            <table className="tbl tbl--sm">
              <thead>
                <tr><th>{t("dash.time")}</th><th>{t("dash.tables")}</th><th>{t("dash.receipt")}</th><th>{t("dash.method")}</th><th className="num">{t("common.amount")}</th></tr>
              </thead>
              <tbody>
                {d.recent_payments.map((p) => (
                  <tr key={p.id}>
                    <td className="num">{formatDateTime(p.created_at)}</td>
                    <td style={{ fontWeight: 600 }}>{p.table_number ?? "—"}</td>
                    <td className="muted">№{p.receipt_number}</td>
                    <td><Badge tone="neutral">{p.method_name}</Badge></td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 600 }}><Money minor={p.amount_minor} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "1fr 1.2fr" }}>
        <Card
          title={t("dash.lowStock")}
          actions={<Link to="/inventory" className="link">{t("inventory.title")}</Link>}
          bodyClass="card__body--flush"
        >
          {d.low_stock.length === 0 ? (
            <Empty title={t("dash.emptyLowStock")} text={t("dash.emptyLowStockText")} />
          ) : (
            <table className="tbl tbl--sm">
              <thead><tr><th>{t("inventory.product")}</th><th className="num">{t("dash.stock")}</th><th className="num">{t("dash.min")}</th></tr></thead>
              <tbody>
                {d.low_stock.map((l) => (
                  <tr key={l.product_id}>
                    <td>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                        <AlertTriangle size={14} style={{ color: "var(--warning)" }} />
                        {l.name}
                      </span>
                    </td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 600, color: "var(--danger)" }}>{formatQty(l.qty_milli)} {l.unit}</td>
                    <td className="num" style={{ textAlign: "right" }}>{formatQty(l.min_stock_milli ?? 0)} {l.unit}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <Card
          title={t("cash.shift")}
          sub={d.shift ? `${t("cash.shiftOpen")} · ${formatDate(d.shift.opened_at)}` : t("cash.shiftClosed")}
          actions={<Link to="/cash" className="link">{t("nav.finance")}</Link>}
          bodyClass="card__body--flush"
        >
          {d.movements.length === 0 ? (
            <Empty title={t("cash.movements")} text={t("cash.noShiftText")} />
          ) : (
            <table className="tbl tbl--sm">
              <tbody>
                {d.movements.slice(0, 6).map((m) => (
                  <tr key={m.id}>
                    <td className="num" style={{ width: 52 }}>{formatDateTime(m.created_at)}</td>
                    <td className="muted" style={{ fontSize: 13 }}>{movementLabel()[m.type] ?? m.type}</td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 600, color: m.amount_minor < 0 ? "var(--danger)" : "var(--text)" }}>
                      {m.amount_minor < 0 ? "−" : "+"}<Money minor={Math.abs(m.amount_minor)} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </div>
  );
}
