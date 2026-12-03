import { useEffect, useState } from "react";
import { Bot, CheckCircle2, Clock, RefreshCw, Send } from "lucide-react";
import { PageHead, ConnBadge } from "../components/layout";
import { Card, Btn, Field, Input, Badge, Modal, Empty } from "../components/ui";
import { useToast } from "../lib/toast";
import { useApi } from "../lib/useApi";
import { api, ApiError } from "../lib/api";
import { formatDateTime } from "../lib/format";
import { t } from "../i18n";

const asError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", t("common.error"));

const statusBadge = (status: string) => {
  if (status === "sent") return <Badge tone="success">{t("tg.statusSent")}</Badge>;
  if (status === "pending") return <Badge tone="warning">{t("tg.statusPending")}</Badge>;
  if (status === "failed") return <Badge tone="danger">{t("tg.statusFailed")}</Badge>;
  return <Badge tone="neutral">{status}</Badge>;
};

export default function TelegramSettings() {
  const { toast } = useToast();
  const settings = useApi(() => api.telegram.settings(), []);
  const outbox = useApi(() => api.telegram.outbox(), []);
  const logs = useApi(() => api.telegram.logs(), []);

  const [token, setToken] = useState("");
  const [chatId, setChatId] = useState("");
  const [time, setTime] = useState("21:00");
  const [enabled, setEnabled] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testOpen, setTestOpen] = useState(false);

  useEffect(() => {
    if (!settings.data) return;
    setChatId(settings.data.owner_chat_id);
    setTime(settings.data.report_time);
    setEnabled(settings.data.enabled);
  }, [settings.data]);

  const save = async () => {
    setSaving(true);
    try {
      await api.telegram.save({
        ...(token.trim() ? { bot_token: token.trim() } : {}),
        owner_chat_id: chatId.trim(),
        report_time: time,
        enabled,
      });
      toast("success", t("tg.saved"));
      setToken("");
      settings.reload();
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setSaving(false);
    }
  };

  const queueTest = async () => {
    setSaving(true);
    try {
      await api.telegram.test();
      toast("success", t("tg.test"));
      setTestOpen(false);
      outbox.reload();
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="page">
      <PageHead
        title={t("tg.title")}
        sub={t("tg.sub")}
        actions={<>
          <Btn variant="ghost" size="sm" onClick={() => { settings.reload(); outbox.reload(); logs.reload(); }} disabled={settings.loading}><RefreshCw size={15} /> {t("common.refresh")}</Btn>
          <ConnBadge online={settings.data?.enabled ?? false} />
        </>}
      />

      {settings.error && (
        <Card head={false} bodyClass="card__body">
          <Empty title={t("tg.loadFailed")} text={`${settings.error.message} (${settings.error.code})`} />
        </Card>
      )}

      {settings.data && (
        <div className="grid" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)", alignItems: "start" }}>
          <div className="col" style={{ gap: 16 }}>
            <Card title={t("tg.title")} bodyClass="card__body">
              <div className="col" style={{ gap: 14 }}>
                <Field
                  label={t("tg.token")}
                  hint={settings.data.token_set ? t("tg.tokenSet") : t("tg.tokenHint")}
                >
                  <Input value={token} onChange={(e) => setToken(e.target.value)} placeholder={settings.data.token_set ? "••••••" : "123456:ABC…"} />
                </Field>
                <Field label={t("tg.chat")} hint={t("tg.sub")}>
                  <Input value={chatId} onChange={(e) => setChatId(e.target.value)} inputMode="numeric" />
                </Field>
                <div className="grid grid--2">
                  <Field label={t("tg.time")}>
                    <Input type="time" value={time} onChange={(e) => setTime(e.target.value)} />
                  </Field>
                  <Field label={t("common.status")}>
                    <div style={{ display: "flex", gap: 8, alignItems: "center", height: 40 }}>
                      <label className="row" style={{ gap: 8, fontSize: 13.5 }}>
                        <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
                        {t("tg.enabled")}
                      </label>
                    </div>
                  </Field>
                </div>
                <div className="row" style={{ gap: 10 }}>
                  <Btn variant="primary" onClick={() => void save()} disabled={saving}><CheckCircle2 size={16} /> {saving ? t("common.saving") : t("common.save")}</Btn>
                  <Btn variant="secondary" onClick={() => setTestOpen(true)} disabled={saving}><Send size={16} /> {t("tg.test")}</Btn>
                </div>
              </div>
            </Card>

            <Card title={t("tg.outbox")} bodyClass="card__body--flush">
              {outbox.loading ? (
                <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
              ) : (outbox.data ?? []).length === 0 ? (
                <Empty title={t("tg.empty")} text={t("tg.test")} />
              ) : (
                <table className="tbl tbl--sm">
                  <thead><tr><th>{t("common.category")}</th><th>{t("common.status")}</th><th className="num">{t("tg.outbox")}</th><th>{t("common.date")}</th></tr></thead>
                  <tbody>
                    {(outbox.data ?? []).map((m) => (
                      <tr key={m.id}>
                        <td style={{ fontWeight: 600 }}>{m.channel}</td>
                        <td>{statusBadge(m.status)}</td>
                        <td className="num" style={{ textAlign: "right" }}>{m.attempts}</td>
                        <td className="num muted">{formatDateTime(m.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              <div className="hint-row" style={{ padding: "10px 16px" }}>
                <RefreshCw size={13} /> {t("tg.sub")}
              </div>
            </Card>
          </div>

          <div className="col" style={{ gap: 16 }}>
            <Card title={t("tg.title")} sub={t("tg.sub")} bodyClass="card__body">
              <div className="col" style={{ gap: 10 }}>
                <div className="row" style={{ gap: 8 }}>
                  <div style={{ width: 34, height: 34, borderRadius: "50%", background: "var(--info)", color: "#fff", display: "grid", placeItems: "center" }}><Bot size={17} /></div>
                  <div>
                    <div style={{ fontWeight: 700 }}>CafePOS</div>
                    <div className="muted" style={{ fontSize: 12 }}>{t("tg.sub")}</div>
                  </div>
                </div>
              </div>
            </Card>

            <Card title={t("tg.logs")} bodyClass="card__body--flush">
              {logs.loading ? (
                <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
              ) : (logs.data ?? []).length === 0 ? (
                <Empty title={t("tg.empty")} text={t("tg.logs")} />
              ) : (
                <table className="tbl tbl--sm">
                  <thead><tr><th>{t("common.time")}</th><th>{t("tg.outbox")}</th><th>{t("common.status")}</th></tr></thead>
                  <tbody>
                    {(logs.data ?? []).map((log) => (
                      <tr key={log.id}>
                        <td className="num">{formatDateTime(log.attempted_at)}</td>
                        <td>#{log.outbox_id}</td>
                        <td>{log.ok ? <Badge tone="success">{log.http_status ?? 200} OK</Badge> : <Badge tone="danger">{log.error ?? t("tg.statusFailed")}</Badge>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Card>
          </div>
        </div>
      )}

      {testOpen && (
        <Modal
          title={t("tg.test")}
          onClose={() => setTestOpen(false)}
          foot={<>
            <Btn variant="secondary" onClick={() => setTestOpen(false)}>{t("common.cancel")}</Btn>
            <Btn variant="primary" onClick={() => void queueTest()} disabled={saving}>{t("common.confirm")}</Btn>
          </>}
        >
          <div className="col" style={{ gap: 10 }}>
            <div className="row" style={{ gap: 8 }}>
              <Clock size={16} style={{ color: "var(--warning)" }} />
              <span className="muted">{t("tg.sub")}</span>
            </div>
            <Field label={t("tg.chat")}><Input value={chatId} readOnly /></Field>
          </div>
        </Modal>
      )}
    </div>
  );
}
