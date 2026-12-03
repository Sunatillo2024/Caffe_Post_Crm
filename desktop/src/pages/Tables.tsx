import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Armchair,
  ChevronRight,
  Clock,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  ShoppingBasket,
  Trash2,
} from "lucide-react";
import { PageHead } from "../components/layout";
import { Badge, Btn, Card, Empty, Field, Input, Modal, Tabs } from "../components/ui";
import { useToast } from "../lib/toast";
import { useApi } from "../lib/useApi";
import { api, ApiError, type Table, type TableStatus } from "../lib/api";
import { formatDuration, formatMoney } from "../lib/format";
import { t } from "../i18n";

const statusMeta = (): Record<
  TableStatus,
  { label: string; tone: "success" | "accent" | "danger" | "neutral"; className: string }
> => ({
  available: { label: t("tables.available"), tone: "success", className: "" },
  occupied: { label: t("tables.occupied"), tone: "accent", className: "table-tile--occupied" },
  payment_pending: {
    label: t("tables.paymentPending"),
    tone: "danger",
    className: "table-tile--pending",
  },
  inactive: { label: t("tables.inactive"), tone: "neutral", className: "table-tile--inactive" },
});

const minutesSince = (iso: string) =>
  Math.max(1, Math.round((Date.now() - new Date(iso).getTime()) / 60000));

/** "Stol 4" / "Стол 4" repeats the number already shown in the tile — hide it. */
const isDefaultName = (name: string, number: number) =>
  new RegExp(`^(stol|стол)\\s*№?\\s*0*${number}$`, "i").test(name.trim());

type Filter = "all" | TableStatus;

interface TableForm {
  number: string;
  name: string;
  capacity: string;
  is_active: boolean;
}

const emptyForm = (nextNumber: number): TableForm => ({
  number: String(nextNumber),
  name: "",
  capacity: "4",
  is_active: true,
});

