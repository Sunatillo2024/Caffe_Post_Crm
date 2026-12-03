import { useState } from "react";
import { Link } from "react-router-dom";
import { Lock, Unlock, Wallet, Banknote, TrendingUp, ReceiptText, RefreshCw, History } from "lucide-react";
import { PageHead } from "../components/layout";
import { Card, Btn, Badge, Modal, Field, Input, Money, Empty } from "../components/ui";
import { useToast } from "../lib/toast";
import { useApi } from "../lib/useApi";
import { api, ApiError, type Shift } from "../lib/api";
import { formatDate, formatDateTime, formatMoney } from "../lib/format";
import { t } from "../i18n";

const movementType = (): Record<string, { label: string; tone: "success" | "danger" | "info" | "warning" | "accent" }> => ({
  opening: { label: t("cash.mvOpening"), tone: "info" },
  payment: { label: t("cash.mvPayment"), tone: "success" },
  expense: { label: t("cash.mvExpense"), tone: "danger" },
  refund: { label: t("cash.mvRefund"), tone: "warning" },
  change_given: { label: t("cash.mvChange"), tone: "warning" },
  adjustment_in: { label: t("cash.mvAdjustIn"), tone: "info" },
  adjustment_out: { label: t("cash.mvAdjustOut"), tone: "warning" },
});

const asError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", t("common.error"));

const parseMinor = (value: string) => Math.round((parseFloat(value.replace(",", ".")) || 0) * 100);

