import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, Plus, Trash2 } from "lucide-react";
import { Card, Btn, Field, Input, Select, Textarea, Money, Empty } from "../components/ui";
import { useToast } from "../lib/toast";
import { useApi } from "../lib/useApi";
import { api, ApiError } from "../lib/api";
import { formatMoney } from "../lib/format";
import { t } from "../i18n";

interface Line {
  key: number;
  product_id: number | "";
  qty: string;
  cost: string;
}

const parseNum = (value: string) => parseFloat(value.replace(",", ".")) || 0;
const parseMoney = (value: string) => Math.round(parseNum(value) * 100);

let nextKey = 1;
const blankLine = (): Line => ({ key: nextKey++, product_id: "", qty: "", cost: "" });

const asError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", t("common.error"));

export default function StockIn() {
  const navigate = useNavigate();
  const { toast } = useToast();
  const { data, error, loading } = useApi(() => api.products.list({ stock_mode: "simple", include_archived: false }), []);
  const products = data ?? [];

  const [supplier, setSupplier] = useState("");
  const [phone, setPhone] = useState("");
  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [note, setNote] = useState("");
  const [lines, setLines] = useState<Line[]>([blankLine()]);
  const [saving, setSaving] = useState(false);

  const lineTotal = (line: Line) => Math.round(parseNum(line.qty) * parseMoney(line.cost));
  const total = lines.reduce((sum, line) => sum + lineTotal(line), 0);

  const update = (key: number, patch: Partial<Line>) =>
    setLines((current) => current.map((line) => (line.key === key ? { ...line, ...patch } : line)));

  const save = async () => {
    const items = lines
      .filter((line) => line.product_id !== "" && parseNum(line.qty) > 0)
      .map((line) => ({
        product_id: Number(line.product_id),
        qty_milli: Math.round(parseNum(line.qty) * 1000),
        unit_cost_minor: parseMoney(line.cost),
      }));
    if (!supplier.trim() || items.length === 0) {
      toast("error", t("inventory.needRows"));
      return;
    }
    setSaving(true);
    try {
      const purchase = await api.inventory.purchase({
        supplier_name: supplier.trim(),
        supplier_phone: phone.trim() || null,
        purchased_at: date ? `${date}T12:00:00+06:00` : null,
        note: note.trim() || null,
        items,
      });
      toast("success", `${t("inventory.posted")} — ${formatMoney(purchase.total_minor)}`);
      navigate("/inventory");
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <div className="page"><Card head={false} bodyClass="card__body"><div className="muted">{t("common.loading")}</div></Card></div>;
  }

  if (error) {
    return <div className="page"><Card><Empty title={t("inventory.loadFailed")} text={error.message} /></Card></div>;
  }

  return (
    <div className="page">
      <div className="row" style={{ marginBottom: 16 }}>
        <Btn variant="ghost" size="sm" onClick={() => navigate("/inventory")}><ArrowLeft size={15} /> {t("inventory.title")}</Btn>
        <span style={{ fontSize: 20, fontWeight: 700 }}>{t("inventory.stockInTitle")}</span>
      </div>

      {products.length === 0 ? (
        <Card>
          <Empty title={t("inventory.empty")} text={t("inventory.emptyText")} />
          <div className="row" style={{ justifyContent: "center" }}>
            <Btn variant="primary" onClick={() => navigate("/products/new")}><Plus size={16} /> {t("products.new")}</Btn>
          </div>
        </Card>
      ) : (
        <div className="grid" style={{ gridTemplateColumns: "minmax(0,1fr) 330px", alignItems: "start" }}>
          <Card
            title={t("inventory.purchase")}
            sub={t("inventory.stockInSub")}
            actions={<Btn variant="secondary" size="sm" onClick={() => setLines((current) => [...current, blankLine()])}><Plus size={14} /> {t("inventory.addRow")}</Btn>}
            bodyClass="card__body--flush"
          >
            <table className="tbl">
              <thead><tr><th style={{ width: "34%" }}>{t("inventory.product")}</th><th className="num">{t("inventory.qtyIn")}</th><th className="num">{t("inventory.unitCost")}</th><th className="num">{t("inventory.lineTotal")}</th><th style={{ width: 44 }} /></tr></thead>
              <tbody>
                {lines.map((line) => (
                  <tr key={line.key}>
                    <td>
                      <Select value={line.product_id} onChange={(e) => update(line.key, { product_id: e.target.value === "" ? "" : Number(e.target.value) })}>
                        <option value="">— {t("common.none")} —</option>
                        {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.unit})</option>)}
                      </Select>
                    </td>
                    <td style={{ width: 110 }}><Input value={line.qty} onChange={(e) => update(line.key, { qty: e.target.value })} inputMode="decimal" placeholder="0" /></td>
                    <td style={{ width: 120 }}><Input value={line.cost} onChange={(e) => update(line.key, { cost: e.target.value })} inputMode="decimal" placeholder="0" /></td>
                    <td className="num" style={{ textAlign: "right", fontWeight: 600 }}>
                      <Money minor={lineTotal(line)} />
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <button className="link" style={{ color: "var(--danger)" }} aria-label={t("common.delete")} onClick={() => setLines((current) => current.length === 1 ? [blankLine()] : current.filter((l) => l.key !== line.key))}><Trash2 size={14} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="tbl__foot">
                  <td>{t("common.total")}</td><td /><td />
                  <td className="num" style={{ textAlign: "right" }}><Money minor={total} /></td><td />
                </tr>
              </tfoot>
            </table>
          </Card>

          <div className="col" style={{ gap: 16 }}>
            <Card title={t("common.details")} bodyClass="card__body">
              <div className="col" style={{ gap: 12 }}>
                <Field label={t("inventory.supplier")} required>
                  <Input value={supplier} onChange={(e) => setSupplier(e.target.value)} placeholder={t("inventory.supplierPh")} />
                </Field>
                <Field label={t("settings.phone")}>
                  <Input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel" placeholder="+996 ..." />
                </Field>
                <Field label={t("common.date")}><Input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
                <Field label={t("common.note")}><Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("common.note")} /></Field>
              </div>
            </Card>
            <Card head={false} bodyClass="card__body">
              <div className="col" style={{ gap: 10 }}>
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <span className="muted">{t("common.total")}</span>
                  <span className="num" style={{ fontWeight: 700, fontSize: 20 }}>{formatMoney(total)}</span>
                </div>
                <div className="hint-row">{t("inventory.stockInSub")}</div>
                <Btn variant="primary" size="lg" block onClick={() => void save()} disabled={saving}>
                  {saving ? t("common.saving") : t("inventory.post")}
                </Btn>
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
