import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, Printer, RefreshCw } from "lucide-react";
import { Card, Btn, Empty } from "../components/ui";
import { ReceiptPaper } from "../components/ReceiptPaper";
import { useApi } from "../lib/useApi";
import { useToast } from "../lib/toast";
import { api, ApiError } from "../lib/api";
import { printReceiptBrowser } from "../lib/print";
import { usePrinterPrintSettings } from "../lib/usePrinter";
import { t } from "../i18n";

// Standalone receipt preview — shows the newest receipt stored by the backend.
export default function ReceiptPreview() {
  const navigate = useNavigate();
  const { toast } = useToast();
  const { data, error, loading, reload } = useApi(() => api.orders.latestReceipt(), []);
  const [printing, setPrinting] = useState(false);
  const printer = usePrinterPrintSettings();

  const print = async () => {
    if (!data || printing) return;
    // Browser transport prints on this workstation, not on the backend host.
    if (printer.transport === "browser") {
      setPrinting(true);
      try {
        printReceiptBrowser(data, { widthMm: printer.widthMm, footer: printer.footer });
      } finally {
        setPrinting(false);
      }
      return;
    }
    setPrinting(true);
    try {
      const job = await api.printing.receipt(data.receipt_number);
      if (job.status === "printed") {
        toast("success", t("checkout.printOk"));
      } else if (job.status === "rendered") {
        toast("success", t("checkout.printQueued"));
      } else {
        toast("error", `${t("checkout.printError")}${job.error ? `: ${job.error}` : ""}`);
      }
    } catch (err) {
      toast("error", err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setPrinting(false);
    }
  };

  return (
    <div className="page">
      <div className="row" style={{ marginBottom: 16 }}>
        <Btn variant="ghost" size="sm" onClick={() => navigate(-1)}><ArrowLeft size={15} /> {t("common.back")}</Btn>
        <span style={{ fontSize: 20, fontWeight: 700 }}>{t("receipt.preview")}</span>
        <div className="spacer" />
        <Btn variant="ghost" size="sm" onClick={reload} disabled={loading}><RefreshCw size={15} /> {t("common.refresh")}</Btn>
        <Btn variant="primary" disabled={!data || printing} onClick={() => void print()}>
          <Printer size={16} /> {printing ? t("common.loading") : t("receipt.print")}
        </Btn>
      </div>
      <Card head={false} bodyClass="card__body">
        {error ? (
          <Empty title={t("receipt.loadFailed")} text={`${error.message} (${error.code})`} />
        ) : loading ? (
          <div className="muted">{t("common.loading")}</div>
        ) : !data ? (
          <Empty title={t("receipt.empty")} text={t("receipt.emptyText")} />
        ) : (
          <div style={{ background: "var(--surface-2)", borderRadius: "var(--radius)", padding: "28px 20px" }}>
            <ReceiptPaper receipt={data} />
          </div>
        )}
      </Card>
    </div>
  );
}
