import React, { useCallback, useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, RotateCcw, Search, Undo2, X } from "lucide-react";
import { JOB_STATUS, MAP_STATUS, PORTAL_THEME, ROW_STATUS, download, fmtWhen, money, pill } from "./importshared";
import { PickDialog } from "./PendingImportPanel";
import { AddRecordDialog } from "./AddRecordDialog";

const BLANK = "__blank__";
const STATUS_ORDER = ["new", "update", "conflict", "pending_mapping", "invalid", "duplicate", "unchanged"];

function Counters({ counters, onPick, active }) {
  return (
    <div className="flex flex-wrap gap-1.5" data-testid="pi-counters">
      {STATUS_ORDER.filter((s) => counters[s]).map((s) => (
        <button key={s} onClick={() => onPick(active === s ? "all" : s)} data-testid={`pi-counter-${s}`}
          className={`${pill} ${ROW_STATUS[s].cls} ${active === s ? "ring-2 ring-offset-1 ring-slate-400" : ""}`}>
          {counters[s]} {ROW_STATUS[s].label}
        </button>
      ))}
      {!STATUS_ORDER.some((s) => counters[s]) && <span className="text-xs text-[var(--muted)]">No rows yet.</span>}
    </div>
  );
}

function MappingPanel({ job, file, reports, onDone }) {
  const [reportKey, setReportKey] = useState(file.report_key || "");
  const [overrides, setOverrides] = useState({});
  const [saveRule, setSaveRule] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setReportKey(file.report_key || ""); setOverrides({}); }, [file.idx, file.report_key]);

  const save = async () => {
    setBusy(true);
    try {
      const r = await api.post(`/portal-import/jobs/${job.id}/files/${file.idx}/mapping`,
        { report_key: reportKey, overrides, save_as_rule: saveRule });
      toast.success("Columns updated.");
      onDone(r.data);
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };
  const skip = async () => {
    try { onDone((await api.post(`/portal-import/jobs/${job.id}/files/${file.idx}/skip`)).data); toast.message("Sheet skipped."); }
    catch (e) { toast.error(formatError(e)); }
  };

  const allowed = reports.filter((r) => r.can_upload);
  return (
    <div className="space-y-3 border border-amber-300 bg-amber-50/50 p-3" data-testid={`pi-mapping-${file.idx}`}>
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-[280px]">
          <Label className="overline">What does this sheet hold?</Label>
          <Select value={reportKey} onValueChange={setReportKey}>
            <SelectTrigger className="rounded-none" data-testid={`pi-report-select-${file.idx}`}><SelectValue placeholder="Choose the report" /></SelectTrigger>
            <SelectContent>
              {allowed.map((r) => <SelectItem key={r.key} value={r.key}>{r.portal.toUpperCase()} · {r.label} → {r.module}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <label className="flex items-center gap-2 text-xs pb-2">
          <Checkbox checked={saveRule} onCheckedChange={(v) => setSaveRule(!!v)} data-testid={`pi-save-rule-${file.idx}`} />
          Remember this mapping for the next upload
        </label>
        <Button className="brand-btn rounded-none" disabled={busy || !reportKey} onClick={save} data-testid={`pi-save-mapping-${file.idx}`}>{busy ? "Saving…" : "Use this mapping"}</Button>
        <Button variant="outline" className="rounded-none" onClick={skip} data-testid={`pi-skip-file-${file.idx}`}>Skip this sheet</Button>
      </div>
      {file.missing_required?.length > 0 && (
        <div className="text-xs text-amber-900 flex gap-1.5"><AlertTriangle size={13} className="shrink-0 mt-0.5" />
          Choose a column for: <b>{file.missing_required.join(", ")}</b>. Nothing is imported while a mandatory column is unmatched.</div>
      )}
      <div className="overflow-x-auto max-h-80 border border-[var(--border)] bg-white">
        <table className="text-xs w-full min-w-max">
          <thead className="bg-gray-50 border-b border-[var(--border)] sticky top-0">
            <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px]">
              <th>Mashara field</th><th>Excel column</th><th>Sample value</th><th>Confidence</th><th>Status</th>
            </tr>
          </thead>
          <tbody>
            {(file.mapping || []).map((m) => (
              <tr key={m.field} className="border-t border-slate-100 [&>td]:p-1.5" data-testid={`pi-map-row-${file.idx}-${m.field}`}>
                <td className="font-semibold whitespace-nowrap">{m.label}{m.required && <span className="text-red-600"> *</span>}</td>
                <td>
                  <Select value={overrides[m.field] ?? (m.source || BLANK)} onValueChange={(v) => setOverrides((o) => ({ ...o, [m.field]: v === BLANK ? "" : v }))}>
                    <SelectTrigger className="rounded-none h-7 text-xs w-56" data-testid={`pi-map-select-${file.idx}-${m.field}`}><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value={BLANK}>— leave empty —</SelectItem>
                      {(file.headers || []).map((h, i) => <SelectItem key={`${h}-${i}`} value={h}>{h}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </td>
                <td className="text-[var(--muted)] max-w-[180px] truncate">{m.sample || "—"}</td>
                <td>{m.source_idx === null ? "—" : `${Math.round(m.confidence * 100)}%`}</td>
                <td className={MAP_STATUS[m.status]?.cls}>{MAP_STATUS[m.status]?.label}{m.reason ? ` · ${m.reason}` : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function JobDialog({ jobId, reports, canRollback, onClose, onChanged }) {
  const [job, setJob] = useState(null);
  const [rows, setRows] = useState([]);
  const [counts, setCounts] = useState({});
  const [pendingCounts, setPendingCounts] = useState({});
  const [status, setStatus] = useState("all");
  const [q, setQ] = useState("");
  const [sel, setSel] = useState([]);
  const [busy, setBusy] = useState(false);
  const [rbReason, setRbReason] = useState("");
  const [fix, setFix] = useState(null);
  const [addFor, setAddFor] = useState(null);

  const loadJob = useCallback(async () => {
    if (!jobId) return;
    try { setJob((await api.get(`/portal-import/jobs/${jobId}`)).data); }
    catch (e) { toast.error(formatError(e)); }
  }, [jobId]);

  const loadRows = useCallback(async () => {
    if (!jobId) return;
    try {
      const params = { limit: 200 };
      if (status !== "all") params.status = status;
      if (q.trim()) params.q = q.trim();
      const r = await api.get(`/portal-import/jobs/${jobId}/rows`, { params });
      setRows(r.data.rows); setCounts(r.data.counts); setPendingCounts(r.data.pending_counts || {});
    } catch { /* job may still be validating */ }
  }, [jobId, status, q]);

  useEffect(() => { loadJob(); }, [loadJob]);
  useEffect(() => { loadRows(); }, [loadRows]);
  const live = job && ["parsing", "validating", "committing"].includes(job.status);
  useEffect(() => {
    if (!jobId) return undefined;
    const t = setInterval(() => { loadJob(); if (!live) loadRows(); }, live ? 1500 : 8000);
    return () => clearInterval(t);
  }, [jobId, live, loadJob, loadRows]);
  useEffect(() => { if (job && !live) loadRows(); /* eslint-disable-next-line */ }, [job?.status]);

  const files = job?.files || [];
  const needs = files.filter((f) => f.state === "needs_mapping");
  const pendingApprove = (pendingCounts.new || 0) + (pendingCounts.update || 0);
  const impact = job?.financial_impact || {};

  const act = async (path, body, msg) => {
    setBusy(true);
    try { await api.post(`/portal-import/jobs/${jobId}/${path}`, body); toast.success(msg); setSel([]); await loadJob(); await loadRows(); onChanged?.(); }
    catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const toggle = (id) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  const addReport = (kind, portal) => reports.find((r) => r.entity === kind && r.portal === portal && r.can_upload)
    || reports.find((r) => r.entity === kind && r.can_upload);
  const visibleIds = useMemo(() => rows.filter((r) => r.decision === "pending" && ["new", "update"].includes(r.status)).map((r) => r.id), [rows]);

  return (
    <Dialog open={!!jobId} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-[95vw] xl:max-w-[1200px] max-h-[92vh] overflow-y-auto" data-testid="pi-job-dialog">
        <DialogHeader>
          <DialogTitle className="flex flex-wrap items-center gap-2">
            Import preview
            {job && <span className={`${pill} ${JOB_STATUS[job.status]?.cls || ""}`} data-testid="pi-job-status">{JOB_STATUS[job.status]?.label || job.status}</span>}
          </DialogTitle>
          <DialogDescription>
            {job ? `${job.counters.files} sheet(s) · ${job.counters.rows} row(s) · uploaded by ${job.created_by_name} on ${fmtWhen(job.created_at)}` : "Loading…"}
            {" "}{job && ["committed", "partial", "rolled_back", "cancelled"].includes(job.status)
              ? `Approved by ${job.approved_by_name || "—"}${job.approved_at ? ` on ${fmtWhen(job.approved_at)}` : ""}.`
              : "Nothing is saved to Mashara until you approve it here."}
          </DialogDescription>
        </DialogHeader>

        {job?.progress && live && (
          <div className="border border-[var(--border)] p-2">
            <div className="text-xs mb-1">{job.progress.message} · {job.progress.pct}%</div>
            <div className="h-1.5 bg-slate-100"><div className="h-1.5 bg-[var(--brand)] transition-all" style={{ width: `${job.progress.pct}%` }} /></div>
          </div>
        )}
        {job?.errors?.length > 0 && (
          <div className="border-l-4 border-red-500 bg-red-50 p-2 text-xs space-y-0.5" data-testid="pi-job-errors">
            {job.errors.map((e, i) => <div key={i}>{e}</div>)}
          </div>
        )}

        {/* ---------------- files ---------------- */}
        <div className="space-y-2">
          <div className="overline">Files recognised</div>
          {files.map((f) => {
            const th = PORTAL_THEME[f.portal] || {};
            return (
              <div key={f.idx} className="space-y-2">
                <div className="flex flex-wrap items-center gap-2 border border-[var(--border)] p-2 text-xs" data-testid={`pi-file-${f.idx}`}>
                  <FileSpreadsheet size={14} className="text-[var(--muted)]" />
                  <span className="font-semibold">{f.filename}</span>
                  <span className="text-[var(--muted)]">[{f.sheet}] · {f.n_rows} rows</span>
                  {f.report_key ? <span className={`${pill} ${th.soft} ${th.text} ${th.border}`}>{th.label} · {f.report_label}</span>
                    : <span className={`${pill} bg-amber-50 text-amber-900 border-amber-300`}>Not recognised</span>}
                  {f.module && <span className="text-[var(--muted)]">→ {f.module}</span>}
                  {f.report_key && <span className="text-[var(--muted)]">· {(f.mapping || []).filter((m) => ["auto", "saved", "manual"].includes(m.status)).length} of {(f.mapping || []).length} columns mapped</span>}
                  <span className="text-[var(--muted)]">{Math.round((f.detection?.confidence || 0) * 100)}% · {f.detection?.reason}</span>
                  {f.state === "ready" && <span className="text-emerald-700 inline-flex items-center gap-1"><CheckCircle2 size={12} /> ready</span>}
                  {f.state === "skipped" && <span className="text-slate-500">skipped</span>}
                  {f.wide_dates?.length > 0 && <span className="text-[var(--muted)]">· {f.wide_dates.length} date columns expanded</span>}
                  {f.seen_before_job && <span className={`${pill} bg-slate-100 text-slate-600 border-slate-300`}>Same file imported before</span>}
                  {f.dropped_columns?.length > 0 && <span className="text-[var(--muted)]">· Aadhaar/biometric columns removed: {f.dropped_columns.join(", ")}</span>}
                </div>
                {f.state === "needs_mapping" && <MappingPanel job={job} file={f} reports={reports} onDone={(j) => { setJob(j); onChanged?.(); }} />}
              </div>
            );
          })}
          {needs.length === 0 && job && ["needs_mapping", "ready"].includes(job.status) && (
            <Button className="brand-btn rounded-none" disabled={busy} onClick={() => act("analyze", {}, "Checking the rows…")} data-testid="pi-analyze">Check all rows</Button>
          )}
        </div>

        {/* ---------------- preview ---------------- */}
        {job && !["parsing", "needs_mapping", "ready"].includes(job.status) && (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="overline">Row preview</div>
              {(impact.gross > 0 || impact.net > 0) && (
                <div className="text-xs border border-purple-300 bg-purple-50 px-2 py-1" data-testid="pi-financial-impact">
                  Financial impact read from the portal: gross {money(impact.gross)} · TDS {money(impact.tds)} · received {money(impact.net)} — reconciled only, nothing is posted.
                </div>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Counters counters={counts} active={status} onPick={setStatus} />
              {job.counters?.linked > 0 && (
                <span className={`${pill} bg-emerald-50 text-emerald-800 border-emerald-300`} data-testid="pi-counter-linked">
                  {job.counters.linked} linked within this import
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative flex-1 min-w-[200px]">
                <Search size={13} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
                <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search portal ID or name" className="rounded-none pl-7 h-8 text-xs" data-testid="pi-row-search" />
              </div>
              <Button size="sm" variant="outline" className="rounded-none gap-1" disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  try { const r = await api.post(`/portal-import/jobs/${jobId}/revalidate`); toast.success(`${r.data.checked} row(s) re-checked, ${r.data.cleared} updated.`); await loadJob(); await loadRows(); onChanged?.(); }
                  catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
                }} data-testid="pi-revalidate-all"><RotateCcw size={12} /> Re-check all rows</Button>
              <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={() => download(`/portal-import/jobs/${jobId}/errors.csv`, "import-errors.csv")} data-testid="pi-download-errors"><Download size={12} /> Error report</Button>
              <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={() => download(`/portal-import/jobs/${jobId}/report.xlsx`, "import-report.xlsx")} data-testid="pi-download-report"><Download size={12} /> Full report</Button>
            </div>

            <div className="border border-[var(--border)] overflow-x-auto max-h-[420px]">
              <table className="text-xs w-full min-w-max">
                <thead className="bg-gray-50 border-b border-[var(--border)] sticky top-0">
                  <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px]">
                    <th className="w-8"><Checkbox checked={sel.length > 0 && sel.length === visibleIds.length} onCheckedChange={(v) => setSel(v ? visibleIds : [])} data-testid="pi-select-all" /></th>
                    <th>Row</th><th>Report</th><th>Record ID</th><th>Matched record</th><th>Status</th><th>Proposed action</th><th>Field differences</th><th>What to fix</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.length === 0 && <tr><td colSpan={9} className="p-6 text-center text-[var(--muted)]" data-testid="pi-rows-empty">No rows in this view.</td></tr>}
                  {rows.map((x) => (
                    <tr key={x.id} className="border-t border-slate-100 [&>td]:p-2 align-top" data-testid={`pi-row-${x.id}`}>
                      <td>{x.decision === "pending" && ["new", "update"].includes(x.status) && <Checkbox checked={sel.includes(x.id)} onCheckedChange={() => toggle(x.id)} data-testid={`pi-row-check-${x.id}`} />}</td>
                      <td>{x.row_no}</td>
                      <td className="whitespace-nowrap">{x.portal.toUpperCase()} · {reports.find((r) => r.key === x.report_key)?.label || x.report_key}</td>
                      <td className="font-mono">{x.ext_key || "—"}</td>
                      <td>
                        {x.existing_label || (x.commit?.internal_id ? (x.commit.created ? "Created in Mashara" : "Updated in Mashara") : "—")}
                        {(x.linked_in_import || []).map((lk, i) => (
                          <div key={i} className="text-[10px] text-emerald-800 mt-0.5" data-testid={`pi-linked-${x.id}`}>
                            Linked to {lk.label} in this import{lk.row_no ? ` (row ${lk.row_no})` : ""}
                          </div>
                        ))}
                      </td>
                      <td><span className={`${pill} ${ROW_STATUS[x.status]?.cls || ""}`}>{ROW_STATUS[x.status]?.label || x.status}</span>
                        {x.decision !== "pending" && <div className="text-[10px] text-[var(--muted)] mt-0.5">{x.decision}</div>}</td>
                      <td className="whitespace-nowrap">{ROW_STATUS[x.status]?.action}</td>
                      <td className="max-w-[300px] whitespace-normal">
                        {(x.diffs || []).map((d) => (
                          <div key={d.field} className={d.lower_priority ? "text-purple-800" : ""}>
                            <b>{d.label}</b>: {String(d.existing || "—")} → {String(d.imported)}
                            {d.lower_priority && ` (kept — ${d.source_portal?.toUpperCase()} has priority)`}
                          </div>
                        ))}
                        {!x.diffs?.length && "—"}
                      </td>
                      <td className="max-w-[320px] whitespace-normal text-red-700">
                        {(x.errors || []).join(" ")}
                        {x.note && <div className="text-slate-600">{x.note}</div>}
                        {(x.unresolved || []).map((u, i) => (
                          <div key={i} className="text-amber-800 mb-1">
                            {u.label || u.kind} “{u.value}” {u.reason === "ambiguous"
                              ? "matches more than one record — pick the right one."
                              : "is not in your records or in the sheets you uploaded."}
                            <div className="inline-flex flex-wrap gap-1 mt-1">
                              <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px]"
                                onClick={() => setFix({ kind: u.kind, kind_label: u.label || u.kind, value: u.value, portal: x.portal, rows: 1, reason: u.reason })}
                                data-testid={`pi-fix-${x.id}-${u.kind}`}>Choose the record</Button>
                              {addReport(u.kind, x.portal) && (
                                <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px]"
                                  onClick={() => setAddFor({ report: addReport(u.kind, x.portal), prefill: { [u.field]: u.value } })}
                                  data-testid={`pi-add-${x.id}-${u.kind}`}>Add it to this import</Button>
                              )}
                            </div>
                          </div>
                        ))}
                        {(x.commit?.error) && <div>{x.commit.error}</div>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex flex-wrap gap-2">
              <Button className="brand-btn rounded-none" disabled={busy || !pendingApprove || !job.can_approve}
                onClick={() => act("approve", { all_valid: true }, "Saving the valid rows…")} data-testid="pi-approve-all">
                Approve all valid rows ({pendingApprove})
              </Button>
              <Button variant="outline" className="rounded-none" disabled={busy || !sel.length || !job.can_approve}
                onClick={() => act("approve", { row_ids: sel }, `Saving ${sel.length} row(s)…`)} data-testid="pi-approve-selected">Approve selected ({sel.length})</Button>
              <Button variant="outline" className="rounded-none" disabled={busy || !sel.length}
                onClick={() => act("rows/reject", { row_ids: sel, reason: "Rejected in import preview" }, "Rows rejected.")} data-testid="pi-reject-selected">Reject selected</Button>
              <Button variant="outline" className="rounded-none" disabled={busy || !sel.length}
                onClick={() => act("rows/skip", { row_ids: sel }, "Rows skipped.")} data-testid="pi-skip-selected">Skip selected</Button>
              {!["committed", "committing", "rolled_back"].includes(job.status) && (
                <Button variant="outline" className="rounded-none gap-1 text-red-700 border-red-300" disabled={busy}
                  onClick={() => act("cancel", {}, "Import cancelled.")} data-testid="pi-cancel"><X size={13} /> Cancel import</Button>
              )}
            </div>
            {!job.can_approve && <p className="text-xs text-amber-800">Your role may review this import but not approve it.</p>}
          </div>
        )}

        {/* ---------------- rollback ---------------- */}
        {job && ["committed", "partial"].includes(job.status) && canRollback && (
          <div className="border border-[var(--border)] p-3 space-y-2" data-testid="pi-rollback-box">
            <div className="overline flex items-center gap-1"><Undo2 size={13} /> Roll this import back</div>
            <p className="text-[11px] text-[var(--muted)] max-w-3xl">
              Field changes are put back only where the stored value is still the one this import wrote, so a later edit is never overwritten.
              Records created here are withdrawn where the module supports it; the rest are listed so you can remove them in their own screen.
              Posted financial entries are never reversed from here.
            </p>
            <div className="flex flex-wrap gap-2">
              <Input value={rbReason} onChange={(e) => setRbReason(e.target.value)} placeholder="Reason (required)" className="rounded-none h-8 text-xs max-w-md" data-testid="pi-rollback-reason" />
              <Button variant="outline" className="rounded-none gap-1 text-red-700 border-red-300" disabled={busy || !rbReason.trim()}
                onClick={() => act("rollback", { reason: rbReason }, "Import rolled back.")} data-testid="pi-rollback"><RotateCcw size={13} /> Roll back</Button>
            </div>
          </div>
        )}
        {job?.rollback_result && (
          <div className="text-xs border border-[var(--border)] p-2" data-testid="pi-rollback-result">
            Rolled back: {job.rollback_result.reverted} change(s) put back, {job.rollback_result.withdrawn} record(s) withdrawn,
            {" "}{job.rollback_result.kept} to remove by hand{job.rollback_result.skipped_changed ? `, ${job.rollback_result.skipped_changed} left alone because they changed since` : ""}.
            {(job.rollback_result.manual || []).map((mm) => <div key={mm.internal_id}>· {mm.module}: {mm.label}</div>)}
          </div>
        )}
        {fix && <PickDialog group={fix} onClose={() => setFix(null)} onDone={() => { loadJob(); loadRows(); onChanged?.(); }} />}
        {addFor && <AddRecordDialog jobId={jobId} report={addFor.report} prefill={addFor.prefill}
          onClose={() => setAddFor(null)} onDone={() => { loadJob(); loadRows(); onChanged?.(); }} />}
      </DialogContent>
    </Dialog>
  );
}
