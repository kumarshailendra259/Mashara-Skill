import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  Activity, Award, BadgeCheck, Building2, CalendarCheck, CalendarDays, FileSignature, GraduationCap, IndianRupee, Inbox,
  Layers, MapPin, Package, Percent, RefreshCw, ShieldAlert, TrendingDown, TrendingUp, Users, Users2, Wallet, Briefcase, Box, Home,
} from "lucide-react";
import { api, formatError } from "@/lib/api";
import { useErpNav } from "@/erp/useErpNav";
import { useAuth } from "@/context/AuthContext";
import FYSwitcher from "@/components/FYSwitcher";
import { useFY } from "@/context/FYContext";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ActivityCard, ChartCard, KpiTile, PanelCard, QuickActions } from "@/pages/erp/widgets";

const KPI_ICON = {
  active_centers: Building2, active_batches: Layers, enrolled: GraduationCap, certified: Award, placed: BadgeCheck,
  income: TrendingUp, expense: TrendingDown, profit: IndianRupee, margin: Percent, awaiting: Inbox,
  my_requests: FileSignature, my_advances: Wallet, vendors: Users2, requests: FileSignature, requested: IndianRupee,
  paid: Wallet, assets: Box, employees: Users, active: BadgeCheck, on_leave: CalendarDays, attendance: CalendarCheck,
  company: Building2, partner: Users, center: MapPin, project: Briefcase, users: Users,
};
const FILTER_LABEL = { company: "Company", project: "Project", center: "Center", work_order: "Work Order" };
const ALL = "all";

function FilterSelect({ name, value, options, onChange }) {
  return (
    <div className="flex items-center gap-1.5 min-w-0" data-testid={`filter-${name}`}>
      <span className="text-[11px] uppercase tracking-wider font-semibold text-slate-500 shrink-0">{FILTER_LABEL[name]}</span>
      <Select value={value || ALL} onValueChange={(v) => onChange(v === ALL ? "" : v)}>
        <SelectTrigger className="h-9 w-[170px] rounded-lg bg-white" data-testid={`filter-${name}-select`}><SelectValue /></SelectTrigger>
        <SelectContent className="max-h-80">
          <SelectItem value={ALL}>All</SelectItem>
          {options.map((o) => <SelectItem key={o.id} value={o.id} data-testid={`filter-${name}-option-${o.id}`}>{o.label}</SelectItem>)}
        </SelectContent>
      </Select>
    </div>
  );
}

