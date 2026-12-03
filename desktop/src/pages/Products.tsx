import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Pencil, Plus, RefreshCw, Tags, Eye, EyeOff } from "lucide-react";
import { PageHead } from "../components/layout";
import { Card, Btn, Badge, SearchBox, Empty, Field, Input, Modal } from "../components/ui";
import { ProductPhoto } from "../components/ProductPhoto";
import { useToast } from "../lib/toast";
import { useApi } from "../lib/useApi";
import { api, ApiError, type StockMode } from "../lib/api";
import { formatMoney } from "../lib/format";
import { t } from "../i18n";

const modeLabel = (): Record<StockMode, string> => ({
  simple: t("products.stockSimple"),
  recipe: t("products.stockRecipe"),
  none: t("products.stockNone"),
});

export default function Products() {
  const navigate = useNavigate();
  const { toast } = useToast();
  const [q, setQ] = useState("");
  const [cat, setCat] = useState<number | null>(null);
  const [catOpen, setCatOpen] = useState(false);
  const [catName, setCatName] = useState("");
  const [busy, setBusy] = useState(false);

  const { data, error, loading, reload } = useApi(() => api.products.list({ include_archived: true }), []);
  const { data: categoryData, reload: reloadCategories } = useApi(() => api.categories.list(true), []);

  const products = data ?? [];
  const categories = (categoryData ?? []).filter((c) => !c.is_archived);
  const list = products.filter((p) => {
    if (cat !== null && p.category_id !== cat) return false;
    return p.name.toLowerCase().includes(q.trim().toLowerCase());
  });

  const toggleAvailability = async (id: number, next: boolean) => {
    setBusy(true);
    try {
      await api.products.update(id, { is_available: next });
      reload();
    } catch (err) {
      const message = err instanceof ApiError ? err.message : t("common.error");
      toast("error", message);
    } finally {
      setBusy(false);
    }
  };

  const createCategory = async () => {
    if (!catName.trim()) return;
    setBusy(true);
    try {
      await api.categories.create({ name: catName.trim() });
      toast("success", t("common.saved"));
      setCatName("");
      setCatOpen(false);
      reloadCategories();
      reload();
    } catch (err) {
      toast("error", err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <PageHead
        title={t("products.title")}
        sub={loading ? t("common.loading") : t("products.sub", { n: products.length, c: categories.length })}
        actions={
          <>
            <Btn variant="ghost" size="sm" onClick={() => { reload(); reloadCategories(); }} disabled={loading}><RefreshCw size={15} /> {t("common.refresh")}</Btn>
            <Btn variant="secondary" onClick={() => setCatOpen(true)}><Tags size={16} /> {t("products.categories")}</Btn>
            <Btn variant="primary" onClick={() => navigate("/products/new")}><Plus size={16} /> {t("products.new")}</Btn>
          </>
        }
      />

      <div className="row" style={{ marginBottom: 14, gap: 12, flexWrap: "wrap" }}>
        <SearchBox placeholder={t("products.search")} style={{ width: 320 }} value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="tabs">
          <button className="tab" aria-selected={cat === null} onClick={() => setCat(null)}>{t("products.allCategories")}</button>
          {categories.map((c) => (
            <button key={c.id} className="tab" aria-selected={cat === c.id} onClick={() => setCat(c.id)}>{c.name}</button>
          ))}
        </div>
      </div>

      {error ? (
        <Card head={false} bodyClass="card__body">
          <Empty title={t("products.loadFailed")} text={`${error.message}${error.code ? ` (${error.code})` : ""}`} />
        </Card>
      ) : loading ? (
        <Card head={false} bodyClass="card__body"><div className="muted">{t("common.loading")}</div></Card>
      ) : list.length === 0 ? (
        <Card head={false} bodyClass="card__body">
          <Empty title={products.length === 0 ? t("products.empty") : t("common.notFound")} text={products.length === 0 ? t("products.emptyText") : undefined} />
        </Card>
      ) : (
        <div className="product-grid">
          {list.map((p) => (
            <div key={p.id} className="product-card" style={{ cursor: "default" }}>
              <button
                type="button"
                onClick={() => navigate(`/products/${p.id}/edit`)}
                style={{ all: "unset", cursor: "pointer", display: "block" }}
                aria-label={`${t("common.edit")}: ${p.name}`}
              >
                <div className="product-card__photo">
                  <ProductPhoto imagePath={p.image_path} name={p.name} />
                </div>
              </button>
              <div className="product-card__body">
                <div className="row" style={{ justifyContent: "space-between", gap: 6 }}>
                  <span className="product-card__meta">{categories.find((c) => c.id === p.category_id)?.name ?? "—"}</span>
                  <Badge tone={p.is_archived ? "neutral" : p.is_available ? "success" : "danger"}>
                    {p.is_archived ? t("products.archived") : p.is_available ? t("products.available") : t("products.hidden")}
                  </Badge>
                </div>
                <div className="product-card__name">{p.name}</div>
                <div className="muted" style={{ fontSize: 11.5 }}>{modeLabel()[p.stock_mode]}</div>
                <div className="row" style={{ justifyContent: "space-between", marginTop: "auto", paddingTop: 6 }}>
                  <span className="product-card__price num" style={{ paddingTop: 0 }}>
                    {formatMoney(p.selling_price_minor)}
                  </span>
                  <span className="row" style={{ gap: 4 }}>
                    <Btn
                      variant="ghost"
                      size="sm"
                      disabled={busy || p.is_archived}
                      title={p.is_available ? t("products.hidden") : t("products.available")}
                      onClick={() => void toggleAvailability(p.id, !p.is_available)}
                    >
                      {p.is_available ? <Eye size={15} /> : <EyeOff size={15} />}
                    </Btn>
                    <Btn variant="ghost" size="sm" onClick={() => navigate(`/products/${p.id}/edit`)} aria-label={t("common.edit")}>
                      <Pencil size={15} />
                    </Btn>
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {catOpen && (
        <Modal
          title={t("products.categories")}
          onClose={() => setCatOpen(false)}
          foot={<>
            <Btn variant="secondary" onClick={() => setCatOpen(false)}>{t("common.close")}</Btn>
            <Btn variant="primary" onClick={() => void createCategory()} disabled={busy || !catName.trim()}>{t("common.add")}</Btn>
          </>}
        >
          <div className="col" style={{ gap: 14 }}>
            <div className="col" style={{ gap: 6 }}>
              {categories.map((c) => (
                <div key={c.id} className="row" style={{ justifyContent: "space-between", padding: "8px 10px", background: "var(--surface-2)", borderRadius: "var(--radius-sm)" }}>
                  <span style={{ fontWeight: 600 }}>{c.name}</span>
                  <span className="muted">{products.filter((p) => p.category_id === c.id).length}</span>
                </div>
              ))}
            </div>
            <Field label={t("common.name")} required>
              <Input value={catName} onChange={(e) => setCatName(e.target.value)} placeholder={t("common.category")} autoFocus />
            </Field>
          </div>
        </Modal>
      )}
    </div>
  );
}