export default function CashShift() {
  const { toast } = useToast();
  const shiftApi = useApi(() => api.shifts.current(), []);
  const shift = shiftApi.data ?? null;
  const register = useApi(() => (shift ? api.shifts.register() : Promise.resolve(null)), [shift?.id]);

  const [opening, setOpening] = useState("");
  const [counted, setCounted] = useState("");
  const [closeNote, setCloseNote] = useState("");
  const [closeOpen, setCloseOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [adjustOpen, setAdjustOpen] = useState(false);
  const [adjustType, setAdjustType] = useState<"adjustment_in" | "adjustment_out">("adjustment_in");
  const [adjustAmount, setAdjustAmount] = useState("");
  const [adjustReason, setAdjustReason] = useState("");

  const movements = register.data?.movements ?? [];
  const expected = register.data?.expected_balance_minor ?? 0;
  const cashSales = movements.filter((m) => m.type === "payment").reduce((s, m) => s + m.amount_minor, 0);
  const refunds = movements.filter((m) => m.type === "refund").reduce((s, m) => s + Math.abs(m.amount_minor), 0);
  const expenses = movements.filter((m) => m.type === "expense").reduce((s, m) => s + Math.abs(m.amount_minor), 0);
  const adjustments = movements
    .filter((m) => m.type === "adjustment_in" || m.type === "adjustment_out")
    .reduce((s, m) => s + m.amount_minor, 0);
  const countedVal = parseMinor(counted);
  const diff = countedVal - expected;
  const noteRequired = counted !== "" && diff !== 0;

  const refresh = () => {
    shiftApi.reload();
    register.reload();
  };

  const openShift = async () => {
    setBusy(true);
    try {
      const created = await api.shifts.open(parseMinor(opening));
      toast("success", `${t("cash.opened")} — ${formatMoney(created.opening_balance_minor)}`);
      setOpening("");
      refresh();
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setBusy(false);
    }
  };

  const closeShift = async () => {
    if (noteRequired && !closeNote.trim()) {
      toast("error", t("cash.diffNote"));
      return;
    }
    setBusy(true);
    try {
      const closed: Shift = await api.shifts.close(countedVal, closeNote.trim() || undefined);
      toast("success", `${t("cash.closedMsg")} — ${t("cash.difference")}: ${formatMoney(closed.difference_minor ?? 0)}`);
      setCounted("");
      setCloseNote("");
      setCloseOpen(false);
      refresh();
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setBusy(false);
    }
  };

  const adjust = async () => {
    const value = parseMinor(adjustAmount);
    if (value <= 0 || !adjustReason.trim()) {
      toast("error", t("cash.needReason"));
      return;
    }
    setBusy(true);
    try {
      await api.shifts.adjust(adjustType, value, adjustReason.trim());
      toast("success", t("common.saved"));
      setAdjustOpen(false);
      setAdjustAmount("");
      setAdjustReason("");
      refresh();
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setBusy(false);
    }
  };

  if (shiftApi.error) {
    return (
      <div className="page">
        <PageHead title={t("cash.title")} sub={t("cash.shift")} />
        <Card head={false} bodyClass="card__body">
          <Empty title={t("cash.loadFailed")} text={shiftApi.error.message} />
          <div className="row" style={{ justifyContent: "center" }}><Btn variant="secondary" onClick={refresh}>{t("common.retry")}</Btn></div>
        </Card>
      </div>
    );
  }

  return (
    <div className="page">
      <PageHead
        title={t("cash.title")}
        sub={shift ? `${t("cash.shiftOpen")}: ${formatDate(shift.opened_at)} · ${formatDateTime(shift.opened_at)}` : t("cash.noShift")}
        actions={<>
          <Link to="/payments" className="btn btn--ghost btn--sm">
            <History size={15} /> {t("payments.title")}
          </Link>
          <Btn variant="ghost" size="sm" onClick={refresh} disabled={shiftApi.loading}><RefreshCw size={15} /> {t("common.refresh")}</Btn>
          {shift
            ? <Badge tone="success" dot="var(--success)">{t("cash.shiftOpen")}</Badge>
            : <Badge tone="warning" dot="var(--warning)">{t("cash.shiftClosed")}</Badge>}
        </>}
      />

      {!shift ? (
        <Card title={t("cash.openTitle")} bodyClass="card__body">
          <div className="grid grid--2" style={{ maxWidth: 760 }}>
            <div className="col" style={{ gap: 14 }}>
              <Field label={t("cash.openingBalance")} hint={t("cash.openingHint")}>
                <Input value={opening} onChange={(e) => setOpening(e.target.value)} placeholder="5000" inputMode="decimal" />
              </Field>
              <Btn variant="primary" size="lg" onClick={() => void openShift()} disabled={busy}>
                <Unlock size={16} /> {busy ? t("common.saving") : t("cash.openShift")}
              </Btn>
              <div className="hint-row">{t("cash.oneShift")}</div>
            </div>
          </div>
        </Card>
      ) : (
        <>
          <div className="stat-grid">
            <div className="stat-card">
              <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--info-soft)", color: "var(--info)" }}><Wallet size={18} /></span>{t("cash.openAmount")}</div>
              <div className="stat-card__value num">{formatMoney(shift.opening_balance_minor)}</div>
              <div style={{ fontSize: 12, color: "var(--text-3)" }}>{formatDateTime(shift.opened_at)}</div>
            </div>
            <div className="stat-card">
              <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--success-soft)", color: "var(--success)" }}><TrendingUp size={18} /></span>{t("cash.sales")}</div>
              <div className="stat-card__value num" style={{ color: "var(--success)" }}>+{formatMoney(cashSales)}</div>
              <div style={{ fontSize: 12, color: "var(--text-3)" }}>{movements.filter((m) => m.type === "payment").length} {t("cash.paymentsCount").toLowerCase()}</div>
            </div>
            <div className="stat-card">
              <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--danger-soft)", color: "var(--danger)" }}><ReceiptText size={18} /></span>{t("cash.out")}</div>
              <div className="stat-card__value num" style={{ color: "var(--danger)" }}>{expenses + refunds > 0 ? "−" : ""}{formatMoney(expenses + refunds)}</div>
              <div style={{ fontSize: 12, color: "var(--text-3)" }}>{t("cash.expensesOut")} + {t("cash.refunds")}</div>
            </div>
            <div className="stat-card" style={{ border: "1.5px solid var(--accent-border)", background: "var(--accent-softer)" }}>
              <div className="stat-card__label"><span style={{ display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, background: "var(--accent)", color: "#fff" }}><Banknote size={18} /></span>{t("cash.currentBalance")}</div>
              <div className="stat-card__value num" style={{ color: "var(--accent-hover)" }}>{formatMoney(expected)}</div>
              <div style={{ fontSize: 12, color: "var(--text-3)" }}>{t("cash.expected")}</div>
            </div>
          </div>

          <div className="grid" style={{ gridTemplateColumns: "minmax(0,1fr) 370px", alignItems: "start" }}>
            <Card
              title={t("cash.movements")}
              sub={t("cash.shiftOpen")}
              actions={<Btn variant="secondary" size="sm" onClick={() => setAdjustOpen(true)}>{t("cash.adjustTitle")}</Btn>}
              bodyClass="card__body--flush"
            >
              {register.loading ? (
                <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
              ) : movements.length === 0 ? (
                <Empty title={t("cash.movements")} text={t("cash.noShiftText")} />
              ) : (
                <table className="tbl tbl--sm">
                  <thead><tr><th>{t("common.time")}</th><th>{t("cash.adjustType")}</th><th>{t("common.status")}</th><th className="num">{t("common.amount")}</th></tr></thead>
                  <tbody>
                    {movements.map((m) => {
                      const meta = movementType()[m.type] ?? { label: m.type, tone: "neutral" as const };
                      return (
                        <tr key={m.id}>
                          <td className="num" style={{ width: 60 }}>{formatDateTime(m.created_at)}</td>
                          <td style={{ fontWeight: 600 }}>{m.reason ?? meta.label}</td>
                          <td><Badge tone={meta.tone}>{meta.label}</Badge></td>
                          <td className="num" style={{ textAlign: "right", fontWeight: 600, color: m.amount_minor < 0 ? "var(--danger)" : "var(--success)" }}>
                            {m.amount_minor < 0 ? "−" : "+"}<Money minor={Math.abs(m.amount_minor)} />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              )}
            </Card>

            <div className="col" style={{ gap: 16 }}>
              <Card title={t("cash.dayReport")} bodyClass="card__body">
                <div className="col" style={{ gap: 8 }}>
                  <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("cash.openAmount")}</span><span className="num">{formatMoney(shift.opening_balance_minor)}</span></div>
                  <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("cash.sales")}</span><span className="num" style={{ color: "var(--success)" }}>+{formatMoney(cashSales)}</span></div>
                  <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("cash.refunds")}</span><span className="num" style={{ color: "var(--danger)" }}>{refunds > 0 ? "−" : ""}{formatMoney(refunds)}</span></div>
                  <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("cash.expensesOut")}</span><span className="num" style={{ color: "var(--danger)" }}>{expenses > 0 ? "−" : ""}{formatMoney(expenses)}</span></div>
                  <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("cash.adjustTitle")}</span><span className="num">{adjustments >= 0 ? "+" : "−"}{formatMoney(Math.abs(adjustments))}</span></div>
                  <hr className="divider" style={{ margin: "4px 0" }} />
                  <div className="row" style={{ justifyContent: "space-between" }}><span style={{ fontWeight: 700 }}>{t("cash.expected")}</span><span className="num" style={{ fontWeight: 700, fontSize: 17 }}>{formatMoney(expected)}</span></div>
                </div>
              </Card>

              <Card title={t("cash.closeTitle")} bodyClass="card__body">
                <div className="col" style={{ gap: 12 }}>
                  <Field label={t("cash.counted")} required hint={t("cash.countedHint")}>
                    <Input value={counted} onChange={(e) => setCounted(e.target.value)} inputMode="decimal" placeholder={t("cash.counted")} />
                  </Field>
                  {counted && (
                    <div className="row" style={{ justifyContent: "space-between", padding: "10px 14px", borderRadius: "var(--radius)", background: diff === 0 ? "var(--success-soft)" : "var(--warning-soft)", border: `1px solid ${diff === 0 ? "var(--success-border)" : "var(--warning-border)"}` }}>
                      <span className="muted" style={{ color: diff === 0 ? "var(--success)" : "var(--warning)", fontWeight: 600 }}>
                        {diff === 0 ? t("cash.match") : diff > 0 ? t("cash.surplus") : t("cash.shortage")}
                      </span>
                      <span className="num" style={{ fontWeight: 700, color: diff === 0 ? "var(--success)" : "var(--warning)" }}>
                        {diff > 0 ? "+" : ""}{formatMoney(diff)}
                      </span>
                    </div>
                  )}
                  {noteRequired && (
                    <Field label={t("cash.diffNote")} required>
                      <Input value={closeNote} onChange={(e) => setCloseNote(e.target.value)} placeholder={t("cash.diffNotePh")} />
                    </Field>
                  )}
                  <Btn variant="primary" size="lg" block disabled={!counted || busy} onClick={() => setCloseOpen(true)}>
                    <Lock size={16} /> {t("cash.closeShift")}
                  </Btn>
                  <div className="hint-row">{t("cash.shiftClosedCannotEdit")}</div>
                </div>
              </Card>
            </div>
          </div>
        </>
      )}

      {closeOpen && (
        <Modal
          title={t("cash.closeTitle")}
          onClose={() => setCloseOpen(false)}
          foot={<>
            <Btn variant="secondary" onClick={() => setCloseOpen(false)}>{t("common.cancel")}</Btn>
            <Btn variant="primary" onClick={() => void closeShift()} disabled={busy || (noteRequired && !closeNote.trim())}>{t("common.confirm")}</Btn>
          </>}
        >
          <div className="col" style={{ gap: 10 }}>
            <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("cash.expected")}</span><span className="num" style={{ fontWeight: 600 }}>{formatMoney(expected)}</span></div>
            <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("cash.counted")}</span><span className="num" style={{ fontWeight: 600 }}>{formatMoney(countedVal)}</span></div>
            <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("cash.difference")}</span><span className="num" style={{ fontWeight: 700, color: diff === 0 ? "var(--success)" : "var(--warning)" }}>{diff > 0 ? "+" : ""}{formatMoney(diff)}</span></div>
            {noteRequired && (
              <Field label={t("cash.diffNote")} required>
                <Input value={closeNote} onChange={(e) => setCloseNote(e.target.value)} placeholder={t("cash.diffNotePh")} autoFocus />
              </Field>
            )}
          </div>
        </Modal>
      )}

      {adjustOpen && (
        <Modal
          title={t("cash.adjustTitle")}
          onClose={() => setAdjustOpen(false)}
          foot={<>
            <Btn variant="secondary" onClick={() => setAdjustOpen(false)}>{t("common.cancel")}</Btn>
            <Btn variant="primary" onClick={() => void adjust()} disabled={busy}>{t("common.save")}</Btn>
          </>}
        >
          <div className="col" style={{ gap: 12 }}>
            <Field label={t("cash.adjustType")}>
              <select className="select" value={adjustType} onChange={(e) => setAdjustType(e.target.value as "adjustment_in" | "adjustment_out")}>
                <option value="adjustment_in">{t("cash.cashIn")}</option>
                <option value="adjustment_out">{t("cash.cashOut")}</option>
              </select>
            </Field>
            <Field label={t("cash.adjustAmount")} required><Input value={adjustAmount} onChange={(e) => setAdjustAmount(e.target.value)} inputMode="decimal" autoFocus /></Field>
            <Field label={t("cash.adjustReason")} required><Input value={adjustReason} onChange={(e) => setAdjustReason(e.target.value)} placeholder={t("cash.adjustReasonPh")} /></Field>
          </div>
        </Modal>
      )}
    </div>
  );
}
