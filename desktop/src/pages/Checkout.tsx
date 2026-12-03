import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Banknote, CreditCard, Landmark, Printer, CheckCircle2 } from "lucide-react";
import { Card, Btn, Modal, Input, Badge, Money, Empty } from "../components/ui";
import { ReceiptPaper } from "../components/ReceiptPaper";
import { useToast } from "../lib/toast";
import {
  api,
  ApiError,
  newRequestId,
  type Order,
  type PaymentMethod,
  type Receipt,
  type Table,
} from "../lib/api";
import { formatMoney } from "../lib/format";
import { printReceiptBrowser } from "../lib/print";
import { usePrinterPrintSettings } from "../lib/usePrinter";
import { t } from "../i18n";

const methodIcons: Record<string, typeof Banknote> = {
  cash: Banknote,
  non_cash: CreditCard,
};

const asError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", t("common.error"));

export default function Checkout() {
  const { id } = useParams();
  const tableId = Number(id);
  const navigate = useNavigate();
  const { toast } = useToast();

  const [table, setTable] = useState<Table | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [methods, setMethods] = useState<PaymentMethod[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [printing, setPrinting] = useState(false);
  const printer = usePrinterPrintSettings();

  const [methodId, setMethodId] = useState<number | null>(null);
  const [amountStr, setAmountStr] = useState<string | null>(null);
  const [tenderedStr, setTenderedStr] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  // Reused while a payment attempt has not succeeded, so a retry after a lost
  // response is idempotent on the server (same UUID -> same payment).
  const pendingUuid = useRef<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [currentTable, methodList] = await Promise.all([
        api.tables.get(tableId),
        api.paymentMethods.list(),
      ]);
      setTable(currentTable);
      setMethods(methodList);
      setOrder(currentTable.active_order_id ? await api.orders.get(currentTable.active_order_id) : null);
      setMethodId((current) => current ?? methodList[0]?.id ?? null);
      setError(null);
    } catch (err) {
      setError(asError(err).message);
    } finally {
      setLoading(false);
    }
  }, [tableId]);

  useEffect(() => {
    void load();
  }, [load]);

  const activeItems = useMemo(() => order?.items.filter((i) => i.status === "active") ?? [], [order]);
  const outstanding = order?.outstanding_minor ?? 0;
  const method = methods.find((m) => m.id === methodId) ?? null;
  const isCash = method?.kind === "cash";

  const amount = amountStr === null ? outstanding : Math.round(parseFloat(amountStr.replace(",", ".")) * 100) || 0;
  const tendered = tenderedStr === null ? amount : Math.round(parseFloat(tenderedStr.replace(",", ".")) * 100) || 0;
  const change = isCash ? Math.max(0, tendered - amount) : 0;
  const valid = !!order && !!method && amount > 0 && amount <= outstanding && (!isCash || tendered >= amount);

  if (loading) {
    return <div className="page"><Card head={false} bodyClass="card__body"><div className="muted">{t("common.loading")}</div></Card></div>;
  }

  if (error || !table) {
    return <div className="page"><Card><Empty title={t("common.error")} text={error ?? t("tables.empty")} /></Card></div>;
  }

  if (!order || activeItems.length === 0) {
    return (
      <div className="page">
        <Card>
          <Empty
            title={t("checkout.noOrder")}
            text={t("checkout.noOrderText", { n: table.number })}
          />
          <div className="row" style={{ justifyContent: "center", gap: 8 }}>
            <Btn variant="secondary" onClick={() => navigate("/tables")}><ArrowLeft size={15} /> {t("tables.title")}</Btn>
          </div>
        </Card>
      </div>
    );
  }

  const confirm = async () => {
    if (!valid || !order || !method) return;
    setBusy(true);
    const uuid = pendingUuid.current ?? newRequestId();
    pendingUuid.current = uuid;
    try {
      const result = await api.orders.pay(order.id, {
        uuid,
        method_id: method.id,
        amount_minor: amount,
        received_minor: isCash ? tendered : undefined,
      });
      pendingUuid.current = null;
      setOrder(result.order);
      toast("success", t("checkout.paymentOk", { sum: formatMoney(amount) }));
      if (result.fully_paid) {
        setReceipt(result.receipt);
      } else {
        setAmountStr(null);
        setTenderedStr(null);
        await load();
      }
    } catch (err) {
      // Keep pendingUuid: a retry of the same attempt must reuse it.
      const apiErr = asError(err);
      toast("error", apiErr.message);
      await load();
    } finally {
      setBusy(false);
    }
  };

  const printReceipt = async (paidReceipt: Receipt) => {
    if (printing) return;
    // Browser transport: the workstation's own print dialog drives the
    // printer, so the backend must not also spool a copy (no duplicates).
    if (printer.transport === "browser") {
      setPrinting(true);
      try {
        printReceiptBrowser(paidReceipt, { widthMm: printer.widthMm, footer: printer.footer });
      } finally {
        setPrinting(false);
      }
      return;
    }
    setPrinting(true);
    try {
      const job = await api.printing.receipt(paidReceipt.receipt_number);
      if (job.status === "printed") {
        toast("success", t("checkout.printOk"));
      } else if (job.status === "rendered") {
        toast("success", t("checkout.printQueued"));
      } else {
        toast("error", `${t("checkout.printError")}${job.error ? `: ${job.error}` : ""}`);
      }
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setPrinting(false);
    }
  };

  return (
    <div className="page">
      <div className="row" style={{ marginBottom: 16, flexWrap: "wrap" }}>
        <Btn variant="ghost" size="sm" onClick={() => navigate(`/tables/${table.id}`)}><ArrowLeft size={15} /> {t("order.title")}</Btn>
        <span style={{ fontSize: 20, fontWeight: 700 }}>{t("checkout.title")} — {t("tables.table", { n: table.number })}</span>
        <Badge tone={outstanding < order.total_minor ? "warning" : "accent"}>{outstanding < order.total_minor ? t("checkout.partial") : t("checkout.full")}</Badge>
        <span className="muted" style={{ fontSize: 12.5 }}>№{order.id}</span>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1fr) 420px", alignItems: "start" }}>
        <Card title={t("checkout.bill")} bodyClass="card__body--flush">
          <table className="tbl tbl--sm">
            <thead><tr><th>{t("common.name")}</th><th className="num">{t("common.quantity")}</th><th className="num">{t("common.price")}</th><th className="num">{t("common.amount")}</th></tr></thead>
            <tbody>
              {activeItems.map((i) => (
                <tr key={i.id}>
                  <td style={{ fontWeight: 600 }}>{i.name}</td>
                  <td className="num" style={{ textAlign: "right" }}>{i.qty_milli / 1000}</td>
                  <td className="num" style={{ textAlign: "right" }}>{formatMoney(i.unit_price_minor)}</td>
                  <td className="num" style={{ textAlign: "right", fontWeight: 600 }}>{formatMoney(i.line_total_minor)}</td>
                </tr>
              ))}
              <tr className="tbl__foot">
                <td>{t("common.total")}</td><td /><td />
                <td className="num" style={{ textAlign: "right" }}><Money minor={order.subtotal_minor} /></td>
              </tr>
              {order.discount_minor > 0 && (
                <tr className="tbl__foot">
                  <td>{t("common.discount")}</td><td /><td />
                  <td className="num" style={{ textAlign: "right", color: "var(--danger)" }}>−<Money minor={order.discount_minor} /></td>
                </tr>
              )}
              {outstanding < order.total_minor && (
                <tr className="tbl__foot">
                  <td>{t("checkout.paidBefore")}</td><td /><td />
                  <td className="num" style={{ textAlign: "right" }}>−<Money minor={order.total_minor - outstanding} /></td>
                </tr>
              )}
            </tbody>
          </table>
          <div className="row" style={{ justifyContent: "flex-end", padding: "14px 16px", gap: 10 }}>
            <span className="muted" style={{ fontSize: 13 }}>{t("common.remaining")}:</span>
            <span style={{ fontWeight: 700, fontSize: 27 }} className="num">
              {formatMoney(outstanding)}
            </span>
          </div>
        </Card>

        <Card title={t("checkout.method")} bodyClass="card__body">
          <div className="col" style={{ gap: 10 }}>
            <div className="col" style={{ gap: 8 }}>
              {methods.map((m) => {
                const Icon = methodIcons[m.kind] ?? Landmark;
                return (
                  <button
                    key={m.id}
                    onClick={() => {
                      setMethodId(m.id);
                      setTenderedStr(null);
                      pendingUuid.current = null;
                    }}
                    className="row"
                    style={{
                      width: "100%", textAlign: "left", cursor: "pointer", gap: 12,
                      padding: "12px 14px", borderRadius: "var(--radius)", fontFamily: "inherit",
                      border: `1.5px solid ${methodId === m.id ? "var(--accent)" : "var(--border-strong)"}`,
                      background: methodId === m.id ? "var(--accent-softer)" : "var(--surface)",
                    }}
                  >
                    <Icon size={20} style={{ color: methodId === m.id ? "var(--accent-hover)" : "var(--text-3)" }} />
                    <div>
                      <div style={{ fontWeight: 700, fontSize: 14 }}>{m.name}</div>
                      <div className="muted" style={{ fontSize: 12 }}>{m.kind === "cash" ? t("checkout.cashDesk") : t("checkout.nonCash")}</div>
                    </div>
                  </button>
                );
              })}
              {methods.length === 0 && <div className="muted">{t("checkout.methodsEmpty")}</div>}
            </div>

            <div className="col" style={{ gap: 8 }}>
              <label className="field__label">{t("checkout.amount")}</label>
              <div className="input-group">
                <Input
                  value={amountStr ?? String(Math.round(amount) / 100).replace(".", ",")}
                  onChange={(e) => {
                    setAmountStr(e.target.value);
                    pendingUuid.current = null;
                  }}
                  inputMode="decimal"
                  invalid={amount > outstanding}
                />
                <Btn variant="secondary" onClick={() => setAmountStr(null)}>{t("checkout.fullBtn")}</Btn>
              </div>
              {amount > outstanding && <span className="field__error">{t("checkout.overpay", { sum: formatMoney(outstanding) })}</span>}
            </div>

            {isCash && (
              <div className="col" style={{ gap: 8 }}>
                <label className="field__label">{t("checkout.received")}</label>
                <Input
                  value={tenderedStr ?? String(Math.round(tendered) / 100).replace(".", ",")}
                  onChange={(e) => {
                    setTenderedStr(e.target.value);
                    pendingUuid.current = null;
                  }}
                  inputMode="decimal"
                  invalid={tendered < amount}
                />
                <div className="row" style={{ justifyContent: "space-between", background: "var(--surface-2)", borderRadius: "var(--radius)", padding: "10px 14px" }}>
                  <span className="muted">{t("checkout.change")}</span>
                  <span className="num" style={{ fontWeight: 700, fontSize: 18 }}>{formatMoney(change)}</span>
                </div>
              </div>
            )}

            <Btn variant="primary" size="lg" disabled={!valid || busy} onClick={() => void confirm()}>
              <CheckCircle2 size={18} /> {outstanding - amount === 0 ? t("checkout.confirm") : t("checkout.confirmPartial")}
            </Btn>
          </div>
        </Card>
      </div>

      {receipt && (
        <Modal
          title={t("checkout.paidTitle", { n: receipt.receipt_number })}
          onClose={() => { setReceipt(null); navigate("/tables"); }}
          foot={<>
            <Btn variant="secondary" onClick={() => { setReceipt(null); navigate("/tables"); }}>{t("common.close")}</Btn>
            <Btn
              variant="primary"
              disabled={printing}
              onClick={() => void printReceipt(receipt)}
            >
              <Printer size={16} /> {printing ? t("common.loading") : t("checkout.print")}
            </Btn>
          </>}
        >
          <ReceiptPaper receipt={receipt} />
        </Modal>
      )}
    </div>
  );
}
