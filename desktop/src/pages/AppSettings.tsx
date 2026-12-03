import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Bot, Database, Printer, Save, Store, RefreshCw, ShieldCheck, Receipt, Info, RotateCcw, Languages } from "lucide-react";
import { PageHead } from "../components/layout";
import { Card, Btn, Field, Input, Select, Badge, Empty, Modal } from "../components/ui";
import { useToast } from "../lib/toast";
import { useApi } from "../lib/useApi";
import { api, ApiError, type BackupInfo, type SettingsSection } from "../lib/api";
import { formatDate, formatDateTime } from "../lib/format";
import { printTestSlipBrowser } from "../lib/print";
import { t } from "../i18n";
import { useLocale } from "../lib/locale";

interface SettingsBundle {
  cafe: SettingsSection;
  printer: SettingsSection;
  backup: SettingsSection;
  language: SettingsSection;
  currency: SettingsSection;
  receipt: SettingsSection;
  pos: SettingsSection;
}

const asError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", t("settings.sectionFailed"));

export default function AppSettings() {
  const { toast } = useToast();
  const { locale, setLanguage } = useLocale();
  const [section, setSection] = useState("cafe");
  const [saving, setSaving] = useState(false);
  const [busyTest, setBusyTest] = useState(false);
  const [retryingJob, setRetryingJob] = useState<string | null>(null);
  const [restoreTarget, setRestoreTarget] = useState<BackupInfo | null>(null);

  // Built per render so section labels follow the selected language.
  const sections = [
    { id: "cafe", label: t("settings.cafe"), icon: Store },
    { id: "receipt", label: t("settings.receipt"), icon: Receipt },
    { id: "printer", label: t("settings.printer"), icon: Printer },
    { id: "security", label: t("settings.security"), icon: ShieldCheck },
    { id: "language", label: t("settings.language"), icon: Languages },
    { id: "telegram", label: t("settings.telegram"), icon: Bot },
    { id: "about", label: t("settings.about"), icon: Info },
  ];

  const settings = useApi<SettingsBundle>(async () => {
    const [cafe, printer, backup, language, currency, receipt, pos] = await Promise.all([
      api.settings.get("cafe"),
      api.settings.get("printer"),
      api.settings.get("backup"),
      api.settings.get("language"),
      api.settings.get("currency"),
      api.settings.get("receipt"),
      api.settings.get("pos"),
    ]);
    return { cafe, printer, backup, language, currency, receipt, pos };
  }, []);

  const backups = useApi(() => api.backups.list(), []);
  const about = useApi(() => api.health(), []);
  const printers = useApi(() => api.printing.printers(), []);
  const printJobs = useApi(() => api.printing.jobs(8), []);

  const [cafeName, setCafeName] = useState("");
  const [cafeAddress, setCafeAddress] = useState("");
  const [cafePhone, setCafePhone] = useState("");
  const [transport, setTransport] = useState("browser");
  const [printerEnabled, setPrinterEnabled] = useState(false);
  const [autoPrint, setAutoPrint] = useState(false);
  const [queueName, setQueueName] = useState("");
  const [width, setWidth] = useState("80");
  const [copies, setCopies] = useState("1");
  const [footer, setFooter] = useState("");
  const [intervalHours, setIntervalHours] = useState("4");
  const [retentionDays, setRetentionDays] = useState("14");
  const [languageCode, setLanguageCode] = useState("ru");
  const [currencyCode, setCurrencyCode] = useState("KGS");
  const [discountPinEnabled, setDiscountPinEnabled] = useState(false);
  const [discountPin, setDiscountPin] = useState("");
  const [allowNegative, setAllowNegative] = useState(false);

  useEffect(() => {
    const data = settings.data;
    if (!data) return;
    setCafeName(String(data.cafe.name ?? ""));
    setCafeAddress(String(data.cafe.address ?? ""));
    setCafePhone(String(data.cafe.phone ?? ""));
    setTransport(data.printer.transport === "native" ? "native" : "browser");
    setPrinterEnabled(Boolean(data.printer.enabled));
    setAutoPrint(Boolean(data.printer.auto_print));
    setQueueName(String(data.printer.queue_name ?? ""));
    setWidth(String(data.printer.width_mm ?? 80));
    setCopies(String(data.printer.copies ?? 1));
    setFooter(String(data.receipt.footer ?? ""));
    setIntervalHours(String(data.backup.interval_hours ?? 4));
    setRetentionDays(String(data.backup.retention_days ?? 14));
    setLanguageCode(String(data.language.code ?? "ru"));
    setCurrencyCode(String(data.currency.code ?? "KGS"));
    setDiscountPinEnabled(Boolean(data.pos.discount_pin_enabled));
    setAllowNegative(Boolean(data.pos.allow_negative_stock));
  }, [settings.data]);

  // Installed printers plus the saved-but-missing queue (the printer may have
  // been unplugged), so the select never silently loses the current choice.
  const printerOptions = useMemo(() => {
    const names = (printers.data?.printers ?? []).map((p) => p.name);
    if (queueName && !names.includes(queueName)) names.unshift(queueName);
    return names;
  }, [printers.data, queueName]);

  const printerLabel = (name: string) => {
    const found = printers.data?.printers.find((p) => p.name === name);
    return found?.status ? `${name} · ${found.status}` : name;
  };

  // Empty selection means "use the Windows default printer" (spooler picks it);
  // the UI shows which queue that currently is so nothing feels implicit.
  const defaultPrinter = printers.data?.default ?? "";
  const effectivePrinter = queueName.trim() || defaultPrinter;

  const printerValues = () => ({
    transport,
    enabled: printerEnabled,
    auto_print: autoPrint,
    queue_name: queueName.trim(),
    width_mm: Number(width),
    copies: Number(copies),
  });

  const testPrint = async () => {
    setBusyTest(true);
    try {
      // Save first: the test must use exactly what the user just selected.
      await api.settings.put("printer", printerValues());
      if (transport === "browser") {
        // Browser transport: this workstation's own print dialog opens, so the
        // XP-58C must be chosen there (it is the Windows default receipt printer).
        printTestSlipBrowser({ cafeName: cafeName, widthMm: Number(width) });
        toast("success", t("settings.printerTestBrowser"));
        settings.reload();
        return;
      }
      const job = await api.printing.test();
      if (job.status === "failed") {
        toast("error", `${t("settings.printerTestFailed")}${job.error ? `: ${job.error}` : ""}`);
      } else if (job.status === "pending") {
        toast("error", `${t("settings.printerTestFailed")}${job.error ? `: ${job.error}` : ""}`);
      } else if (job.status === "rendered") {
        toast("success", t("settings.printerTestRendered"));
      } else {
        toast("success", t("settings.printerTestOk"));
      }
      printJobs.reload();
      printers.reload();
      settings.reload();
    } catch (err) {
      toast("error", `${t("settings.printerTestError")}: ${asError(err).message}`);
    } finally {
      setBusyTest(false);
    }
  };

  const retryPrintJob = async (jobId: string) => {
    setRetryingJob(jobId);
    try {
      const job = await api.printing.retry(jobId);
      if (job.status === "printed" || job.status === "rendered") {
        toast("success", t("settings.printStatus." + job.status));
      } else {
        toast("error", `${t("settings.printerTestFailed")}${job.error ? `: ${job.error}` : ""}`);
      }
      printJobs.reload();
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setRetryingJob(null);
    }
  };

  const save = async (target: "cafe" | "printer" | "backup" | "language" | "currency" | "receipt" | "pos") => {
    setSaving(true);
    try {
      const values: Record<string, unknown> =
        target === "cafe"
          ? { name: cafeName.trim(), address: cafeAddress.trim(), phone: cafePhone.trim() }
          : target === "printer"
            ? printerValues()
            : target === "backup"
              ? { interval_hours: Number(intervalHours), retention_days: Number(retentionDays) }
              : target === "receipt"
                ? { footer: footer.trim() }
                : target === "language"
                  ? { code: languageCode }
                  : target === "pos"
                    ? { discount_pin_enabled: discountPinEnabled, allow_negative_stock: allowNegative, ...(discountPin.trim() ? { pin: discountPin.trim() } : {}) }
                    : { code: currencyCode };
      await api.settings.put(target, values);
      toast("success", t("settings.sectionSaved"));
      if (target === "pos") setDiscountPin("");
      if (target === "language") setLanguage(languageCode === "uz" ? "uz" : "ru");
      settings.reload();
    } catch (err) {
      const apiErr = asError(err);
      const field = apiErr.fieldErrors[0];
      toast("error", field ? `${field.field}: ${field.message}` : apiErr.message);
    } finally {
      setSaving(false);
    }
  };

  const createBackup = async () => {
    setSaving(true);
    try {
      const created = await api.backups.create();
      toast("success", `${t("settings.backupCreated")}: ${created.name}`);
      backups.reload();
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setSaving(false);
    }
  };

  const restore = async () => {
    if (!restoreTarget) return;
    setSaving(true);
    try {
      await api.backups.restore(restoreTarget.name);
      toast("success", t("settings.restored"));
      setRestoreTarget(null);
      backups.reload();
    } catch (err) {
      toast("error", asError(err).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="page">
      <PageHead
        title={t("settings.title")}
        sub={t("settings.sub")}
        actions={<Btn variant="ghost" size="sm" onClick={() => { settings.reload(); backups.reload(); }} disabled={settings.loading}><RefreshCw size={15} /> {t("common.refresh")}</Btn>}
      />

      {settings.error && (
        <Card head={false} bodyClass="card__body">
          <Empty title={t("settings.loadFailed")} text={`${settings.error.message} (${settings.error.code})`} />
        </Card>
      )}

      {!settings.error && settings.loading && <Card head={false} bodyClass="card__body"><div className="muted">{t("common.loading")}</div></Card>}

      {settings.data && (
        <div className="grid" style={{ gridTemplateColumns: "230px minmax(0,1fr)", alignItems: "start" }}>
          <Card head={false} bodyClass="card__body">
            <div className="col" style={{ gap: 2 }}>
              {sections.map((s) => (
                <button
                  key={s.id}
                  onClick={() => setSection(s.id)}
                  className="nav-item"
                  aria-current={section === s.id ? "page" : undefined}
                  style={{ color: "var(--text)", background: section === s.id ? "var(--accent-soft)" : undefined }}
                >
                  <s.icon size={17} />
                  <span className="nav-item__label">{s.label}</span>
                </button>
              ))}
            </div>
          </Card>

          <div className="col" style={{ gap: 16 }}>
            {section === "cafe" && (
              <Card title={t("settings.cafe")} sub={t("settings.address")} bodyClass="card__body">
                <div className="grid grid--2" style={{ gap: 14, maxWidth: 760 }}>
                  <Field label={t("settings.cafeName")}><Input value={cafeName} onChange={(e) => setCafeName(e.target.value)} placeholder={t("settings.namePlaceholder")} /></Field>
                  <Field label={t("settings.address")}><Input value={cafeAddress} onChange={(e) => setCafeAddress(e.target.value)} /></Field>
                  <Field label={t("settings.phone")}><Input value={cafePhone} onChange={(e) => setCafePhone(e.target.value)} inputMode="tel" placeholder="+996 ..." /></Field>
                </div>
                <div className="row" style={{ marginTop: 14 }}>
                  <Btn variant="primary" onClick={() => void save("cafe")} disabled={saving}><Save size={16} /> {t("common.save")}</Btn>
                </div>
              </Card>
            )}

            {section === "receipt" && (
              <Card title={t("settings.receipt")} bodyClass="card__body">
                <div style={{ maxWidth: 520 }}>
                  <Field label={t("settings.footer")}><Input value={footer} onChange={(e) => setFooter(e.target.value)} placeholder={t("receipt.thanks")} /></Field>
                </div>
                <div className="row" style={{ marginTop: 14 }}>
                  <Btn variant="primary" onClick={() => void save("receipt")} disabled={saving}><Save size={16} /> {t("common.save")}</Btn>
                </div>
              </Card>
            )}

            {section === "printer" && (
              <>
                <Card title={t("settings.printer")} sub={transport === "native" ? "ESC/POS · Windows" : t("settings.transportBrowser")} bodyClass="card__body">
                  <div className="grid grid--2" style={{ gap: 14, maxWidth: 820 }}>
                    <Field label={t("settings.printerTransport")} hint={t("settings.printerTransportHint")}>
                      <Select value={transport} onChange={(e) => setTransport(e.target.value)}>
                        <option value="browser">{t("settings.transportBrowser")}</option>
                        <option value="native">{t("settings.transportNative")}</option>
                      </Select>
                    </Field>
                    <Field label={t("settings.printerWidth")} hint={t("settings.printerWidthHint")}>
                      <Select value={width} onChange={(e) => setWidth(e.target.value)}>
                        <option value="80">{t("settings.mm80")}</option>
                        <option value="58">{t("settings.mm58")}</option>
                      </Select>
                    </Field>
                    {transport === "native" && (
                      <>
                        <Field label={t("settings.printerSelect")} hint={t("settings.printerQueueHint")}>
                          <div className="row" style={{ gap: 8 }}>
                            <Select
                              value={queueName}
                              onChange={(e) => setQueueName(e.target.value)}
                              style={{ flex: 1 }}
                            >
                              <option value="">
                                {defaultPrinter
                                  ? t("settings.printerDefaultOption", { name: defaultPrinter })
                                  : t("settings.printerDefaultOptionMissing")}
                              </option>
                              {printerOptions.map((name) => (
                                <option key={name} value={name}>
                                  {printerLabel(name)}
                                  {printers.data?.printers.find((p) => p.name === name)?.is_default
                                    ? ` — ${t("settings.printerDefaultTag")}`
                                    : ""}
                                </option>
                              ))}
                            </Select>
                            <Btn
                              variant="secondary"
                              disabled={printers.loading}
                              onClick={() => printers.reload()}
                            >
                              <RefreshCw size={15} /> {t("settings.printerRefresh")}
                            </Btn>
                          </div>
                        </Field>
                        <Field label={t("settings.printerSelected")}>
                          <div
                            className="row"
                            style={{
                              minHeight: 38, padding: "0 12px", border: "1px solid var(--border-strong)",
                              borderRadius: "var(--radius)", background: "var(--surface-2)", fontSize: 13.5,
                            }}
                          >
                            <Printer size={15} />
                            <span style={{ fontWeight: 600 }}>{effectivePrinter || t("settings.printerNotSelected")}</span>
                            {!queueName.trim() && effectivePrinter && (
                              <span className="muted" style={{ fontSize: 12 }}>
                                · {t("settings.printerDefaultTag")}
                              </span>
                            )}
                          </div>
                        </Field>
                        <Field label={t("settings.printerCopies")}>
                          <Select value={copies} onChange={(e) => setCopies(e.target.value)}>
                            <option value="1">1</option><option value="2">2</option>
                            <option value="3">3</option><option value="4">4</option>
                            <option value="5">5</option>
                          </Select>
                        </Field>
                      </>
                    )}
                  </div>

                  {transport === "native" && printers.data?.message && (
                    <div className="hint-row" style={{ marginTop: 12 }}>
                      {(printers.data.printers.length === 0 ? "⚠ " : "") + printers.data.message}
                    </div>
                  )}

                  {transport === "native" && (
                    <div className="hint-row" style={{ marginTop: 10 }}>
                      {t("settings.printerDefaultHint")}
                    </div>
                  )}

                  {transport === "native" ? (
                    <div className="grid" style={{ gap: 10, marginTop: 14 }}>
                      <label className="row" style={{ gap: 8, fontSize: 14 }}>
                        <input type="checkbox" checked={printerEnabled} onChange={(e) => setPrinterEnabled(e.target.checked)} />
                        {t("settings.printerEnabled")}
                      </label>
                      <label className="row" style={{ gap: 8, fontSize: 14 }}>
                        <input type="checkbox" checked={autoPrint} onChange={(e) => setAutoPrint(e.target.checked)} />
                        {t("settings.printerAuto")}
                      </label>
                    </div>
                  ) : (
                    <>
                      <div className="hint-row" style={{ marginTop: 12 }}>{t("settings.transportBrowserNote")}</div>
                      <div className="hint-row" style={{ marginTop: 6 }}>{t("settings.transportBrowserListNote")}</div>
                    </>
                  )}
                  <div className="row" style={{ marginTop: 14 }}>
                    <Btn variant="primary" onClick={() => void save("printer")} disabled={saving}><Save size={16} /> {t("common.save")}</Btn>
                    <Btn variant="secondary" disabled={busyTest} onClick={() => void testPrint()}>
                      <Printer size={16} /> {busyTest ? t("common.saving") : t("settings.printerTest")}
                    </Btn>
                  </div>
                  {transport === "native" && (
                    <div className="hint-row" style={{ marginTop: 10 }}>{t("settings.printerOfflineNote")}</div>
                  )}
                </Card>

                <Card title={t("settings.printerJobs")} bodyClass="card__body--flush">
                  {printJobs.loading ? (
                    <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
                  ) : (printJobs.data ?? []).length === 0 ? (
                    <div className="muted" style={{ padding: 16 }}>{t("settings.printerJobsEmpty")}</div>
                  ) : (
                    <table className="tbl tbl--sm">
                      <thead><tr><th>{t("common.date")}</th><th>{t("settings.printerDoc")}</th><th>{t("common.status")}</th><th>{t("settings.printerError")}</th><th /></tr></thead>
                      <tbody>
                        {(printJobs.data ?? []).map((job) => (
                          <tr key={job.id}>
                            <td className="num">{formatDateTime(job.created_at)}</td>
                            <td>
                              {job.kind === "test"
                                ? t("settings.printerDocTest")
                                : job.kind === "refund"
                                  ? t("settings.printerDocRefund", { n: job.receipt_number ?? "—" })
                                  : t("settings.printerDocReceipt", { n: job.receipt_number ?? "—" })}
                            </td>
                            <td>
                              <Badge tone={job.status === "printed" || job.status === "rendered" ? "success" : job.status === "failed" ? "danger" : "warning"}>
                                {t("settings.printStatus." + job.status)}
                              </Badge>
                            </td>
                            <td className="muted" style={{ fontSize: 12 }}>{job.error ?? "—"}</td>
                            <td style={{ textAlign: "right" }}>
                              {(job.status === "failed" || job.status === "pending") && (
                                <Btn
                                  variant="ghost"
                                  size="sm"
                                  disabled={retryingJob === job.id}
                                  onClick={() => void retryPrintJob(job.id)}
                                >
                                  {retryingJob === job.id ? t("common.loading") : t("settings.printerRetry")}
                                </Btn>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </Card>
              </>
            )}

            {section === "backup" && (
              <>
                <Card title={t("settings.backup")} bodyClass="card__body">
                  <div className="grid grid--2" style={{ gap: 14, maxWidth: 760 }}>
                    <Field label={t("settings.backupInterval")}>
                      <Select value={intervalHours} onChange={(e) => setIntervalHours(e.target.value)}>
                        <option value="4">4</option>
                        <option value="8">8</option>
                        <option value="24">24</option>
                      </Select>
                    </Field>
                    <Field label={t("settings.backupRetention")}>
                      <Select value={retentionDays} onChange={(e) => setRetentionDays(e.target.value)}>
                        <option value="7">7</option>
                        <option value="14">14</option>
                        <option value="30">30</option>
                      </Select>
                    </Field>
                  </div>
                  <div className="row" style={{ marginTop: 14, gap: 10 }}>
                    <Btn variant="primary" onClick={() => void save("backup")} disabled={saving}><Save size={16} /> {t("common.save")}</Btn>
                    <Btn variant="secondary" onClick={() => void createBackup()} disabled={saving}><Database size={16} /> {t("settings.backupNow")}</Btn>
                  </div>
                </Card>
                <Card title={t("settings.backupList")} bodyClass="card__body--flush">
                  {backups.error ? (
                    <Empty title={t("settings.backupFailed")} text={backups.error.message} />
                  ) : backups.loading ? (
                    <div className="muted" style={{ padding: 16 }}>{t("common.loading")}</div>
                  ) : (backups.data ?? []).length === 0 ? (
                    <Empty title={t("settings.backupEmpty")} text={t("settings.backupNow")} />
                  ) : (
                    <table className="tbl tbl--sm">
                      <thead><tr><th>{t("common.name")}</th><th>{t("common.date")}</th><th className="num">MB</th><th>{t("common.actions")}</th></tr></thead>
                      <tbody>
                        {(backups.data ?? []).map((b) => (
                          <tr key={b.name}>
                            <td className="num" style={{ fontFamily: "var(--font-mono)", fontSize: 12 }}>{b.name}</td>
                            <td className="num">{formatDate(b.created_at)}</td>
                            <td className="num" style={{ textAlign: "right" }}>{(b.size_bytes / 1024 / 1024).toFixed(1)}</td>
                            <td style={{ textAlign: "right" }}>
                              <Btn variant="secondary" size="sm" onClick={() => setRestoreTarget(b)}><RotateCcw size={14} /> {t("settings.restore")}</Btn>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </Card>
              </>
            )}

            {section === "security" && (
              <Card title={t("settings.security")} sub={t("settings.discountPinHint")} bodyClass="card__body">
                <div className="col" style={{ gap: 14, maxWidth: 560 }}>
                  <label className="row" style={{ gap: 8, fontSize: 13.5 }}>
                    <input type="checkbox" checked={discountPinEnabled} onChange={(e) => setDiscountPinEnabled(e.target.checked)} />
                    {t("settings.discountPin")}
                  </label>
                  <Field label={t("settings.discountPin")} hint={t("settings.discountPinHint")}>
                    <Input type="password" value={discountPin} onChange={(e) => setDiscountPin(e.target.value)} inputMode="numeric" data-vk="numeric" placeholder={settings.data?.pos.pin_set ? t("settings.discountPinSet") : "••••"} autoComplete="off" />
                  </Field>
                  <label className="row" style={{ gap: 8, fontSize: 13.5 }}>
                    <input type="checkbox" checked={allowNegative} onChange={(e) => setAllowNegative(e.target.checked)} />
                    {t("settings.negativeStock")}
                  </label>
                  <div className="row">
                    <Btn variant="primary" onClick={() => void save("pos")} disabled={saving}><Save size={16} /> {t("common.save")}</Btn>
                  </div>
                </div>
              </Card>
            )}

            {section === "language" && (
              <Card title={t("settings.languageSection")} sub={t("settings.languageHint")} bodyClass="card__body">
                <div className="col" style={{ gap: 10, maxWidth: 460 }}>
                  {([
                    { code: "ru", label: t("settings.languageRu") },
                    { code: "uz", label: t("settings.languageUz") },
                  ] as const).map((option) => (
                    <button
                      key={option.code}
                      type="button"
                      onClick={() => setLanguageCode(option.code)}
                      aria-pressed={languageCode === option.code}
                      className="row"
                      style={{
                        width: "100%",
                        justifyContent: "space-between",
                        gap: 12,
                        padding: "12px 14px",
                        cursor: "pointer",
                        fontFamily: "inherit",
                        borderRadius: "var(--radius)",
                        border: `1.5px solid ${languageCode === option.code ? "var(--accent)" : "var(--border-strong)"}`,
                        background: languageCode === option.code ? "var(--accent-softer)" : "var(--surface)",
                      }}
                    >
                      <span style={{ fontWeight: 600 }}>{option.label}</span>
                      <span className="muted" style={{ fontSize: 12 }}>{option.code.toUpperCase()}</span>
                    </button>
                  ))}
                </div>
                <div className="row" style={{ marginTop: 14 }}>
                  <Btn variant="primary" onClick={() => void save("language")} disabled={saving}><Save size={16} /> {t("common.save")}</Btn>
                </div>
              </Card>
            )}

            {section === "telegram" && (
              <Card title={t("settings.telegram")} bodyClass="card__body">
                <div className="row" style={{ justifyContent: "space-between", maxWidth: 760 }}>
                  <div>
                    <div style={{ fontWeight: 600 }}>{t("tg.sub")}</div>
                    <div className="muted" style={{ fontSize: 13 }}>{t("tg.token")}</div>
                  </div>
                  <Link to="/settings/telegram"><Btn variant="secondary">{t("common.open")}</Btn></Link>
                </div>
              </Card>
            )}

            {section === "about" && (
              <Card title={t("settings.about")} bodyClass="card__body">
                <div className="col" style={{ gap: 8, maxWidth: 640 }}>
                  <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("settings.version")}</span><span className="num">{about.data?.version ?? "—"}</span></div>
                  <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("settings.schema")}</span><span className="num">{about.data?.schema_version ?? "—"}</span></div>
                  <div className="row" style={{ justifyContent: "space-between", gap: 16 }}><span className="muted">{t("settings.dataDir")}</span><span className="num" style={{ fontSize: 12, wordBreak: "break-all" }}>{about.data?.data_dir ?? "—"}</span></div>
                  <div className="row" style={{ justifyContent: "space-between" }}><span className="muted">{t("settings.language")}</span><span>{locale === "uz" ? t("settings.languageUz") : t("settings.languageRu")}</span></div>
                </div>
              </Card>
            )}
          </div>
        </div>
      )}

      {restoreTarget && (
        <Modal
          title={t("settings.restore")}
          onClose={() => setRestoreTarget(null)}
          foot={<>
            <Btn variant="secondary" onClick={() => setRestoreTarget(null)}>{t("common.cancel")}</Btn>
            <Btn variant="danger" onClick={() => void restore()} disabled={saving}>{t("settings.restore")}</Btn>
          </>}
        >
          <div className="col" style={{ gap: 10 }}>
            <div className="row" style={{ background: "var(--danger-soft)", border: "1px solid var(--danger-border)", borderRadius: "var(--radius)", padding: "10px 12px", fontSize: 13, color: "var(--danger)" }}>
              {t("settings.restoreConfirm")}
            </div>
            <div className="num" style={{ fontFamily: "var(--font-mono)", fontSize: 12 }}>{restoreTarget.name}</div>
            <Badge tone="neutral">{formatDate(restoreTarget.created_at)}</Badge>
          </div>
        </Modal>
      )}
    </div>
  );
}
