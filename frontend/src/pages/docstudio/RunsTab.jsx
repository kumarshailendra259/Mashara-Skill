import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { CheckCircle2, Download, Eye, FileArchive, RefreshCw, RotateCcw, Search, ShieldAlert, XCircle } from "lucide-react";
import { APPROVAL, DS, RUN_STATUS, dsDownload, dsOpen, fmtWhen, pill } from "./shared";

export function RunsTab({ employers, openRunId, onOpened, onChanged }) {
  const [rows, setRows] = useState([]);
  const [employerId, setEmployerId] = useState("");
  const [openRun, setOpenRun] = useState(null);
  const timer = useRef(null);

  const load = useCallback(async () => {
    try { setRows((await api.get(`${DS}/runs`, { params: { employer_id: employerId } })).data || []); }
    catch (e) { toast.error(formatError(e)); }
  }, [employerId]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    const live = rows.some((r) => ["queued", "running"].includes(r.status));
    clearInterval(timer.current);
    if (live) timer.current = setInterval(load, 2000);
    return () => clearInterval(timer.current);
  }, [rows, load]);
  useEffect(() => {
    if (!openRunId) return;
    api.get(`${DS}/runs/${openRunId}`).then((r) => setOpenRun(r.data)).catch(() => {});
    onOpened && onOpened();
  }, [openRunId, onOpened]);

  return (
    <div className="space-y-3" data-testid="ds-runs-tab">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <select value={employerId} onChange={(e) => setEmployerId(e.target.value)}
          className="h-8 border border-[var(--border)] text-xs px-2" data-testid="ds-runs-filter-employer">
          <option value="">All employers</option>
          {employers.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
        </select>
        <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={load} data-testid="ds-runs-refresh">
          <RefreshCw size={13} /> Refresh
        </Button>
      </div>

      <div className="swiss-card overflow-x-auto">
        <table className="w-full text-xs" data-testid="ds-runs-table">
          <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-[var(--muted)]">
            <tr>
              {["When", "Document type", "Employer", "Sheet", "Result", "Approval", ""].map((h) => (
                <th key={h} className="px-2 py-2 text-left font-bold">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-t border-[var(--border)]" data-testid={`ds-run-row-${r.id}`}>
                <td className="px-2 py-1.5 whitespace-nowrap">{fmtWhen(r.created_at)}<div className="text-[10px] text-[var(--muted)]">{r.created_by_name}</div></td>
                <td className="px-2 py-1.5">{r.category_label}{r.draft && <span className={`${pill} ml-1 bg-amber-50 text-amber-900 border-amber-300`}>Draft</span>}</td>
                <td className="px-2 py-1.5">{r.mode === "auto" ? <i className="text-[var(--muted)]">per row</i> : r.employer_name}</td>
                <td className="px-2 py-1.5 max-w-[180px] truncate">{r.sheet_name}</td>
                <td className="px-2 py-1.5">
                  <span className={`${pill} ${RUN_STATUS[r.status]?.cls}`}>{RUN_STATUS[r.status]?.label || r.status}</span>
                  {["queued", "running"].includes(r.status)
                    ? <Progress value={Math.round(((r.progress?.done || 0) / Math.max(1, r.progress?.total || 1)) * 100)} className="h-1 mt-1 rounded-none" />
                    : <div className="text-[10px] text-[var(--muted)] mt-0.5">{r.counters?.generated || 0} made{r.counters?.failed ? ` · ${r.counters.failed} failed` : ""}</div>}
                </td>
                <td className="px-2 py-1.5"><span className={`${pill} ${APPROVAL[r.approval?.status]?.cls}`}>{APPROVAL[r.approval?.status]?.label}</span></td>
                <td className="px-2 py-1.5 text-right">
                  <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px]" onClick={() => setOpenRun(r)} data-testid={`ds-run-open-${r.id}`}>Open</Button>
                </td>
              </tr>
            ))}
            {!rows.length && <tr><td colSpan={7} className="px-3 py-6 text-center text-[var(--muted)]" data-testid="ds-runs-empty">No generation run yet.</td></tr>}
          </tbody>
        </table>
      </div>

      <RunDialog run={openRun} onClose={() => { setOpenRun(null); load(); onChanged && onChanged(); }} />
    </div>
  );
}

