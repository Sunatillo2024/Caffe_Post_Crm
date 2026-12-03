import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDownToLine, Boxes, RefreshCw, TrendingDown } from "lucide-react";
import { PageHead } from "../components/layout";
import { Card, Btn, Badge, Tabs, Money, SearchBox, Empty } from "../components/ui";
import { useApi } from "../lib/useApi";
import { api } from "../lib/api";
import { formatDate, formatMoney, formatQty } from "../lib/format";
import { t } from "../i18n";

const movementLabels = (): Record<string, string> => ({
  opening: t("inventory.typeOpening"),
  purchase: t("inventory.mvPurchase"),
  sale: t("inventory.mvSale"),
  consumption: t("inventory.mvConsumption"),
  sale_return: t("inventory.mvSaleReturn"),
  adjustment_in: t("inventory.mvAdjustIn"),
  adjustment_out: t("inventory.mvAdjustOut"),
  waste: t("inventory.mvWaste"),
});

export default function Inventory() {
  const [tab, setTab] = useState("levels");
  const [q, setQ] = useState("");
  const levels = useApi(() => api.inventory.levels(), []);
  const movements = useApi(() => api.inventory.movements(100), []);

  const rows = levels.data ?? [];
  const list = rows.filter((r) => r.name.toLowerCase().includes(q.trim().toLowerCase()));
  const lowCount = rows.filter((r) => r.is_low).length;
  const valuation = rows.reduce((sum, r) => sum + r.value_minor, 0);

  const reload = () => {
    levels.reload();
    movements.reload();
  };

  return (
    <div className="page">
      <PageHead
        title={t("inventory.title")}
        sub={t("inventory.levels")}
        actions={<>
          <Btn variant="secondary" onClick={reload} disabled={levels.loading || movements.loading}><RefreshCw size={15} /> {t("common.refresh")}</Btn>
          <Link to="/inventory/stock-in"><Btn variant="primary"><ArrowDownToLine size={16} /> {t("inventory.purchase")}</Btn></Link>
        </>}
      />

      {levels.error && (
        <Card head={false} bodyClass="card__body">
          <Empty title={t("inventory.loadFailed")} text={`${levels.error.message}${levels.error.code ? ` (${levels.error.code})` : ""}`} />
        </Card>
      )}

      <div className="stat-grid" style={{ gridTemplateColumns: "repeat(3, minmax(0,1fr))" }}>
        <div className="stat-card">
          <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--info-soft)", color: "var(--info)" }}><Boxes size={18} /></span>{t("inventory.value")}</div>
          <div className="stat-card__value num" style={{ fontSize: 22 }}>{formatMoney(valuation)}</div>
          <div style={{ fontSize: 12, color: "var(--text-3)" }}>{t("inventory.avgCost")}</div>
        </div>
        <div className="stat-card">
          <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--warning-soft)", color: "var(--warning)" }}><TrendingDown size={18} /></span>{t("dash.lowStock")}</div>
          <div className="stat-card__value num">{lowCount}</div>
          <div style={{ fontSize: 12, color: "var(--text-3)" }}>{t("inventory.low")}</div>
        </div>
        <div className="stat-card">
          <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--success-soft)", color: "var(--success)" }}><ArrowDownToLine size={18} /></span>{t("inventory.levels")}</div>
          <div className="stat-card__value num">{rows.length}</div>
          <div style={{ fontSize: 12, color: "var(--text-3)" }}>{t("common.count")}</div>
        </div>
      </div>

      <div className="row" style={{ marginBottom: 14, gap: 12, flexWrap: "wrap" }}>
        <Tabs
          items={[{ id: "levels", label: t("inventory.levels") }, { id: "moves", label: t("inventory.movements") }]}
          value={tab}
          onChange={setTab}
        />
        <div className="spacer" />
        <SearchBox placeholder={t("common.search")} style={{ width: 280 }} value={q} onChange={(e) => setQ(e.target.value)} />
      </div>

      {tab === "levels" ? (
        <Card head={false} bodyClass="card__body--flush">
          {levels.loading ? (
            <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
          ) : rows.length === 0 ? (
            <Empty title={t("inventory.empty")} text={t("inventory.emptyText")} />
          ) : (
            <table className="tbl">
              <thead>
                <tr><th>{t("inventory.product")}</th><th>{t("common.unit")}</th><th className="num">{t("inventory.qty")}</th><th className="num">{t("inventory.min")}</th><th className="num">{t("inventory.avgCost")}</th><th className="num">{t("inventory.value")}</th><th>{t("common.status")}</th></tr>
              </thead>
              <tbody>
                {list.map((r) => (
                  <tr key={r.product_id}>
                    <td style={{ fontWeight: 600 }}>{r.name}</td>
                    <td className="muted">{r.unit}</td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 700, color: r.is_low ? "var(--danger)" : "var(--text)" }}>{formatQty(r.qty_milli)}</td>
                    <td className="num" style={{ textAlign: "right" }}>{r.min_stock_milli != null ? formatQty(r.min_stock_milli) : "—"}</td>
                    <td className="num" style={{ textAlign: "right" }}><Money minor={r.avg_cost_minor} /></td>
                    <td className="num" style={{ textAlign: "right" }}><Money minor={r.value_minor} /></td>
                    <td><Badge tone={r.is_low ? "danger" : "success"}>{r.is_low ? t("inventory.low") : t("inventory.ok")}</Badge></td>
                  </tr>
                ))}
                {list.length === 0 && (
                  <tr><td colSpan={7}><div className="muted" style={{ padding: 16 }}>{t("products.notFound", { q })}</div></td></tr>
                )}
              </tbody>
            </table>
          )}
        </Card>
      ) : (
        <Card head={false} bodyClass="card__body--flush">
          {movements.loading ? (
            <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
          ) : (movements.data ?? []).length === 0 ? (
            <Empty title={t("inventory.movements")} text={t("inventory.emptyText")} />
          ) : (
            <table className="tbl">
              <thead><tr><th>{t("common.date")}</th><th>{t("inventory.product")}</th><th>{t("inventory.movementType")}</th><th>{t("common.note")}</th><th className="num">{t("common.amount")}</th></tr></thead>
              <tbody>
                {(movements.data ?? []).map((m) => (
                  <tr key={m.id}>
                    <td className="num">{formatDate(m.created_at)}</td>
                    <td style={{ fontWeight: 600 }}>{m.product_name}</td>
                    <td><Badge tone={m.type === "purchase" ? "success" : m.type === "sale" || m.type === "consumption" ? "info" : "warning"}>{movementLabels()[m.type] ?? m.type}</Badge></td>
                    <td className="muted">{m.reason ?? m.created_by}</td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 600, color: m.qty_delta_milli < 0 ? "var(--danger)" : "var(--success)" }}>
                      {m.qty_delta_milli > 0 ? "+" : ""}{formatQty(m.qty_delta_milli)}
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
