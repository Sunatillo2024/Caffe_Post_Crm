import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Check, Plus, ShoppingBasket } from "lucide-react";
import { SearchBox, Btn, Card, Empty } from "../components/ui";
import { ProductPhoto } from "../components/ProductPhoto";
import { useToast } from "../lib/toast";
import { api, ApiError, type Category, type Order, type Product, type Table } from "../lib/api";
import { formatMoney, formatQty } from "../lib/format";
import { t } from "../i18n";

const asError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", t("common.error"));

export default function ProductSelection() {
  const { id } = useParams();
  const tableId = Number(id);
  const navigate = useNavigate();
  const { toast } = useToast();

  const [table, setTable] = useState<Table | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState<number | null>(null);

  const [cat, setCat] = useState<number | null>(null);
  const [q, setQ] = useState("");

  const load = useCallback(async () => {
    try {
      const [currentTable, productList, categoryList] = await Promise.all([
        api.tables.get(tableId),
        api.products.list({ available_only: true }),
        api.categories.list(),
      ]);
      setTable(currentTable);
      setProducts(productList);
      setCategories(categoryList);
      setOrder(currentTable.active_order_id ? await api.orders.get(currentTable.active_order_id) : null);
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

  const list = useMemo(() => {
    let items = products;
    if (cat !== null) items = items.filter((p) => p.category_id === cat);
    if (q.trim()) {
      const needle = q.trim().toLowerCase();
      items = items.filter((p) => p.name.toLowerCase().includes(needle));
    }
    return items;
  }, [products, cat, q]);

  if (loading) {
    return <div className="page"><Card head={false} bodyClass="card__body"><div className="muted">{t("common.loading")}</div></Card></div>;
  }

  if (error || !table) {
    return (
      <div className="page">
        <Card><Empty title={t("common.error")} text={error ?? t("tables.empty")} /></Card>
      </div>
    );
  }

  if (!order) {
    return (
      <div className="page">
        <div className="row" style={{ marginBottom: 16 }}>
          <Btn variant="ghost" size="sm" onClick={() => navigate("/tables")}><ArrowLeft size={15} /> {t("tables.title")}</Btn>
        </div>
        <Card head={false} bodyClass="card__body">
          <Empty title={t("select.noOrder")} text={t("select.noOrderText")} />
          <div className="row" style={{ justifyContent: "center" }}>
            <Btn variant="primary" onClick={() => navigate("/tables")}>{t("tables.title")}</Btn>
          </div>
        </Card>
      </div>
    );
  }

  const add = async (product: Product) => {
    setAdding(product.id);
    try {
      const updated = await api.orders.addItem(order.id, { product_id: product.id, qty_milli: 1000 });
      setOrder(updated);
      toast("success", t("select.added", { name: product.name }));
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setAdding(null);
    }
  };

  const activeItems = order.items.filter((i) => i.status === "active");

  return (
    <div className="page" style={{ display: "flex", flexDirection: "column" }}>
      <div className="row" style={{ marginBottom: 14, flexWrap: "wrap" }}>
        <Btn variant="ghost" size="sm" onClick={() => navigate(`/tables/${table.id}`)}><ArrowLeft size={15} /> {t("tables.table", { n: table.number })}</Btn>
        <span style={{ fontWeight: 700, fontSize: 16 }}>{t("select.title")}</span>
        <span className="muted" style={{ fontSize: 12.5 }}>№{order.id}</span>
        <div className="spacer" />
      </div>

      <div className="row" style={{ marginBottom: 14, gap: 12, flexWrap: "wrap" }}>
        <SearchBox lg placeholder={t("select.search")} style={{ flex: 1, minWidth: 260, maxWidth: 420 }} value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="tabs">
          <button className="tab" aria-selected={cat === null} onClick={() => setCat(null)}>{t("select.all")}</button>
          {categories.map((c) => (
            <button key={c.id} className="tab" aria-selected={cat === c.id} onClick={() => setCat(c.id)}>{c.name}</button>
          ))}
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) 310px", gap: 16, alignItems: "start", flex: 1, minHeight: 0 }}>
        <div className="product-grid">
          {list.map((p) => (
            <button
              key={p.id}
              onClick={() => void add(p)}
              disabled={adding === p.id || order.status !== "open"}
              className="product-card"
            >
              <div className="product-card__photo">
                <ProductPhoto imagePath={p.image_path} name={p.name} />
                <span className="product-card__add"><Plus size={16} /></span>
              </div>
              <div className="product-card__body">
                <div className="product-card__meta">
                  {categories.find((c) => c.id === p.category_id)?.name ?? "—"}
                </div>
                <div className="product-card__name">{p.name}</div>
                <div className="product-card__price num">
                  {formatMoney(p.selling_price_minor)}
                </div>
              </div>
            </button>
          ))}
          {list.length === 0 && (
            <div style={{ gridColumn: "1 / -1" }}>
              <Card>
                <Empty
                  title={t("select.empty")}
                  text={products.length === 0 ? t("select.emptyCatalog") : t("select.emptySearch")}
                />
              </Card>
            </div>
          )}
        </div>

        <div className="card" style={{ padding: 16, display: "flex", flexDirection: "column", gap: 12, position: "sticky", top: 0 }}>
          <div className="row" style={{ gap: 8 }}>
            <ShoppingBasket size={16} style={{ color: "var(--accent)" }} />
            <span style={{ fontWeight: 700, fontSize: 14 }}>{t("tables.table", { n: table.number })} — {t("select.currentBill")}</span>
          </div>
          <div className="col" style={{ gap: 6, maxHeight: 260, overflowY: "auto" }}>
            {activeItems.map((i) => (
              <div key={i.id} className="row" style={{ justifyContent: "space-between", fontSize: 13 }}>
                <span style={{ color: "var(--text-2)" }}>{formatQty(i.qty_milli)} × {i.name}</span>
                <span className="num" style={{ fontWeight: 600 }}>{formatMoney(i.line_total_minor)}</span>
              </div>
            ))}
            {activeItems.length === 0 && <div className="muted">{t("select.stillEmpty")}</div>}
          </div>
          <hr className="divider" style={{ margin: "4px 0" }} />
          <div className="row" style={{ justifyContent: "space-between", alignItems: "baseline" }}>
            <span style={{ fontWeight: 700 }}>{t("common.total")}</span>
            <span style={{ fontWeight: 700, fontSize: 21 }} className="num">
              {formatMoney(order.total_minor)}
            </span>
          </div>
          <Btn variant="primary" block onClick={() => navigate(`/tables/${table.id}`)}><Check size={16} /> {t("select.finish")}</Btn>
          <Btn variant="secondary" size="sm" block disabled={activeItems.length === 0} onClick={() => navigate(`/tables/${table.id}/checkout`)}>{t("select.toPayment")}</Btn>
        </div>
      </div>
    </div>
  );
}
