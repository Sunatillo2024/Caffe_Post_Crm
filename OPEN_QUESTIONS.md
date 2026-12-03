# CafePOS — Open Questions

Unresolved decisions. Each entry: ID, question, context, impact, owner, status.

---

## #1 — Receipt printer: exact model and connection type
- **Question:** What is the printer make/model? Is it connected via USB (with vendor
  driver installed), Ethernet, or serial?
- **Context:** Discovery §7. Affects only the physical print path; the recommended
  abstraction (Windows queue RAW pass-through) works for all cases.
- **Impact:** Phase 9 verification; receipt width (58mm vs 80mm) affects layout.
- **Owner:** Cafe owner / on-site check.
- **Status:** OPEN — does not block Phases 1–8.

## #2 — Product units: whole units only, or fractional quantities?
- **Question:** Are any products sold by weight/loose measure (e.g., 0.5 kg of sweets,
  0.3 l)? Or everything is per-piece/per-cup?
- **Context:** Assumption A6. Default plan: per-piece with explicit decimal support
  disabled unless a product is marked "sold by weight".
- **Impact:** Order item quantity model (Phase 1 schema).
- **Owner:** Cafe owner.
- **Status:** OPEN — resolve before Phase 4 checkout implementation; schema will support both.

## #3 — Receipt details: cafe name, address, tax (TIN/OKED), footer text
- **Question:** Exact legal/branding text for the receipt header/footer (cafe name,
  address, tax ID if applicable), and receipt width (58/80mm).
- **Impact:** Receipt layout settings (Phase 4/9).
- **Owner:** Cafe owner.
- **Status:** OPEN — not blocking; defaults provided.

## #4 — GitHub account for CI-based Windows builds
- **Question:** Which GitHub account/org will host the repo for Actions-based
  Windows packaging (Decision D-003)?
- **Impact:** Phase 9 packaging pipeline. Alternative: a Windows VM/build PC.
- **Owner:** Developer.
- **Status:** OPEN — resolve before Phase 9; pre-check CI early in Phase 3.

## #5 — Language scope: Uzbek only, or Uzbek + Russian toggle?
- **Question:** Should the app ship only Uzbek (Latin), or also Russian as a
  switchable second language (many cafe staff in Kyrgyzstan read Russian)?
- **Impact:** i18n structure (Phase 2); small extra effort if planned from the start.
- **Owner:** Cafe owner.
- **Status:** OPEN — default: Uzbek primary, i18n-ready architecture, Russian added later.

## #6 — Cash shift policy: single shift per day, or multiple?
- **Question:** Does the cafe run one cashier shift per day (open in the morning,
  close at night), or can shifts be split (day/night)?
- **Impact:** Cash register module design (Phase 6).
- **Owner:** Cafe owner.
- **Status:** OPEN — default: one shift per business day, manual open/close, but
  schema will support multiple shifts per day.

## #7 — Payment methods in use
- **Question:** Which payment methods are actually used? Cash only, or also card
  terminal (with terminal receipt), bank transfer/Elsom/other local wallets?
- **Impact:** Payment methods configuration (Phase 4/6).
- **Owner:** Cafe owner.
- **Status:** OPEN — default: Cash + Card; others configurable.
