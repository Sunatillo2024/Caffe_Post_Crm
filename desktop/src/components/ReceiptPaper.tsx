// Receipt paper — ESC/POS-style preview rendered from a real `/receipts` payload.
import { formatDateTime, formatMoney, formatQty } from "../lib/format";
import type { Receipt } from "../lib/api";
import { t } from "../i18n";

export function ReceiptPaper({ receipt }: { receipt: Receipt }) {
  const businessDate = receipt.business_date.split("-").reverse().join(".");
  return (
    <div style={{ background: "#FDFCFA", width: 300, margin: "0 auto", padding: "22px 18px", fontFamily: "var(--font-mono)", fontSize: 12, lineHeight: 1.5, color: "#1B1815", boxShadow: "0 2px 12px rgba(0,0,0,.10)", borderRadius: 4 }}>
      <div style={{ textAlign: "center" }}>
        <div style={{ fontWeight: 700, fontSize: 15 }}>{receipt.cafe_name}</div>
        {receipt.cafe_address && <div>{receipt.cafe_address}</div>}
        {receipt.cafe_phone && <div>{t("receipt.phone")} {receipt.cafe_phone}</div>}
      </div>
      <div style={{ borderTop: "1px dashed #A79C8E", margin: "10px 0", textAlign: "center", paddingTop: 8 }}>
        <div>{t("receipt.number", { n: receipt.receipt_number })}</div>
        <div>{formatDateTime(receipt.created_at)}</div>
        <div>
          {t("receipt.table")}: {receipt.table_number ?? "—"} · {t("receipt.shift")}: {businessDate}
        </div>
      </div>
      <div style={{ borderTop: "1px dashed #A79C8E", margin: "8px 0" }} />
      {receipt.items.map((item, idx) => (
        <div key={idx} style={{ marginBottom: 6 }}>
          <div>{item.name}</div>
          <div style={{ display: "flex", justifyContent: "space-between" }}>
            <span>{formatQty(item.qty_milli)} × {formatMoney(item.unit_price_minor)}</span>
            <span>{formatMoney(item.line_total_minor)}</span>
          </div>
        </div>
      ))}
      <div style={{ borderTop: "1px dashed #A79C8E", margin: "8px 0" }} />
      <div style={{ display: "flex", justifyContent: "space-between" }}><span>{t("receipt.total")}</span><span>{formatMoney(receipt.subtotal_minor)}</span></div>
      {receipt.discount_minor > 0 && (
        <div style={{ display: "flex", justifyContent: "space-between" }}><span>{t("receipt.discount")}</span><span>−{formatMoney(receipt.discount_minor)}</span></div>
      )}
      <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700, fontSize: 14 }}>
        <span>{t("receipt.payment")}</span><span>{formatMoney(receipt.total_minor)}</span>
      </div>
      <div style={{ borderTop: "1px dashed #A79C8E", margin: "8px 0" }} />
      {receipt.payments.map((payment, idx) => (
        <div key={idx} style={{ display: "flex", justifyContent: "space-between" }}>
          <span>{payment.method_name}</span><span>{formatMoney(payment.amount_minor)}</span>
        </div>
      ))}
      {receipt.change_minor > 0 && (
        <div style={{ display: "flex", justifyContent: "space-between" }}><span>{t("receipt.change")}</span><span>{formatMoney(receipt.change_minor)}</span></div>
      )}
      <div style={{ borderTop: "1px dashed #A79C8E", margin: "8px 0" }} />
      <div style={{ textAlign: "center", marginTop: 8 }}>
        <div>{t("receipt.cashier")}: {receipt.cashier}</div>
        <div style={{ marginTop: 6 }}>{t("receipt.thanks")}</div>
      </div>
    </div>
  );
}
