"""Pydantic schemas — catalog, tables, cash, settings, backups.

Money = integer minor units; quantities = integer milli-units (API_CONTRACT §1).
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import DISCOUNT_PIN_MAX_LENGTH, DISCOUNT_PIN_MIN_LENGTH

# ---------------- Enums ----------------

StockMode = Literal["none", "simple", "recipe"]

# ---------------- Tables ----------------

TABLE_AVAILABLE = "available"
TABLE_OCCUPIED = "occupied"
TABLE_PAYMENT_PENDING = "payment_pending"
TABLE_INACTIVE = "inactive"

TableStatus = Literal["available", "occupied", "payment_pending", "inactive"]


class TableCreate(BaseModel):
    number: int = Field(ge=1, le=9999)
    name: str | None = Field(default=None, max_length=64)
    capacity: int = Field(default=4, ge=1, le=100)
    is_active: bool = True
    sort: int | None = None


class TableOut(BaseModel):
    id: int
    number: int
    name: str
    capacity: int
    is_active: bool
    status: TableStatus
    active_order_id: int | None = None
    active_order_amount_minor: int | None = None
    active_order_opened_at: str | None = None
    active_order_item_count: int = 0


class TableUpdate(BaseModel):
    number: int | None = Field(default=None, ge=1, le=9999)
    name: str | None = Field(default=None, min_length=1, max_length=64)
    capacity: int | None = Field(default=None, ge=1, le=100)
    is_active: bool | None = None
    sort: int | None = None


# ---------------- Catalog ----------------

class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    sort: int = 0


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sort: int
    is_archived: bool


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    sort: int | None = None
    is_archived: bool | None = None


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    category_id: int | None = None
    unit: str = Field(default="pcs", min_length=1, max_length=16)
    is_weighted: bool = False
    selling_price_minor: int = Field(ge=0)
    cost_price_minor: int = Field(default=0, ge=0)
    stock_mode: StockMode = "none"
    min_stock_milli: int | None = Field(default=None, ge=0)
    is_available: bool = True
    image_path: str | None = None

    @field_validator("selling_price_minor")
    @classmethod
    def _price_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("цена не может быть отрицательной")
        return v


class ProductUpdate(ProductCreate):
    name: str | None = None  # type: ignore[assignment]
    selling_price_minor: int | None = Field(default=None, ge=0)  # type: ignore[assignment]
    is_archived: bool | None = None


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category_id: int | None
    unit: str
    is_weighted: bool
    selling_price_minor: int
    cost_price_minor: int
    stock_mode: str
    min_stock_milli: int | None
    is_available: bool
    image_path: str | None
    is_archived: bool
    created_at: str
    updated_at: str


class RecipeItemIn(BaseModel):
    ingredient_id: int
    qty_milli: int = Field(gt=0)


class RecipeOut(BaseModel):
    items: list[RecipeItemIn]
    recipe_cost_minor: int


# ---------------- Cash shifts ----------------

SHIFT_OPEN = "open"
SHIFT_CLOSED = "closed"


class ShiftOpenIn(BaseModel):
    opening_balance_minor: int = Field(default=0, ge=0)


class ShiftCloseIn(BaseModel):
    counted_closing_minor: int = Field(ge=0)
    note: str | None = None


class CashMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shift_id: int
    type: str
    amount_minor: int
    payment_id: int | None
    refund_id: int | None
    expense_id: int | None
    reason: str | None
    created_at: str
    created_by: str


class ShiftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_date: str
    status: str
    opened_at: str
    closed_at: str | None
    opening_balance_minor: int
    counted_closing_minor: int | None
    expected_closing_minor: int | None
    difference_minor: int | None
    note: str | None


class ShiftDetailOut(ShiftOut):
    movements: list[CashMovementOut] = []


class CashRegisterOut(BaseModel):
    shift: ShiftOut
    expected_balance_minor: int
    movements: list[CashMovementOut] = []


# ---------------- Settings ----------------

class SettingsPut(BaseModel):
    values: dict[str, Any]


# ---------------- Backups ----------------

class BackupInfo(BaseModel):
    name: str
    created_at: str
    size_bytes: int
    sha256: str
    schema_version: str | None = None
    kind: str | None = None


class RestoreIn(BaseModel):
    name: str = Field(min_length=1)


# ---------------- System ----------------

class HealthOut(BaseModel):
    status: Literal["ok"]
    version: str
    schema_version: str | None
    data_dir: str
    time: str


class BootstrapOut(BaseModel):
    version: str
    tables: list[TableOut]
    categories: list[CategoryOut]
    payment_methods: list[dict[str, Any]]
    current_shift: ShiftOut | None
    today: dict[str, Any]
    settings: dict[str, Any]


class DailyTotals(BaseModel):
    business_date: date
    gross_sales_minor: int
    discounts_minor: int
    refunds_minor: int
    net_sales_minor: int


# ---------------- Audit ----------------

class AuditEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: str
    actor: str
    action: str
    entity_type: str | None
    entity_id: str | None
    payload_json: str | None


class AuditPage(BaseModel):
    items: list[AuditEntryOut]
    total: int


# ---------------- Order history (read-only in Phase 3) ----------------

class OrderSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int | None
    status: str
    opened_at: str
    closed_at: str | None
    total_minor: int
    item_count: int = 0


class OrderHistoryOut(BaseModel):
    items: list[OrderSummaryOut]
    total: int


# ---------------- About ----------------

class AboutOut(BaseModel):
    version: str
    schema_version: str | None
    data_dir: str
    log_dir: str
    db_path: str
    backup_dir: str


# ---------------- Auth, users & cafes ----------------

Role = Literal["admin", "cafe_owner"]
PIN_PATTERN = r"^\d{4}$"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: Role
    cafe_id: int | None = None
    is_active: bool
    created_at: str | None = None


class LoginIn(BaseModel):
    pin: str = Field(min_length=4, max_length=4, pattern=PIN_PATTERN)


class LoginOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: str
    user: UserOut


class CafeOut(BaseModel):
    id: int
    name: str
    address: str
    owner_id: int | None = None
    owner_username: str | None = None
    is_active: bool
    created_at: str


class CafeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    address: str = Field(default="", max_length=255)
    owner_username: str = Field(min_length=3, max_length=64)
    owner_pin: str = Field(min_length=4, max_length=4, pattern=PIN_PATTERN)


class CafeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    address: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    owner_id: int | None = None


class OwnerCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    pin: str = Field(min_length=4, max_length=4, pattern=PIN_PATTERN)
    cafe_id: int | None = None


class UserUpdate(BaseModel):
    is_active: bool | None = None
    pin: str | None = Field(default=None, min_length=4, max_length=4, pattern=PIN_PATTERN)
    cafe_id: int | None = None


class AdminStatsOut(BaseModel):
    total_cafes: int
    active_cafes: int
    total_owners: int
    total_revenue_minor: int
    total_orders: int
    total_products: int


class AdminCafeStatsOut(BaseModel):
    cafe_id: int
    name: str
    is_active: bool
    orders_count: int
    paid_orders: int
    revenue_minor: int
    refunds_minor: int
    products_count: int
    tables_count: int


class RecentOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int | None = None
    status: str
    opened_at: str
    closed_at: str | None = None
    total_minor: int


class OwnerDashboardOut(BaseModel):
    cafe: CafeOut
    today: DailyTotals
    orders_today: int
    expenses_today_minor: int
    net_profit_minor: int
    products_count: int
    recent_orders: list[RecentOrderOut] = []


# ---------------- Orders & payments ----------------


class OrderItemIn(BaseModel):
    product_id: int
    qty_milli: int = Field(default=1000, gt=0)
    note: str | None = Field(default=None, max_length=255)


class OrderItemOut(BaseModel):
    id: int
    product_id: int | None
    name: str
    unit_price_minor: int
    qty_milli: int
    line_total_minor: int
    unit_cost_minor: int
    cost_source: str
    status: str
    void_reason: str | None
    note: str | None
    created_at: str


class OrderPaymentOut(BaseModel):
    id: int
    method_id: int
    method_name: str
    method_kind: str
    amount_minor: int
    change_minor: int
    receipt_number: int
    created_at: str


class OrderOut(BaseModel):
    id: int
    table_id: int | None
    table_number: int | None
    status: str
    opened_at: str
    closed_at: str | None
    subtotal_minor: int
    discount_minor: int
    discount_reason: str | None
    total_minor: int
    paid_minor: int
    outstanding_minor: int
    cancel_reason: str | None
    note: str | None
    item_count: int
    items: list[OrderItemOut] = []
    payments: list[OrderPaymentOut] = []


class OrderQtyIn(BaseModel):
    qty_milli: int = Field(gt=0, le=1_000_000)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=255)


class DiscountIn(BaseModel):
    amount_minor: int = Field(gt=0)
    reason: str | None = Field(default=None, max_length=255)
    # Required only when settings.pos.discount_pin_enabled has a PIN set.
    # V-11: the bounds are shared with settings writes.
    pin: str | None = Field(
        default=None,
        min_length=DISCOUNT_PIN_MIN_LENGTH,
        max_length=DISCOUNT_PIN_MAX_LENGTH,
    )


class PaymentIn(BaseModel):
    # Client-generated idempotency key: a retry with the same uuid returns the
    # original payment instead of creating a second one (DB unique index).
    uuid: str = Field(min_length=1, max_length=36)
    method_id: int
    amount_minor: int = Field(gt=0)
    # Cash tendered by the customer. The server computes change and never
    # trusts a client-supplied change value.
    received_minor: int | None = Field(default=None, ge=0)


class PaymentMethodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: str
    sort: int


class ReceiptLineOut(BaseModel):
    name: str
    qty_milli: int
    unit_price_minor: int
    line_total_minor: int


class ReceiptPaymentOut(BaseModel):
    method_name: str
    amount_minor: int
    change_minor: int


class ReceiptOut(BaseModel):
    receipt_number: int
    business_date: str
    created_at: str
    order_id: int
    table_number: int | None
    cafe_name: str
    cafe_address: str
    cafe_phone: str
    cashier: str
    items: list[ReceiptLineOut]
    subtotal_minor: int
    discount_minor: int
    total_minor: int
    payments: list[ReceiptPaymentOut]
    change_minor: int


class PaymentResultOut(BaseModel):
    order: OrderOut
    receipt: ReceiptOut
    fully_paid: bool


class RefundItemIn(BaseModel):
    order_item_id: int
    qty_milli: int = Field(gt=0)


class RefundIn(BaseModel):
    # Client-generated idempotency key: a retry with the same uuid returns the
    # original refund instead of refunding twice.
    uuid: str = Field(min_length=1, max_length=36)
    reason: str = Field(min_length=1, max_length=255)
    # Omit amount_minor to refund the full remaining captured amount.
    amount_minor: int | None = Field(default=None, ge=0)
    payment_id: int | None = None
    items: list[RefundItemIn] | None = None
    restock: bool = False


class RefundItemOut(BaseModel):
    order_item_id: int
    name: str
    qty_milli: int
    amount_minor: int


class RefundOut(BaseModel):
    id: int
    uuid: str
    order_id: int
    payment_id: int | None
    reason: str
    total_minor: int
    restock: bool
    receipt_number: int | None
    business_date: str | None
    created_by: str | None
    created_at: str
    items: list[RefundItemOut] = []


class PrinterInfoOut(BaseModel):
    name: str
    is_default: bool = False
    status: str | None = None
    is_current: bool = False


class PrinterListOut(BaseModel):
    platform: str
    printers: list[PrinterInfoOut]
    default: str | None
    selected: str
    message: str | None


class PrintJobOut(BaseModel):
    id: str
    kind: str
    receipt_number: int | None
    order_id: int | None
    width_mm: int
    copies: int
    printer: str
    status: str
    error: str | None
    created_at: str


class PaymentHistoryOut(BaseModel):
    id: int
    order_id: int
    table_number: int | None
    receipt_number: int
    business_date: str
    method_id: int
    method_name: str
    method_kind: str
    amount_minor: int
    change_minor: int
    refunded_minor: int
    created_at: str
    created_by: str | None


# ---------------- Inventory ----------------


class StockLevelOut(BaseModel):
    product_id: int
    name: str
    unit: str
    stock_mode: str
    qty_milli: int
    avg_cost_minor: int
    min_stock_milli: int | None
    value_minor: int
    is_low: bool
    updated_at: str | None = None


class StockMovementOut(BaseModel):
    id: int
    product_id: int
    product_name: str
    type: str
    qty_delta_milli: int
    unit_cost_minor: int
    reason: str | None
    created_at: str
    created_by: str


class PurchaseItemIn(BaseModel):
    product_id: int
    qty_milli: int = Field(gt=0)
    unit_cost_minor: int = Field(ge=0)


class PurchaseIn(BaseModel):
    supplier_name: str = Field(min_length=1, max_length=64)
    supplier_phone: str | None = Field(default=None, max_length=32)
    purchased_at: str | None = None
    note: str | None = Field(default=None, max_length=255)
    items: list[PurchaseItemIn] = Field(min_length=1)


class PurchaseLineOut(BaseModel):
    product_id: int
    product_name: str
    qty_milli: int
    unit_cost_minor: int
    line_total_minor: int


class PurchaseOut(BaseModel):
    id: int
    supplier: str
    purchased_at: str
    total_minor: int
    note: str | None
    items: list[PurchaseLineOut]


class StockAdjustIn(BaseModel):
    product_id: int
    type: Literal["adjustment_in", "adjustment_out", "waste", "opening"]
    qty_milli: int = Field(gt=0)
    unit_cost_minor: int = Field(default=0, ge=0)
    reason: str = Field(min_length=1, max_length=255)


# ---------------- Expenses ----------------


class ExpenseCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sort: int
    is_archived: bool


class ExpenseIn(BaseModel):
    category_id: int
    amount_minor: int = Field(gt=0)
    paid_at: str | None = None
    description: str | None = Field(default=None, max_length=255)
    method: Literal["cash", "card", "other"] = "cash"


class ExpenseOut(BaseModel):
    id: int
    category_id: int
    category_name: str
    amount_minor: int
    paid_at: str
    description: str | None
    method: str
    created_at: str


# ---------------- Reports & dashboard ----------------


class PaymentMethodTotalOut(BaseModel):
    method_id: int
    method_name: str
    kind: str
    amount_minor: int
    count: int


class ReportSummaryOut(BaseModel):
    date_from: str
    date_to: str
    gross_sales_minor: int
    discounts_minor: int
    refunds_minor: int
    net_sales_minor: int
    cogs_minor: int
    gross_profit_minor: int
    expenses_minor: int
    net_profit_minor: int
    orders_count: int
    receipts_count: int
    payments_by_method: list[PaymentMethodTotalOut] = []


class ProductStatOut(BaseModel):
    product_id: int | None
    name: str
    qty_milli: int
    revenue_minor: int
    cogs_minor: int
    profit_minor: int


class StockFlowRowOut(BaseModel):
    product_id: int
    name: str
    unit: str
    stock_mode: str
    received_milli: int
    issued_milli: int
    balance_milli: int
    value_minor: int


class CashReportRowOut(BaseModel):
    shift_id: int
    business_date: str
    status: str
    opened_at: str
    closed_at: str | None
    opening_minor: int
    payments_in_minor: int
    refunds_out_minor: int
    expenses_out_minor: int
    adjustments_minor: int
    expected_minor: int
    counted_minor: int | None
    difference_minor: int | None
    payments_count: int


class ActiveOrderRowOut(BaseModel):
    id: int
    table_id: int | None
    table_number: int | None
    status: str
    opened_at: str
    item_count: int
    total_minor: int
    outstanding_minor: int


class RecentPaymentRowOut(BaseModel):
    id: int
    receipt_number: int
    table_number: int | None
    method_name: str
    amount_minor: int
    created_at: str


class LowStockRowOut(BaseModel):
    product_id: int
    name: str
    unit: str
    qty_milli: int
    min_stock_milli: int | None


class DashboardOut(BaseModel):
    today: DailyTotals
    orders_today: int
    expenses_today_minor: int
    gross_profit_minor: int
    net_profit_minor: int
    active_orders: list[ActiveOrderRowOut] = []
    recent_payments: list[RecentPaymentRowOut] = []
    low_stock: list[LowStockRowOut] = []
    shift: ShiftOut | None = None
    expected_balance_minor: int = 0
    movements: list[CashMovementOut] = []


# ---------------- Telegram ----------------


class TelegramSettingsOut(BaseModel):
    owner_chat_id: str
    report_time: str
    enabled: bool
    token_set: bool


class TelegramSettingsIn(BaseModel):
    bot_token: str | None = None
    owner_chat_id: str | None = None
    report_time: str | None = None
    enabled: bool | None = None


class TelegramOutboxOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    channel: str
    status: str
    attempts: int
    last_error: str | None
    created_at: str
    sent_at: str | None


class TelegramLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    outbox_id: int
    attempted_at: str
    ok: bool
    http_status: int | None
    error: str | None