export default function Tables() {
  const navigate = useNavigate();
  const { toast } = useToast();
  const { data, error, loading, reload } = useApi(() => api.tables.list(), []);
  const [opening, setOpening] = useState<number | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [editor, setEditor] = useState<Table | null>(null);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState<TableForm>(emptyForm(1));
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const tables = useMemo(() => data ?? [], [data]);

  const counts = useMemo(
    () => ({
      all: tables.length,
      available: tables.filter((x) => x.status === "available").length,
      occupied: tables.filter((x) => x.status === "occupied").length,
      payment_pending: tables.filter((x) => x.status === "payment_pending").length,
      inactive: tables.filter((x) => x.status === "inactive").length,
    }),
    [tables],
  );

  const openAmount = useMemo(
    () =>
      tables
        .filter((x) => x.status === "occupied" || x.status === "payment_pending")
        .reduce((sum, x) => sum + (x.active_order_amount_minor ?? 0), 0),
    [tables],
  );

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return tables.filter((table) => {
      if (filter !== "all" && table.status !== filter) return false;
      if (!needle) return true;
      return (
        table.name.toLowerCase().includes(needle) ||
        String(table.number) === needle ||
        String(table.number).includes(needle)
      );
    });
  }, [tables, filter, query]);

  const openTable = async (table: Table) => {
    if (table.status === "inactive") {
      startEdit(table);
      return;
    }
    if (table.active_order_id) {
      navigate(`/tables/${table.id}`);
      return;
    }
    setOpening(table.id);
    try {
      const order = await api.orders.open(table.id);
      toast("success", t("tables.openedOrder", { id: order.id }));
      navigate(`/tables/${table.id}`);
    } catch (err) {
      const message = err instanceof ApiError ? err.message : t("common.error");
      toast("error", message);
      if (err instanceof ApiError && err.code === "NO_OPEN_SHIFT") navigate("/cash");
    } finally {
      setOpening(null);
    }
  };

  const startCreate = () => {
    const next = tables.reduce((max, x) => Math.max(max, x.number), 0) + 1;
    setForm(emptyForm(next));
    setCreating(true);
    setEditor(null);
    setFormError(null);
  };

  function startEdit(table: Table) {
    setForm({
      number: String(table.number),
      name: isDefaultName(table.name, table.number) ? "" : table.name,
      capacity: String(table.capacity),
      is_active: table.is_active,
    });
    setEditor(table);
    setCreating(false);
    setFormError(null);
  }

  const closeEditor = () => {
    setCreating(false);
    setEditor(null);
    setFormError(null);
  };

  const save = async () => {
    const number = Number(form.number);
    const capacity = Number(form.capacity);
    if (!Number.isInteger(number) || number < 1) {
      setFormError(t("tables.numberHint"));
      return;
    }
    if (!Number.isInteger(capacity) || capacity < 1 || capacity > 100) {
      setFormError(t("tables.capacityHint"));
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      const payload = {
        number,
        name: form.name.trim() || undefined,
        capacity,
        is_active: form.is_active,
      };
      if (editor) {
        await api.tables.update(editor.id, payload);
      } else {
        await api.tables.create({ ...payload, number });
      }
      toast("success", t("tables.saved"));
      closeEditor();
      reload();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    if (!editor) return;
    if (!window.confirm(t("tables.deleteConfirm", { n: editor.number }))) return;
    setSaving(true);
    setFormError(null);
    try {
      await api.tables.remove(editor.id);
      toast("success", t("tables.deleted"));
      closeEditor();
      reload();
    } catch (err) {
      setFormError(
        err instanceof ApiError
          ? err.code === "TABLE_HAS_ACTIVE_ORDER"
            ? t("tables.deleteBlocked")
            : err.message
          : t("common.error"),
      );
    } finally {
      setSaving(false);
    }
  };

  const filters: { id: Filter; label: string }[] = [
    { id: "all", label: `${t("tables.filterAll")} · ${counts.all}` },
    { id: "available", label: `${t("tables.available")} · ${counts.available}` },
    { id: "occupied", label: `${t("tables.occupied")} · ${counts.occupied}` },
    {
      id: "payment_pending",
      label: `${t("tables.paymentPending")} · ${counts.payment_pending}`,
    },
    { id: "inactive", label: `${t("tables.inactive")} · ${counts.inactive}` },
  ];

  return (
    <div className="page">
      <PageHead
        title={t("tables.title")}
        sub={t("tables.sub")}
        actions={
          <>
            <Btn variant="ghost" size="sm" onClick={reload} disabled={loading}>
              <RefreshCw size={15} className={loading ? "spin" : undefined} />{" "}
              {loading ? t("common.loading") : t("common.refresh")}
            </Btn>
            <Btn variant="primary" onClick={startCreate}>
              <Plus size={16} /> {t("tables.add")}
            </Btn>
          </>
        }
      />

      {error && (
        <Card head={false} bodyClass="card__body">
          <Empty
            title={t("tables.loadFailed")}
            text={`${error.message}${error.code ? ` (${error.code})` : ""}`}
          />
          <div className="row" style={{ justifyContent: "center" }}>
            <Btn variant="secondary" onClick={reload}>
              {t("common.retry")}
            </Btn>
          </div>
        </Card>
      )}

      {!error && loading && (
        <Card head={false} bodyClass="card__body">
          <div className="muted">{t("common.loading")}</div>
        </Card>
      )}

      {!error && !loading && tables.length > 0 && (
        <>
          <div
            className="grid"
            style={{
              gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
              marginBottom: 16,
            }}
          >
            {[
              { label: t("tables.total"), value: String(counts.all), foot: t("tables.hall") },
              {
                label: t("tables.freeNow"),
                value: String(counts.available),
                foot: t("tables.freeFoot"),
              },
              {
                label: t("tables.busyNow"),
                value: String(counts.occupied + counts.payment_pending),
                foot: `${t("tables.pendingFoot")}: ${counts.payment_pending}`,
              },
              {
                label: t("tables.openAmount"),
                value: formatMoney(openAmount),
                foot: t("common.open"),
                money: true,
              },
            ].map((s) => (
              <div className="stat-card" key={s.label}>
                <div className="stat-card__label">{s.label}</div>
                <div
                  className={`stat-card__value num${s.money ? " stat-card__value--money" : ""}`}
                >
                  {s.value}
                </div>
                <div style={{ fontSize: 12, color: "var(--text-3)" }}>{s.foot}</div>
              </div>
            ))}
          </div>

          <div className="table-toolbar" style={{ flexWrap: "wrap", gap: 10 }}>
            <Tabs items={filters} value={filter} onChange={(id) => setFilter(id as Filter)} />
            <div className="row" style={{ marginLeft: "auto", gap: 10 }}>
              <div style={{ position: "relative" }}>
                <Search
                  size={15}
                  style={{
                    position: "absolute",
                    left: 10,
                    top: "50%",
                    transform: "translateY(-50%)",
                    color: "var(--text-3)",
                  }}
                />
                <Input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={t("tables.search")}
                  style={{ paddingLeft: 32, width: 250 }}
                />
              </div>
              <span className="table-toolbar__count">
                {t("tables.shown", { n: visible.length, total: tables.length })}
              </span>
            </div>
          </div>

          {visible.length === 0 ? (
            <Card head={false} bodyClass="card__body">
              <Empty
                icon={<Armchair size={22} />}
                title={t("tables.noMatch")}
                text={t("tables.noMatchText")}
              />
            </Card>
          ) : (
            <div className="table-grid">
              {visible.map((table) => {
                const meta = statusMeta()[table.status];
                const occupied =
                  table.status === "occupied" || table.status === "payment_pending";
                const inactive = table.status === "inactive";
                const openedAt = table.active_order_opened_at;
                const defaultName = isDefaultName(table.name, table.number);
                const title = defaultName
                  ? t("tables.table", { n: table.number })
                  : table.name;

                return (
                  <div
                    key={table.id}
                    role="button"
                    tabIndex={0}
                    className={`table-tile ${meta.className}${
                      opening === table.id ? " table-tile--busy" : ""
                    }`}
                    onClick={() => void openTable(table)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        void openTable(table);
                      }
                    }}
                    aria-label={`${title} — ${meta.label}`}
                  >
                    <div className="table-tile__head">
                      <div className="table-tile__num num">{table.number}</div>
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div className="table-tile__name">{title}</div>
                        {(occupied || !defaultName) && (
                          <div className="table-tile__meta">
                            {occupied && table.active_order_id
                              ? `${t("tables.order")} №${table.active_order_id}`
                              : t("tables.table", { n: table.number })}
                          </div>
                        )}
                      </div>
                      <Badge tone={meta.tone}>{meta.label}</Badge>
                      <button
                        type="button"
                        className="icon-btn"
                        title={t("tables.edit")}
                        aria-label={`${t("tables.edit")}: ${title}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          startEdit(table);
                        }}
                        onKeyDown={(e) => e.stopPropagation()}
                      >
                        <Pencil size={14} />
                      </button>
                    </div>

                    {occupied && table.active_order_id ? (
                      <div className="table-tile__body">
                        <div className="table-tile__line">
                          <span>
                            <Clock size={13} />
                            {openedAt ? formatDuration(minutesSince(openedAt)) : "—"}
                          </span>
                          <span>
                            <ShoppingBasket size={13} />
                            {t("tables.items", { n: table.active_order_item_count })}
                          </span>
                        </div>
                        <div className="table-tile__line">
                          <span>
                            {table.status === "payment_pending"
                              ? t("tables.billRequested")
                              : t("tables.noBill")}
                          </span>
                          <span className="table-tile__amount num">
                            {formatMoney(table.active_order_amount_minor ?? 0)}
                          </span>
                        </div>
                      </div>
                    ) : (
                      <div className="table-tile__free">
                        <Armchair size={15} /> {t("tables.seats", { n: table.capacity })}
                        {!inactive && <Plus size={15} style={{ marginLeft: 6 }} />}
                        {!inactive && <span>{t("tables.openOrder")}</span>}
                        <ChevronRight
                          size={15}
                          style={{ marginLeft: "auto", color: "var(--text-3)" }}
                        />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}

      {!error && !loading && tables.length === 0 && (
        <Card head={false} bodyClass="card__body">
          <Empty
            icon={<Armchair size={22} />}
            title={t("tables.empty")}
            text={t("tables.emptyManageText")}
          />
          <div className="row" style={{ justifyContent: "center" }}>
            <Btn variant="primary" onClick={startCreate}>
              <Plus size={16} /> {t("tables.add")}
            </Btn>
          </div>
        </Card>
      )}

      {(creating || editor) && (
        <Modal
          title={creating ? t("tables.new") : t("tables.edit")}
          onClose={closeEditor}
          foot={
            <>
              {editor && (
                <Btn
                  variant="ghost"
                  onClick={() => void remove()}
                  disabled={saving}
                  style={{ color: "var(--danger)", marginRight: "auto" }}
                >
                  <Trash2 size={15} /> {t("common.delete")}
                </Btn>
              )}
              <Btn variant="secondary" onClick={closeEditor}>
                {t("common.cancel")}
              </Btn>
              <Btn
                variant="primary"
                onClick={() => void save()}
                disabled={saving || !form.number.trim()}
              >
                {saving ? t("common.saving") : t("common.save")}
              </Btn>
            </>
          }
        >
          <div className="col" style={{ gap: 14 }}>
            <div className="grid" style={{ gridTemplateColumns: "1fr 1fr", gap: 12 }}>
              <Field label={t("tables.number")} required hint={t("tables.numberHint")}>
                <Input
                  value={form.number}
                  inputMode="numeric"
                  onChange={(e) =>
                    setForm({ ...form, number: e.target.value.replace(/\D/g, "").slice(0, 4) })
                  }
                  placeholder="1"
                />
              </Field>
              <Field label={t("tables.capacity")} hint={t("tables.capacityHint")}>
                <Input
                  value={form.capacity}
                  inputMode="numeric"
                  onChange={(e) =>
                    setForm({
                      ...form,
                      capacity: e.target.value.replace(/\D/g, "").slice(0, 3),
                    })
                  }
                  placeholder="4"
                />
              </Field>
            </div>
            <Field label={t("tables.name")}>
              <Input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder={t("tables.namePlaceholder")}
                maxLength={64}
              />
            </Field>
            <label className="row" style={{ gap: 10, cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              />
              <span>
                <span style={{ fontWeight: 600 }}>{t("tables.active")}</span>
                <span className="muted" style={{ display: "block", fontSize: 12 }}>
                  {t("tables.activeHint")}
                </span>
              </span>
            </label>
            {editor && editor.active_order_id && (
              <div className="field__error">{t("tables.deleteBlocked")}</div>
            )}
            {formError && <div className="field__error">{formError}</div>}
          </div>
        </Modal>
      )}
    </div>
  );
}
