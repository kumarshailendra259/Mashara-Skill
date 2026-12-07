import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  CheckCircle2, Download, Eye, FileSpreadsheet, History, Pencil, Play, Printer, RotateCcw, Save,
} from "lucide-react";
import { ConfigForm } from "./inout/ConfigForm";
import { CandidateGrid } from "./inout/CandidateGrid";
import { HistoryTab } from "./inout/HistoryTab";
import { IO, MONTHS, ioDownload, ioUrl, pill } from "./inout/shared";

const ALLOWED = ["admin", "super_admin", "company_admin", "manager", "center_manager", "hr"];

export default function InOutReport() {
  const { user } = useAuth();
  if (!ALLOWED.includes(user?.role)) {
    return (
      <div className="swiss-card p-8 text-sm" data-testid="ior-no-access">
        The Monthly IN-OUT Report Generator is open to administrators, managers and centre staff only.
      </div>
    );
  }
  return <Generator user={user} />;
}

const blankCfg = (meta) => ({
  company_id: meta?.company_id || "",
  center_id: "", batch_id: "", batch_label: "", department: "", course_name: "", qp_code: "",
  center_name: "", center_address: "", district: "", state: "",
  month: new Date().getMonth() + 1, year: new Date().getFullYear(),
  start_date: "", end_date: "",
  batch_start: meta?.defaults?.batch_start || "09:00",
  batch_end: meta?.defaults?.batch_end || "13:00",
  min_hours: meta?.defaults?.min_hours ?? 4, max_hours: meta?.defaults?.max_hours ?? 5,
  in_window_minutes: meta?.defaults?.in_window_minutes ?? 60,
  weekly_offs: meta?.defaults?.weekly_offs || ["0"], holidays: [],
  absent_days: meta?.defaults?.absent_days ?? 2,
  max_duplicate_pct: meta?.defaults?.max_duplicate_pct ?? 25,
  paper: "A4", orientation: "landscape", demo: false,
});