function RunDialog({ run, onClose }) {
  const [state, setState] = useState(run);
  const [docs, setDocs] = useState({ rows: [], total: 0, counts: {} });
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!run) return;
    try {
      const [r1, r2] = await Promise.all([
        api.get(`${DS}/runs/${run.id}`),
        api.get(`${DS}/runs/${run.id}/documents`, { params: { q, page, limit: 25 } }),
      ]);
      setState(r1.data); setDocs(r2.data);
    } catch (e) { toast.error(formatError(e)); }
  }, [run, q, page]);

  useEffect(() => { setState(run); setPage(1); setQ(""); }, [run]);
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t); }, [load, q]);

  const act = async (what) => {
    setBusy(true);
    try {
      if (what === "approve") { await api.post(`${DS}/runs/${run.id}/approve`, { reason: "" }); toast.success("Run approved — bulk download is open."); }
      if (what === "reject") {
        const reason = window.prompt("Why is this run rejected?");
        if (!reason) return;
        await api.post(`${DS}/runs/${run.id}/reject`, { reason });
        toast.success("Run rejected.");
      }
      if (what === "retry") { const r = await api.post(`${DS}/runs/${run.id}/retry`); toast.success(`Retrying ${r.data.retrying} row(s).`); }
      if (what === "zip") {
        const r = await api.post(`${DS}/documents/zip`, { run_id: run.id });
        dsDownload(`/zips/${r.data.id}/file`, r.data.filename);
        toast.success(`${r.data.documents} document(s) packed.`);
      }
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  if (!run) return null;
  const r = state || run;
  const pages = Math.max(1, Math.ceil(docs.total / 25));

  return (
    <Dialog open={!!run} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-5xl rounded-none" data-testid="ds-run-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading flex flex-wrap items-center gap-2">
            {r.category_label} · {r.mode === "auto" ? "automatic employer selection" : r.employer_name}
            <span className={`${pill} ${RUN_STATUS[r.status]?.cls}`}>{RUN_STATUS[r.status]?.label}</span>
            <span className={`${pill} ${APPROVAL[r.approval?.status]?.cls}`}>{APPROVAL[r.approval?.status]?.label}</span>
            {r.draft && <span className={`${pill} bg-amber-50 text-amber-900 border-amber-300`}>DRAFT – NOT FOR ISSUE</span>}
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-[11px] text-[var(--muted)]">
            <span>{r.sheet_name}</span>·<span>{r.counters?.generated || 0} generated</span>
            {!!r.counters?.failed && <span className="text-red-700">{r.counters.failed} failed</span>}
            <span>· started {fmtWhen(r.created_at)} by {r.created_by_name}</span>
            {r.approval?.status === "rejected" && <span className="text-red-700">· rejected: {r.approval.reason}</span>}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search size={13} className="absolute left-2 top-2.5 text-[var(--muted)]" />
              <Input value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Search a candidate"
                className="pl-7 h-8 w-60 rounded-none text-xs" data-testid="ds-run-search" />
            </div>
            {r.approval?.status === "pending" && !r.draft && (
              <>
                <Button size="sm" className="brand-btn rounded-none gap-1" disabled={busy} onClick={() => act("approve")} data-testid="ds-run-approve">
                  <CheckCircle2 size={13} /> Approve
                </Button>
                <Button size="sm" variant="outline" className="rounded-none gap-1 text-red-700" disabled={busy} onClick={() => act("reject")} data-testid="ds-run-reject">
                  <XCircle size={13} /> Reject
                </Button>
              </>
            )}
            {r.draft && (
              <div className="border-l-4 border-amber-500 bg-amber-50 px-2 py-1 text-[11px] flex items-center gap-1.5" data-testid="ds-run-draft-note">
                <ShieldAlert size={13} className="text-amber-700 shrink-0" />
                These are DRAFT pages and cannot be approved. Tick the employer's authorisation on the Generate tab and
                generate the run again to issue them.
              </div>
            )}
            {!!r.counters?.failed && (
              <Button size="sm" variant="outline" className="rounded-none gap-1" disabled={busy} onClick={() => act("retry")} data-testid="ds-run-retry">
                <RotateCcw size={13} /> Retry the failed rows
              </Button>
            )}
            <Button size="sm" variant="outline" className="rounded-none gap-1" disabled={busy || !r.counters?.generated} onClick={() => act("zip")} data-testid="ds-run-zip">
              <FileArchive size={13} /> Download all as ZIP
            </Button>
          </div>

          <div className="border border-[var(--border)] max-h-80 overflow-auto">
            <table className="w-full text-[11px]" data-testid="ds-run-docs">
              <thead className="bg-slate-50 sticky top-0">
                <tr>{["Row", "Candidate", "Employer", "File", "State", ""].map((h) => <th key={h} className="px-2 py-1.5 text-left font-bold uppercase text-[10px] text-[var(--muted)]">{h}</th>)}</tr>
              </thead>
              <tbody>
                {docs.rows.map((d) => (
                  <tr key={d.id} className="border-t border-[var(--border)]" data-testid={`ds-doc-row-${d.row_no}`}>
                    <td className="px-2 py-1">{d.row_no}</td>
                    <td className="px-2 py-1">{d.candidate_name}<div className="text-[10px] text-[var(--muted)]">{d.candidate_id}</div></td>
                    <td className="px-2 py-1">{d.employer_name || "—"}</td>
                    <td className="px-2 py-1 max-w-[220px] truncate">{d.file_name || "—"}</td>
                    <td className="px-2 py-1">
                      {d.status === "generated"
                        ? <span className={`${pill} bg-emerald-50 text-emerald-800 border-emerald-300`}>Ready</span>
                        : <span className={`${pill} bg-red-50 text-red-700 border-red-300`} title={d.error}>Failed</span>}
                      {!!(d.warnings || []).length && <div className="text-[10px] text-amber-800">{d.warnings.join("; ")}</div>}
                      {d.status === "failed" && <div className="text-[10px] text-red-700">{d.error}</div>}
                    </td>
                    <td className="px-2 py-1 text-right whitespace-nowrap">
                      {d.status === "generated" && (
                        <>
                          <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px] gap-1 mr-1"
                            onClick={() => dsOpen(`/documents/${d.id}/file`)} data-testid={`ds-doc-view-${d.row_no}`}><Eye size={10} /> View</Button>
                          <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px] gap-1"
                            onClick={() => dsDownload(`/documents/${d.id}/file?download=true`, d.file_name)} data-testid={`ds-doc-dl-${d.row_no}`}><Download size={10} /></Button>
                        </>
                      )}
                      {d.status === "failed" && (
                        <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px]"
                          onClick={async () => { await api.post(`${DS}/documents/${d.id}/regenerate`); toast.message("Retrying this row."); setTimeout(load, 1500); }}
                          data-testid={`ds-doc-retry-${d.row_no}`}>Retry</Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {pages > 1 && (
            <div className="flex items-center gap-2 text-[11px]">
              <Button size="sm" variant="outline" className="rounded-none h-7" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} data-testid="ds-run-prev">Previous</Button>
              <span>Page {page} of {pages}</span>
              <Button size="sm" variant="outline" className="rounded-none h-7" disabled={page >= pages} onClick={() => setPage((p) => p + 1)} data-testid="ds-run-next">Next</Button>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
