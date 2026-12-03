# Stage 3 — POS Redesign Implementation Plan

Status: **plan only** — no visual redesign has been applied yet.
Input: `docs/STAGE2_VERIFICATION.md` and the four-viewport screenshots in
`docs/screenshots/verification/`.

## 0. Preconditions before visual work

The independent verification found defects that had to be fixed before a redesign;
Stage 2.1 resolved the financial ones:

1. **V-10 (Critical) — ✅ FIXED and regression-tested.** `pay()` now reserves the
   order balance with an atomic conditional `UPDATE`, re-reads the ledger and keeps
   the unique-UUID insert. 20/20 forced races return one 201 + one 409; see
   `docs/STAGE2_VERIFICATION.md` §8. Stage 3 is unblocked.
2. **V-11 (Medium) — ✅ FIXED.** One `validate_discount_pin` policy (4–12 characters)
   is used by settings writes and `DiscountIn`; round-trip and legacy tests added.
3. **V-12 (Medium) — ✅ FIXED.** `payment.received` is written only when a new
   payment row is created; replay is audit-neutral.
4. **V-06 (Low) — ✅ FIXED for the implementation gap.** The counter advances only
   for a new payment; concurrent same-UUID bursts advance it once. The separate
   receipt-numbering policy for failed prints/refunds remains `OPEN_QUESTIONS` #4.
5. **V-14 (High) — ✅ FIXED.** The request transaction is committed before the
   response is sent, so a follow-up request always sees the row the previous response
   reported. Deterministic ASGI tests cover it; the visual redesign must not move
   writes back into response-time teardown.
6. **V-04 / open questions — still open:** do not add a cashier role, cafe switcher,
   refund UI, printer flow or Telegram delivery UI as part of the visual redesign.

## 1. Goals and non-goals

**Goals**
- A modern, professional cashier interface that stays fast on a 1280×720 till.
- Warm neutral background, charcoal text, one controlled orange accent; no decorative
  gradients, glow, bouncy animation or oversized shadows.
- Clear visual hierarchy: table/order state → current bill → primary action.
- Keyboard-first operation for the repeatable cashier loop.
- Consistent spacing, type, status colour and component states across all screens.

**Non-goals / must not change**
- No business-rule, database, ledger, auth or API-contract changes.
- No refund, printer, Telegram-worker, multi-cafe or cashier-role decisions.
- No change to server-side change, discount PIN enforcement, lockout or settings
  allow-list behaviour. Payment idempotency changes only as the **V-10 correctness
  fix** (transactional guard), not as a product-policy change.
- Existing routes and API calls stay; the redesign is CSS/components/layout and
  presentation state only. The Stage 2 regression suite must stay green throughout.

## 2. Design tokens

```
--bg:          #F6F3EE   warm paper (app background)
--surface:     #FFFFFF   cards, sheets
--surface-2:   #EFEAE3   table headers, wells
--border:      #E3DCD2
--border-strong: #CFC5B8
--text:        #23201C
--text-2:      #5D564D
--text-3:      #8B8175
--accent:      #C2551A   controlled burnt orange (primary actions only)
--accent-hover:#A64512
--accent-soft: #FBEDE4
--success:     #2F7D4F
--warning:     #A66A12
--danger:      #B23A32
```

- Type: one UI family (Inter/system) with tabular numbers for money; 13 px body,
  12 px meta, 15–16 px section titles, 20–24 px page title, 28–32 px totals.
  No label under 11 px; the 10.5 px role label becomes 11.5 px.
- Spacing: 4 px base; 8/12/16/24/32 rhythm. Cards 16–20 px padding, 8 px gaps inside
  forms, 14–16 px between cards.
- Radius: 10 px cards, 8 px inputs/buttons, 999 px only for status dots.
- Elevation: one soft shadow for cards (`0 1px 2px rgb(35 32 28 / 6%)`), one stronger
  for modals. No shadow on every row.
- Motion: 120–160 ms ease-out for dialogs/popovers only; respect
  `prefers-reduced-motion`.

## 3. Layout system

- Shell: 216 px sidebar at ≥1366; 72 px icon rail below 1366; top bar 56 px with
  connection/session/shift status. Content padding 20 px at 1280, 24 px above.
- Max content width 1440 px for management screens; POS uses full width.
- Breakpoints: 1280 (reference till), 1366, 1440, 1920. The 1280 layout is the
  constraint: no horizontal scroll, primary action above the fold, minimum 44 px
  hit targets.
- Tables screen: 5-column grid at ≥1440, 4 columns at 1366, 4 at 1280 with tighter
  cards; status is a left border + text, not a coloured top stripe alone.
- Order screen: two columns `minmax(0,1fr) 360px`; the bill panel is sticky and its
  primary action always visible at 720 px height.
- Product selection: search + category chips on one row; 4/3/2 product columns;
  sticky current-bill panel. Placeholder shortened so it never clips at 1280.
- Checkout: bill table left, payment method panel 400 px right; totals and primary
  button grouped at the bottom of the panel.
- Dialogs: max-height `calc(100vh - 32px)`, internal scroll, focus trap and focus
  restore; footer actions stay visible.

## 4. Screen-by-screen work

1. **Login** — restrained lock screen, 4-digit dots, 44 px keypad, visible error and
   lockout countdown. No marketing illustration.
