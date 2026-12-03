// Printer settings needed by the receipt screens.
//
// The transport decides who talks to the printer:
//   browser → the workstation's browser print dialog (Wi-Fi setup),
//   native  → the backend's ESC/POS spooler (backend on the Windows machine).

import { api } from "./api";
import { transportOf, type PrintTransport } from "./print";
import { useApi } from "./useApi";

export interface PrinterPrintSettings {
  transport: PrintTransport;
  widthMm: 58 | 80;
  footer: string;
  loading: boolean;
}

export function usePrinterPrintSettings(): PrinterPrintSettings {
  const printer = useApi(() => api.settings.get("printer"), []);
  const receipt = useApi(() => api.settings.get("receipt"), []);

  return {
    transport: transportOf(printer.data ?? undefined),
    widthMm: printer.data?.width_mm === 58 ? 58 : 80,
    footer: typeof receipt.data?.footer === "string" ? receipt.data.footer : "",
    loading: printer.loading || receipt.loading,
  };
}
