// App-level error boundary: a render exception must not blank the whole shell.
import React from "react";
import { AlertTriangle } from "lucide-react";
import { Btn } from "./ui";
import { t } from "../i18n";

interface State {
  error: Error | null;
}

export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo): void {
    // Keep the console diagnostic for support; the UI shows a recoverable state.
    console.error("CafePOS render error", error, info.componentStack);
  }

  private reset = () => {
    this.setState({ error: null });
  };

  render() {
    if (!this.state.error) return this.props.children;

    return (
      <div className="crash">
        <div className="crash__card">
          <div className="crash__icon">
            <AlertTriangle size={22} />
          </div>
          <div>
            <div className="crash__title">{t("crash.title")}</div>
            <div className="crash__text">{t("crash.text")}</div>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <Btn variant="secondary" onClick={this.reset}>
              {t("crash.retry")}
            </Btn>
            <Btn variant="primary" onClick={() => window.location.reload()}>
              {t("crash.reload")}
            </Btn>
          </div>
        </div>
      </div>
    );
  }
}
