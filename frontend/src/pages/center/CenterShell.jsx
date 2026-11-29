import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import {
  Activity, AlertTriangle, ArrowLeft, Award, BadgeCheck, CalendarCheck, CalendarClock, CheckCircle2, ChevronRight, Clock,
  Download, FileText, Gauge, Hourglass, IndianRupee, Layers, Lock, Percent, RefreshCw, Search, ShieldAlert, ShieldCheck,
  Upload, UserCheck, UserPlus, UserX, Users, XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { api, formatError } from "@/lib/api";
import { inr } from "@/lib/i18n";
import { useFY } from "@/context/FYContext";
import FYSwitcher from "@/components/FYSwitcher";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ChartCard, compactInr, fmtValue } from "@/pages/erp/widgets";
import { blobError, Btn, DataTable, download, fmtDate, num, StatusBadge, STEPS } from "@/pages/center/kit";

const CHART_COLORS = ["#2563EB", "#38BDF8", "#F59E0B", "#94A3B8", "#1D4ED8"];
const KPI_ICON = {
  total_target: Layers, allocated: CheckCircle2, remaining: Hourglass, utilization: Gauge, wo_value: IndianRupee, pbg: ShieldCheck,
  alloc_value: IndianRupee, avg_value: IndianRupee, total: Layers, active: Activity, upcoming: CalendarClock, completed: CheckCircle2,
  closed: Lock, pending_creation: Hourglass, capacity: Users, seat_util: Gauge, open: UserPlus, enrolled: Users, available: UserPlus,
  fill: Gauge, full: UserCheck, imports: Upload, rejected: XCircle, running: Activity, att_pct: Percent, today: CalendarCheck,
  pending: Hourglass, low: AlertTriangle, hours: Clock, eligible: UserCheck, appeared: Users, passed: Award, failed: XCircle,
  absent: UserX, pass_pct: Percent, reassess: RefreshCw, generated: Award, files: FileText, progress: Gauge, batches_pending: Layers,
  placed: BadgeCheck, unplaced: UserX, pct: Percent, verified: ShieldCheck, docs: FileText, ctc: IndianRupee, retention: UserCheck,
  ready: CheckCircle2, extensions: CalendarClock,
};
const PEND_TONE = { amber: "bg-amber-100 text-amber-800", red: "bg-red-100 text-red-700", blue: "bg-blue-100 text-blue-700" };
const ALL = "all";

// URL-driven state + data of one Center Management page.
export function useCenterPage(page) {
  const [params] = useSearchParams();
  const { hash, pathname } = useLocation();
  const navigate = useNavigate();
  const { fy } = useFY();
  const filters = useMemo(() => ({ project: params.get("project") || "", center: params.get("center") || "", wo: params.get("wo") || "" }), [params]);
  const tab = params.get("tab") || ALL;
  const batchId = params.get("batch") || "";
  const day = params.get("date") || "";
  const view = hash ? hash.slice(1) : "register";
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [version, setVersion] = useState(0);

  const query = useMemo(() => Object.fromEntries(Object.entries({
    project_id: filters.project, center_id: filters.center, work_order_id: filters.wo, date: day,
  }).filter(([, v]) => v)), [filters, day]);

  const load = useCallback(() => {
    setLoading(true);
    return api.get(`/center-ops/page/${page}`, { params: query })
      .then((r) => { setData(r.data); setError(null); })
      .catch((e) => { setData(null); setError({ status: e?.response?.status, text: formatError(e) }); })
      .finally(() => setLoading(false));
  }, [page, query, fy]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [load]);

  const go = useCallback((patch = {}, nextHash) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    const h = nextHash === undefined ? hash : nextHash && nextHash !== "register" ? `#${nextHash}` : "";
    navigate({ pathname, search: next.toString() ? `?${next}` : "", hash: h }, { replace: true });
  }, [params, hash, pathname, navigate]);

  const ctxQs = useMemo(() => {
    const q = new URLSearchParams();
    Object.entries(filters).forEach(([k, v]) => v && q.set(k, v));
    return q;
  }, [filters]);
  const linkTo = useCallback((path, extra = {}) => {
    const q = new URLSearchParams(ctxQs);
    Object.entries(extra).forEach(([k, v]) => v && q.set(k, v));
    return `${path}${q.toString() ? `?${q}` : ""}`;
  }, [ctxQs]);

  const exportCsv = useCallback(async (table, tabKey, q) => {
    try {
      await download(`/center-ops/page/${page}/export.csv`, { ...query, table, tab: tabKey || ALL, q: q || "" }, `${page}.csv`);
      toast.success("Export downloaded");
    } catch (e) { toast.error(await blobError(e)); }
  }, [page, query]);

  const reload = useCallback(() => { setVersion((v) => v + 1); return load(); }, [load]);

  return {
    page, data, loading, error, load, reload, version, filters, tab, view, batchId, day, go, linkTo, exportCsv, navigate,
    setFilter: (k, v) => go({ [k]: v, ...(k === "center" ? { wo: "" } : {}) }),
    setTab: (t) => go({ tab: t === ALL ? "" : t }, "register"),
    setView: (v) => go({}, v),
    openBatch: (id) => go({ batch: id }, "register"),
    closeBatch: () => go({ batch: "" }),
  };
}

