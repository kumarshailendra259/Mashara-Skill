import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";

// Roles that may see investments / income / expense / profit-loss / milestones / TDS.
// Must mirror FINANCE_VISIBLE_ROLES in backend/server.py.
const FINANCE_VISIBLE_ROLES = ["admin", "super_admin", "company_admin", "partner", "senior_manager", "hr", "accountant"];

// Roles that DO see a dashboard at `/` (but a different, operational one — no financial data).
// Used by App.js to route `/` to the right component.
const OPS_DASHBOARD_ROLES = ["center_manager"];

// Where to send a non-finance user instead of the financial dashboard.
// Note: center_manager NOW lands on `/` (an operational dashboard auto-renders for that role)
// so they're NOT in this map any more.
const LANDING_FOR_ROLE = {
  manager:             "/hrms",
  center_staff:        "/check-in",
  viewer:              "/pending-approvals",
  reporting_authority: "/pending-approvals",
  center_partner:      "/pending-approvals",
  center_manager:      "/",
};

export default function ProtectedRoute({ children, requireFinance = false, requireAdmin = false, requireSuper = false }) {
  const { user, loading, companies, isSuperCompanies, isSuperAdmin, isCompanyAdmin } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen text-sm overline" data-testid="loading-screen">
        Loading…
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  // Phase 72 — multi-company gate: non-super users pick a company after login.
  // A Company Admin belongs to exactly one company and cannot switch, so it
  // goes straight to the workspace.
  let chosen = false;
  try { chosen = sessionStorage.getItem("companyChosen") === "1"; } catch { chosen = false; }
  if (!isSuperCompanies && !isSuperAdmin && !isCompanyAdmin && !chosen && (companies?.length || 0) >= 1) {
    return <Navigate to="/select-company" replace />;
  }
  // Global administration (companies, company admins, platform settings).
  if (requireSuper && !isSuperAdmin) {
    return <Navigate to="/" replace />;
  }
  if (requireAdmin && !["admin", "super_admin"].includes(user.role)) {
    return <Navigate to="/" replace />;
  }
  if (requireFinance && !FINANCE_VISIBLE_ROLES.includes(user.role)) {
    // Operational roles (center_manager) get to stay ONLY on `/dashboard` — App.js will render the ops dashboard.
    // Any other requireFinance route (e.g. /payment-dashboard, /transactions, /reports) redirects to LANDING.
    if (OPS_DASHBOARD_ROLES.includes(user.role) && location.pathname === "/dashboard") return children;
    return <Navigate to={LANDING_FOR_ROLE[user.role] || "/hrms"} replace />;
  }
  return children;
}
