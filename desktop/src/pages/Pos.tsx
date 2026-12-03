import { useNavigate } from "react-router-dom";
import { ArrowRight, Clock, Plus, RefreshCw, ShoppingBasket, Wallet } from "lucide-react";
import { PageHead } from "../components/layout";
import { Card, Badge, Btn, Money, Empty } from "../components/ui";
import { useApi } from "../lib/useApi";
import { api } from "../lib/api";
import { formatDuration, formatMoney } from "../lib/format";
import { t } from "../i18n";

const minutesSince = (iso: string) => Math.max(1, Math.round((Date.now() - new Date(iso).getTime()) / 60000));

export default function Pos() {
  const navigate = useNavigate();
  const { data, error, loading, reload } = useApi(() => api.orders.list("active"), []);
  const shift = useApi(() => api.shifts.current(), []);

  const active = data ?? [];

  return (
    <div className="page">
      <PageHead
        title={t("nav.cash")}
        sub={t("tables.sub")}
        actions={
          <>
            <Btn variant="ghost" size="sm" onClick={() => { reload(); shift.reload(); }} disabled={loading}>
              <RefreshCw size={15} /> {t("common.refresh")}
            </Btn>
            <Btn variant="primary" onClick={() => navigate("/tables")}><Plus size={16} /> {t("products.new")}</Btn>
          </>
        }
      />

      <div className="stat-grid" style={{ gridTemplateColumns: "1.4fr 1fr 1fr" }}>
        <Card head={false} bodyClass="card__body">
          <div className="row" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
            <div>
              <div style={{ fontSize: 12, color: "var(--text-3)", fontWeight: 600 }}>{t("cash.shift")}</div>
              <div style={{ fontSize: 19, fontWeight: 700, marginTop: 2 }}>
                {shift.loading ? t("nav.shiftChecking") : shift.data ? t("cash.shiftOpen") : t("cash.shiftClosed")}
              </div>
              {shift.data && (
                <div className="muted" style={{ fontSize: 12.5 }}>
                  {t("cash.currentBalance")}: {formatMoney(shift.data.expected_closing_minor ?? shift.data.opening_balance_minor)}
                </div>
              )}
            </div>
            <Btn variant={shift.data ? "secondary" : "primary"} size="sm" onClick={() => navigate("/cash")}>
              <Wallet size={15} /> {shift.data ? t("nav.finance") : t("cash.openShift")}
            </Btn>
          </div>
        </Card>
        <Card head={false} bodyClass="card__body">
          <div style={{ fontSize: 12, color: "var(--text-3)", fontWeight: 600 }}>{t("dash.activeOrders")}</div>
          <div className="num" style={{ fontSize: 27, fontWeight: 700 }}>{active.length}</div>
        </Card>
        <Card head={false} bodyClass="card__body">
          <div style={{ fontSize: 12, color: "var(--text-3)", fontWeight: 600 }}>{t("common.total")}</div>
          <div className="num" style={{ fontSize: 27, fontWeight: 700 }}>
            {formatMoney(active.reduce((sum, o) => sum + (o.status === "awaiting_payment" ? o.outstanding_minor : o.total_minor), 0))}
          </div>
        </Card>
      </div>

      {error && (
        <Card head={false} bodyClass="card__body">
          <Empty title={t("dash.emptyOrders")} text={`${error.message}${error.code ? ` (${error.code})` : ""}`} />
        </Card>
      )}

      {!error && loading && <Card head={false} bodyClass="card__body"><div className="muted">{t("common.loading")}</div></Card>}

      {!error && !loading && (
        <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: 14 }}>
          {active.map((o) => (
            <Card key={o.id} head={false} bodyClass="card__body">
              <div className="col" style={{ gap: 11 }}>
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <div className="row" style={{ gap: 11 }}>
                    <div style={{ width: 40, height: 40, borderRadius: "var(--radius)", background: "var(--accent-soft)", color: "var(--accent-hover)", display: "grid", placeItems: "center", fontWeight: 700, fontSize: 17 }}>{o.table_number ?? "—"}</div>
                    <div>
                      <div style={{ fontWeight: 650 }}>{t("tables.table", { n: o.table_number ?? "—" })}</div>
                      <div className="muted" style={{ fontSize: 12 }}>{t("tables.items", { n: o.item_count })} · №{o.id}</div>
                    </div>
                  </div>
                  <Badge tone={o.status === "awaiting_payment" ? "danger" : "accent"}>
                    {o.status === "awaiting_payment" ? t("tables.paymentPending") : t("tables.occupied")}
                  </Badge>
                </div>
                <div className="row" style={{ justifyContent: "space-between", fontSize: 13, color: "var(--text-2)" }}>
                  <span className="row" style={{ gap: 5 }}><Clock size={13} /> {formatDuration(minutesSince(o.opened_at))}</span>
                  <span className="num" style={{ fontWeight: 700, fontSize: 17, color: "var(--text)" }}>
                    <Money minor={o.status === "awaiting_payment" ? o.outstanding_minor : o.total_minor} />
                  </span>
                </div>
                <Btn variant="primary" size="sm" block onClick={() => navigate(`/tables/${o.table_id}`)}>
                  <ShoppingBasket size={15} /> {t("common.open")} <ArrowRight size={14} style={{ marginLeft: "auto" }} />
                </Btn>
              </div>
            </Card>
          ))}
          {active.length === 0 && (
            <div style={{ gridColumn: "1 / -1" }}>
              <Card><Empty title={t("dash.emptyOrders")} text={t("dash.emptyOrdersText")} /></Card>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