2. **Shell** — sidebar hierarchy, active indicator (2 px orange bar + soft tint),
   compact status strip at the bottom. Connection/shift/Telegram remain real data.
3. **Tables** — status-first cards: number, state, open duration, item count, amount;
   keyboard target; legend simplified. Empty state explains how to open the first order.
4. **Table order** — line items with quantity stepper, void action secondary; bill
   panel with subtotal/discount/total; primary “Hisobni so'rash”, destructive cancel
   separated. Replace “1 daq avval” with a real elapsed value.
5. **Product selection** — search first, categories as chips, price prominent, tap
   target full card; selected items visible without leaving the page; disabled states
   when the order is not open.
6. **Checkout** — method cards with icon + label, amount/tendered/change grouped,
   server error rendered next to the field, primary action “To'lovni tasdiqlash”.
   Keep UUID reuse on retry and `received_minor` only.
7. **Receipt** — paper preview with clear hierarchy, print still disabled until the
   printer decision; no fake success.
8. **POS hub** — compact active-order cards (table, state, live elapsed, total) with
   one obvious action; clear empty state. Remove the developer-facing
   “Manba: GET /api/v1/orders?status=active …” line and any other route/debug copy.
9. **Cash shift / reports / expenses / inventory / products / settings** — shared
   data-table styling, right-aligned tabular money, status pills, consistent filter
   bar and empty/loading states. Remove `−0`; only show the sign when the value is
   non-zero. Use one money format everywhere (product cards, line items and totals
   must all show the currency unit, not bare numbers). Replace “Phase 9” developer
   labels on disabled print actions with a neutral “Tez orada” / hidden control.
10. **Admin** — keep it visually separate but on the same tokens; no POS affordances.

## 5. Keyboard-first workflow

| Key | Context | Action |
|---|---|---|
| `F2` | Product selection / tables | Focus search |
| `F3` | Tables | Focus table grid |
| `F4` | Table order | Focus current bill / quantity |
| `F9` | Checkout / order | Submit payment / request bill |
| `+` / `-` | Focused line item | Quantity stepper |
| `Enter` | Product card / dialog | Add product / confirm |
| `Esc` | Dialog / nested screen | Close dialog / go back |
| `Tab` / `Shift+Tab` | Dialog | Stay inside the dialog (focus trap) |
| `?` | Global | Shortcut help overlay |

Requirements: visible 2 px focus ring on every interactive element, no keyboard trap
outside dialogs, focus restored to the trigger on close, `aria-live` for totals and
errors, `aria-disabled` instead of hidden disabled controls, and no shortcut that
fires while typing in an input.

**Current state (V-13):** the F2/F9/+ hints are rendered but have no handlers. Do not
carry decorative hints into the redesign: either wire each shortcut with a test or
remove the hint. A shortcut must be discoverable *and* functional.

## 6. Component work

- `components/ui.tsx`: tokenised `Btn`, `Card`, `Input`, `Select`, `Field`, `Badge`,
  `Modal`, `Tabs`, `Empty`, `Money`; add `Dialog` focus trap/restore and a data-table
  wrapper.
- `components/layout.tsx`: rail/sidebar variants, compact top bar, status strip.
- `lib/toast.tsx`: keep the Stage 2 manager; restyle only. Add a persistent critical
  variant placement that cannot cover the payment button (verified by the UI script).
- `styles`: replace ad-hoc inline styles on POS screens with named utility/component
  classes; keep inline styles only for one-off layout.
- Add `prefers-reduced-motion` and `:focus-visible` rules globally.

## 7. Verification for Stage 3

- Keep `80` backend tests, `16` Vitest tests and the `5` Playwright E2E flows green.
- Add Playwright visual snapshots for the 16 routes at 1280/1366/1440/1920 and a
  diff threshold; screenshots become the baseline, not one-off evidence.
- Extend `scripts/verify-ui.mjs` checks: dialog focus containment, focus restore,
  contrast of text tokens, minimum 11 px text, toast/control intersection, keyboard
  path through table → product → checkout → payment.
- Manual acceptance: complete one cash sale using only the keyboard at 1280×720;
  wrong discount PIN; expired session; offline banner; retry payment after a lost
  response.
- Do not mark a screen done until its four screenshots and keyboard path are captured.

## 8. Suggested delivery slices

1. **3.0 Tokens + shell + login** (foundation, no workflow change).
2. **3.1 Tables + order + product selection + checkout** (cashier critical path).
3. **3.2 POS hub + receipt + cash shift** (fast repeat flow).
4. **3.3 Management tables (products, inventory, expenses, reports, settings)**.
5. **3.4 Keyboard/ARIA/focus + visual regression + acceptance**.

Each slice ends with `tsc`, Vitest, E2E, backend regression and fresh four-viewport
screenshots. The redesign is not accepted until the cashier can finish a sale without
a mouse and all Stage 2 security tests still pass.

## 9. Risks

- **Layout regression on 1280×720** — the current two-column order/checkout screens
  are tight; keep the bill panel fixed and test at 125% OS scaling.
- **Shortcut conflicts** — F-keys can collide with the browser/Tauri shell; document
  and verify in the packaged shell before making them the only path.
- **Token drift** — inline styles are widespread; migrate screen by screen, not with a
  big-bang CSS rewrite.
- **Focus-trap changes** can break Playwright selectors; add tests with the dialog,
  not after the fact.
- **No visual baseline yet** — take the Stage 3 baseline only after tokens are stable.
