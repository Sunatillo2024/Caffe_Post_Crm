import { useState } from "react";
import { Building2, CheckCircle2, Plus, Store, UserPlus, Users, Wallet } from "lucide-react";
import { PageHead } from "../components/layout";
import { Badge, Btn, Card, Empty, Field, Input, Modal, Select } from "../components/ui";
import { useApi } from "../lib/useApi";
import { adminApi, ApiError } from "../lib/api";
import { formatDate, formatMoney } from "../lib/format";
import { api } from "../lib/api";
import { t } from "../i18n";

interface CafeForm {
  name: string;
  address: string;
  owner_username: string;
  owner_pin: string;
}

interface OwnerForm {
  username: string;
  pin: string;
  cafe_id: string;
}

const emptyCafeForm: CafeForm = { name: "", address: "", owner_username: "", owner_pin: "" };
const emptyOwnerForm: OwnerForm = { username: "", pin: "", cafe_id: "" };

export default function AdminDashboard() {
  const stats = useApi(() => adminApi.stats(), []);
  const cafes = useApi(() => adminApi.cafes(), []);
  const perCafe = useApi(() => adminApi.cafeStats(), []);
  const users = useApi(() => adminApi.users(), []);
  const backups = useApi(() => api.backups.list(), []);
  const [backupBusy, setBackupBusy] = useState(false);

  const [cafeOpen, setCafeOpen] = useState(false);
  const [ownerOpen, setOwnerOpen] = useState(false);
  const [cafeForm, setCafeForm] = useState<CafeForm>(emptyCafeForm);
  const [ownerForm, setOwnerForm] = useState<OwnerForm>(emptyOwnerForm);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = () => {
    stats.reload();
    cafes.reload();
    perCafe.reload();
    users.reload();
    backups.reload();
  };

  const createBackup = async () => {
    setBackupBusy(true);
    setFormError(null);
    try {
      const created = await api.backups.create();
      setNotice(`${t("settings.backupCreated")}: ${created.name}`);
      backups.reload();
    } catch (err) {
      fail(err);
    } finally {
      setBackupBusy(false);
    }
  };

  const restoreBackup = async (name: string) => {
    if (!window.confirm(t("settings.restoreConfirm"))) return;
    setBackupBusy(true);
    setFormError(null);
    try {
      await api.backups.restore(name);
      setNotice(t("settings.restored"));
      refresh();
    } catch (err) {
      fail(err);
    } finally {
      setBackupBusy(false);
    }
  };

  const fail = (err: unknown) => {
    if (err instanceof ApiError) {
      const field = err.fieldErrors[0];
      setFormError(field ? `${field.field}: ${field.message}` : `${err.message} (${err.code})`);
    } else {
      setFormError(t("common.error"));
    }
  };

  const submitCafe = async () => {
    setSaving(true);
    setFormError(null);
    try {
      await adminApi.createCafe({
        name: cafeForm.name.trim(),
        address: cafeForm.address.trim(),
        owner_username: cafeForm.owner_username.trim(),
        owner_pin: cafeForm.owner_pin,
      });
      setCafeOpen(false);
      setCafeForm(emptyCafeForm);
      setNotice(t("admin.cafeCreated"));
      refresh();
    } catch (err) {
      fail(err);
    } finally {
      setSaving(false);
    }
  };

  const submitOwner = async () => {
    setSaving(true);
    setFormError(null);
    try {
      await adminApi.createOwner({
        username: ownerForm.username.trim(),
        pin: ownerForm.pin,
        cafe_id: ownerForm.cafe_id ? Number(ownerForm.cafe_id) : null,
      });
      setOwnerOpen(false);
      setOwnerForm(emptyOwnerForm);
      setNotice(t("admin.ownerCreated"));
      refresh();
    } catch (err) {
      fail(err);
    } finally {
      setSaving(false);
    }
  };

  const toggleCafe = async (id: number, isActive: boolean) => {
    setFormError(null);
    try {
      await adminApi.updateCafe(id, { is_active: !isActive });
      refresh();
    } catch (err) {
      fail(err);
    }
  };

  const toggleUser = async (id: number, isActive: boolean) => {
    setFormError(null);
    try {
      await adminApi.updateUser(id, { is_active: !isActive });
      refresh();
    } catch (err) {
      fail(err);
    }
  };

  const s = stats.data;
  const cafeList = cafes.data ?? [];
  const cafeStats = perCafe.data ?? [];
  const userList = users.data ?? [];
  const ownerCafes = cafeList;

  return (
    <div className="page">
      <PageHead
        title={t("admin.title")}
        sub={t("admin.sub")}
        actions={
          <>
            <Btn variant="secondary" onClick={() => { setFormError(null); setOwnerOpen(true); }}>
              <UserPlus size={16} /> {t("admin.newOwner")}
            </Btn>
            <Btn variant="primary" onClick={() => { setFormError(null); setCafeOpen(true); }}>
              <Plus size={16} /> {t("admin.newCafe")}
            </Btn>
          </>
        }
      />

      {notice && (
        <div className="row" style={{ marginBottom: 12, gap: 8, color: "var(--success)", fontWeight: 600 }}>
          <CheckCircle2 size={16} /> {notice}
        </div>
      )}
      {formError && !cafeOpen && !ownerOpen && (
        <div className="row" style={{ marginBottom: 12, color: "var(--danger)", fontWeight: 600 }}>{formError}</div>
      )}

      <div className="stat-grid">
        <div className="stat-card">
          <span className="stat-card__label"><Building2 size={13} /> {t("admin.totalCafes")}</span>
          <span className="stat-card__value">{stats.loading ? "…" : s?.total_cafes ?? 0}</span>
        </div>
        <div className="stat-card">
          <span className="stat-card__label"><Store size={13} /> {t("admin.activeCafes")}</span>
          <span className="stat-card__value">{stats.loading ? "…" : s?.active_cafes ?? 0}</span>
        </div>
        <div className="stat-card">
          <span className="stat-card__label"><Users size={13} /> {t("admin.totalOwners")}</span>
          <span className="stat-card__value">{stats.loading ? "…" : s?.total_owners ?? 0}</span>
        </div>
        <div className="stat-card">
          <span className="stat-card__label"><Wallet size={13} /> {t("admin.totalRevenue")}</span>
          <span className="stat-card__value stat-card__value--money">
            {formatMoney(stats.data?.total_revenue_minor ?? 0)}
          </span>
        </div>
      </div>

      {stats.error && <Card head={false} bodyClass="card__body"><Empty title={t("admin.loadFailed")} text={`${stats.error.message} (${stats.error.code})`} /></Card>}

      <div style={{ marginBottom: 16 }}>
      <Card
        title={t("admin.perCafe")}
        sub={t("admin.sub")}
        bodyClass="card__body--flush"
      >
        {perCafe.error ? (
          <Empty title={t("admin.loadFailed")} text={perCafe.error.message} />
        ) : perCafe.loading ? (
          <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
        ) : cafeStats.length === 0 ? (
          <Empty title={t("admin.perCafe")} text={t("admin.createCafeHint")} />
        ) : (
          <table className="tbl tbl--sm">
            <thead>
              <tr>
                <th>{t("admin.cafe")}</th>
                <th>{t("common.status")}</th>
                <th className="num" style={{ textAlign: "right" }}>{t("admin.ordersTotal")}</th>
                <th className="num" style={{ textAlign: "right" }}>{t("admin.revenue")}</th>
                <th className="num" style={{ textAlign: "right" }}>{t("admin.refunds")}</th>
                <th className="num" style={{ textAlign: "right" }}>{t("admin.tablesCount")}</th>
                <th className="num" style={{ textAlign: "right" }}>{t("admin.productsCount")}</th>
              </tr>
            </thead>
            <tbody>
              {cafeStats.map((row) => (
                <tr key={row.cafe_id}>
                  <td style={{ fontWeight: 600 }}>{row.name}</td>
                  <td>
                    <Badge tone={row.is_active ? "success" : "danger"}>
                      {row.is_active ? t("admin.active") : t("admin.inactive")}
                    </Badge>
                  </td>
                  <td className="num" style={{ textAlign: "right" }}>{row.orders_count}</td>
                  <td className="num" style={{ textAlign: "right", fontWeight: 600 }}>
                    {formatMoney(row.revenue_minor)}
                  </td>
                  <td className="num" style={{ textAlign: "right", color: row.refunds_minor ? "var(--danger)" : undefined }}>
                    {formatMoney(row.refunds_minor)}
                  </td>
                  <td className="num" style={{ textAlign: "right" }}>{row.tables_count}</td>
                  <td className="num" style={{ textAlign: "right" }}>{row.products_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      </div>

      <Card
        title={t("settings.backup")}
        actions={
          <Btn variant="secondary" size="sm" onClick={() => void createBackup()} disabled={backupBusy}>
            <Plus size={15} /> {t("settings.backupNow")}
          </Btn>
        }
        bodyClass="card__body--flush"
      >
        {backups.error ? (
          <Empty title={t("settings.backupFailed")} text={backups.error.message} />
        ) : backups.loading ? (
          <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
        ) : (backups.data ?? []).length === 0 ? (
          <Empty title={t("settings.backupEmpty")} text={t("settings.backupNow")} />
        ) : (
          <table className="tbl tbl--sm">
            <thead>
              <tr>
                <th>{t("common.name")}</th>
                <th>{t("common.date")}</th>
                <th>{t("common.actions")}</th>
              </tr>
            </thead>
            <tbody>
              {(backups.data ?? []).slice(0, 5).map((b) => (
                <tr key={b.name}>
                  <td className="num" style={{ fontFamily: "var(--font-mono)", fontSize: 12 }}>{b.name}</td>
                  <td className="num">{formatDate(b.created_at)}</td>
                  <td style={{ textAlign: "right" }}>
                    <Btn variant="secondary" size="sm" onClick={() => void restoreBackup(b.name)} disabled={backupBusy}>
                      {t("settings.restore")}
                    </Btn>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <div className="two-col" style={{ marginTop: 16 }}>
        <Card title={t("admin.cafes")} sub={`${cafeList.length}`} bodyClass="card__body--flush">
          {cafes.error ? (
            <Empty title={t("admin.loadFailed")} text={cafes.error.message} />
          ) : cafes.loading ? (
            <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
          ) : cafeList.length === 0 ? (
            <Empty title={t("admin.cafes")} text={t("admin.createCafeHint")} />
          ) : (
            <table className="tbl tbl--sm">
              <thead>
                <tr><th>{t("common.name")}</th><th>{t("admin.owner")}</th><th>{t("common.status")}</th><th style={{ width: 130 }} /></tr>
              </thead>
              <tbody>
                {cafeList.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{c.name}</div>
                      <div className="muted" style={{ fontSize: 12 }}>{c.address || "—"}</div>
                    </td>
                    <td className="muted">{c.owner_username ?? "—"}</td>
                    <td><Badge tone={c.is_active ? "success" : "danger"}>{c.is_active ? t("admin.active") : t("admin.inactive")}</Badge></td>
                    <td style={{ textAlign: "right" }}>
                      <Btn variant={c.is_active ? "ghost" : "secondary"} size="sm" onClick={() => void toggleCafe(c.id, c.is_active)}>
                        {c.is_active ? t("admin.inactive") : t("admin.active")}
                      </Btn>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <Card title={t("admin.owners")} sub={`${userList.length}`} bodyClass="card__body--flush">
          {users.error ? (
            <Empty title={t("admin.loadFailed")} text={users.error.message} />
          ) : users.loading ? (
            <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
          ) : (
            <table className="tbl tbl--sm">
              <thead>
                <tr><th>{t("admin.ownerLogin")}</th><th>{t("common.status")}</th><th>{t("admin.cafe")}</th><th>{t("common.status")}</th><th style={{ width: 130 }} /></tr>
              </thead>
              <tbody>
                {userList.map((u) => (
                  <tr key={u.id}>
                    <td style={{ fontWeight: 600 }}>{u.username}</td>
                    <td><Badge tone={u.role === "admin" ? "accent" : "info"}>{u.role === "admin" ? t("nav.roleAdmin") : t("nav.roleOwner")}</Badge></td>
                    <td className="muted">{u.cafe_id ?? "—"}</td>
                    <td><Badge tone={u.is_active ? "success" : "danger"}>{u.is_active ? t("admin.active") : t("admin.inactive")}</Badge></td>
                    <td style={{ textAlign: "right" }}>
                      <Btn variant={u.is_active ? "ghost" : "secondary"} size="sm" onClick={() => void toggleUser(u.id, u.is_active)}>
                        {u.is_active ? t("admin.inactive") : t("admin.active")}
                      </Btn>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>

      {cafeOpen && (
        <Modal
          title={t("admin.newCafe")}
          onClose={() => setCafeOpen(false)}
          foot={
            <>
              <Btn variant="secondary" onClick={() => setCafeOpen(false)}>{t("common.cancel")}</Btn>
              <Btn
                variant="primary"
                disabled={saving || !cafeForm.name.trim() || !cafeForm.owner_username.trim() || cafeForm.owner_pin.length !== 4}
                onClick={() => void submitCafe()}
              >
                {saving ? t("common.saving") : t("common.save")}
              </Btn>
            </>
          }
        >
          <div className="col" style={{ gap: 14 }}>
            <Field label={t("admin.cafeName")} required>
              <Input value={cafeForm.name} onChange={(e) => setCafeForm({ ...cafeForm, name: e.target.value })} placeholder={t("settings.namePlaceholder")} />
            </Field>
            <Field label={t("admin.address")}>
              <Input value={cafeForm.address} onChange={(e) => setCafeForm({ ...cafeForm, address: e.target.value })} />
            </Field>
            <Field label={t("admin.ownerLogin")} required hint={t("admin.createCafeHint")}>
              <Input value={cafeForm.owner_username} onChange={(e) => setCafeForm({ ...cafeForm, owner_username: e.target.value })} placeholder="owner2" />
            </Field>
            <Field label={t("admin.pin")} required>
              <Input
                value={cafeForm.owner_pin}
                inputMode="numeric"
                maxLength={4}
                onChange={(e) => setCafeForm({ ...cafeForm, owner_pin: e.target.value.replace(/\D/g, "").slice(0, 4) })}
                placeholder="0000"
              />
            </Field>
            {formError && <div className="field__error">{formError}</div>}
          </div>
        </Modal>
      )}

      {ownerOpen && (
        <Modal
          title={t("admin.newOwner")}
          onClose={() => setOwnerOpen(false)}
          foot={
            <>
              <Btn variant="secondary" onClick={() => setOwnerOpen(false)}>{t("common.cancel")}</Btn>
              <Btn
                variant="primary"
                disabled={saving || !ownerForm.username.trim() || ownerForm.pin.length !== 4}
                onClick={() => void submitOwner()}
              >
                {saving ? t("common.saving") : t("common.save")}
              </Btn>
            </>
          }
        >
          <div className="col" style={{ gap: 14 }}>
            <Field label={t("admin.ownerLogin")} required>
              <Input value={ownerForm.username} onChange={(e) => setOwnerForm({ ...ownerForm, username: e.target.value })} placeholder="owner3" />
            </Field>
            <Field label={t("admin.pin")} required>
              <Input
                value={ownerForm.pin}
                inputMode="numeric"
                maxLength={4}
                onChange={(e) => setOwnerForm({ ...ownerForm, pin: e.target.value.replace(/\D/g, "").slice(0, 4) })}
                placeholder="0000"
              />
            </Field>
            <Field label={t("admin.cafe")}>
              <Select value={ownerForm.cafe_id} onChange={(e) => setOwnerForm({ ...ownerForm, cafe_id: e.target.value })}>
                <option value="">— {t("common.none")} —</option>
                {ownerCafes.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </Select>
            </Field>
            {formError && <div className="field__error">{formError}</div>}
          </div>
        </Modal>
      )}
    </div>
  );
}
