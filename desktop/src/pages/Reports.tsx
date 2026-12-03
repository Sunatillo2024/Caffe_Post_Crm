import { useMemo, useState } from "react";
import { TrendingUp, TrendingDown, Percent, Wallet, RefreshCw } from "lucide-react";
import { PageHead } from "../components/layout";
import { Card, Btn, Tabs, Badge, Money, Empty } from "../components/ui";
import { useApi } from "../lib/useApi";
import { api } from "../lib/api";
import { formatDate, formatMoney, formatQty } from "../lib/format";
import { t } from "../i18n";

const periodItems = () => [
  { id: "day", label: t("reports.daily") },
  { id: "week", label: t("reports.weekly") },
  { id: "month", label: t("reports.monthly") },
];

const typeItems = () => [
  { id: "overview", label: t("nav.dashboard") },
  { id: "products", label: t("nav.menu") },
  { id: "expenses", label: t("expenses.title") },
  { id: "cash", label: t("cash.title") },
  { id: "inventory", label: t("reports.stockFlow") },
];

const isoDay = (d: Date) => {
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
};

export default function Reports() {
  const [period, setPeriod] = useState("day");
  const [type, setType] = useState("overview");

  const { from, to } = useMemo(() => {
    const now = new Date();
    const today = isoDay(now);
    if (period === "day") return { from: today, to: today };
    if (period === "week") {
      const offset = (now.getDay() + 6) % 7;
      const monday = new Date(now);
      monday.setDate(now.getDate() - offset);
      return { from: isoDay(monday), to: today };
    }
    return { from: isoDay(new Date(now.getFullYear(), now.getMonth(), 1)), to: today };
  }, [period]);

  const summary = useApi(() => api.reports.summary(from, to), [from, to]);
  const products = useApi(() => (type === "products" ? api.reports.products(from, to) : Promise.resolve([])), [from, to, type]);
  const expenses = useApi(() => (type === "expenses" ? api.expenses.list(from, to, 200) : Promise.resolve([])), [from, to, type]);
  const cash = useApi(() => (type === "cash" ? api.reports.cash(from, to) : Promise.resolve([])), [from, to, type]);
  const stock = useApi(() => (type === "inventory" ? api.reports.inventory(from, to) : Promise.resolve([])), [from, to, type]);

  const reload = () => {
    summary.reload();
    products.reload();
    expenses.reload();
    cash.reload();
    stock.reload();
  };

  const s = summary.data;
  const loading = summary.loading || products.loading || expenses.loading || cash.loading || stock.loading;
  const avgOrder = s && s.orders_count > 0 ? Math.round(s.gross_sales_minor / s.orders_count) : 0;

  return (
    <div className="page">
      <PageHead
        title={t("reports.title")}
        sub={`${formatDate(from)} — ${formatDate(to)}`}
        actions={<Btn variant="secondary" onClick={reload} disabled={loading}><RefreshCw size={16} /> {t("common.refresh")}</Btn>}
      />

      <div className="row" style={{ marginBottom: 16, gap: 12, flexWrap: "wrap" }}>
        <Tabs items={periodItems()} value={period} onChange={setPeriod} />
        <div className="spacer" />
        <Tabs items={typeItems()} value={type} onChange={setType} />
      </div>

      {summary.error && (
        <Card head={false} bodyClass="card__body">
          <Empty title={t("reports.loadFailed")} text={`${summary.error.message} (${summary.error.code})`} />
        </Card>
      )}

      {!summary.error && loading && !s && <Card head={false} bodyClass="card__body"><div className="muted">{t("common.loading")}</div></Card>}

      {s && type === "overview" && (
        <>
          <div className="stat-grid">
            <div className="stat-card">
              <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--accent-soft)", color: "var(--accent)" }}><TrendingUp size={18} /></span>{t("reports.grossSales")}</div>
              <div className="stat-card__value num">{formatMoney(s.gross_sales_minor)}</div>
              <div style={{ fontSize: 12, color: "var(--text-3)" }}>{t("reports.orders")}: {s.orders_count} · {t("reports.avgOrder")}: {formatMoney(avgOrder)}</div>
            </div>
            <div className="stat-card">
              <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--warning-soft)", color: "var(--warning)" }}><Percent size={18} /></span>{t("reports.discounts")}</div>
              <div className="stat-card__value num" style={{ color: "var(--warning)" }}>{s.discounts_minor > 0 ? "−" : ""}{formatMoney(s.discounts_minor)}</div>
              <div style={{ fontSize: 12, color: "var(--text-3)" }}>{t("reports.refunds")}: {formatMoney(s.refunds_minor)}</div>
            </div>
            <div className="stat-card">
              <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--surface-2)", color: "var(--text-2)" }}><TrendingDown size={18} /></span>{t("reports.cogs")}</div>
              <div className="stat-card__value num">{formatMoney(s.cogs_minor)}</div>
              <div style={{ fontSize: 12, color: "var(--text-3)" }}>{t("reports.netSales")}: {formatMoney(s.net_sales_minor)}</div>
            </div>
            <div className="stat-card">
              <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--success-soft)", color: "var(--success)" }}><Wallet size={18} /></span>{t("reports.netProfit")}</div>
              <div className="stat-card__value num" style={{ color: "var(--success)" }}>{formatMoney(s.net_profit_minor)}</div>
              <div style={{ fontSize: 12, color: "var(--text-3)" }}>{t("reports.expenses")}: {formatMoney(s.expenses_minor)}</div>
            </div>
          </div>

          <div className="grid" style={{ gridTemplateColumns: "1.3fr 1fr", alignItems: "start" }}>
            <Card title={t("reports.netProfit")} sub={`${t("reports.grossSales")} → ${t("reports.netProfit")}`} bodyClass="card__body">
              <div className="col" style={{ gap: 8 }}>
                {[
                  { l: t("reports.grossSales"), v: s.gross_sales_minor, c: "var(--text)" },
                  { l: `− ${t("reports.discounts")}`, v: s.discounts_minor, c: "var(--warning)" },
                  { l: `− ${t("reports.refunds")}`, v: s.refunds_minor, c: "var(--warning)" },
                  { l: `= ${t("reports.netSales")}`, v: s.net_sales_minor, c: "var(--text)" },
                  { l: `− ${t("reports.cogs")}`, v: s.cogs_minor, c: "var(--danger)" },
                  { l: `= ${t("reports.grossProfit")}`, v: s.gross_profit_minor, c: "var(--success)" },
                  { l: `− ${t("reports.expenses")}`, v: s.expenses_minor, c: "var(--danger)" },
                  { l: `= ${t("reports.netProfit")}`, v: s.net_profit_minor, c: "var(--success)" },
                ].map((row) => (
                  <div key={row.l} className="row" style={{ justifyContent: "space-between", fontSize: 13.5 }}>
                    <span className="muted">{row.l}</span>
                    <span className="num" style={{ fontWeight: 700, color: row.c }}>{formatMoney(row.v)}</span>
                  </div>
                ))}
              </div>
            </Card>

            <Card title={t("reports.byMethod")} sub={t("reports.period")} bodyClass="card__body--flush">
              {s.payments_by_method.length === 0 ? (
                <Empty title={t("reports.methodsEmpty")} text={t("reports.empty")} />
              ) : (
                <table className="tbl tbl--sm">
                  <thead><tr><th>{t("dash.method")}</th><th className="num">{t("common.count")}</th><th className="num">{t("common.amount")}</th></tr></thead>
                  <tbody>
                    {s.payments_by_method.map((m) => (
                      <tr key={m.method_id}>
                        <td style={{ fontWeight: 600 }}>{m.method_name}</td>
                        <td className="num" style={{ textAlign: "right" }}>{m.count}</td>
                        <td className="num" style={{ textAlign: "right", fontWeight: 600 }}><Money minor={m.amount_minor} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              <div className="hint-row" style={{ padding: "10px 16px" }}>
                {s.orders_count} {t("reports.orders").toLowerCase()} · {s.receipts_count} {t("reports.receipts").toLowerCase()}
              </div>
            </Card>
          </div>
        </>
      )}

      {type === "products" && (
        <Card title={t("reports.topProducts")} sub={t("reports.period")} bodyClass="card__body--flush">
          {products.loading ? (
            <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
          ) : (products.data ?? []).length === 0 ? (
            <Empty title={t("reports.productsEmpty")} text={t("reports.empty")} />
          ) : (
            <table className="tbl">
              <thead><tr><th>{t("reports.product")}</th><th className="num">{t("reports.qty")}</th><th className="num">{t("reports.revenue")}</th><th className="num">{t("reports.cogs")}</th><th className="num">{t("reports.profit")}</th><th className="num">%</th></tr></thead>
              <tbody>
                {(products.data ?? []).map((p) => (
                  <tr key={p.name}>
                    <td style={{ fontWeight: 600 }}>{p.name}</td>
                    <td className="num" style={{ textAlign: "right" }}>{formatQty(p.qty_milli)}</td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 600 }}>{formatMoney(p.revenue_minor)}</td>
                    <td className="num" style={{ textAlign: "right", color: "var(--text-2)" }}>{formatMoney(p.cogs_minor)}</td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 700, color: "var(--success)" }}>{formatMoney(p.profit_minor)}</td>
                    <td className="num" style={{ textAlign: "right" }}>
                      <Badge tone={p.revenue_minor > 0 && p.profit_minor / p.revenue_minor > 0.5 ? "success" : "warning"}>
                        {p.revenue_minor > 0 ? Math.round((p.profit_minor / p.revenue_minor) * 100) : 0}%
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      )}

      {type === "expenses" && (
        <Card title={t("expenses.title")} sub={t("reports.period")} bodyClass="card__body--flush">
          {expenses.loading ? (
            <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
          ) : (expenses.data ?? []).length === 0 ? (
            <Empty title={t("expenses.empty")} text={t("reports.empty")} />
          ) : (
            <>
              <table className="tbl">
                <thead><tr><th>{t("common.date")}</th><th>{t("common.category")}</th><th>{t("expenses.description")}</th><th>{t("expenses.method")}</th><th className="num">{t("common.amount")}</th></tr></thead>
                <tbody>
                  {(expenses.data ?? []).map((e) => (
                    <tr key={e.id}>
                      <td className="num">{formatDate(e.paid_at)}</td>
                      <td style={{ fontWeight: 600 }}>{e.category_name}</td>
                      <td className="muted">{e.description ?? "—"}</td>
                      <td><Badge tone={e.method === "cash" ? "success" : "info"}>{e.method === "cash" ? t("expenses.cash") : e.method === "card" ? t("expenses.card") : t("expenses.other")}</Badge></td>
                      <td className="num" style={{ textAlign: "right", fontWeight: 600 }}><Money minor={e.amount_minor} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="hint-row" style={{ padding: "10px 16px" }}>
                {t("common.total")}: {formatMoney((expenses.data ?? []).reduce((sum, e) => sum + e.amount_minor, 0))}
              </div>
            </>
          )}
        </Card>
      )}

      {type === "inventory" && (
        <Card title={t("reports.stockFlow")} sub={t("reports.period")} bodyClass="card__body--flush">
          {stock.loading ? (
            <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
          ) : (stock.data ?? []).length === 0 ? (
            <Empty title={t("reports.stockFlow")} text={t("reports.stockEmpty")} />
          ) : (
            <>
              <table className="tbl">
                <thead><tr><th>{t("reports.product")}</th><th>{t("reports.unit")}</th><th className="num">{t("reports.stockReceived")}</th><th className="num">{t("reports.stockIssued")}</th><th className="num">{t("reports.stockBalance")}</th><th className="num">{t("reports.stockValue")}</th></tr></thead>
                <tbody>
                  {(stock.data ?? []).map((row) => (
                    <tr key={row.product_id}>
                      <td style={{ fontWeight: 600 }}>{row.name}</td>
                      <td className="muted">{row.unit}</td>
                      <td className="num" style={{ textAlign: "right", color: "var(--success)" }}>{row.received_milli ? `+${formatQty(row.received_milli)}` : "—"}</td>
                      <td className="num" style={{ textAlign: "right", color: "var(--danger)" }}>{row.issued_milli ? `−${formatQty(row.issued_milli)}` : "—"}</td>
                      <td className="num" style={{ textAlign: "right", fontWeight: 700 }}>{formatQty(row.balance_milli)}</td>
                      <td className="num" style={{ textAlign: "right" }}><Money minor={row.value_minor} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="hint-row" style={{ padding: "10px 16px" }}>
                {t("reports.stockValue")}: {formatMoney((stock.data ?? []).reduce((sum, row) => sum + row.value_minor, 0))}
              </div>
            </>
          )}
        </Card>
      )}

      {type === "cash" && (
        <Card title={t("reports.cashRecon")} sub={t("reports.period")} bodyClass="card__body--flush">
          {cash.loading ? (
            <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
          ) : (cash.data ?? []).length === 0 ? (
            <Empty title={t("reports.cashEmpty")} text={t("reports.empty")} />
          ) : (
            <table className="tbl">
              <thead><tr><th>{t("common.date")}</th><th>{t("common.status")}</th><th className="num">{t("reports.inflows")}</th><th className="num">{t("reports.outflows")}</th><th className="num">{t("reports.expected")}</th><th className="num">{t("reports.counted")}</th><th className="num">{t("reports.difference")}</th></tr></thead>
              <tbody>
                {(cash.data ?? []).map((row) => (
                  <tr key={row.shift_id}>
                    <td style={{ fontWeight: 600 }}>{row.business_date.split("-").reverse().join(".")}</td>
                    <td><Badge tone={row.status === "open" ? "success" : "neutral"}>{row.status === "open" ? t("cash.shiftOpen") : t("cash.shiftClosed")}</Badge></td>
                    <td className="num" style={{ textAlign: "right", color: "var(--success)" }}>+{formatMoney(row.payments_in_minor)}</td>
                    <td className="num" style={{ textAlign: "right", color: "var(--danger)" }}>{row.expenses_out_minor + row.refunds_out_minor > 0 ? "−" : ""}{formatMoney(row.expenses_out_minor + row.refunds_out_minor)}</td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 600 }}>{formatMoney(row.expected_minor)}</td>
                    <td className="num" style={{ textAlign: "right" }}>{row.counted_minor != null ? formatMoney(row.counted_minor) : "—"}</td>
                    <td className="num" style={{ textAlign: "right" }}>
                      {row.difference_minor != null ? (
                        <Badge tone={row.difference_minor === 0 ? "success" : "warning"}>
                          {row.difference_minor > 0 ? "+" : ""}{formatMoney(row.difference_minor)}
                        </Badge>
                      ) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      )}
    </div>
  );
}
