import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Plus, Trash2, FlaskConical, ImagePlus, X } from "lucide-react";
import { Card, Btn, Field, Input, Select, Money, Empty } from "../components/ui";
import { useToast } from "../lib/toast";
import { api, ApiError, productImageUrl, type Category, type Product, type StockMode } from "../lib/api";
import { formatMoney } from "../lib/format";
import { t } from "../i18n";

interface RecipeLine {
  ingredient_id: number;
  qtyMilli: number;
}

const parseMoney = (value: string) => Math.round(parseFloat(value.replace(",", ".")) * 100) || 0;
const parseQty = (value: string) => Math.round((parseFloat(value.replace(",", ".")) || 0) * 1000);

const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 5 * 1024 * 1024;

const asError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", t("common.error"));

export default function ProductEditor() {
  const { id } = useParams();
  const productId = id ? Number(id) : null;
  const navigate = useNavigate();
  const { toast } = useToast();

  const [categories, setCategories] = useState<Category[]>([]);
  const [ingredients, setIngredients] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [categoryId, setCategoryId] = useState<number | "">("");
  const [unit, setUnit] = useState("шт");
  const [priceStr, setPriceStr] = useState("");
  const [costStr, setCostStr] = useState("");
  const [minStockStr, setMinStockStr] = useState("");
  const [stockMode, setStockMode] = useState<StockMode>("none");
  const [available, setAvailable] = useState(true);
  const [recipe, setRecipe] = useState<RecipeLine[]>([]);

  const [imagePath, setImagePath] = useState<string | null>(null);
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const fileInput = useRef<HTMLInputElement | null>(null);

  const load = useCallback(async () => {
    try {
      const [categoryList, productList] = await Promise.all([
        api.categories.list(true),
        api.products.list({ include_archived: false }),
      ]);
      setCategories(categoryList.filter((c) => !c.is_archived));
      setIngredients(productList.filter((p) => p.stock_mode === "simple" && p.id !== productId));

      if (productId) {
        const product = await api.products.get(productId);
        setName(product.name);
        setCategoryId(product.category_id ?? "");
        setUnit(product.unit);
        setPriceStr(String(product.selling_price_minor / 100).replace(".", ","));
        setCostStr(String(product.cost_price_minor / 100).replace(".", ","));
        setMinStockStr(product.min_stock_milli != null ? String(product.min_stock_milli / 1000).replace(".", ",") : "");
        setStockMode(product.stock_mode);
        setAvailable(product.is_available);
        setImagePath(product.image_path);
        if (product.stock_mode === "recipe") {
          const stored = await api.products.recipe(product.id);
          setRecipe(stored.items.map((i) => ({ ingredient_id: i.ingredient_id, qtyMilli: i.qty_milli })));
        }
      }
      setError(null);
    } catch (err) {
      setError(asError(err).message);
    } finally {
      setLoading(false);
    }
  }, [productId]);

  useEffect(() => {
    void load();
  }, [load]);

  // Local preview object URL must be revoked when replaced/unmounted.
  useEffect(() => {
    if (!pendingFile) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(pendingFile);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [pendingFile]);

  const pickFile = (file: File | null) => {
    if (!file) return;
    if (!ACCEPTED.includes(file.type)) {
      toast("error", t("products.photoHint"));
      return;
    }
    if (file.size > MAX_BYTES) {
      toast("error", t("products.photoHint"));
      return;
    }
    setPendingFile(file);
    if (productId) void uploadNow(productId, file);
  };

  const uploadNow = async (id: number, file: File) => {
    setUploading(true);
    try {
      const updated = await api.products.uploadImage(id, file);
      setImagePath(updated.image_path);
      setPendingFile(null);
      toast("success", t("common.saved"));
    } catch (err) {
      toast("error", `${t("products.photoError")}: ${asError(err).message}`);
    } finally {
      setUploading(false);
    }
  };

  const removeImage = async () => {
    setPendingFile(null);
    if (!imagePath) return;
    if (!productId) {
      setImagePath(null);
      return;
    }
    try {
      await api.products.removeImage(productId);
      setImagePath(null);
      toast("success", t("common.deleted"));
    } catch (err) {
      toast("error", asError(err).message);
    }
  };

  const save = async () => {
    if (!name.trim() || !priceStr.trim()) {
      toast("error", t("products.nameRequired"));
      return;
    }
    setSaving(true);
    try {
      const payload = {
        name: name.trim(),
        category_id: categoryId === "" ? null : Number(categoryId),
        unit,
        selling_price_minor: parseMoney(priceStr),
        cost_price_minor: parseMoney(costStr),
        stock_mode: stockMode,
        min_stock_milli: minStockStr.trim() ? parseQty(minStockStr) : null,
        is_available: available,
      };
      const saved = productId
        ? await api.products.update(productId, payload)
        : await api.products.create(payload);
      if (stockMode === "recipe") {
        await api.products.setRecipe(
          saved.id,
          recipe
            .filter((line) => line.ingredient_id && line.qtyMilli > 0)
            .map((line) => ({ ingredient_id: line.ingredient_id, qty_milli: line.qtyMilli })),
        );
      }
      if (pendingFile && !productId) {
        await api.products.uploadImage(saved.id, pendingFile);
      }
      toast("success", productId ? t("products.updatedMsg") : t("products.created"));
      navigate("/products");
    } catch (err) {
      const apiErr = asError(err);
      const field = apiErr.fieldErrors[0];
      toast("error", field ? `${field.field}: ${field.message}` : apiErr.message);
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <div className="page"><Card head={false} bodyClass="card__body"><div className="muted">{t("common.loading")}</div></Card></div>;
  }

  if (error) {
    return <div className="page"><Card><Empty title={t("products.loadFailed")} text={error} /></Card></div>;
  }

  const recipeCost = recipe.reduce((sum, line) => {
    const ingredient = ingredients.find((i) => i.id === line.ingredient_id);
    const cost = ingredient?.cost_price_minor ?? 0;
    return sum + Math.round((line.qtyMilli / 1000) * cost);
  }, 0);

  const previewSrc = previewUrl ?? productImageUrl(imagePath);

  return (
    <div className="page">
      <div className="row" style={{ marginBottom: 16 }}>
        <Btn variant="ghost" size="sm" onClick={() => navigate("/products")}><ArrowLeft size={15} /> {t("products.title")}</Btn>
        <span style={{ fontSize: 20, fontWeight: 700 }}>{productId ? `${t("products.editorEdit")} — ${name}` : t("products.editorNew")}</span>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)", alignItems: "start" }}>
        <div className="col" style={{ gap: 16 }}>
          <Card title={t("products.photo")} bodyClass="card__body">
            <div className="col" style={{ gap: 10 }}>
              <div className="image-drop">
                {previewSrc ? (
                  <img src={previewSrc} alt={name || t("products.photo")} />
                ) : (
                  <div className="image-drop__hint">
                    <ImagePlus size={30} strokeWidth={1.5} />
                    <span>{t("products.photoHint")}</span>
                  </div>
                )}
              </div>
              <input
                ref={fileInput}
                type="file"
                accept={ACCEPTED.join(",")}
                style={{ display: "none" }}
                onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
              />
              <div className="row" style={{ gap: 8 }}>
                <Btn variant="secondary" size="sm" onClick={() => fileInput.current?.click()} disabled={uploading || saving}>
                  <ImagePlus size={15} /> {previewSrc ? t("products.photoReplace") : t("products.photoUpload")}
                </Btn>
                {previewSrc && (
                  <Btn variant="ghost" size="sm" onClick={() => void removeImage()} disabled={uploading || saving}>
                    <X size={15} /> {t("products.photoRemove")}
                  </Btn>
                )}
              </div>
              <div className="hint-row">{t("products.photoHint")}</div>
            </div>
          </Card>

          <Card title={t("common.details")} bodyClass="card__body">
            <div className="col" style={{ gap: 14 }}>
              <Field label={t("products.name")} required><Input value={name} onChange={(e) => setName(e.target.value)} placeholder={t("products.namePh")} /></Field>
              <div className="grid grid--2">
                <Field label={t("common.category")}>
                  <Select value={categoryId} onChange={(e) => setCategoryId(e.target.value === "" ? "" : Number(e.target.value))}>
                    <option value="">— {t("common.none")} —</option>
                    {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </Select>
                </Field>
                <Field label={t("products.unit")}>
                  <Select value={unit} onChange={(e) => setUnit(e.target.value)}>
                    <option value="шт">{t("products.unitPiece")}</option>
                    <option value="кг">{t("products.unitKg")}</option>
                    <option value="л">{t("products.unitL")}</option>
                    <option value="порция">{t("products.unitPortion")}</option>
                  </Select>
                </Field>
              </div>
              <div className="grid grid--2">
                <Field label={t("products.price")} required>
                  <Input value={priceStr} onChange={(e) => setPriceStr(e.target.value)} inputMode="decimal" />
                </Field>
                <Field label={t("products.cost")}><Input value={costStr} onChange={(e) => setCostStr(e.target.value)} inputMode="decimal" /></Field>
              </div>
              <label className="row" style={{ gap: 8, fontSize: 13.5 }}>
                <input type="checkbox" checked={available} onChange={(e) => setAvailable(e.target.checked)} />
                {t("products.availableToggle")}
              </label>
            </div>
          </Card>
        </div>

        <div className="col" style={{ gap: 16 }}>
          <Card title={t("products.stockMode")} bodyClass="card__body">
            <div className="col" style={{ gap: 8 }}>
              {([
                { id: "recipe", label: t("products.stockRecipe"), desc: t("products.stockRecipeDesc") },
                { id: "simple", label: t("products.stockSimple"), desc: t("products.stockSimpleDesc") },
                { id: "none", label: t("products.stockNone"), desc: t("products.stockNoneDesc") },
              ] as const).map((m) => (
                <button
                  key={m.id}
                  onClick={() => setStockMode(m.id)}
                  className="row"
                  style={{
                    width: "100%", textAlign: "left", cursor: "pointer", gap: 12, padding: "10px 12px",
                    borderRadius: "var(--radius)", fontFamily: "inherit", border: `1.5px solid ${stockMode === m.id ? "var(--accent)" : "var(--border-strong)"}`,
                    background: stockMode === m.id ? "var(--accent-softer)" : "var(--surface)",
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 13.5 }}>{m.label}</div>
                    <div className="muted" style={{ fontSize: 12 }}>{m.desc}</div>
                  </div>
                </button>
              ))}
            </div>
          </Card>

          <Card
            title={stockMode === "recipe" ? t("products.recipe") : t("inventory.min")}
            sub={stockMode === "recipe" ? t("products.qtyPerPortion") : t("products.minStock")}
            actions={stockMode === "recipe" ? (
              <Btn
                variant="secondary"
                size="sm"
                onClick={() => setRecipe((lines) => [...lines, { ingredient_id: ingredients[0]?.id ?? 0, qtyMilli: 1000 }])}
                disabled={ingredients.length === 0}
              >
                <Plus size={14} /> {t("products.ingredient")}
              </Btn>
            ) : undefined}
            bodyClass="card__body"
          >
            {stockMode === "recipe" ? (
              <div className="col" style={{ gap: 10 }}>
                <div className="row" style={{ background: "var(--info-soft)", border: "1px solid var(--info-border)", borderRadius: "var(--radius)", padding: "10px 12px", fontSize: 13, color: "var(--info)" }}>
                  <FlaskConical size={16} /> {t("products.cost")}: <Money minor={recipeCost} bold /> / {t("products.unit")}
                </div>
                {ingredients.length === 0 && <div className="muted" style={{ fontSize: 13 }}>{t("products.addIngredient")}</div>}
                <table className="tbl tbl--sm">
                  <thead><tr><th>{t("products.ingredient")}</th><th className="num">{t("products.qtyPerUnit")}</th><th style={{ width: 40 }} /></tr></thead>
                  <tbody>
                    {recipe.map((line, index) => (
                      <tr key={`${line.ingredient_id}-${index}`}>
                        <td>
                          <Select
                            value={line.ingredient_id}
                            onChange={(e) => setRecipe((lines) => lines.map((l, i) => i === index ? { ...l, ingredient_id: Number(e.target.value) } : l))}
                          >
                            {ingredients.map((ing) => <option key={ing.id} value={ing.id}>{ing.name} ({ing.unit})</option>)}
                          </Select>
                        </td>
                        <td className="num" style={{ textAlign: "right" }}>
                          <Input
                            value={String(line.qtyMilli / 1000).replace(".", ",")}
                            inputMode="decimal"
                            onChange={(e) => setRecipe((lines) => lines.map((l, i) => i === index ? { ...l, qtyMilli: parseQty(e.target.value) } : l))}
                          />
                        </td>
                        <td style={{ textAlign: "right" }}>
                          <button className="link" style={{ color: "var(--danger)" }} aria-label={t("common.delete")} onClick={() => setRecipe((lines) => lines.filter((_, i) => i !== index))}><Trash2 size={14} /></button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {recipe.length === 0 && <div className="muted" style={{ fontSize: 13 }}>{t("products.recipe")}: —</div>}
              </div>
            ) : (
              <div className="col" style={{ gap: 14 }}>
                <Field label={t("products.minStock")} hint={t("products.photoHint")}>
                  <Input value={minStockStr} onChange={(e) => setMinStockStr(e.target.value)} inputMode="decimal" disabled={stockMode === "none"} />
                </Field>
                {stockMode === "simple" && priceStr && (
                  <div className="muted" style={{ fontSize: 13 }}>
                    {t("products.price")}: {formatMoney(parseMoney(priceStr))} · {t("products.cost")}: {formatMoney(parseMoney(costStr))}
                  </div>
                )}
              </div>
            )}
          </Card>

          <div className="row" style={{ gap: 10 }}>
            <Btn variant="primary" onClick={() => void save()} disabled={saving}>{saving ? t("common.saving") : t("common.save")}</Btn>
            <Btn variant="secondary" onClick={() => navigate("/products")}>{t("common.cancel")}</Btn>
          </div>
        </div>
      </div>
    </div>
  );
}
