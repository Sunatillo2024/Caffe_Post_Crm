import { useCallback, useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { Coffee, Delete, LogIn } from "lucide-react";
import { homePath, useAuth } from "../auth/AuthContext";
import { Btn } from "../components/ui";
import { t } from "../i18n";

const PIN_LENGTH = 4;

type Key = { id: string; label: string; kind?: "clear" | "back" };

const KEYS: Key[] = [
  { id: "1", label: "1" },
  { id: "2", label: "2" },
  { id: "3", label: "3" },
  { id: "4", label: "4" },
  { id: "5", label: "5" },
  { id: "6", label: "6" },
  { id: "7", label: "7" },
  { id: "8", label: "8" },
  { id: "9", label: "9" },
  { id: "C", label: "C", kind: "clear" },
  { id: "0", label: "0" },
  { id: "back", label: "⌫", kind: "back" },
];

export default function Login() {
  const { user, loading, busy, error, login, clearError } = useAuth();
  const [pin, setPin] = useState("");

  const press = useCallback(
    (key: Key) => {
      clearError();
      if (key.kind === "clear") {
        setPin("");
        return;
      }
      if (key.kind === "back") {
        setPin((prev) => prev.slice(0, -1));
        return;
      }
      setPin((prev) => (prev.length >= PIN_LENGTH ? prev : prev + key.label));
    },
    [clearError],
  );

  const submit = useCallback(async () => {
    if (pin.length !== PIN_LENGTH || busy) return;
    try {
      await login(pin);
    } catch {
      setPin("");
    }
  }, [pin, busy, login]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (/^\d$/.test(event.key)) {
        press({ id: event.key, label: event.key });
      } else if (event.key === "Backspace") {
        press({ id: "back", label: "⌫", kind: "back" });
      } else if (event.key === "Enter") {
        void submit();
      } else if (event.key === "Escape") {
        setPin("");
        clearError();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [press, submit, clearError]);

  if (loading) {
    return (
      <div className="auth">
        <div className="auth__card">
          <div className="muted">{t("common.loading")}</div>
        </div>
      </div>
    );
  }

  if (user) return <Navigate to={homePath(user.role)} replace />;

  return (
    <div className="auth">
      <div className="auth__card">
        <div className="auth__brand">
          <div className="auth__logo">
            <Coffee size={21} />
          </div>
          <div>
            <div className="auth__title">{t("common.appName")}</div>
            <div className="auth__sub">{t("common.tagline")}</div>
          </div>
        </div>

        <div className="auth__label">{t("login.pinLabel")}</div>

        <div className="pin-dots" aria-label={t("login.digits", { n: pin.length, max: PIN_LENGTH })}>
          {Array.from({ length: PIN_LENGTH }).map((_, index) => (
            <span key={index} className={`pin-dot ${index < pin.length ? "pin-dot--filled" : ""}`} />
          ))}
        </div>

        <div className={`auth__error ${error ? "auth__error--visible" : ""}`} role="alert">
          {error ?? ""}
        </div>

        <div className="keypad">
          {KEYS.map((key) => (
            <button
              key={key.id}
              type="button"
              className={`keypad__key ${key.kind ? "keypad__key--action" : ""}`}
              onClick={() => press(key)}
              disabled={busy}
              aria-label={key.kind === "back" ? t("login.backspace") : key.kind === "clear" ? t("login.clear") : key.label}
            >
              {key.kind === "back" ? <Delete size={20} /> : key.label}
            </button>
          ))}
        </div>

        <Btn variant="primary" block size="lg" onClick={() => void submit()} disabled={pin.length !== PIN_LENGTH || busy}>
          <LogIn size={17} /> {busy ? t("login.checking") : t("login.enter")}
        </Btn>

        <div className="auth__hint">{t("login.hint")}</div>
      </div>
    </div>
  );
}
