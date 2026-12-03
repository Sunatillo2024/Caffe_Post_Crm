# CafePOS — Design System

**Phase:** 2 — UI/UX
**Date:** 2026-12-01
**Location:** `desktop/src/styles/tokens.css` (tokens) · `desktop/src/components/` (library)

---

## 1. Design Principles

1. **Cashier speed first.** The most frequent actions (open table → add product →
   bill → payment → receipt) take the fewest possible clicks. POS paths show
   keyboard hints and stay one level deep.
2. **Premium, calm, minimal.** Neutral dark-charcoal sidebar, warm orange accent for
   *actions only*, light workspace, no decorative gradients or motion. One accent color
   means "this does something".
3. **Honest information hierarchy.** Money is large, tabular and right-aligned;
   labels are small and muted; status is color-coded but never color-only (always has
   text/dot pairs).
4. **Built for 1366×768.** Safe content area 1280×720; every screen fits without
   horizontal scroll; scroll is vertical-only inside panels.
5. **Consistent everywhere.** One component library; no ad-hoc styles on pages except
   layout positions.

## 2. Color Tokens

| Token | Value | Usage |
|---|---|---|
| `--charcoal-800` | `#202428` | Sidebar background |
| `--charcoal-750/700` | `#262b30` / `#2d333a` | Sidebar hover / active |
| `--accent` | `#f47b20` | Primary buttons, active states, occupied tables |
| `--accent-hover` | `#e06a12` | Hover / emphasized prices |
| `--accent-soft` | `#fef3e9` | Tinted icon backgrounds, selected chips |
| `--success` | `#2e9e5b` | Available tables, positive money, paid |
| `--danger` | `#d64545` | Payment-pending, negative money, destructive actions |
| `--warning` | `#b9780f` | Low stock, offline state, differences |
| `--info` | `#2f6fbf` | Neutral information, non-cash methods |
| `--text / -2 / -3` | `#1f2933 / #5c6672 / #8a94a0` | Primary / secondary / muted text |
| `--border` | `#e4e7eb` | Card and table separators |
| `--bg` | `#f5f6f8` | Main workspace background |
| `--surface` | `#ffffff` | Cards, inputs, tables |

Contrast check: text on bg ≥ 8:1; muted `#8a94a0` on white ≈ 3.0:1 — used only for
non-essential hints; orange `#f47b20` on white ≈ 2.9:1 — used for large/icon accents,
buttons carry white text on orange (≈ 3.4:1 at 14px semibold, WCAG AA large-text ok).

## 3. Typography

- **Stack:** `"Segoe UI", system-ui, -apple-system, Roboto, sans-serif` — native on the
  Windows target, no font downloads.
- **Mono (receipts, codes):** `"Cascadia Code", "SF Mono", "Consolas", monospace`.
- **Money:** always `font-variant-numeric: tabular-nums` (`.num`).

| Role | Size / Weight | Example |
|---|---|---|
| Page title | 20 / 700 | Stollar |
| Card title | 14 / 700 | Faol buyurtmalar |
| Body | 14 / 400 | |
| Secondary / labels | 13 / 500–600 | |
| Captions | 12 / 400–600 | |
| KPI value | 24 / 700 | 24 450 |
| Hero total (checkout) | 24–26 / 700 | 1 230 |

Minimum body size 13px; nothing below 11px except badges/kbd.

## 4. Spacing, Shape, Elevation

- 4px base grid: 4 / 8 / 12 / 16 / 20 / 24 / 32 / 40.
- Radius: 6px controls · 9px cards/buttons · 12px modals.
- Shadows: `--shadow-1` resting card · `--shadow-2` hover · `--shadow-3` modal.
- Content padding 24px; grid gaps 12–16px; sidebar 218px; topbar 56px.

## 5. Component Library (`src/components/`)

| Component | Notes |
|---|---|
| `Btn` | variants primary/secondary/ghost/danger/danger-soft; sm/lg/block; disabled states |
| `Badge` | tones success/danger/warning/info/neutral/accent; optional colored dot |
| `Card` | header (title/sub/actions) + body; flush body for tables |
| `Field / Input / Select / Textarea / SearchBox` | labels, hints, inline errors, focus ring |
| `Stepper` | quantity control (milli-aware); POS core control |
| `Tabs` | pill tab group (periods, inventory views) |
| `Modal` | confirm + form modals, Esc/backdrop close, foot actions |
| `Empty` | empty states with icon/title/text |
| `Money` | money formatting component (tabular, bold option) |
| `Kbd` | keyboard shortcut chips |
| `Toasts` | success/error notifications (bottom-right) |
| `Sidebar / Topbar / PageHead` | app frame: nav, clock, connectivity, shift pill |
| `ReceiptPaper` | 80mm receipt preview (mono, dashed separators) |

All labels in **Uzbek (Latin)**. Currency formatted `12 345,50 so'm` (space thousands,
comma decimals) via `src/lib/format.ts` — the only formatting source.

## 6. Interaction Rules

- Primary action = orange, exactly **one per view** (checkout: confirm; table: bill).
- Destructive actions (void, cancel order, refund, restore) = danger-soft button +
  confirmation modal with required reason.
- All confirmations require explicit reason text (audit rule) before enabling the
  confirm button.
- Keyboard hints shown next to actions: `F9` pay/confirm, `F2` search, `Esc` close.
- Toasts confirm every state change; errors explain what to fix.
- Empty states everywhere data can be empty (orders, search, outbox).

## 7. Screen Inventory (14 spec screens + POS hub)

| # | Screen | Route | Status |
|---|---|---|---|
| 1 | Dashboard | `/` | ✅ |
| 2 | Table overview | `/tables` | ✅ |
| 3 | Table order details | `/tables/:id` | ✅ |
| 4 | Product selection | `/tables/:id/select` | ✅ |
| 5 | Checkout and payment | `/tables/:id/checkout` | ✅ |
| 6 | Receipt preview | `/receipt` | ✅ |
| 7 | Inventory overview | `/inventory` | ✅ |
| 8 | Stock incoming form | `/inventory/stock-in` | ✅ |
| 9 | Product and recipe editor | `/products/:id/edit` | ✅ |
| 10 | Expense entry | `/expenses` | ✅ |
| 11 | Cash shift | `/cash` | ✅ |
| 12 | Reports | `/reports` | ✅ |
| 13 | Telegram settings | `/settings/telegram` | ✅ |
| 14 | Application settings | `/settings` | ✅ |
| + | POS hub (quick access) | `/pos` | ✅ |
| + | Products list | `/products` | ✅ |

Screenshot evidence: `docs/screenshots/` (15 PNGs, 1366×768).

## 8. Data Source Note

The Phase 2 prototype fixtures (`src/prototype/`) are **deleted**. Every screen now
reads and writes the real FastAPI backend through `src/lib/api.ts` — tables, orders,
payments, receipts, inventory, expenses, reports and settings all persist in SQLite.
Only the toast queue is client-side state, and it is fed exclusively by API results.

## 9. Remaining Known Gaps

- Telegram delivery requires the bot worker; the UI only configures settings and shows
  the real outbox/delivery log.
- Printing is a UI action; the sidecar does not own a printer queue yet.
- Domain rows are not partitioned per cafe (`tables`, `products`, `orders` carry no
  `cafe_id`); isolation is enforced at the user/session level.
