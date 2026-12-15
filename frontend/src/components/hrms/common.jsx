import React, { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Building2 } from "lucide-react";
import { toast } from "sonner";

// Companies the signed-in user may work in. A Super Admin picks one, everybody
// else is locked to their own company.
export const useHrmsCompanies = () => {
  const { user } = useAuth();
  const isSuper = ["admin", "super_admin"].includes(user?.role);
  const [companies, setCompanies] = useState([]);
  const [companyId, setCompanyId] = useState("");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const r = await api.get("/entities/company");
        if (!alive) return;
        const rows = (r.data || []).filter((c) => c.active !== false);
        setCompanies(rows);
        setCompanyId((prev) => prev || (rows.length ? rows[0].id : ""));
      } catch { /* dropdown stays empty — the page still loads the user's own scope */ }
      finally { if (alive) setReady(true); }
    })();
    return () => { alive = false; };
  }, []);

  // `ready` lets a page load even when the dropdown is empty: the backend then
  // scopes the data to the signed-in user's own company.
  return { companies, companyId, setCompanyId, isSuper, ready };
};

export const CompanyFilter = ({ companies, companyId, setCompanyId, testId = "hrms-company-filter" }) => (
  <div className="flex items-center gap-2">
    <span className="text-[11px] uppercase tracking-wide text-[var(--muted)]">Company</span>
    <Select value={companyId} onValueChange={setCompanyId}>
      <SelectTrigger className="w-[230px] h-9" data-testid={testId}>
        <SelectValue placeholder="Select company" />
      </SelectTrigger>
      <SelectContent>
        {companies.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
      </SelectContent>
    </Select>
  </div>
);

export const PageHead = ({ icon: Icon = Building2, title, subtitle, children, testId }) => (
  <div className="flex items-start justify-between flex-wrap gap-3" data-testid={testId}>
    <div className="flex items-center gap-2">
      <div className="h-9 w-9 rounded-md flex items-center justify-center"
        style={{ background: "var(--mod-soft)", color: "var(--mod)" }}>
        <Icon size={18} />
      </div>
      <div>
        <h1 className="text-xl font-heading font-bold">{title}</h1>
        {subtitle && <p className="text-xs text-[var(--muted)]">{subtitle}</p>}
      </div>
    </div>
    <div className="flex items-center gap-2 flex-wrap">{children}</div>
  </div>
);

export const StatCard = ({ label, value, hint, onClick, testId }) => (
  <button type="button" onClick={onClick} disabled={!onClick}
    className={`swiss-card p-3 text-left w-full transition-transform ${onClick ? "hover:-translate-y-0.5 hover:shadow-md cursor-pointer" : "cursor-default"}`}
    data-testid={testId}>
    <div className="text-[11px] uppercase tracking-wide text-[var(--muted)]">{label}</div>
    <div className="text-2xl font-heading font-bold mt-1" style={{ color: "var(--mod)" }}>{value ?? "—"}</div>
    {hint && <div className="text-[11px] text-[var(--muted)] mt-0.5">{hint}</div>}
  </button>
);

// Streams a backend export straight to the browser.
export const useDownload = () => useCallback(async (url, filename, params) => {
  try {
    const r = await api.get(url, { params, responseType: "blob" });
    const href = URL.createObjectURL(new Blob([r.data]));
    const a = document.createElement("a");
    a.href = href; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    URL.revokeObjectURL(href);
  } catch { toast.error("Download failed"); }
}, []);

export const StatusBadge = ({ active }) => (
  <span className={`text-[11px] px-2 py-0.5 rounded-full border ${active
    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
    : "bg-slate-100 text-slate-600 border-slate-200"}`}>
    {active ? "Active" : "Inactive"}
  </span>
);
