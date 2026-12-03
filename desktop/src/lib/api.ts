// ------------------------------------------------------------
// API client for the CafePOS FastAPI sidecar (API_CONTRACT.md).
//
// Base URL: `/api/v1` by default — Vite proxies it to the sidecar in dev
// (see vite.config.ts). Override with VITE_API_BASE for a direct origin.
// Auth: every route requires `X-CafePOS-Token`; the Tauri shell injects the
// real launch token, so the dev token is only a fallback. Login adds a
// session bearer token (see AuthContext).
// ------------------------------------------------------------

import { t } from "../i18n";
import { backendBase, backendToken } from "./backend";

/** Absolute/relative URL for a locally stored product photo (null when unset). */
export function productImageUrl(imagePath: string | null | undefined): string | null {
  if (!imagePath) return null;
  if (/^https?:\/\//i.test(imagePath)) return imagePath;
  const file = imagePath.replace(/^.*[\\/]/, "");
  return `${backendBase()}/media/products/${encodeURIComponent(file)}`;
}

// ------------------------------------------------------------
// Session token (PIN login). Kept in localStorage so a reload keeps the
// session; the server stores only a SHA-256 digest and enforces expiry.
// ------------------------------------------------------------

const SESSION_KEY = "cafepos.session.token";

export function getSessionToken(): string | null {
  try {
    return window.localStorage.getItem(SESSION_KEY);
  } catch {
    return null;
  }
}

export function setSessionToken(token: string | null): void {
  try {
    if (token) window.localStorage.setItem(SESSION_KEY, token);
    else window.localStorage.removeItem(SESSION_KEY);
  } catch {
    // storage unavailable (private mode) — session simply won't persist
  }
}

// A single place to react to an expired/revoked session: the auth provider
// clears the user and every guarded route redirects to /login.
type UnauthorizedHandler = () => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler;
}

/** Client-generated idempotency key for financial POST requests. */
export function newRequestId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export type TableStatus = "available" | "occupied" | "payment_pending" | "inactive";

/** GET /tables — status and active order figures are derived server-side. */
export interface Table {
  id: number;
  number: number;
  name: string;
  capacity: number;
  is_active: boolean;
  status: TableStatus;
  active_order_id: number | null;
  active_order_amount_minor: number | null;
  active_order_opened_at: string | null;
  active_order_item_count: number;
}

export interface OrderSummary {
  id: number;
  table_id: number | null;
  status: string;
  opened_at: string;
  closed_at: string | null;
  total_minor: number;
  item_count: number;
}

export interface OrderHistory {
  items: OrderSummary[];
  total: number;
}

export interface TableInput {
  number?: number;
  name?: string;
  capacity?: number;
  is_active?: boolean;
  sort?: number;
}

export interface Category {
  id: number;
  name: string;
  sort: number;
  is_archived: boolean;
}

export type StockMode = "none" | "simple" | "recipe";

export interface Product {
  id: number;
  name: string;
  category_id: number | null;
  unit: string;
  is_weighted: boolean;
  selling_price_minor: number;
  cost_price_minor: number;
  stock_mode: StockMode;
  min_stock_milli: number | null;
  is_available: boolean;
  image_path: string | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface Recipe {
  items: { ingredient_id: number; qty_milli: number }[];
  recipe_cost_minor: number;
}

export interface FieldError {
  field: string;
  message: string;
}

/** Uniform error shape: `{ detail, code, field_errors }` (API_CONTRACT §1). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fieldErrors: FieldError[];

  constructor(status: number, code: string, detail: string, fieldErrors: FieldError[] = []) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fieldErrors = fieldErrors;
  }
}

interface ErrorBody {
  detail?: unknown;
  code?: string;
  field_errors?: FieldError[];
}

/**
 * A failed `fetch` carries no status: the browser rejected the request before
 * the response existed (server down, DNS, TLS, CORS/CSP block). Keep the URL
 * and the native reason in the message — "нет связи" alone is undiagnosable on
 * a customer machine, where DevTools may be unavailable.
 */
function networkError(path: string, err: unknown): ApiError {
  const url = `${backendBase()}${path}`;
  const detail = err instanceof Error && err.message ? err.message : String(err);
  return new ApiError(0, "NETWORK_ERROR", t("api.networkErrorDetail", { url, detail }));
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${backendBase()}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        "X-CafePOS-Token": backendToken(),
        ...(getSessionToken() ? { Authorization: `Bearer ${getSessionToken()}` } : {}),
        ...init.headers,
      },
    });
  } catch (err) {
    throw networkError(path, err);
  }

  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/login")) {
      setSessionToken(null);
      unauthorizedHandler?.();
    }
    let body: ErrorBody = {};
    try {
      body = (await res.json()) as ErrorBody;
    } catch {
      // non-JSON error body (e.g. proxy failure) — keep defaults
    }
    const detail = typeof body.detail === "string" ? body.detail : t("api.requestFailed", { status: res.status });
    throw new ApiError(res.status, body.code ?? "HTTP_ERROR", detail, body.field_errors ?? []);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

