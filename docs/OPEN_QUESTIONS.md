# CafePOS — Open Questions

Decisions that remain unresolved after `docs/PROJECT_AUDIT.md`. Stage 2 deliberately
did **not** make irreversible choices on these; affected work is isolated below.

| # | Question | Blocks | Current behaviour / workaround | Owner decision needed |
|---|---|---|---|---|
| 1 | **Multi-cafe or single-cafe?** `admin` can create cafes and bind owners, but tables, products, categories, orders and expenses have no `cafe_id`. `owner_dashboard` (despite its docstring) aggregates globally (audit C-04). | Schema migration, scoped reports, owner dashboards, admin revenue | Not changed in Stage 2. Single-cafe deployment is assumed by the data model; the admin multi-cafe UI is therefore misleading. | Choose: add `cafe_id` everywhere + migration, or drop multi-cafe from the MVP and document a single-cafe install. |
| 2 | **Printing scope.** Which printer/model and connection (USB or network)? Is printing part of Phase 4 or Phase 9? | Receipt print endpoint, print queue, reprint, cashier workflow | Print buttons are **disabled** and labelled "Phase 9"; no fake success notifications remain. | Confirm hardware and whether Phase 4 must print. |
| 3 | **Refund restocking.** When an order is refunded, are items returned to stock by default? How are revenue/COGS adjusted for partial refunds? | Refund service/routes/UI, reports | No refund endpoints implemented; `Refund` models exist but are unused. | Approve refund policy and restock default. |
| 4 | **Receipt numbering.** Must a failed print consume a number, or is the number allocated at payment (current behaviour)? Are refund receipts numbered in the same series? | Receipt/print, refunds, reports | Numbers are allocated transactionally at payment via the `receipt` counter. A payment retry with the same UUID does not consume a new number. | Confirm numbering policy before printing exists. |
| 5 | **Telegram worker.** Who sends messages in an offline-first product — the sidecar itself when online, or a separate process? What is the retry/backoff policy? | Telegram delivery, daily report, manual report | Settings and outbox rows exist; nothing is delivered. No fake "sent" status is shown. | Choose worker placement and retry policy. |
| 6 | **Windows CI/build host.** The target i5/8 GB Windows 10 machine cannot cross-compile Tauri; which CI produces the installer and sidecar bundle? | Phase 9 packaging, installer, updates, global keyboard shortcuts | No `src-tauri/` yet; the app runs as a Vite dev build on a relative `/api` base. | Pick CI (e.g. GitHub Actions `windows-latest`) and signing/update strategy. |
| 7 | **Cashier role.** The role model has only `admin` and `cafe_owner`; there is no limited cashier account, although the POS workflow assumes cashier vs owner permissions. | RBAC, audit identity, cashier login, permission E2E, Stage 3 shell | Owner accounts currently operate the whole POS. A cashier role was **not** added silently. | Decide: introduce a `cashier` role with an explicit route allow-list, or document owner-only POS use and drop the cashier permission requirement. |

## Dependencies from the Stage 2 verification (2026-12-02)

| Finding | Depends on | Status / blocked work |
|---|---|---|
| **V-04 — no cashier role** | #7 | Still open. Cashier-vs-owner permission tests, audit actor naming, Stage 3 role-aware navigation. |
| **V-06 — replay could skip receipt numbers** | #4 | ✅ Fixed in Stage 2.1: the counter advances only for a new payment, so a same-UUID burst advances it once. The remaining question is the policy for failed prints/refunds. |
| **V-10 — concurrent distinct-UUID payments overpaid** | none (correctness bug, not a product decision) | ✅ Fixed in Stage 2.1 with an atomic conditional balance update, ledger re-check and real-server races (`STAGE2_VERIFICATION.md` §8). No policy choice needed. |
| **V-11 — saved discount PIN could be unusable** | #7? (only if PIN policy changes with role model) | ✅ Fixed in Stage 2.1: one 4–12 character policy for save and use, with legacy-config handling. A broader numeric/charset policy can still be decided with the cashier-role work. |
| **V-12 — replay duplicated the payment audit row** | none (correctness bug) | ✅ Fixed in Stage 2.1: the financial audit is written only when a payment row is inserted. |
| **V-09 — dialogs do not trap focus** | none (Stage 3 implementation) | Open. Keyboard-only acceptance; focus trap + restore is planned in `docs/STAGE3_PLAN.md`. |
| **V-13 — advertised F2/F9/+ shortcuts have no handlers** | none (Stage 3 implementation) | Open. Implement or remove the hints as part of the keyboard-first work. |
| **Disabled print actions** | #2, #6 | Stage 3 receipt screen and any reprint flow stay disabled. |
| **Multi-cafe admin UI** | #1 | Owner reports/dashboards; Stage 3 must not add a cafe switcher before the schema decision. |
| **Refund and Telegram UI** | #3, #5 | Refund/restock screens, Telegram delivery status; no fake states are shown meanwhile. |

## Notes

- Stage 2 implementation details are recorded in `DECISIONS.md` D-025…D-030; the
  verification findings are logged in D-032 and the Stage 2.1 fix in D-033.
- Independent verification, defects V-01…V-14 and the frontend test/UI evidence are in
  `docs/STAGE2_VERIFICATION.md`.
- Items 1, 2 and 7 also affect the frontend: a cafe switcher (if kept), the disabled
  print actions and role-aware navigation must be revisited once decided.
- Nothing in Stage 2 or the verification silently chose any of these answers.
