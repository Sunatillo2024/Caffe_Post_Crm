import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Clock, Plus, Receipt, RotateCcw, Trash2, Ban, BadgePercent } from "lucide-react";
import { Card, Btn, Badge, Modal, Stepper, Input, Field, Money, Empty } from "../components/ui";
import { useToast } from "../lib/toast";
import { api, ApiError, type Order, type Table } from "../lib/api";
import { formatDuration, formatMoney, formatQty } from "../lib/format";
import { t } from "../i18n";

const minutesSince = (iso: string) => Math.max(1, Math.round((Date.now() - new Date(iso).getTime()) / 60000));

const asError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", t("common.error"));

export default function TableOrder() {
  const { id } = useParams();
  const tableId = Number(id);
  const navigate = useNavigate();
  const { toast } = useToast();

  const [table, setTable] = useState<Table | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  const [voidTarget, setVoidTarget] = useState<number | null>(null);
  const [voidReason, setVoidReason] = useState("");
  const [discountOpen, setDiscountOpen] = useState(false);
  const [discountAmount, setDiscountAmount] = useState("50");
  const [discountReason, setDiscountReason] = useState("");
  const [discountPin, setDiscountPin] = useState("");
  const [pinRequired, setPinRequired] = useState(false);
  const [pinError, setPinError] = useState<string | null>(null);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("");

  const load = useCallback(async () => {
    try {
      const current = await api.tables.get(tableId);
      setTable(current);
      setOrder(current.active_order_id ? await api.orders.get(current.active_order_id) : null);
      setError(null);
    } catch (err) {
      setError(asError(err));
    } finally {
      setLoading(false);
    }
  }, [tableId]);

  useEffect(() => {
    void load();
  }, [load]);

  const run = async (action: () => Promise<Order>, success?: string) => {
    setBusy(true);
    try {
      const updated = await action();
      setOrder(updated);
      if (success) toast("success", success);
      await load();
      return updated;
    } catch (err) {
      toast("error", asError(err).message);
      return null;
    } finally {
      setBusy(false);
    }
  };

  const openOrder = async () => {
    setBusy(true);
    try {
      const created = await api.orders.open(tableId);
      toast("success", t("tables.openedOrder", { id: created.id }));
      await load();
    } catch (err) {
      const apiErr = asError(err);
      toast("error", apiErr.message);
      if (apiErr.code === "NO_OPEN_SHIFT") navigate("/cash");
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return <div className="page"><Card head={false} bodyClass="card__body"><div className="muted">{t("common.loading")}</div></Card></div>;
  }

  if (error || !table) {
    return (
      <div className="page">
        <Card><Empty title={t("common.error")} text={error?.message ?? t("tables.empty")} /></Card>
      </div>
    );
  }

  if (!order) {
    return (
      <div className="page">
        <div className="row" style={{ marginBottom: 16 }}>
          <Btn variant="ghost" size="sm" onClick={() => navigate("/tables")}><ArrowLeft size={15} /> {t("tables.title")}</Btn>
          <span style={{ fontSize: 20, fontWeight: 700 }}>{t("tables.table", { n: table.number })}</span>
        </div>
        <Card>
          <Empty title={t("order.noOpen")} text={t("order.noOpenText")} />
          <div className="row" style={{ justifyContent: "center" }}>
            <Btn variant="primary" onClick={() => void openOrder()} disabled={busy}>
              <Plus size={16} /> {t("order.openOrder")}
            </Btn>
          </div>
        </Card>
      </div>
    );
  }

  const activeItems = order.items.filter((i) => i.status === "active");
  const subtotal = order.subtotal_minor;
  const total = order.total_minor;
  const outstanding = order.outstanding_minor;

  const setQty = (itemId: number, qtyMilli: number) => {
    void run(() => api.orders.setQty(order.id, itemId, qtyMilli));
  };

  const confirmVoid = async () => {
    if (!voidReason.trim() || voidTarget == null) return;
    const updated = await run(
      () => api.orders.voidItem(order.id, voidTarget, voidReason.trim()),
      t("order.voidSuccess"),
    );
    if (updated) {
      setVoidTarget(null);
      setVoidReason("");
    }
  };

  // The server enforces the discount PIN; the UI asks for it only when the
  // configured setting says a PIN exists.
  const openDiscount = async () => {
    setDiscountPin("");
    setPinError(null);
    try {
      const pos = await api.settings.get("pos");
      setPinRequired(Boolean(pos.discount_pin_enabled && pos.pin_set));
    } catch {
      setPinRequired(false);
    }
    setDiscountOpen(true);
  };

  const applyDiscount = async () => {
    const amt = Math.round(parseFloat(discountAmount.replace(",", ".")) * 100) || 0;
    if (amt <= 0) {
      setPinError(t("cash.needAmount"));
      return;
    }
    if (pinRequired && discountPin.trim().length < 4) {
      setPinError(t("order.discountPin"));
      return;
    }
    setPinError(null);
    const updated = await run(
      () =>
        api.orders.discount(
          order.id,
          amt,
          discountReason.trim() || t("common.discount"),
          pinRequired ? discountPin.trim() : undefined,
        ),
      t("common.saved"),
    );
    if (updated) {
      setDiscountOpen(false);
      setDiscountPin("");
    }
  };

  const confirmCancel = async () => {
    if (!cancelReason.trim()) return;
    const updated = await run(
      () => api.orders.cancel(order.id, cancelReason.trim()),
      t("order.cancelOrder"),
    );
    if (updated) navigate("/tables");
  };

  const requestBill = async () => {
    const updated = await run(() => api.orders.bill(order.id));
    if (updated) navigate(`/tables/${table.id}/checkout`);
  };

  return (
    <div className="page">
      <div className="row" style={{ marginBottom: 16, flexWrap: "wrap" }}>
        <Btn variant="ghost" size="sm" onClick={() => navigate("/tables")}><ArrowLeft size={15} /> {t("tables.title")}</Btn>
        <div className="row" style={{ gap: 10 }}>
          <span style={{ fontSize: 20, fontWeight: 700 }}>{t("tables.table", { n: table.number })}</span>
          <Badge tone={order.status === "awaiting_payment" ? "danger" : "accent"}>
            {order.status === "awaiting_payment" ? t("tables.paymentPending") : t("tables.occupied")}
          </Badge>
          <span className="muted" style={{ fontSize: 12.5 }}>№{order.id}</span>
        </div>
        <span className="row" style={{ gap: 6, color: "var(--text-2)", fontSize: 13 }}>
          <Clock size={14} /> {t("order.openedAgo", { time: formatDuration(minutesSince(order.opened_at)) })}
        </span>
        <div className="spacer" />
      </div>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1fr) 360px", alignItems: "start" }}>
        <Card
          title={`${t("order.items")} — ${t("order.itemsCount", { n: activeItems.length })}`}
          sub={t("order.changeQty")}
          actions={
            <Btn variant="primary" size="sm" onClick={() => navigate(`/tables/${table.id}/select`)} disabled={order.status !== "open"}>
              <Plus size={15} /> {t("order.addProduct")}
            </Btn>
          }
          bodyClass="card__body--flush"
        >
          {order.items.length === 0 ? (
            <Empty title={t("order.empty")} text={t("order.emptyText")} />
          ) : (
            <table className="tbl">
              <thead>
                <tr>
                  <th>{t("common.name")}</th>
                  <th className="num">{t("common.price")}</th>
                  <th style={{ width: 150, textAlign: "center" }}>{t("common.quantity")}</th>
                  <th className="num">{t("common.amount")}</th>
                  <th style={{ width: 90 }} />
                </tr>
              </thead>
              <tbody>
                {order.items.map((item) => {
                  const voided = item.status === "voided";
                  return (
                    <tr key={item.id} style={voided ? { opacity: 0.45 } : undefined}>
                      <td>
                        <div style={{ fontWeight: 600, textDecoration: voided ? "line-through" : "none" }}>{item.name}</div>
                        {item.note && <div className="muted" style={{ fontSize: 12 }}>{t("common.note")}: {item.note}</div>}
                        {voided && <Badge tone="neutral">{t("order.cancelledItem")}{item.void_reason ? ` · ${item.void_reason}` : ""}</Badge>}
                      </td>
                      <td className="num" style={{ textAlign: "right" }}>{formatMoney(item.unit_price_minor)}</td>
                      <td style={{ textAlign: "center" }}>
                        {voided ? (
                          <span className="muted">{formatQty(item.qty_milli)}</span>
                        ) : (
                          <Stepper
                            value={formatQty(item.qty_milli)}
                            onDec={() => setQty(item.id, Math.max(1000, item.qty_milli - 1000))}
                            onInc={() => setQty(item.id, item.qty_milli + 1000)}
                            decDisabled={busy || item.qty_milli <= 1000}
                          />
                        )}
                      </td>
                      <td className="num" style={{ textAlign: "right", fontWeight: 600 }}>
                        <Money minor={item.line_total_minor} />
                      </td>
                      <td style={{ textAlign: "right" }}>
                        {voided ? (
                          <Btn variant="ghost" size="sm" disabled={busy} onClick={() => void run(() => api.orders.restoreItem(order.id, item.id))}><RotateCcw size={14} /> {t("order.restore")}</Btn>
                        ) : (
                          <Btn variant="danger-soft" size="sm" disabled={busy} onClick={() => setVoidTarget(item.id)} aria-label={t("order.voidItem")}><Trash2 size={14} /></Btn>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </Card>

        <Card title={t("order.bill")} bodyClass="card__body">
          <div className="col" style={{ gap: 10 }}>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <span className="muted">{t("order.productsTotal")}</span>
              <span className="num" style={{ fontWeight: 600 }}><Money minor={subtotal} /></span>
            </div>
            {order.discount_minor > 0 && (
              <div className="row" style={{ justifyContent: "space-between", color: "var(--danger)" }}>
                <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <BadgePercent size={14} /> {t("common.discount")}
                  <span className="muted">({order.discount_reason})</span>
                </span>
                <span className="num" style={{ fontWeight: 600 }}>−<Money minor={order.discount_minor} /></span>
              </div>
            )}
            {outstanding < total && (
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span className="muted">{t("common.paid")}</span>
                <span className="num">−<Money minor={total - outstanding} /></span>
              </div>
            )}
            <hr className="divider" style={{ margin: "6px 0" }} />
            <div className="row" style={{ justifyContent: "space-between", alignItems: "baseline" }}>
              <span style={{ fontWeight: 700, fontSize: 15 }}>{outstanding < total ? t("common.remaining") : t("common.total")}</span>
              <span style={{ fontWeight: 700, fontSize: 25 }} className="num">
                <Money minor={outstanding} />
              </span>
            </div>

            {order.discount_minor > 0 ? (
              <Btn variant="ghost" size="sm" disabled={busy || order.status !== "open"} onClick={() => void run(() => api.orders.clearDiscount(order.id), t("common.saved"))}>{t("order.removeDiscount")}</Btn>
            ) : (
              <Btn variant="ghost" size="sm" disabled={busy || order.status !== "open" || activeItems.length === 0} onClick={() => void openDiscount()}><BadgePercent size={14} /> {t("order.applyDiscount")}</Btn>
            )}

            {order.status === "open" ? (
              <Btn variant="primary" size="lg" disabled={busy || activeItems.length === 0} onClick={() => void requestBill()}>
                <Receipt size={17} /> {t("order.requestBill")}
              </Btn>
            ) : (
              <div className="col" style={{ gap: 8 }}>
                <Btn variant="primary" size="lg" disabled={busy} onClick={() => navigate(`/tables/${table.id}/checkout`)}><Receipt size={17} /> {t("order.goToPayment")}</Btn>
                <Btn variant="secondary" size="sm" disabled={busy} onClick={() => void run(() => api.orders.resume(order.id), t("common.saved"))}><RotateCcw size={14} /> {t("order.backToOrder")}</Btn>
              </div>
            )}
            <Btn variant="danger-soft" size="sm" disabled={busy} onClick={() => setCancelOpen(true)}><Ban size={14} /> {t("order.cancelOrder")}</Btn>
          </div>
        </Card>
      </div>

      {voidTarget != null && (
        <Modal
          title={t("order.voidItem")}
          onClose={() => setVoidTarget(null)}
          foot={<>
            <Btn variant="secondary" onClick={() => setVoidTarget(null)}>{t("common.close")}</Btn>
            <Btn variant="danger" onClick={() => void confirmVoid()} disabled={!voidReason.trim() || busy}>{t("common.confirm")}</Btn>
          </>}
        >
          <div className="col" style={{ gap: 14 }}>
            <p className="muted">{t("order.voidReason")}</p>
            <Field label={t("common.reason")} required>
              <Input value={voidReason} onChange={(e) => setVoidReason(e.target.value)} placeholder={t("order.voidReasonPh")} autoFocus />
            </Field>
          </div>
        </Modal>
      )}

      {discountOpen && (
        <Modal
          title={t("order.discountTitle")}
          onClose={() => { setDiscountOpen(false); setDiscountPin(""); setPinError(null); }}
          foot={<>
            <Btn variant="secondary" onClick={() => setDiscountOpen(false)}>{t("common.cancel")}</Btn>
            <Btn variant="primary" onClick={() => void applyDiscount()} disabled={busy}>{t("common.apply")}</Btn>
          </>}
        >
          <div className="col" style={{ gap: 14 }}>
            <Field label={t("order.discountAmount")} hint={`${t("common.total")}: ${formatMoney(subtotal)}`}>
              <Input value={discountAmount} onChange={(e) => setDiscountAmount(e.target.value)} inputMode="decimal" autoFocus />
            </Field>
            <Field label={t("common.reason")} hint={t("order.discountReasonPh")}>
              <Input value={discountReason} onChange={(e) => setDiscountReason(e.target.value)} placeholder={t("order.discountReasonPh")} />
            </Field>
            {pinRequired && (
              <Field label={t("order.discountPin")} required hint={t("order.discountPinHint")} error={pinError ?? undefined}>
                <Input
                  type="password"
                  value={discountPin}
                  onChange={(e) => { setDiscountPin(e.target.value); setPinError(null); }}
                  inputMode="numeric"
                  autoComplete="off"
                />
              </Field>
            )}
            {!pinRequired && pinError && <span className="field__error">{pinError}</span>}
            <div className="row" style={{ background: "var(--warning-soft)", border: "1px solid var(--warning-border)", borderRadius: "var(--radius)", padding: "10px 12px", fontSize: 13, color: "var(--warning)" }}>
              {t("order.auditWarning")}
            </div>
          </div>
        </Modal>
      )}

      {cancelOpen && (
        <Modal
          title={t("order.cancelTitle")}
          onClose={() => setCancelOpen(false)}
          foot={<>
            <Btn variant="secondary" onClick={() => setCancelOpen(false)}>{t("common.close")}</Btn>
            <Btn variant="danger" onClick={() => void confirmCancel()} disabled={!cancelReason.trim() || busy}>{t("order.cancelOrder")}</Btn>
          </>}
        >
          <div className="col" style={{ gap: 14 }}>
            <div className="row" style={{ background: "var(--danger-soft)", border: "1px solid var(--danger-border)", borderRadius: "var(--radius)", padding: "10px 12px", fontSize: 13, color: "var(--danger)" }}>
              {t("order.cancelWarning")}
            </div>
            <Field label={t("common.reason")} required>
              <Input value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} placeholder={t("order.cancelReasonPh")} autoFocus />
            </Field>
          </div>
        </Modal>
      )}
    </div>
  );
}