async function requestMultipart<T>(path: string, form: FormData): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${backendBase()}${path}`, {
      method: "POST",
      headers: {
        "X-CafePOS-Token": backendToken(),
        ...(getSessionToken() ? { Authorization: `Bearer ${getSessionToken()}` } : {}),
      },
      body: form,
    });
  } catch (err) {
    throw networkError(path, err);
  }
  if (!res.ok) {
    if (res.status === 401) {
      setSessionToken(null);
      unauthorizedHandler?.();
    }
    let body: ErrorBody = {};
    try {
      body = (await res.json()) as ErrorBody;
    } catch {
      // non-JSON error body
    }
    const detail =
      typeof body.detail === "string" ? body.detail : t("api.requestFailed", { status: res.status });
    throw new ApiError(res.status, body.code ?? "HTTP_ERROR", detail, body.field_errors ?? []);
  }
  return (await res.json()) as T;
}

interface ProductQuery {
  category_id?: number;
  available_only?: boolean;
  include_archived?: boolean;
  q?: string;
  stock_mode?: StockMode;
  low_stock?: boolean;
}

function queryString(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

// ---------------- Orders ----------------

export interface OrderItem {
  id: number;
  product_id: number | null;
  name: string;
  unit_price_minor: number;
  qty_milli: number;
  line_total_minor: number;
  unit_cost_minor: number;
  cost_source: string;
  status: "active" | "voided";
  void_reason: string | null;
  note: string | null;
  created_at: string;
}

export interface OrderPayment {
  id: number;
  method_id: number;
  method_name: string;
  method_kind: string;
  amount_minor: number;
  change_minor: number;
  receipt_number: number;
  created_at: string;
}

export type OrderStatus = "open" | "awaiting_payment" | "paid" | "cancelled";

export interface Order {
  id: number;
  table_id: number | null;
  table_number: number | null;
  status: OrderStatus;
  opened_at: string;
  closed_at: string | null;
  subtotal_minor: number;
  discount_minor: number;
  discount_reason: string | null;
  total_minor: number;
  paid_minor: number;
  outstanding_minor: number;
  cancel_reason: string | null;
  note: string | null;
  item_count: number;
  items: OrderItem[];
  payments: OrderPayment[];
}

export interface PaymentMethod {
  id: number;
  name: string;
  kind: "cash" | "non_cash";
  sort: number;
}

export interface Receipt {
  receipt_number: number;
  business_date: string;
  created_at: string;
  order_id: number;
  table_number: number | null;
  cafe_name: string;
  cafe_address: string;
  cafe_phone: string;
  cashier: string;
  items: { name: string; qty_milli: number; unit_price_minor: number; line_total_minor: number }[];
  subtotal_minor: number;
  discount_minor: number;
  total_minor: number;
  payments: { method_name: string; amount_minor: number; change_minor: number }[];
  change_minor: number;
}

export interface PaymentResult {
  order: Order;
  receipt: Receipt;
  fully_paid: boolean;
}

export interface RefundLine {
  order_item_id: number;
  name: string;
  qty_milli: number;
  amount_minor: number;
}

export interface Refund {
  id: number;
  uuid: string;
  order_id: number;
  payment_id: number | null;
  reason: string;
  total_minor: number;
  restock: boolean;
  receipt_number: number | null;
  business_date: string | null;
  created_by: string | null;
  created_at: string;
  items: RefundLine[];
}

export interface RefundInput {
  uuid: string;
  reason: string;
  amount_minor?: number;
  payment_id?: number;
  items?: { order_item_id: number; qty_milli: number }[];
  restock?: boolean;
}

export interface PrinterInfo {
  name: string;
  is_default: boolean;
  status: string | null;
  is_current: boolean;
}

export interface PrinterList {
  platform: string;
  printers: PrinterInfo[];
  default: string | null;
  selected: string;
  message: string | null;
}

export interface PrintJob {
  id: string;
  kind: "receipt" | "refund" | "test";
  receipt_number: number | null;
  order_id: number | null;
  width_mm: number;
  copies: number;
  printer: string;
  status: string;
  error: string | null;
  created_at: string;
}

export interface PaymentHistoryRow {
  id: number;
  order_id: number;
  table_number: number | null;
  receipt_number: number;
  business_date: string;
  method_id: number;
  method_name: string;
  method_kind: "cash" | "non_cash";
  amount_minor: number;
  change_minor: number;
  refunded_minor: number;
  created_at: string;
  created_by: string | null;
}

// ---------------- Cash ----------------

export interface CashMovement {
  id: number;
  shift_id: number;
  type: string;
  amount_minor: number;
  payment_id: number | null;
  refund_id: number | null;
  expense_id: number | null;
  reason: string | null;
  created_at: string;
  created_by: string;
}

export interface Shift {
  id: number;
  business_date: string;
  status: "open" | "closed";
  opened_at: string;
  closed_at: string | null;
  opening_balance_minor: number;
  counted_closing_minor: number | null;
  expected_closing_minor: number | null;
  difference_minor: number | null;
  note: string | null;
}

export interface CashRegister {
  shift: Shift;
  expected_balance_minor: number;
  movements: CashMovement[];
}

// ---------------- Inventory, expenses, reports ----------------

export interface StockLevel {
  product_id: number;
  name: string;
  unit: string;
  stock_mode: StockMode;
  qty_milli: number;
  avg_cost_minor: number;
  min_stock_milli: number | null;
  value_minor: number;
  is_low: boolean;
  updated_at: string | null;
}

export interface StockMovement {
  id: number;
  product_id: number;
  product_name: string;
  type: string;
  qty_delta_milli: number;
  unit_cost_minor: number;
  reason: string | null;
  created_at: string;
  created_by: string;
}

export interface PurchaseInput {
  supplier_name: string;
  supplier_phone?: string | null;
  purchased_at?: string | null;
  note?: string | null;
  items: { product_id: number; qty_milli: number; unit_cost_minor: number }[];
}

export interface Purchase {
  id: number;
  supplier: string;
  purchased_at: string;
  total_minor: number;
  note: string | null;
  items: {
    product_id: number;
    product_name: string;
    qty_milli: number;
    unit_cost_minor: number;
    line_total_minor: number;
  }[];
}

export interface ExpenseCategory {
  id: number;
  name: string;
  sort: number;
  is_archived: boolean;
}

export interface Expense {
  id: number;
  category_id: number;
  category_name: string;
  amount_minor: number;
  paid_at: string;
  description: string | null;
  method: "cash" | "card" | "other";
  created_at: string;
}

export interface ExpenseInput {
  category_id: number;
  amount_minor: number;
  paid_at?: string;
  description?: string | null;
  method?: "cash" | "card" | "other";
}

export interface DailyTotals {
  business_date: string;
  gross_sales_minor: number;
  discounts_minor: number;
  refunds_minor: number;
  net_sales_minor: number;
}

export interface PaymentMethodTotal {
  method_id: number;
  method_name: string;
  kind: string;
  amount_minor: number;
  count: number;
}

export interface ReportSummary {
  date_from: string;
  date_to: string;
  gross_sales_minor: number;
  discounts_minor: number;
  refunds_minor: number;
  net_sales_minor: number;
  cogs_minor: number;
  gross_profit_minor: number;
  expenses_minor: number;
  net_profit_minor: number;
  orders_count: number;
  receipts_count: number;
  payments_by_method: PaymentMethodTotal[];
}

export interface ProductStat {
  product_id: number | null;
  name: string;
  qty_milli: number;
  revenue_minor: number;
  cogs_minor: number;
  profit_minor: number;
}

export interface StockFlowRow {
  product_id: number;
  name: string;
  unit: string;
  stock_mode: string;
  received_milli: number;
  issued_milli: number;
  balance_milli: number;
  value_minor: number;
}

export interface CashReportRow {
  shift_id: number;
  business_date: string;
  status: string;
  opened_at: string;
  closed_at: string | null;
  opening_minor: number;
  payments_in_minor: number;
  refunds_out_minor: number;
  expenses_out_minor: number;
  adjustments_minor: number;
  expected_minor: number;
  counted_minor: number | null;
  difference_minor: number | null;
  payments_count: number;
}

export interface ActiveOrderRow {
  id: number;
  table_id: number | null;
  table_number: number | null;
  status: string;
  opened_at: string;
  item_count: number;
  total_minor: number;
  outstanding_minor: number;
}

export interface RecentPaymentRow {
  id: number;
  receipt_number: number;
  table_number: number | null;
  method_name: string;
  amount_minor: number;
  created_at: string;
}

export interface LowStockRow {
  product_id: number;
  name: string;
  unit: string;
  qty_milli: number;
  min_stock_milli: number | null;
}

export interface Dashboard {
  today: DailyTotals;
  orders_today: number;
  expenses_today_minor: number;
  gross_profit_minor: number;
  net_profit_minor: number;
  active_orders: ActiveOrderRow[];
  recent_payments: RecentPaymentRow[];
  low_stock: LowStockRow[];
  shift: Shift | null;
  expected_balance_minor: number;
  movements: CashMovement[];
}

export interface TelegramSettings {
  owner_chat_id: string;
  report_time: string;
  enabled: boolean;
  token_set: boolean;
}

export interface TelegramOutbox {
  id: number;
  channel: string;
  status: string;
  attempts: number;
  last_error: string | null;
  created_at: string;
  sent_at: string | null;
}

export interface TelegramLog {
  id: number;
  outbox_id: number;
  attempted_at: string;
  ok: boolean;
  http_status: number | null;
  error: string | null;
}

export interface BackupInfo {
  name: string;
  created_at: string;
  size_bytes: number;
  sha256: string;
  schema_version: string | null;
  kind: string | null;
}

export interface SettingsSection {
  [key: string]: unknown;
  name?: string;
  address?: string;
  phone?: string;
  queue_name?: string;
  width_mm?: number;
  copies?: number;
  footer?: string;
  show_tax?: boolean;
  interval_hours?: number;
  retention_days?: number;
  code?: string;
  allow_negative_stock?: boolean;
  discount_pin_enabled?: boolean;
  pin_set?: boolean;
}

// ---------------- Auth, users & cafes ----------------

export type Role = "admin" | "cafe_owner";

export interface AuthUser {
  id: number;
  username: string;
  role: Role;
  cafe_id: number | null;
  is_active: boolean;
  created_at?: string | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_at: string;
  user: AuthUser;
}

export interface Cafe {
  id: number;
  name: string;
  address: string;
  owner_id: number | null;
  owner_username: string | null;
  is_active: boolean;
  created_at: string;
}

export interface AdminStats {
  total_cafes: number;
  active_cafes: number;
  total_owners: number;
  total_revenue_minor: number;
  total_orders: number;
  total_products: number;
}

export interface AdminCafeStats {
  cafe_id: number;
  name: string;
  is_active: boolean;
  orders_count: number;
  paid_orders: number;
  revenue_minor: number;
  refunds_minor: number;
  products_count: number;
  tables_count: number;
}

export interface RecentOrder {
  id: number;
  table_id: number | null;
  status: string;
  opened_at: string;
  closed_at: string | null;
  total_minor: number;
}

export interface OwnerDashboard {
  cafe: Cafe;
  today: DailyTotals;
  orders_today: number;
  expenses_today_minor: number;
  net_profit_minor: number;
  products_count: number;
  recent_orders: RecentOrder[];
}

export interface CafeCreateInput {
  name: string;
  address: string;
  owner_username: string;
  owner_pin: string;
}

export interface OwnerCreateInput {
  username: string;
  pin: string;
  cafe_id: number | null;
}

export interface Health {
  status: string;
  version: string;
  schema_version: string;
  data_dir: string;
  time: string;
}

export const api = {
  health: () => request<Health>("/health"),
  tables: {
    list: (params: { q?: string; status?: string } = {}) =>
      request<Table[]>(`/tables${queryString(params)}`),
    get: (id: number) => request<Table>(`/tables/${id}`),
    create: (data: TableInput & { number: number }) =>
      request<Table>("/tables", { method: "POST", body: JSON.stringify(data) }),
    update: (id: number, data: TableInput) =>
      request<Table>(`/tables/${id}`, { method: "PUT", body: JSON.stringify(data) }),
    remove: (id: number) =>
      request<Table>(`/tables/${id}`, { method: "DELETE" }),
    history: (id: number, limit = 50) =>
      request<OrderHistory>(`/tables/${id}/orders${queryString({ limit })}`),
  },
  categories: {
    list: (includeArchived = false) =>
      request<Category[]>(`/categories${queryString({ include_archived: includeArchived })}`),
    create: (data: { name: string; sort?: number }) =>
      request<Category>("/categories", { method: "POST", body: JSON.stringify(data) }),
  },
  products: {
    list: (params: ProductQuery = {}) => request<Product[]>(`/products${queryString({ ...params })}`),
    get: (id: number) => request<Product>(`/products/${id}`),
    create: (data: Partial<Product> & { name: string; selling_price_minor: number }) =>
      request<Product>("/products", { method: "POST", body: JSON.stringify(data) }),
    update: (id: number, data: Partial<Product>) =>
      request<Product>(`/products/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
    recipe: (id: number) => request<Recipe>(`/products/${id}/recipe`),
    setRecipe: (id: number, items: { ingredient_id: number; qty_milli: number }[]) =>
      request<Recipe>(`/products/${id}/recipe`, { method: "PUT", body: JSON.stringify(items) }),
    uploadImage: (id: number, file: File) => {
      const form = new FormData();
      form.append("file", file);
      return requestMultipart<Product & { image_path: string }>(`/products/${id}/image`, form);
    },
    removeImage: (id: number) =>
      request<Product>(`/products/${id}/image`, { method: "DELETE" }),
  },
  paymentMethods: {
    list: () => request<PaymentMethod[]>("/payment-methods"),
  },
  orders: {
    list: (status: "active" | "paid" | "cancelled" | "all" = "active", limit = 50) =>
      request<Order[]>(`/orders${queryString({ status, limit })}`),
    get: (id: number) => request<Order>(`/orders/${id}`),
    open: (tableId: number) =>
      request<Order>(`/tables/${tableId}/orders`, { method: "POST" }),
    addItem: (orderId: number, data: { product_id: number; qty_milli?: number; note?: string }) =>
      request<Order>(`/orders/${orderId}/items`, { method: "POST", body: JSON.stringify(data) }),
    setQty: (orderId: number, itemId: number, qtyMilli: number) =>
      request<Order>(`/orders/${orderId}/items/${itemId}`, {
        method: "PATCH",
        body: JSON.stringify({ qty_milli: qtyMilli }),
      }),
    voidItem: (orderId: number, itemId: number, reason: string) =>
      request<Order>(`/orders/${orderId}/items/${itemId}/void`, {
        method: "POST",
        body: JSON.stringify({ reason }),
      }),
    restoreItem: (orderId: number, itemId: number) =>
      request<Order>(`/orders/${orderId}/items/${itemId}/restore`, { method: "POST" }),
    discount: (orderId: number, amountMinor: number, reason: string, pin?: string) =>
      request<Order>(`/orders/${orderId}/discount`, {
        method: "POST",
        body: JSON.stringify({ amount_minor: amountMinor, reason, pin: pin || undefined }),
      }),
    clearDiscount: (orderId: number) =>
      request<Order>(`/orders/${orderId}/discount`, { method: "DELETE" }),
    bill: (orderId: number) => request<Order>(`/orders/${orderId}/bill`, { method: "POST" }),
    resume: (orderId: number) => request<Order>(`/orders/${orderId}/resume`, { method: "POST" }),
    cancel: (orderId: number, reason: string) =>
      request<Order>(`/orders/${orderId}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason }),
      }),
    pay: (
      orderId: number,
      data: {
        uuid: string;
        method_id: number;
        amount_minor: number;
        received_minor?: number;
      },
    ) =>
      request<PaymentResult>(`/orders/${orderId}/payments`, {
        method: "POST",
        body: JSON.stringify(data),
      }),
    latestReceipt: () => request<Receipt | null>("/receipts/latest"),
    receipt: (receiptNumber: number) => request<Receipt>(`/receipts/${receiptNumber}`),
    payments: (orderId: number) => request<PaymentHistoryRow[]>(`/orders/${orderId}/payments`),
    refunds: (orderId: number) => request<Refund[]>(`/orders/${orderId}/refunds`),
    refund: (orderId: number, data: RefundInput) =>
      request<Refund>(`/orders/${orderId}/refunds`, {
        method: "POST",
        body: JSON.stringify(data),
      }),
  },
  payments: {
    history: (params: { from?: string; to?: string; method_id?: number; q?: string; limit?: number } = {}) =>
      request<PaymentHistoryRow[]>(`/payments${queryString({ ...params })}`),
  },
  printing: {
    printers: () => request<PrinterList>("/print/printers"),
    receipt: (receiptNumber: number) =>
      request<PrintJob>(`/print/receipts/${receiptNumber}`, { method: "POST" }),
    refund: (refundId: number) =>
      request<PrintJob>(`/print/refunds/${refundId}`, { method: "POST" }),
    test: () => request<PrintJob>("/print/test", { method: "POST" }),
    jobs: (limit = 100) => request<PrintJob[]>(`/print/jobs${queryString({ limit })}`),
    retry: (jobId: string) =>
      request<PrintJob>(`/print/jobs/${encodeURIComponent(jobId)}/retry`, { method: "POST" }),
  },
  shifts: {
    current: () => request<Shift | null>("/cash-shifts/current"),
    open: (openingBalanceMinor: number) =>
      request<Shift>("/cash-shifts/open", {
        method: "POST",
        body: JSON.stringify({ opening_balance_minor: openingBalanceMinor }),
      }),
    close: (countedClosingMinor: number, note?: string) =>
      request<Shift>("/cash-shifts/close", {
        method: "POST",
        body: JSON.stringify({ counted_closing_minor: countedClosingMinor, note }),
      }),
    list: (from?: string, to?: string) => request<Shift[]>(`/cash-shifts${queryString({ from, to })}`),
    register: () => request<CashRegister>("/cash-register"),
    adjust: (type: "adjustment_in" | "adjustment_out", amountMinor: number, reason: string) =>
      request<CashMovement>("/cash-register/adjustments", {
        method: "POST",
        body: JSON.stringify({ type, amount_minor: amountMinor, reason }),
      }),
  },
  inventory: {
    levels: () => request<StockLevel[]>("/inventory/levels"),
    movements: (limit = 100) => request<StockMovement[]>(`/inventory/movements${queryString({ limit })}`),
    purchase: (data: PurchaseInput) =>
      request<Purchase>("/inventory/purchases", { method: "POST", body: JSON.stringify(data) }),
    adjust: (data: {
      product_id: number;
      type: "adjustment_in" | "adjustment_out" | "waste" | "opening";
      qty_milli: number;
      unit_cost_minor?: number;
      reason: string;
    }) => request<StockMovement>("/inventory/adjustments", { method: "POST", body: JSON.stringify(data) }),
  },
  expenses: {
    categories: () => request<ExpenseCategory[]>("/expense-categories"),
    list: (from?: string, to?: string, limit = 100) =>
      request<Expense[]>(`/expenses${queryString({ from, to, limit })}`),
    create: (data: ExpenseInput) =>
      request<Expense>("/expenses", { method: "POST", body: JSON.stringify(data) }),
  },
  reports: {
    summary: (from?: string, to?: string) =>
      request<ReportSummary>(`/reports/summary${queryString({ from, to })}`),
    products: (from?: string, to?: string) =>
      request<ProductStat[]>(`/reports/products${queryString({ from, to })}`),
    cash: (from?: string, to?: string) =>
      request<CashReportRow[]>(`/reports/cash${queryString({ from, to })}`),
    inventory: (from?: string, to?: string) =>
      request<StockFlowRow[]>(`/reports/inventory${queryString({ from, to })}`),
  },
  dashboard: {
    get: () => request<Dashboard>("/dashboard"),
  },
  settings: {
    get: (section: string) => request<SettingsSection>(`/settings/${section}`),
    put: (section: string, values: Record<string, unknown>) =>
      request<SettingsSection>(`/settings/${section}`, {
        method: "PUT",
        body: JSON.stringify({ values }),
      }),
  },
  backups: {
    list: () => request<BackupInfo[]>("/backups"),
    create: () => request<BackupInfo>("/backups", { method: "POST" }),
    restore: (name: string) =>
      request<{ ok: boolean }>(`/backups/${encodeURIComponent(name)}/restore`, { method: "POST" }),
  },
  telegram: {
    settings: () => request<TelegramSettings>("/telegram/settings"),
    save: (data: Partial<{ bot_token: string; owner_chat_id: string; report_time: string; enabled: boolean }>) =>
      request<TelegramSettings>("/telegram/settings", { method: "PUT", body: JSON.stringify(data) }),
    outbox: () => request<TelegramOutbox[]>("/telegram/outbox"),
    logs: () => request<TelegramLog[]>("/telegram/logs"),
    test: () => request<TelegramOutbox>("/telegram/test", { method: "POST" }),
  },
};

export const authApi = {
  login: (pin: string) =>
    request<LoginResponse>("/auth/login", { method: "POST", body: JSON.stringify({ pin }) }),
  logout: () => request<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  me: () => request<AuthUser>("/auth/me"),
};

export const adminApi = {
  stats: () => request<AdminStats>("/admin/stats"),
  cafes: () => request<Cafe[]>("/admin/cafes"),
  cafeStats: () => request<AdminCafeStats[]>("/admin/cafes/stats"),
  createCafe: (data: CafeCreateInput) =>
    request<Cafe>("/admin/cafes", { method: "POST", body: JSON.stringify(data) }),
  updateCafe: (id: number, data: { name?: string; address?: string; is_active?: boolean }) =>
    request<Cafe>(`/admin/cafes/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  users: () => request<AuthUser[]>("/admin/users"),
  createOwner: (data: OwnerCreateInput) =>
    request<AuthUser>("/admin/owners", { method: "POST", body: JSON.stringify(data) }),
  updateUser: (id: number, data: { is_active?: boolean; pin?: string; cafe_id?: number }) =>
    request<AuthUser>(`/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
};

export const ownerApi = {
  dashboard: () => request<OwnerDashboard>("/owner/dashboard"),
};