function WorkflowNav({ current, ctl, pages }) {
  return (
    <nav className="erp-card px-2 py-2 overflow-x-auto" data-testid="workflow-nav" aria-label="Center Management workflow">
      <ol className="flex items-center gap-1 min-w-max">
        {STEPS.map((s, i) => {
          const Icon = s.icon;
          const active = s.key === current;
          const allowed = !pages || pages.includes(s.key);
          const cls = `flex items-center gap-2 px-3 h-9 rounded-lg text-xs font-semibold whitespace-nowrap transition-colors ${
            active ? "erp-accent-bg shadow-sm" : allowed ? "text-slate-600 hover:bg-[var(--mod-soft)] hover:text-[var(--mod)]" : "text-slate-300 cursor-not-allowed"}`;
          const body = <><span className={`num w-5 h-5 rounded-full text-[10px] flex items-center justify-center ${active ? "bg-white/25" : "bg-slate-100 text-slate-500"}`}>{i + 1}</span><Icon size={14} />{s.label}</>;
          return (
            <li key={s.key} className="flex items-center gap-1">
              {allowed && !active
                ? <Link to={ctl.linkTo(s.path, s.key === "work-orders" ? {} : { batch: ctl.batchId })} className={cls} data-testid={`workflow-step-${s.key}`}>{body}</Link>
                : <span className={cls} aria-current={active ? "step" : undefined} data-testid={`workflow-step-${s.key}`}>{body}</span>}
              {i < STEPS.length - 1 && <ChevronRight size={13} className="text-slate-300 shrink-0" />}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function FilterBar({ ctl }) {
  const [options, setOptions] = useState({ project: [], center: [], wo: [] });
  useEffect(() => {
    const named = (rows) => (rows || []).filter((r) => r.name).map((r) => ({ id: r.id, label: r.name }));
    Promise.all([
      api.get("/entities/project").then((r) => named(r.data)).catch(() => []),
      api.get("/entities/center").then((r) => named(r.data)).catch(() => []),
      api.get("/work-orders", { params: { include_inactive: true } })
        .then((r) => (r.data || []).map((w) => ({ id: w.id, label: w.wo_number || w.id, center_id: w.center_id, project_id: w.project_id }))).catch(() => []),
    ]).then(([project, center, wo]) => setOptions({ project, center, wo }));
  }, []);
  const f = ctl.filters;
  const wos = options.wo.filter((w) => (!f.center || w.center_id === f.center) && (!f.project || w.project_id === f.project));
  const select = (name, label, list) => (
    <div className="flex items-center gap-1.5 min-w-0" data-testid={`filter-${name}`}>
      <span className="text-[11px] uppercase tracking-wider font-semibold text-slate-500 shrink-0">{label}</span>
      <Select value={f[name] || ALL} onValueChange={(v) => ctl.setFilter(name, v === ALL ? "" : v)}>
        <SelectTrigger className="h-9 w-[180px] rounded-lg bg-white" data-testid={`filter-${name}-select`}><SelectValue /></SelectTrigger>
        <SelectContent className="max-h-80">
          <SelectItem value={ALL}>All</SelectItem>
          {list.map((o) => <SelectItem key={o.id} value={o.id} data-testid={`filter-${name}-option-${o.id}`}>{o.label}</SelectItem>)}
        </SelectContent>
      </Select>
    </div>
  );
  return (
    <div className="erp-card px-4 py-3 flex flex-wrap items-center gap-x-5 gap-y-2.5" data-testid="page-filter-bar">
      <FYSwitcher variant="inline" />
      {select("project", "Project", options.project)}
      {select("center", "Center", options.center)}
      {select("wo", "Work Order", wos)}
      {(f.project || f.center || f.wo) && (
        <button type="button" onClick={() => ctl.go({ project: "", center: "", wo: "" })} className="text-xs font-semibold erp-accent hover:underline" data-testid="page-filter-clear">Clear filters</button>
      )}
    </div>
  );
}

function Kpi({ kpi, onOpen, delay }) {
  const Icon = KPI_ICON[kpi.key] || Activity;
  const clickable = Boolean(kpi.tab || kpi.link);
  const Tag = clickable ? "button" : "div";
  return (
    <Tag {...(clickable ? { type: "button", onClick: () => onOpen(kpi) } : {})} data-testid={`kpi-${kpi.key}`} style={{ animationDelay: `${delay}ms` }}
      className={`erp-card erp-rise p-4 flex items-center gap-3.5 text-left w-full ${clickable ? "erp-card-hover" : ""}`}>
      <span className="erp-icon-tile w-11 h-11 rounded-xl flex items-center justify-center shrink-0"><Icon size={20} strokeWidth={1.9} /></span>
      <span className="min-w-0">
        <span className="block num font-black text-2xl tracking-tight text-slate-900 leading-tight truncate" title={kpi.format === "inr" ? inr(kpi.value) : undefined}
          data-testid={`kpi-value-${kpi.key}`}>{fmtValue(kpi.value, kpi.format)}</span>
        <span className="block text-[11px] font-semibold uppercase tracking-wider text-slate-500 mt-0.5 truncate">{kpi.label}</span>
        {kpi.sub && <span className="block text-[11px] text-slate-500 mt-0.5 truncate">{kpi.sub}</span>}
      </span>
    </Tag>
  );
}

function Ranked({ chart }) {
  const show = (v) => (chart.format === "inr" ? compactInr(v) : chart.format === "pct" ? `${v}%` : num(v));
  return (
    <section className="erp-card p-5" data-testid={`chart-${chart.key}`}>
      <h2 className="text-[15px] font-bold tracking-tight text-slate-900 mb-4">{chart.title}</h2>
      {chart.data.length === 0 ? <div className="py-8 text-center text-xs text-slate-400">No data for the selected filters</div> : (
        <ul className="space-y-2.5">
          {chart.data.map((d) => (
            <li key={d.label} className="flex items-center gap-3">
              <span className="w-28 shrink-0 text-xs font-semibold text-slate-600 truncate" title={d.label}>{d.label}</span>
              <span className="flex-1 h-2.5 bg-slate-100 rounded-full overflow-hidden"><span className="erp-funnel-bar block h-full rounded-full bg-[var(--mod)]" style={{ width: `${Math.max(d.pct, 2)}%` }} /></span>
              <span className="num w-20 shrink-0 text-right text-xs font-bold text-slate-900">{show(d.value)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function PendingCard({ items, alerts, onOpen }) {
  const open = items.filter((p) => p.count > 0);
  return (
    <section className="erp-card p-5" data-testid="pending-actions">
      <h2 className="text-[15px] font-bold tracking-tight text-slate-900 mb-3">Pending Actions</h2>
      {open.length === 0 && <div className="flex items-center gap-2 py-4 text-xs text-emerald-700"><CheckCircle2 size={16} /> Nothing is pending for the selected filters.</div>}
      <ul className="space-y-1">
        {open.map((p) => (
          <li key={p.key}>
            <button type="button" onClick={() => onOpen(p)} data-testid={`pending-${p.key}`}
              className="w-full flex items-center gap-3 py-2 px-2 -mx-2 rounded-lg text-left hover:bg-slate-50 transition-colors">
              <span className={`num min-w-[2.25rem] h-7 px-2 rounded-md text-xs font-black flex items-center justify-center ${PEND_TONE[p.tone] || PEND_TONE.amber}`}>{num(p.count)}</span>
              <span className="flex-1 text-[13px] text-slate-700">{p.label}</span>
              <ChevronRight size={14} className="text-slate-300" />
            </button>
          </li>
        ))}
      </ul>
      {alerts?.length > 0 && (
        <ul className="mt-3 pt-3 border-t border-slate-100 space-y-1.5" data-testid="page-alerts">
          {alerts.map((a, i) => (
            <li key={i} className={`flex items-start gap-2 text-xs ${a.tone === "red" ? "text-red-700" : "text-amber-800"}`}>
              <AlertTriangle size={13} className="mt-0.5 shrink-0" /><span>{a.text}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

// Batch chosen from the register: context header shown above the page's own tool.
function BatchHeader({ batch, onBack }) {
  const facts = [
    ["Project", batch.project], ["Center", batch.center], ["Work Order", batch.wo_no || "Not linked"],
    ["Training", `${fmtDate(batch.start_date)} → ${fmtDate(batch.end_date)}`], ["Capacity", `${num(batch.enrolled)} / ${num(batch.capacity)} enrolled`],
  ];
  return (
    <div className="erp-card p-4 sm:p-5" data-testid="batch-context">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <button type="button" onClick={onBack} className="inline-flex items-center gap-1 text-xs font-semibold erp-accent hover:underline" data-testid="batch-context-back">
            <ArrowLeft size={13} /> Back to register
          </button>
          <div className="flex flex-wrap items-center gap-2 mt-1.5">
            <h2 className="text-xl font-black tracking-tight text-slate-900 truncate" data-testid="batch-context-name">{batch.name}</h2>
            <StatusBadge value={batch.status} testid="batch-context-status" />
          </div>
        </div>
      </div>
      <dl className="mt-3 grid grid-cols-2 md:grid-cols-5 gap-x-5 gap-y-2">
        {facts.map(([k, v]) => (
          <div key={k} className="min-w-0">
            <dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">{k}</dt>
            <dd className="text-[13px] font-medium text-slate-800 truncate" title={v}>{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export function BatchPicker({ open, onClose, rows, onPick, title = "Choose a batch", hint }) {
  const [q, setQ] = useState("");
  const list = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (rows || []).filter((r) => !s || [r.name, r.center, r.project].some((v) => (v || "").toLowerCase().includes(s))).slice(0, 60);
  }, [rows, q]);
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="batch-picker">
        <DialogHeader><DialogTitle>{title}</DialogTitle><DialogDescription>{hint || "Only batches at your mapped centers are listed."}</DialogDescription></DialogHeader>
        <Input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search batch, center or project" data-testid="batch-picker-search" />
        <ul className="max-h-80 overflow-y-auto divide-y divide-slate-100 -mx-1">
          {list.length === 0 && <li className="py-8 text-center text-xs text-slate-400">No batch matches</li>}
          {list.map((r) => (
            <li key={r.id}>
              <button type="button" onClick={() => { onPick(r.id); onClose(); }} data-testid={`batch-picker-option-${r.id}`}
                className="w-full text-left px-2 py-2 rounded-md hover:bg-[var(--mod-soft)] transition-colors">
                <span className="block text-sm font-semibold text-slate-900">{r.name}</span>
                <span className="block text-[11px] text-slate-500">{r.center} · {r.project}</span>
              </button>
            </li>
          ))}
        </ul>
      </DialogContent>
    </Dialog>
  );
}

function useBatchDetail(page, batchId, version) {
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    if (!batchId) { setDetail(null); return Promise.resolve(); }
    return api.get(`/center-ops/batches/${batchId}`, { params: { page } })
      .then((r) => { setDetail(r.data); setError(""); })
      .catch((e) => { setDetail(null); setError(formatError(e)); });
  }, [page, batchId]);
  useEffect(() => { setDetail(null); load(); }, [load]);
  useEffect(() => { if (version) load(); }, [version]); // eslint-disable-line react-hooks/exhaustive-deps
  return { detail, error, load };
}

/**
 * One Center Management page. It shows only its own KPIs, charts, pending actions and registers.
 * views: [{ key, label, table }] — `table` is "main" or a key of data.extra; `render` replaces the table.
 * workspace({ batch, raw, detail, can, refresh }) — the page's own tool for one batch (opened with ?batch=).
 */
export default function CenterShell({ ctl, title, subtitle, icon: Icon, views, headerActions, rowActions, onRowClick, workspace,
  extraHead, extraCells, viewToolbar, children }) {
  const { data, loading, error } = ctl;
  const [q, setQ] = useState("");
  const tableRef = useRef(null);
  const { detail, error: detailError, load: loadDetail } = useBatchDetail(ctl.page, workspace ? ctl.batchId : "", ctl.version);
  const list = views || [{ key: "register", label: "Register", table: "main" }];
  const view = list.find((v) => v.key === ctl.view) || list[0];
  const inWorkspace = Boolean(workspace && ctl.batchId);

  const focusTable = () => setTimeout(() => tableRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
  const open = (item) => {
    if (item.tab) { setQ(""); ctl.setTab(item.tab); focusTable(); return; }
    if (!item.link) return;
    if (item.link.startsWith("#")) { setQ(""); ctl.setView(item.link.slice(1)); focusTable(); return; }
    if (item.link.startsWith("?")) { ctl.navigate(`${window.location.pathname}${item.link}`); return; }
    ctl.navigate(item.link);
  };

  const source = view.table === "main" ? data : data?.extra?.[view.table];
  const rows = useMemo(() => {
    let out = source?.rows || [];
    if (view.table === "main" && ctl.tab !== ALL) out = out.filter((r) => (r._tags || []).includes(ctl.tab));
    const s = q.trim().toLowerCase();
    if (s && source?.columns) out = out.filter((r) => source.columns.some((c) => String(r[c.key] ?? "").toLowerCase().includes(s)));
    return out;
  }, [source, view.table, ctl.tab, q]);

  const refresh = () => { ctl.load(); loadDetail(); };

  if (error && !data) {
    return (
      <div className="max-w-xl mx-auto py-16" data-testid="center-page-error">
        <div className="erp-card p-8 text-center">
          <div className="w-14 h-14 rounded-full bg-amber-100 text-amber-600 flex items-center justify-center mx-auto"><ShieldAlert size={26} /></div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900 mt-4">{error.status === 403 ? "This page is not available to you" : "This page could not be loaded"}</h1>
          <p className="text-sm text-slate-600 mt-2">{error.text}</p>
          {error.status !== 403 && <Btn tone="primary" icon={RefreshCw} onClick={ctl.load} className="mt-5" data-testid="center-page-retry">Try again</Btn>}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4" data-testid={`center-page-${ctl.page}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <span className="erp-accent-bg w-11 h-11 rounded-xl flex items-center justify-center shrink-0 shadow-sm"><Icon size={21} /></span>
          <div className="min-w-0">
            <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-slate-900 truncate" data-testid="center-page-title">{title}</h1>
            <p className="text-xs text-slate-500 truncate" data-testid="center-page-scope">
              {data ? (data.scope.org_wide ? `${subtitle} · organisation-wide` : `${subtitle} · ${data.scope.centers} center${data.scope.centers === 1 ? "" : "s"} mapped to you`) : subtitle}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {!inWorkspace && headerActions}
          <Btn icon={RefreshCw} onClick={refresh} data-testid="center-page-refresh" className={loading ? "[&>svg]:animate-spin" : ""}>Refresh</Btn>
        </div>
      </div>

      <WorkflowNav current={ctl.page} ctl={ctl} pages={data?.pages} />

      {data && !data.scope.org_wide && data.scope.centers === 0 && (
        <div className="erp-card p-4 flex items-start gap-3 border-amber-200 bg-amber-50 text-amber-900 text-sm" data-testid="no-center-mapped">
          <ShieldAlert size={18} className="mt-0.5 shrink-0" />
          <span>No center is mapped to your account, so no records are shown here. Ask an administrator to map your centers under User Management.</span>
        </div>
      )}

      {inWorkspace ? (
        <>
          {detailError && <div className="erp-card p-4 text-sm text-red-700 bg-red-50 border-red-200" data-testid="batch-context-error">{detailError}</div>}
          {!detail && !detailError && <div className="erp-card h-28 animate-pulse bg-slate-100" />}
          {detail && <BatchHeader batch={detail.batch} onBack={ctl.closeBatch} />}
          {detail && workspace({ batch: detail.batch, raw: detail.raw, detail, can: detail.can, refresh })}
        </>
      ) : (
        <>
          <FilterBar ctl={ctl} />

          {!data && loading && (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4" data-testid="center-page-loading">
              {[0, 1, 2, 3].map((i) => <div key={i} className="erp-card h-[84px] animate-pulse bg-slate-100" />)}
            </div>
          )}

          {data && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4" data-testid="page-kpis">
                {data.kpis.map((k, i) => <Kpi key={k.key} kpi={k} onOpen={open} delay={i * 45} />)}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4" data-testid="page-insights">
                {data.charts.map((c) => (c.type === "ranked" ? <Ranked key={c.key} chart={c} /> : <ChartCard key={c.key} chart={c} colors={CHART_COLORS} />))}
                <PendingCard items={data.pending} alerts={data.alerts} onOpen={open} />
              </div>

              {children}

              <div ref={tableRef} className="space-y-3 scroll-mt-4" data-testid="page-register">
                {list.length > 1 && (
                  <div className="flex flex-wrap gap-1.5" role="tablist" data-testid="page-views">
                    {list.map((v) => (
                      <button key={v.key} type="button" role="tab" aria-selected={v.key === view.key} onClick={() => { setQ(""); ctl.setView(v.key); }} data-testid={`view-${v.key}`}
                        className={`h-9 px-3.5 rounded-lg text-xs font-bold transition-colors ${v.key === view.key ? "bg-slate-900 text-white" : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"}`}>
                        {v.label}
                      </button>
                    ))}
                  </div>
                )}

                {view.render ? view.render({ data, ctl, refresh }) : (
                  <>
                    <div className="flex flex-wrap items-center gap-2">
                      {view.table === "main" && data.tabs.map((t) => (
                        <button key={t.key} type="button" onClick={() => ctl.setTab(t.key)} data-testid={`tab-${t.key}`}
                          className={`h-8 px-3 rounded-full text-xs font-semibold border transition-colors ${ctl.tab === t.key
                            ? "bg-[var(--mod)] border-[var(--mod)] text-white" : "bg-white border-slate-200 text-slate-600 hover:border-[var(--mod-border)] hover:text-[var(--mod)]"}`}>
                          {t.label} <span className="num opacity-80">{num(t.count)}</span>
                        </button>
                      ))}
                      {viewToolbar?.({ view, data, ctl })}
                      <div className="ml-auto flex items-center gap-2">
                        <div className="relative">
                          <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
                          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search this list" className="h-8 w-52 pl-8 rounded-lg text-xs" data-testid="register-search" />
                        </div>
                        {data.can.export && source?.columns && (
                          <Btn icon={Download} onClick={() => ctl.exportCsv(view.table, view.table === "main" ? ctl.tab : ALL, q)} data-testid="register-export">Export</Btn>
                        )}
                      </div>
                    </div>
                    <DataTable columns={source?.columns || []} rows={rows} loading={loading && !data} testid={`register-${view.key}`}
                      onRowClick={view.onRowClick || (view.table === "main" ? onRowClick : undefined)}
                      rowActions={view.rowActions || (view.table === "main" ? rowActions : undefined)}
                      extraHead={view.table === "main" ? extraHead : undefined} extraCells={view.table === "main" ? extraCells : undefined} />
                  </>
                )}
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