function DashboardBody({ module }) {
  const { user } = useAuth();
  const nav = useNavigate();
  const { fy } = useFY();
  const storeKey = `erp_filters_${module.key}`;
  const [filters, setFilters] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem(storeKey) || "{}"); } catch { return {}; }
  });
  const [options, setOptions] = useState({ company: [], project: [], center: [], work_order: [] });
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const want = module.filters;
    const named = (rows) => (rows || []).map((r) => ({ id: r.id, label: r.name || r.center_code || r.id }));
    const jobs = [];
    ["company", "project", "center"].filter((f) => want.includes(f)).forEach((f) => {
      jobs.push(api.get(`/entities/${f}`).then((r) => [f, named(r.data)]).catch(() => [f, []]));
    });
    if (want.includes("work_order")) {
      jobs.push(api.get("/work-orders", { params: { include_inactive: true } })
        .then((r) => ["work_order", (r.data || []).map((w) => ({ id: w.id, label: w.wo_number || w.id, center_id: w.center_id }))])
        .catch(() => ["work_order", []]));
    }
    Promise.all(jobs).then((res) => setOptions((cur) => ({ ...cur, ...Object.fromEntries(res) })));
  }, [module]);

  const load = useCallback(() => {
    setLoading(true);
    const params = Object.fromEntries(Object.entries({
      company_id: filters.company, project_id: filters.project, center_id: filters.center, work_order_id: filters.work_order,
    }).filter(([, v]) => v));
    api.get(`/erp/dashboard/${module.key}`, { params })
      .then((r) => { setData(r.data); setError(""); })
      .catch((e) => { setData(null); setError(formatError(e)); })
      .finally(() => setLoading(false));
  }, [module.key, filters, fy]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { load(); }, [load]);

  const setFilter = (name, value) => {
    setFilters((cur) => {
      const next = { ...cur, [name]: value };
      if (name === "center" && cur.work_order) next.work_order = "";
      try { sessionStorage.setItem(storeKey, JSON.stringify(next)); } catch { /* ignore */ }
      return next;
    });
  };

  const workOrders = useMemo(
    () => options.work_order.filter((w) => !filters.center || w.center_id === filters.center),
    [options.work_order, filters.center],
  );
  const quick = useMemo(() => module.quick
    .map((q) => ({ ...q, item: module.items.find((it) => it.id === q.item) }))
    .filter((q) => q.item), [module]);
  const colors = module.theme.chart;
  const MIcon = module.icon;

  return (
    <div className="space-y-5" data-testid={`module-dashboard-${module.key}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <span className="erp-accent-bg w-11 h-11 rounded-xl flex items-center justify-center shrink-0 shadow-sm"><MIcon size={21} /></span>
          <div className="min-w-0">
            <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-slate-900 truncate" data-testid="module-dashboard-title">{module.label} Dashboard</h1>
            <p className="text-xs text-slate-500 truncate" data-testid="module-dashboard-scope">
              {data ? (data.scope.org_wide ? "Organisation-wide view"
                : user?.actual_role === "company_admin" ? `Your company · ${data.scope.centers} centre${data.scope.centers === 1 ? "" : "s"}`
                : `Showing ${data.scope.centers} center${data.scope.centers === 1 ? "" : "s"} mapped to you`) : module.tagline}
            </p>
          </div>
        </div>
        <button type="button" onClick={load} data-testid="module-dashboard-refresh"
          className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors">
          <RefreshCw size={13} className={loading ? "animate-spin" : ""} /> Refresh
        </button>
      </div>

      <div className="erp-card px-4 py-3 flex flex-wrap items-center gap-x-5 gap-y-2.5" data-testid="module-filter-bar">
        <FYSwitcher variant="inline" />
        {module.filters.map((f) => (
          <FilterSelect key={f} name={f} value={filters[f]} options={f === "work_order" ? workOrders : options[f]} onChange={(v) => setFilter(f, v)} />
        ))}
        {Object.values(filters).some(Boolean) && (
          <button type="button" onClick={() => { setFilters({}); try { sessionStorage.removeItem(storeKey); } catch { /* ignore */ } }}
            className="text-xs font-semibold erp-accent hover:underline" data-testid="module-filter-clear">Clear filters</button>
        )}
      </div>

      {error && (
        <div className="erp-card p-4 flex items-center gap-3 border-red-200 bg-red-50 text-red-800 text-sm" data-testid="module-dashboard-error">
          <ShieldAlert size={18} /> {error}
        </div>
      )}

      {!data && loading && (
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-4" data-testid="module-dashboard-loading">
          {[0, 1, 2, 3, 4].map((i) => <div key={i} className="erp-card h-[84px] animate-pulse bg-slate-100" />)}
        </div>
      )}

      {data && (
        <>
          <div className={`grid grid-cols-1 sm:grid-cols-2 gap-4 ${data.kpis.length >= 5 ? "xl:grid-cols-5 lg:grid-cols-3" : "lg:grid-cols-4"}`} data-testid="module-kpis">
            {data.kpis.map((k, i) => <KpiTile key={k.key} kpi={k} icon={KPI_ICON[k.key] || Activity} delay={i * 60} />)}
          </div>

          {(data.charts.length > 0 || data.panels.length > 0) && (
            <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-4">
              {data.charts.map((c) => <ChartCard key={c.key} chart={c} colors={colors} />)}
              {data.panels.map((p) => <PanelCard key={p.key} panel={p} />)}
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
            <div className="lg:col-span-3"><ActivityCard items={data.activities} /></div>
            <div className="lg:col-span-2"><QuickActions actions={quick} onGo={(it) => nav(it.to)} /></div>
          </div>
        </>
      )}
    </div>
  );
}

export default function ModuleDashboard() {
  const { moduleKey } = useParams();
  const { modules, loading } = useErpNav();
  const module = modules.find((m) => m.key === moduleKey);
  if (!module) {
    if (loading) return <div className="py-20 text-center text-sm overline" data-testid="module-dashboard-resolving">Loading…</div>;
    return (
      <div className="max-w-xl mx-auto py-16" data-testid="module-not-authorised">
        <div className="erp-card p-8 text-center">
          <div className="w-14 h-14 rounded-full bg-amber-100 text-amber-600 flex items-center justify-center mx-auto"><ShieldAlert size={26} /></div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900 mt-4">This module is not available to you</h1>
          <p className="text-sm text-slate-600 mt-2">Your role does not have access to this workspace. Ask your administrator to enable it under Roles &amp; Permissions.</p>
          <Link to="/" className="inline-flex items-center gap-2 mt-5 px-4 py-2 rounded-lg bg-slate-900 text-white text-sm font-semibold hover:bg-slate-700 transition-colors" data-testid="module-not-authorised-home">
            <Home size={14} /> Back to Home
          </Link>
        </div>
      </div>
    );
  }
  return <DashboardBody key={module.key} module={module} />;
}