function Generator({ user }) {
  const [meta, setMeta] = useState(null);
  const [cfg, setCfg] = useState({});
  const [rows, setRows] = useState([]);
  const [report, setReport] = useState(null);
  const [tab, setTab] = useState("build");
  const [busy, setBusy] = useState("");
  const [batchId, setBatchId] = useState("");
  const frame = useRef(null);

  useEffect(() => {
    api.get(`${IO}/meta`).then((r) => {
      setMeta(r.data);
      setCfg(blankCfg(r.data));
    }).catch((e) => toast.error(formatError(e)));
  }, []);

  const generated = report?.status === "generated";
  const ready = rows.length > 0 && rows.every((r) => r.code?.trim() && r.name?.trim())
    && !!cfg.company_id;

  const payload = useMemo(() => ({
    config: cfg,
    rows: rows.map((r) => ({ code: r.code || "", name: r.name || "",
                             absent_days: r.absent_days ?? null })),
    source: "Manual entry",
  }), [cfg, rows]);

  const saveDraft = useCallback(async (quiet) => {
    setBusy("save");
    try {
      const r = report && !generated
        ? await api.put(`${IO}/reports/${report.id}`, payload)
        : await api.post(`${IO}/reports`, payload);
      setReport(r.data);
      if (!quiet) toast.success("Draft saved.");
      return r.data;
    } catch (e) { toast.error(formatError(e)); return null; }
    finally { setBusy(""); }
  }, [payload, report, generated]);

  const generate = async () => {
    if (!ready) return toast.error("Every trainee needs a beneficiary code and a name.");
    setBusy("generate");
    try {
      const draft = generated ? await (async () => {
        const r = await api.post(`${IO}/reports`, payload);
        setReport(r.data);
        return r.data;
      })() : (report ? await saveDraft(true) : await saveDraft(true));
      if (!draft) return;
      const r = await api.post(`${IO}/reports/${draft.id}/generate`);
      setReport(r.data);
      toast.success(`Report ready — ${r.data.counters.candidates} trainee(s), `
        + `${r.data.counters.working_days} working day(s).`);
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(""); }
  };

  const reset = () => {
    if (!window.confirm("Clear the form and the trainee list?")) return;
    setCfg(blankCfg(meta));
    setRows([]);
    setReport(null);
    setBatchId("");
  };

  const openReport = async (id) => {
    try {
      const r = await api.get(`${IO}/reports/${id}`);
      setReport(r.data);
      setCfg(r.data.config);
      setRows((r.data.rows || []).map((x) => ({ code: x.code, name: x.name,
                                                absent_days: x.absent_days })));
      setTab("build");
    } catch (e) { toast.error(formatError(e)); }
  };

  if (!meta) return <div className="swiss-card p-6 text-sm" data-testid="ior-loading">Loading…</div>;

  return (
    <div className="space-y-4" data-testid="inout-report">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-3xl sm:text-4xl font-black tracking-tight">
            Monthly IN-OUT Report
          </h1>
          <p className="text-sm text-[var(--muted)] max-w-3xl mt-1">
            Build the month's IN-OUT sheet for a batch: paste the trainee list, set the batch timing,
            and download a print-ready PDF with every date column.
          </p>
        </div>
        <span className={`${pill} bg-blue-50 text-blue-800 border-blue-300`} data-testid="ior-role-badge">
          {["admin", "super_admin"].includes(user?.role) ? "All companies"
            : user?.role === "center_manager" ? "Your centres only" : "Your company only"}
        </span>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="rounded-none" data-testid="ior-tabs">
          <TabsTrigger value="build" className="rounded-none gap-1.5 text-xs" data-testid="ior-tab-build">
            <Play size={13} /> Generator
          </TabsTrigger>
          <TabsTrigger value="history" className="rounded-none gap-1.5 text-xs" data-testid="ior-tab-history">
            <History size={13} /> Report history
          </TabsTrigger>
        </TabsList>

        <TabsContent value="build" className="mt-4 space-y-4">
          <ConfigForm meta={meta} cfg={cfg} setCfg={setCfg} disabled={generated}
            onBatchPicked={(id) => setBatchId(id)} />
          <CandidateGrid rows={rows} setRows={setRows} batchId={batchId || cfg.batch_id}
            disabled={generated} />

          <div className="swiss-card p-3 flex flex-wrap items-center gap-2" data-testid="ior-actions">
            <Button className="brand-btn rounded-none gap-1" disabled={!!busy || !ready}
              onClick={generate} data-testid="ior-generate">
              <Play size={14} /> {busy === "generate" ? "Generating…" : "Generate report"}
            </Button>
            <Button variant="outline" className="rounded-none gap-1" disabled={!!busy || generated}
              onClick={() => saveDraft(false)} data-testid="ior-save-draft">
              <Save size={14} /> Save draft
            </Button>
            {generated && (
              <Button variant="outline" className="rounded-none gap-1"
                onClick={() => setReport({ ...report, status: "draft" })} data-testid="ior-edit-config">
                <Pencil size={14} /> Edit configuration
              </Button>
            )}
            <Button variant="outline" className="rounded-none gap-1" onClick={reset} data-testid="ior-reset">
              <RotateCcw size={14} /> Reset form
            </Button>
            {!cfg.company_id && (
              <span className="text-[11px] text-amber-800" data-testid="ior-need-company">
                Choose the company this report belongs to.
              </span>
            )}
            <span className="text-[11px] text-[var(--muted)] ml-auto">
              {MONTHS[(cfg.month || 1) - 1]} {cfg.year} · {rows.length} trainee(s)
              {cfg.demo ? " · DEMO" : ""}
            </span>
          </div>

          {generated && <Preview report={report} setReport={setReport} frame={frame} />}
        </TabsContent>

        <TabsContent value="history" className="mt-4">
          <HistoryTab onOpen={openReport} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function Preview({ report, setReport, frame }) {
  const [fix, setFix] = useState({ row_id: "", date: report.days?.[0] || "", status: "A",
                                   in_time: "", out_time: "", remark: "" });
  const [rows, setRows] = useState([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get(`${IO}/reports/${report.id}`).then((r) => setRows(r.data.rows || [])).catch(() => {});
  }, [report.id, report.version]);

  const correct = async () => {
    if (!fix.row_id || !fix.remark.trim()) return toast.error("Choose the trainee and write a remark.");
    setBusy(true);
    try {
      await api.post(`${IO}/reports/${report.id}/corrections`, fix);
      const r = await api.post(`${IO}/reports/${report.id}/rebuild`);
      setReport(r.data);
      setFix({ ...fix, remark: "" });
      toast.success("Correction saved and the PDF rebuilt.");
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const verify = async () => {
    try {
      setReport((await api.post(`${IO}/reports/${report.id}/verify`)).data);
      toast.success("Marked as verified.");
    } catch (e) { toast.error(formatError(e)); }
  };

  const c = report.counters || {};
  return (
    <div className="swiss-card p-3 space-y-3" data-testid="ior-preview">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="font-heading text-sm font-bold flex items-center gap-1.5">
          <Eye size={14} /> 3 · {report.report_no} · version {report.version}
        </div>
        <div className="flex flex-wrap gap-1.5">
          <span className={`${pill} bg-slate-100 text-slate-700 border-slate-300`}>{c.candidates} trainees</span>
          <span className={`${pill} bg-emerald-50 text-emerald-800 border-emerald-300`}>{c.working_days} working days</span>
          <span className={`${pill} ${c.exceptions ? "bg-amber-50 text-amber-900 border-amber-300" : "bg-slate-100 text-slate-600 border-slate-300"}`}
            data-testid="ior-exception-count">{c.exceptions || 0} to review</span>
          <span className={`${pill} bg-blue-50 text-blue-800 border-blue-300`} data-testid="ior-repeat-pct">
            busiest repeat {c.max_repeat_pct}%
          </span>
          {report.verification_status === "verified" && (
            <span className={`${pill} bg-emerald-50 text-emerald-800 border-emerald-300`}>Verified</span>
          )}
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        <Button size="sm" className="brand-btn rounded-none gap-1"
          onClick={() => ioDownload(`/reports/${report.id}/pdf?download=true`, report.pdf?.filename)}
          data-testid="ior-download-pdf"><Download size={13} /> Download PDF</Button>
        <Button size="sm" variant="outline" className="rounded-none gap-1"
          onClick={() => ioDownload(`/reports/${report.id}/excel`, report.xlsx?.filename)}
          data-testid="ior-download-excel"><FileSpreadsheet size={13} /> Download Excel</Button>
        <Button size="sm" variant="outline" className="rounded-none gap-1"
          onClick={() => { try { frame.current?.contentWindow?.focus(); frame.current?.contentWindow?.print(); } catch { window.open(ioUrl(`/reports/${report.id}/pdf`), "_blank", "noopener"); } }}
          data-testid="ior-print"><Printer size={13} /> Print report</Button>
        <Button size="sm" variant="outline" className="rounded-none gap-1"
          onClick={() => window.open(ioUrl(`/reports/${report.id}/pdf`), "_blank", "noopener")}
          data-testid="ior-open-tab"><Eye size={13} /> Open in a new tab</Button>
        {report.verification_status !== "verified" && (
          <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={verify}
            data-testid="ior-verify"><CheckCircle2 size={13} /> Mark verified</Button>
        )}
      </div>

      <iframe ref={frame} title="IN-OUT report preview" data-testid="ior-pdf-frame"
        src={`${ioUrl(`/reports/${report.id}/pdf`)}#view=FitH&v=${report.version}`}
        className="w-full h-[70vh] border border-[var(--border)] bg-slate-100" />

      {!!(report.exceptions || []).length && (
        <div className="border border-[var(--border)] max-h-40 overflow-auto" data-testid="ior-exceptions">
          {report.exceptions.map((x, i) => (
            <div key={i} className="px-2 py-1 border-b border-[var(--border)] text-[11px]">
              <b>{x.code}</b> {x.name} · {x.date} — {x.problem}
            </div>
          ))}
        </div>
      )}

      <div className="border-l-4 border-blue-500 bg-blue-50 p-2 space-y-2" data-testid="ior-correction">
        <div className="text-[11px] font-bold uppercase tracking-wide">Correct one cell (remark required)</div>
        <div className="grid gap-2 sm:grid-cols-3 xl:grid-cols-6 text-[11px]">
          <select value={fix.row_id} onChange={(e) => setFix({ ...fix, row_id: e.target.value })}
            className="h-7 border border-[var(--border)] px-1" data-testid="ior-fix-row">
            <option value="">Trainee…</option>
            {rows.map((r) => <option key={r.id} value={r.id}>{r.sr}. {r.code} — {r.name}</option>)}
          </select>
          <select value={fix.date} onChange={(e) => setFix({ ...fix, date: e.target.value })}
            className="h-7 border border-[var(--border)] px-1" data-testid="ior-fix-date">
            {(report.days || []).map((d, i) => <option key={d} value={d}>{report.labels?.[i] || d}</option>)}
          </select>
          <select value={fix.status} onChange={(e) => setFix({ ...fix, status: e.target.value })}
            className="h-7 border border-[var(--border)] px-1" data-testid="ior-fix-status">
            {["P", "A", "L", "MP", "NR", "WO", "H"].map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <Input type="time" value={fix.in_time} disabled={fix.status !== "P"}
            onChange={(e) => setFix({ ...fix, in_time: e.target.value })}
            className="h-7 rounded-none text-[11px]" data-testid="ior-fix-in" />
          <Input type="time" value={fix.out_time} disabled={fix.status !== "P"}
            onChange={(e) => setFix({ ...fix, out_time: e.target.value })}
            className="h-7 rounded-none text-[11px]" data-testid="ior-fix-out" />
          <Input value={fix.remark} onChange={(e) => setFix({ ...fix, remark: e.target.value })}
            placeholder="Why is it being changed?" className="h-7 rounded-none text-[11px]"
            data-testid="ior-fix-remark" />
        </div>
        <Button size="sm" className="brand-btn rounded-none h-7 text-[11px]" disabled={busy}
          onClick={correct} data-testid="ior-fix-save">Save correction and rebuild</Button>
      </div>
    </div>
  );
}
