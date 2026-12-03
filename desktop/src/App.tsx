import React from "react";
import { HashRouter, Navigate, Route, Routes } from "react-router-dom";
import { Toaster, ToastProvider } from "./lib/toast";
import { ConnectionProvider } from "./lib/connection";
import { AuthProvider, homePath, useAuth } from "./auth/AuthContext";
import { RequireAuth } from "./components/RequireAuth";
import { ConnectionBanner, Sidebar } from "./components/layout";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { LocaleProvider } from "./lib/locale";
import { VirtualKeyboardProvider } from "./components/keyboard/VirtualKeyboardProvider";
import { t } from "./i18n";

import Login from "./pages/Login";
import AdminDashboard from "./pages/AdminDashboard";
import Dashboard from "./pages/Dashboard";
import Tables from "./pages/Tables";
import TableOrder from "./pages/TableOrder";
import ProductSelection from "./pages/ProductSelection";
import Checkout from "./pages/Checkout";
import Pos from "./pages/Pos";
import Products from "./pages/Products";
import ProductEditor from "./pages/ProductEditor";
import Inventory from "./pages/Inventory";
import StockIn from "./pages/StockIn";
import Expenses from "./pages/Expenses";
import CashShift from "./pages/CashShift";
import Payments from "./pages/Payments";
import Reports from "./pages/Reports";
import TelegramSettings from "./pages/TelegramSettings";
import AppSettings from "./pages/AppSettings";
import ReceiptPreview from "./pages/ReceiptPreview";

/** Entry route: send each role to its own dashboard. */
function RoleHome() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="page">
        <div className="muted">{t("common.loading")}</div>
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={homePath(user.role)} replace />;
}

/** POS screens are for the cafe owner; admins get their own dashboard. */
const owner = (element: React.ReactNode) => <RequireAuth role="cafe_owner">{element}</RequireAuth>;

function Shell() {
  return (
    <div className="app">
      <Sidebar />
      <main className="app__main">
        <ConnectionBanner />
        <Routes>
          <Route path="/" element={<RoleHome />} />
          <Route path="/admin/dashboard" element={<RequireAuth role="admin"><AdminDashboard /></RequireAuth>} />
          <Route path="/owner/dashboard" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={owner(<Dashboard />)} />
          <Route path="/tables" element={owner(<Tables />)} />
          <Route path="/tables/:id" element={owner(<TableOrder />)} />
          <Route path="/tables/:id/select" element={owner(<ProductSelection />)} />
          <Route path="/tables/:id/checkout" element={owner(<Checkout />)} />
          <Route path="/pos" element={owner(<Pos />)} />
          <Route path="/products" element={owner(<Products />)} />
          <Route path="/products/new" element={owner(<ProductEditor />)} />
          <Route path="/products/:id/edit" element={owner(<ProductEditor />)} />
          <Route path="/inventory" element={owner(<Inventory />)} />
          <Route path="/inventory/stock-in" element={owner(<StockIn />)} />
          <Route path="/receipt" element={owner(<ReceiptPreview />)} />
          <Route path="/expenses" element={owner(<Expenses />)} />
          <Route path="/cash" element={owner(<CashShift />)} />
          <Route path="/payments" element={owner(<Payments />)} />
          <Route path="/reports" element={owner(<Reports />)} />
          <Route path="/settings" element={owner(<AppSettings />)} />
          <Route path="/settings/telegram" element={owner(<TelegramSettings />)} />
          <Route path="*" element={<RoleHome />} />
        </Routes>
      </main>
      <Toaster />
    </div>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <ToastProvider>
        <ConnectionProvider>
          <AuthProvider>
            <LocaleProvider>
              <HashRouter>
                <VirtualKeyboardProvider>
                  <Routes>
                    <Route path="/login" element={<Login />} />
                    <Route path="*" element={<Shell />} />
                  </Routes>
                </VirtualKeyboardProvider>
              </HashRouter>
            </LocaleProvider>
          </AuthProvider>
        </ConnectionProvider>
      </ToastProvider>
    </ErrorBoundary>
  );
}
