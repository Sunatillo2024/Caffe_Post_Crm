import { useState } from "react";
import { PlusCircle, RefreshCw } from "lucide-react";
import { PageHead } from "../components/layout";
import { Card, Btn, Field, Input, Select, Textarea, Badge, Money, Empty } from "../components/ui";
import { useToast } from "../lib/toast";
import { useApi } from "../lib/useApi";
import { api, ApiError } from "../lib/api";
import { formatDate, formatMoney } from "../lib/format";
import { t } from "../i18n";

const methodLabels = (): Record<string, string> => ({ cash: t("expenses.cash"), card: t("expenses.card"), other: t("expenses.other") });

const localToday = () => {
  const now = new Date();
  const mm = String(now.getMonth() + 1).padStart(2, "0");
  const dd = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${mm}-${dd}`;
};

const asError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", t("common.error"));

export default function Expenses() {
  const { toast } = useToast();
  const categories = useApi(() => api.expenses.categories(), []);
  const expenses = useApi(() => api.expenses.list(undefined, undefined, 100), []);

  const [amount, setAmount] = useState("");
  const [categoryId, setCategoryId] = useState<number | "">("");
  const [method, setMethod] = useState<"cash" | "card" | "other">("cash");
  const [date, setDate] = useState(localToday);
  const [desc, setDesc] = useState("");
  const [saving, setSaving] = useState(false);

  const categoryList = categories.data ?? [];
  const list = expenses.data ?? [];
  const today = localToday();
  const todayTotal = list
    .filter((e) => e.paid_at.slice(0, 10) === today)
    .reduce((sum, e) => sum + e.amount_minor, 0);

  const save = async () => {
    const value = Math.round((parseFloat(amount.replace(",", ".")) || 0) * 100);
    if (value <= 0) {
      toast("error", t("cash.needAmount"));
      return;
    }
    const chosen = categoryId === "" ? categoryList[0]?.id : Number(categoryId);
    if (!chosen) {
      toast("error", t("expenses.needFields"));
      return;
    }
    setSaving(true);
    try {
      const created = await api.expenses.create({
        category_id: chosen,
        amount_minor: value,
        method,
        paid_at: date === today ? undefined : `${date}T12:00:00+06:00`,
        description: desc.trim() || null,
      });
      toast("success", `${formatMoney(created.amount_minor)} — ${t("expenses.added")}`);
      setAmount("");
      setDesc("");
      expenses.reload();
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="page">
      <PageHead
        title={t("expenses.title")}
        sub={`${t("common.today")}: ${formatMoney(todayTotal)} · ${list.length}`}
        actions={<Btn variant="ghost" size="sm" onClick={expenses.reload} disabled={expenses.loading}><RefreshCw size={15} /> {t("common.refresh")}</Btn>}
      />

      <div className="grid" style={{ gridTemplateColumns: "370px minmax(0,1fr)", alignItems: "start" }}>
        <Card title={t("expenses.new")} bodyClass="card__body">
          <div className="col" style={{ gap: 12 }}>
            <Field label={t("expenses.amount")} required>
              <Input value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="1500" inputMode="decimal" autoFocus />
            </Field>
            <Field label={t("expenses.category")}>
              <Select value={categoryId} onChange={(e) => setCategoryId(e.target.value === "" ? "" : Number(e.target.value))}>
                {categoryList.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>
            </Field>
            <div className="grid grid--2">
              <Field label={t("expenses.method")}>
                <Select value={method} onChange={(e) => setMethod(e.target.value as "cash" | "card" | "other")}>
                  <option value="cash">{t("expenses.cash")}</option>
                  <option value="card">{t("expenses.card")}</option>
                  <option value="other">{t("expenses.other")}</option>
                </Select>
              </Field>
              <Field label={t("expenses.date")}>
                <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
              </Field>
            </div>
            <Field label={t("expenses.description")}>
              <Textarea rows={2} value={desc} onChange={(e) => setDesc(e.target.value)} placeholder={t("expenses.description")} />
            </Field>
            <div className="hint-row" style={{ fontSize: 12, color: "var(--warning)", background: "var(--warning-soft)", border: "1px solid var(--warning-border)", padding: "8px 10px", borderRadius: "var(--radius-sm)" }}>
              {t("expenses.cashWarning")}
            </div>
            <Btn variant="primary" block onClick={() => void save()} disabled={saving || categoryList.length === 0}>
              <PlusCircle size={16} /> {saving ? t("common.saving") : t("common.save")}
            </Btn>
          </div>
        </Card>

        <Card title={t("expenses.title")} sub={t("common.period")} bodyClass="card__body--flush">
          {expenses.error ? (
            <Empty title={t("expenses.loadFailed")} text={expenses.error.message} />
          ) : expenses.loading ? (
            <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
          ) : list.length === 0 ? (
            <Empty title={t("expenses.empty")} text={t("expenses.emptyText")} />
          ) : (
            <table className="tbl">
              <thead><tr><th>{t("common.date")}</th><th>{t("common.category")}</th><th>{t("expenses.description")}</th><th>{t("expenses.method")}</th><th className="num">{t("common.amount")}</th></tr></thead>
              <tbody>
                {list.map((e) => (
                  <tr key={e.id}>
                    <td className="num">{formatDate(e.paid_at)}</td>
                    <td style={{ fontWeight: 600 }}>{e.category_name}</td>
                    <td className="muted">{e.description ?? "—"}</td>
                    <td><Badge tone={e.method === "cash" ? "success" : "info"}>{methodLabels()[e.method] ?? e.method}</Badge></td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 600 }}><Money minor={e.amount_minor} /></td>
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
