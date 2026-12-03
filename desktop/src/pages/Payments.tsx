import { useMemo, useState } from "react";
import { Banknote, RefreshCw, RotateCcw, Search, CreditCard } from "lucide-react";
import { PageHead } from "../components/layout";
import { Card, Btn, Badge, Modal, Field, Input, Select, Money, Empty } from "../components/ui";
import { useToast } from "../lib/toast";
import { useApi } from "../lib/useApi";
import { api, ApiError, type PaymentHistoryRow, type PaymentMethod } from "../lib/api";
import { formatDateTime, formatMoney } from "../lib/format";
import { t } from "../i18n";

const isoDay = (d: Date) => {
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
};

const parseMinor = (value: string) => Math.round((parseFloat(value.replace(",", ".")) || 0) * 100);

export default function Payments() {
  const { toast } = useToast();
  const today = isoDay(new Date());
  const [from, setFrom] = useState(today);
  const [to, setTo] = useState(today);
  const [methodId, setMethodId] = useState("");
  const [q, setQ] = useState("");

  const methods = useApi<PaymentMethod[]>(() => api.paymentMethods.list(), []);
  const history = useApi<PaymentHistoryRow[]>(
    () =>
      api.payments.history({
        from,
        to,
        method_id: methodId ? Number(methodId) : undefined,
        q: q.trim() || undefined,
      }),
    [from, to, methodId, q],
  );

  const rows = history.data ?? [];
  const total = useMemo(() => rows.reduce((sum, row) => sum + row.amount_minor, 0), [rows]);
  const refunded = useMemo(() => rows.reduce((sum, row) => sum + row.refunded_minor, 0), [rows]);

  const [target, setTarget] = useState<PaymentHistoryRow | null>(null);
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  const available = target ? target.amount_minor - target.refunded_minor : 0;

  const openRefund = (row: PaymentHistoryRow) => {
    setTarget(row);
    setAmount(((row.amount_minor - row.refunded_minor) / 100).toFixed(2));
    setReason("");
  };

  const submitRefund = async () => {
    if (!target) return;
    const minor = parseMinor(amount);
    if (!reason.trim()) {
      toast("error", t("payments.refundReasonRequired"));
      return;
    }
    if (minor <= 0 || minor > available) {
      toast("error", t("payments.refundAmountInvalid"));
      return;
    }
    setBusy(true);
    try {
      await api.orders.refund(target.order_id, {
        uuid: crypto.randomUUID(),
        reason: reason.trim(),
        amount_minor: minor,
        payment_id: target.id,
      });
      toast("success", t("payments.refundSuccess"));
      setTarget(null);
      history.reload();
    } catch (err) {
      toast("error", err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <PageHead
        title={t("payments.title")}
        sub={t("payments.sub")}
        actions={
          <Btn variant="ghost" onClick={() => history.reload()} disabled={history.loading}>
            <RefreshCw size={16} /> {t("common.refresh")}
          </Btn>
        }
      />

      <Card>
        <div className="filters">
          <Field label={t("payments.from")}>
            <Input type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} />
          </Field>
          <Field label={t("payments.to")}>
            <Input type="date" value={to} min={from} onChange={(e) => setTo(e.target.value)} />
          </Field>
          <Field label={t("payments.method")}>
            <Select value={methodId} onChange={(e) => setMethodId(e.target.value)}>
              <option value="">{t("payments.allMethods")}</option>
              {(methods.data ?? []).map((m) => (
                <option key={m.id} value={m.id}>{m.name}</option>
              ))}
            </Select>
          </Field>
          <Field label={t("payments.search")}>
            <div style={{ position: "relative" }}>
              <Search size={15} style={{ position: "absolute", left: 10, top: 12, color: "var(--text-3)" }} />
              <Input value={q} onChange={(e) => setQ(e.target.value)} style={{ paddingLeft: 32 }} />
            </div>
          </Field>
        </div>
      </Card>

      <Card bodyClass="card__body--flush">
        {history.error ? (
          <Empty title={t("common.error")} text={history.error.message} />
        ) : history.loading ? (
          <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
        ) : rows.length === 0 ? (
          <Empty title={t("payments.empty")} text={t("payments.emptyHint")} />
        ) : (
          <table className="tbl">
            <thead>
              <tr>
                <th>{t("payments.date")}</th>
                <th>{t("payments.receipt")}</th>
                <th>{t("payments.order")}</th>
                <th>{t("payments.method")}</th>
                <th>{t("payments.cashier")}</th>
                <th className="num">{t("payments.amount")}</th>
                <th className="num">{t("payments.refunded")}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const left = row.amount_minor - row.refunded_minor;
                return (
                  <tr key={row.id}>
                    <td className="num muted">{formatDateTime(row.created_at)}</td>
                    <td style={{ fontWeight: 600 }}>№{row.receipt_number}</td>
                    <td>
                      #{row.order_id}
                      {row.table_number !== null && (
                        <span className="muted"> · {t("payments.table")} {row.table_number}</span>
                      )}
                    </td>
                    <td>
                      <Badge tone={row.method_kind === "cash" ? "success" : "info"}>
                        {row.method_kind === "cash" ? <Banknote size={12} /> : <CreditCard size={12} />} {row.method_name}
                      </Badge>
                    </td>
                    <td className="muted">{row.created_by ?? "—"}</td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 600 }}>
                      <Money minor={row.amount_minor} />
                    </td>
                    <td className="num" style={{ textAlign: "right", color: row.refunded_minor ? "var(--warning)" : "var(--text-3)" }}>
                      {row.refunded_minor ? <Money minor={row.refunded_minor} /> : "—"}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      {left > 0 ? (
                        <Btn size="sm" variant="ghost" onClick={() => openRefund(row)}>
                          <RotateCcw size={14} /> {t("payments.refundAction")}
                        </Btn>
                      ) : (
                        <span className="muted" style={{ fontSize: 12 }}>{t("payments.refundedFully")}</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr>
                <td colSpan={5} style={{ textAlign: "right", fontWeight: 600 }}>{t("payments.total")}</td>
                <td className="num" style={{ textAlign: "right", fontWeight: 700 }}><Money minor={total} /></td>
                <td className="num" style={{ textAlign: "right", fontWeight: 700 }}>
                  {refunded ? <Money minor={refunded} /> : "—"}
                </td>
                <td />
              </tr>
            </tfoot>
          </table>
        )}
      </Card>

      {target && (
        <Modal
          title={t("payments.refundTitle", { receipt: target.receipt_number })}
          onClose={() => setTarget(null)}
          foot={
            <>
              <Btn variant="ghost" onClick={() => setTarget(null)} disabled={busy}>{t("common.cancel")}</Btn>
              <Btn variant="primary" onClick={() => void submitRefund()} disabled={busy || available <= 0}>
                <RotateCcw size={16} /> {busy ? t("common.saving") : t("payments.refundSubmit")}
              </Btn>
            </>
          }
        >
          <p className="muted" style={{ marginTop: 0 }}>
            {t("payments.refundHint", { amount: formatMoney(available) })}
          </p>
          <Field label={t("payments.refundAmount")} required>
            <Input
              inputMode="decimal"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              autoFocus
            />
          </Field>
          <Field label={t("payments.refundReason")} required>
            <Input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder={t("payments.refundReasonPlaceholder")}
              maxLength={255}
            />
          </Field>
        </Modal>
      )}
    </div>
  );
}
