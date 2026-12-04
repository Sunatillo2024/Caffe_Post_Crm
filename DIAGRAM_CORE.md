# 🗂 CafePOS — Loyiha strukturasi (Project Tree)

> Bu fayl loyihada **nima qayerda turishini** oddiy, tushunarli tilda ko'rsatadi.
> Kodni bilmasangiz ham bemalol o'qib chiqishingiz mumkin.
>
> **Loyiha nima?** — Kafe uchun `offline` (internetsiz ham ishlaydigan) kassa dasturi.
> Ichida 2 ta katta qism bor: **backend** (hisob-kitob va ma'lumotlar — Python) va
> **desktop** (foydalanuvchi ko'radigan oyna — React + Tauri).

---

## 🌳 Umumiy ko'rinish

```
CafePOS/  (loyihaning ildiz papkasi)
│
├── 📘 Hujjatlar (README'lar)
│   ├── DISCOVERY.md              · Loyiha boshidagi tahlil, talablar
│   ├── ARCHITECTURE.md           · Tizim arxitekturasi (qanday ishlaydi)
│   ├── DATABASE_SCHEMA.md        · Ma'lumotlar bazasi jadvallari
│   ├── API_CONTRACT.md           · Backend va frontend kelishuvi (API)
│   ├── BUSINESS_RULES.md         · Biznes qoidalar (pul, skidka, smena...)
│   ├── DESIGN_SYSTEM.md          · Dizayn qoidalari (rang, shrift, tugma)
│   ├── PROJECT_STATUS.md         · Bosqichlar holati (nima tayyor, nima yo'q)
│   ├── DECISIONS.md              · Qabul qilingan qarorlar tarixi
│   ├── TASKS.md                  · Vazifalar ro'yxati
│   ├── OPEN_QUESTIONS.md         · Hal qilinishi kerak bo'lgan savollar
│   ├── CHANGELOG.md              · O'zgarishlar tarixi
│   ├── FINAL_RELEASE_REPORT.md   · Yakuniy hisobot
│   └── name.md                   · 👉 SIZ O'QIB TURGAN FAYL
│
├── 🐍 backend/                   ← MIYA: hisob-kitob, baza, qoidalar (Python)
│   │
│   ├── app/                      · Asosiy backend kodi
│   │   ├── main.py               · Kirish nuqtasi (FastAPI serverni yoqadi)
│   │   ├── config.py             · Sozlamalar (papkalar, port, versiya)
│   │   │
│   │   ├── api/v1/               · 🌐 Tashqi "eshiklar" (HTTP endpointlar)
│   │   │   ├── auth.py           ·   Kirish / chiqish (login)
│   │   │   ├── admin.py          ·   Admin panel (kafelar statistikasi)
│   │   │   ├── owner.py          ·   Kafe egasi uchun ma'lumotlar
│   │   │   ├── tables.py         ·   Stolalar (yaratish, band qilish)
│   │   │   ├── catalog.py        ·   Mahsulotlar va kategoriyalar
│   │   │   ├── orders.py         ·   Buyurtmalar
│   │   │   ├── printing.py       ·   Chek chiqarish (printer)
│   │   │   ├── inventory.py      ·   Ombor (qoldiq, kirim-chiqim)
│   │   │   ├── expenses.py       ·   Xarajatlar
│   │   │   ├── reports.py        ·   Hisobotlar (kunlik, oylik)
│   │   │   ├── telegram.py       ·   Telegram bot sozlamalari
│   │   │   ├── cash.py           ·   Kassa smenasi (ochish/yopish)
│   │   │   ├── settings.py       ·   Sozlamalar
│   │   │   ├── backups.py        ·   Zaxira nusxa (backup) va tiklash
│   │   │   ├── system.py         ·   Health check, shutdown, versiya
│   │   │   └── deps.py           ·   Umumiy tekshiruvlar (token, baza)
│   │   │
│   │   ├── core/                 · 🔧 Eng muhim "asosiy" qoidalar
│   │   │   ├── money.py          ·   Pul hisobi (float ishlatilmaydi!)
│   │   │   ├── security.py       ·   Parol/PIN shifrlash, token tekshirish
│   │   │   ├── tenant.py         ·   Har bir kafe faqat o'z ma'lumotini ko'radi
│   │   │   ├── time.py           ·   Vaqt (Asia/Bishkek)
│   │   │   └── errors.py         ·   Xatolarni bir xil formatda qaytarish
│   │   │
│   │   ├── db/                   · 💾 Ma'lumotlar bazasi bilan ishlash
│   │   │   ├── base.py           ·   Baza ulanish asosi
│   │   │   ├── session.py        ·   SQLite ulanish (WAL, FK yoqilgan)
│   │   │   ├── counters.py       ·   Chek raqamlarini hisoblash
│   │   │   ├── migrations.py     ·   Bazani yangilash (migratsiya)
│   │   │   └── transactions.py   ·   Tranzaksiyalar (hammasi yoki hech narsa)
│   │   │
│   │   ├── models/               · 🧱 Baza jadvallari (SQLAlchemy)
│   │   │   ├── auth.py           ·   Foydalanuvchilar, sessiyalar
│   │   │   ├── catalog.py        ·   Mahsulotlar, kategoriyalar, retseptlar
│   │   │   ├── tables.py         ·   Stolalar
│   │   │   ├── orders.py         ·   Buyurtmalar
│   │   │   ├── payments.py       ·   To'lovlar va qaytarishlar
│   │   │   ├── cash.py           ·   Kassa va smena
│   │   │   ├── stock.py          ·   Ombor qoldiqlari va harakatlari
│   │   │   ├── purchases.py      ·   Tovar kirimi
│   │   │   ├── expenses.py       ·   Xarajatlar
│   │   │   ├── system.py         ·   Sozlamalar, audit, chek hisoblagichlari
│   │   │   └── telegram.py       ·   Telegram xabarlar navbati
│   │   │
│   │   ├── schemas/              · 📋 So'rov/javob formatlari (Pydantic)
│   │   │   └── schemas.py
│   │   │
│   │   ├── services/             · 🧠 Biznes logika (asosiy aql shu yerda)
│   │   │   ├── order_service.py         ·   Buyurtma va to'lov qoidalari
│   │   │   ├── refund_service.py        ·   Pulni qaytarish
│   │   │   ├── cash_service.py          ·   Smena va kassa hisobi
│   │   │   ├── catalog_service.py       ·   Mahsulot boshqaruvi
│   │   │   ├── inventory_service.py     ·   Ombor hisobi
│   │   │   ├── expense_service.py       ·   Xarajatlar
│   │   │   ├── report_service.py        ·   Hisobotlarni yig'ish
│   │   │   ├── print_service.py         ·   Chek matnini tayyorlash
│   │   │   ├── backup_service.py        ·   Zaxira nusxa yaratish/tiklash
│   │   │   ├── backup_scheduler.py      ·   Avtomatik backup (har 4 soat)
│   │   │   ├── auth_service.py          ·   Login va rol tekshiruvi
│   │   │   ├── settings_service.py      ·   Sozlamalarni saqlash
│   │   │   ├── table_service.py         ·   Stolalar holati
│   │   │   ├── telegram_service.py      ·   Telegramga yuborish
│   │   │   ├── image_service.py         ·   Mahsulot rasmlari
│   │   │   └── audit_service.py         ·   Kim nima qilganini yozib borish
│   │   │
│   │   └── __init__.py
│   │
│   ├── alembic/                  · 📦 Baza versiyalari (migratsiyalar)
│   │   ├── env.py
│   │   └── versions/             ·   Har bir o'zgarish — alohida fayl
│   │       ├── 5bcc01173c2c_initial_schema.py
│   │       ├── 9f2c7a1d4b60_multi_user_auth.py
│   │       ├── c3d8e5f1a920_order_discount_reason.py
│   │       ├── d4e9f6a2b031_refunds_and_payment_actor.py
│   │       ├── e7a1b2c3d4e5_refund_foreign_keys.py
│   │       ├── f1a2b3c4d5e6_multi_cafe_isolation.py
│   │       ├── g2b3c4d5e6f7_tenant_constraint_alignment.py
│   │       └── h8d1e2f3a4b5_restore_cafe_payment_methods.py
│   │
│   ├── tests/                    · ✅ Sinovlar (testlar)
│   │   ├── conftest.py           ·   Test uchun umumiy sozlama
│   │   ├── unit/                 ·   Kichik qismlar testi
│   │   │   ├── test_money.py
│   │   │   └── test_backup_scheduler.py
│   │   ├── integration/          ·   Haqiqiy baza bilan test
│   │   │   ├── test_migrations.py
│   │   │   └── test_payment_concurrency.py
│   │   └── api/                  ·   API endpointlar testi
│   │       ├── test_auth.py                 test_backups.py
│   │       ├── test_cash.py                 test_catalog.py
│   │       ├── test_commit_boundary.py      test_images.py
│   │       ├── test_inventory_expenses_reports.py
│   │       ├── test_multi_cafe_isolation.py test_orders.py
│   │       ├── test_printing.py             test_rbac_matrix.py
│   │       ├── test_refunds.py              test_settings.py
│   │       ├── test_stage21_pin_and_audit.py
│   │       ├── test_stage2_security.py      test_system.py
│   │       └── test_tables.py
│   │
│   ├── data/                     · 🗄 Ish vaqtidagi ma'lumotlar (git'ga tushmaydi)
│   │   ├── cafepos.db            ·   Asosiy SQLite baza
│   │   ├── backups/              ·   Zaxira nusxalar
│   │   ├── images/products/      ·   Mahsulot rasmlari
│   │   └── print_queue/          ·   Chop etilishi kerak bo'lgan cheklar
│   │
│   ├── cafepos-backend.spec      ·   EXE yig'ish sozlamasi (PyInstaller)
│   ├── alembic.ini
│   ├── pyproject.toml            ·   Kutubxonalar va tool sozlamalari
│   └── requirements.txt          ·   Kutubxonalar ro'yxati (qotirilgan versiya)
│
├── 🖥 desktop/                   ← YUZ: foydalanuvchi ko'radigan oyna
│   │
│   ├── src/                      · React + TypeScript kodi
│   │   ├── main.tsx              ·   Dasturning kirish nuqtasi
│   │   ├── App.tsx               ·   Sahifalar orasidagi yo'l (routing)
│   │   │
│   │   ├── pages/                · 📄 Har bir ekran — alohida fayl
│   │   │   ├── Login.tsx                 ·   Kirish (PIN)
│   │   │   ├── Dashboard.tsx             ·   Asosiy panel
│   │   │   ├── Pos.tsx                   ·   Tez kassa (POS)
│   │   │   ├── Tables.tsx                ·   Stolalar xaritasi
│   │   │   ├── TableOrder.tsx            ·   Stolga buyurtma
│   │   │   ├── ProductSelection.tsx      ·   Mahsulot tanlash
│   │   │   ├── Checkout.tsx              ·   To'lov qilish
│   │   │   ├── ReceiptPreview.tsx        ·   Chekni ko'rish
│   │   │   ├── Payments.tsx              ·   To'lovlar tarixi
│   │   │   ├── Products.tsx              ·   Mahsulotlar ro'yxati
│   │   │   ├── ProductEditor.tsx         ·   Mahsulot qo'shish/tahrirlash
│   │   │   ├── Inventory.tsx             ·   Ombor
│   │   │   ├── StockIn.tsx               ·   Tovar kirimi
│   │   │   ├── Expenses.tsx              ·   Xarajatlar
│   │   │   ├── CashShift.tsx             ·   Smena ochish/yopish
│   │   │   ├── Reports.tsx               ·   Hisobotlar
│   │   │   ├── TelegramSettings.tsx      ·   Telegram sozlamalari
│   │   │   ├── AppSettings.tsx           ·   Umumiy sozlamalar
│   │   │   └── AdminDashboard.tsx        ·   Admin panel
│   │   │
│   │   ├── components/           · 🧩 Qayta ishlatiladigan bo'laklar
│   │   │   ├── layout.tsx                ·   Yon menyu, sahifa ramkasi
│   │   │   ├── ui.tsx                    ·   Tugma, karta, modal...
│   │   │   ├── RequireAuth.tsx           ·   Kirmagan foydalanuvchini to'sish
│   │   │   ├── ErrorBoundary.tsx         ·   Xato bo'lsa oq ekran o'rniga xabar
│   │   │   ├── ProductPhoto.tsx          ·   Mahsulot rasmi
│   │   │   ├── ReceiptPaper.tsx          ·   Chek qog'oz ko'rinishi
│   │   │   └── keyboard/                 ·   ⌨️ Ekran klaviaturasi (RU/EN)
│   │   │       ├── VirtualKeyboard.tsx
│   │   │       ├── VirtualKeyboardProvider.tsx
│   │   │       ├── layouts.ts            ·   Klaviatura tugmalari tartibi
│   │   │       ├── keyboardUtils.ts      ·   Matn kiritish mantiqi
│   │   │       └── virtual-keyboard.css
│   │   │
│   │   ├── lib/                  · 🔌 Yordamchi "asboblar"
│   │   │   ├── api.ts            ·   Backend bilan gaplashish
│   │   │   ├── backend.ts        ·   Backend manzili va token
│   │   │   ├── connection.tsx    ·   Ulanish holati (online/offline)
│   │   │   ├── format.ts         ·   Pul/raqam/sana ko'rinishi
│   │   │   ├── locale.tsx        ·   Til (RU/UZ)
│   │   │   ├── toast.tsx         ·   Qalqib chiquvchi xabarlar
│   │   │   ├── useApi.ts         ·   Ma'lumot yuklash yordamchisi
│   │   │   ├── print.ts          ·   Chek chiqarish
│   │   │   └── usePrinter.ts     ·   Printer holati
│   │   │
│   │   ├── auth/                 · 🔐 Kim kirgani haqida ma'lumot
│   │   │   └── AuthContext.tsx
│   │   │
│   │   ├── styles/               · 🎨 CSS
│   │   │   ├── tokens.css        ·   Ranglar, o'lchamlar (dizayn tizimi)
│   │   │   ├── base.css          ·   Umumiy uslublar
│   │   │   └── auth.css          ·   Login sahifasi uslubi
│   │   │
│   │   ├── i18n.ts               ·   Ruscha matnlar
│   │   ├── i18n.uz.ts            ·   O'zbekcha matnlar
│   │   └── test/setup.ts         ·   Test sozlamasi
│   │
│   ├── src-tauri/                · ⚙️ Rust "qobiq" (oyna + backend'ni boshqaradi)
│   │   ├── src/
│   │   │   ├── main.rs           ·   Dastur kirishi
│   │   │   └── lib.rs            ·   Backend'ni ishga tushirish/to'xtatish
│   │   ├── Cargo.toml            ·   Rust kutubxonalari
│   │   ├── tauri.conf.json       ·   Oyna nomi, o'lchami, installer
│   │   ├── capabilities/         ·   Ruxsatlar
│   │   ├── icons/                ·   Dastur ikonkalari
│   │   └── binaries/             ·   Yig'ilgan backend (EXE)
│   │
│   ├── e2e/                      · 🎭 Playwright (haqiqiy brauzer testi)
│   │   ├── pos.spec.ts           ·   Kassa oqimi testi
│   │   └── keyboard.spec.ts      ·   Klaviatura testi
│   │
│   ├── scripts/                  · 📸 Skrinshot va UI tekshirish skriptlari
│   ├── public/                   ·   Statik fayllar (favicon)
│   ├── index.html                ·   Sahifa shabloni
│   ├── package.json              ·   JS kutubxonalari va buyruqlar
│   ├── vite.config.ts            ·   Build sozlamasi
│   ├── vitest.config.ts          ·   Test sozlamasi
│   ├── playwright.config.ts      ·   E2E test sozlamasi
│   └── tsconfig.json             ·   TypeScript sozlamasi
│
├── 📚 docs/                      · Qo'shimcha hujjatlar
│   ├── STAGE0_AUDIT_AND_PLAN.md  ·   Audit va reja
│   ├── STAGE2_VERIFICATION.md    ·   Tekshiruv natijalari
│   ├── STAGE3_PLAN.md
│   ├── STAGE4_7_VERIFICATION.md
│   ├── PROJECT_AUDIT.md
│   ├── OPEN_QUESTIONS.md
│   ├── WINDOWS_BUILD.md          ·   Windows uchun yig'ish qo'llanmasi
│   ├── WINDOWS_PRINTER.md        ·   Printerni ulash qo'llanmasi
│   └── screenshots/              ·   Barcha ekranlarning rasmlari
│
├── 🛠 scripts/                   · Yig'ish skriptlari
│   ├── build-sidecar.ps1         ·   Backend'ni EXE qilish (Windows)
│   └── build-windows.ps1         ·   Butun ilovani Windows uchun yig'ish
│
├── 🤖 .github/workflows/
│   └── windows-package.yml       ·   Avtomatik Windows build (GitHub Actions)
│
└── 🚫 .gitignore                 · Qaysi fayllar git'ga tushmasligi
```

---

## 🧭 Qaysi faylni qachon ochaman?

| Nima qilmoqchisiz? | Qaysi papkaga qarang |
|---|---|
| Yangi API (endpoint) qo'shish | `backend/app/api/v1/` + `backend/app/services/` |
| Hisob-kitob qoidasini o'zgartirish | `backend/app/services/` va `backend/app/core/money.py` |
| Bazaga yangi ustun/jadval qo'shish | `backend/app/models/` + `backend/alembic/versions/` |
| Yangi ekran (sahifa) qo'shish | `desktop/src/pages/` + `desktop/src/App.tsx` |
| Dizaynni (rang, tugma) o'zgartirish | `desktop/src/styles/tokens.css` |
| Matnni tarjima qilish | `desktop/src/i18n.ts` (RU) / `i18n.uz.ts` (UZ) |
| Oynani yoki installerni sozlash | `desktop/src-tauri/tauri.conf.json` |
| Test yozish | `backend/tests/` yoki `desktop/src/**/*.test.tsx` |
| Windows build qilish | `scripts/` + `.github/workflows/` |

---

## 🚀 Tez buyruqlar (qanday ishga tushiriladi)

**Backend (Python):**
```bash
cd backend
PYTHONPATH=. .venv/bin/python -m pytest -q     # testlarni ishlatish
.venv/bin/uvicorn app.main:app                 # serverni ishga tushirish
```

**Frontend (React):**
```bash
cd desktop
npm install      # birinchi marta
npm run dev      # brauzerda ochish
npm test         # unit testlar
npm run e2e      # Playwright testlari
npm run build    # ishlab chiqarish uchun yig'ish
npm run desktop:dev   # haqiqiy desktop oynasida ochish
```

---

## 📌 Muhim eslatmalar

- **`backend/data/`, `backend/build/`, `backend/dist/`, `desktop/node_modules/`,
  `desktop/src-tauri/target/`, `__pycache__/`, `.venv/`** — bular **yaratilgan** (generated)
  papkalar. Ular kodga kirmaydi va git'ga tushmaydi. Tree'da ataylab ko'rsatilmadi.
- **`backend copy/`** — eski/nusxa papka. Loyihaning ishchi qismi emas, e'tiborsiz qoldirish mumkin.
- **Pul hech qachon `float` bilan hisoblanmaydi** — faqat butun son (tiyin) ishlatiladi.
  Bu xato va "yo'qolgan tiyin" muammolarining oldini oladi.
- **Har bir kafe faqat o'z ma'lumotini ko'radi** (multi-tenant) — bu `core/tenant.py` da ta'minlangan.

---

*Oxirgi yangilanish: 2026-12-04 · Loyiha: CafePOS v0.4.1*
