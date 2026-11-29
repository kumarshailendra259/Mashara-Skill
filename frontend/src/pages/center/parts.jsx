import React, { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { CheckCircle2, Lock } from "lucide-react";
import { api, formatError } from "@/lib/api";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { blobError, Btn, download } from "@/pages/center/kit";

const TEXT = { green: "text-emerald-700", red: "text-red-700", amber: "text-amber-700", blue: "text-blue-700" };

export function Panel({ title, hint, actions, children, testid, flush }) {
  return (
    <section className="erp-card overflow-hidden" data-testid={testid}>
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 sm:px-5 py-3 border-b border-slate-100">
        <div className="min-w-0">
          <h3 className="text-[15px] font-bold tracking-tight text-slate-900">{title}</h3>
          {hint && <p className="text-xs text-slate-500 mt-0.5">{hint}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      <div className={flush ? "" : "p-4 sm:p-5"}>{children}</div>
    </section>
  );
}

export function Stats({ items, testid = "batch-stats" }) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3" data-testid={testid}>
      {items.map((s) => (
        <div key={s.key} className="erp-card px-4 py-3" data-testid={`stat-${s.key}`}>
          <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 truncate">{s.label}</div>
          <div className={`num text-xl font-black mt-0.5 ${TEXT[s.tone] || "text-slate-900"}`}>{s.value ?? "—"}</div>
          {s.sub && <div className="text-[11px] text-slate-500 truncate">{s.sub}</div>}
        </div>
      ))}
    </div>
  );
}

export function Field({ label, children, className = "" }) {
  return (
    <label className={`block ${className}`}>
      <span className="block text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-1">{label}</span>
      {children}
    </label>
  );
}

// Button that opens the file chooser and hands over the chosen file.
export function FileBtn({ onFile, accept = ".csv,.xlsx", children, testid, ...btn }) {
  const ref = useRef(null);
  return (
    <>
      <input ref={ref} type="file" accept={accept} className="hidden" data-testid={`${testid}-input`}
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onFile(f); }} />
      <Btn {...btn} onClick={() => ref.current?.click()} data-testid={testid}>{children}</Btn>
    </>
  );
}

export function LockNote({ children, testid = "read-only-note" }) {
  return (
    <div className="erp-card px-4 py-3 flex items-start gap-2.5 bg-slate-50 text-slate-700 text-[13px]" data-testid={testid}>
      <Lock size={15} className="mt-0.5 shrink-0 text-slate-500" /><span>{children}</span>
    </div>
  );
}

// Outcome of a file import: what was saved and which rows were rejected.
export function ResultDialog({ result, onClose }) {
  return (
    <Dialog open={Boolean(result)} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="import-result">
        <DialogHeader>
          <DialogTitle>{result?.title}</DialogTitle>
          <DialogDescription data-testid="import-result-summary">{result?.summary}</DialogDescription>
        </DialogHeader>
        {result?.errors?.length > 0 ? (
          <ul className="max-h-64 overflow-y-auto rounded-lg border border-red-200 bg-red-50 p-3 space-y-1 text-xs text-red-800" data-testid="import-result-errors">
            {result.errors.map((e, i) => <li key={i}><b>Row {e.row}:</b> {e.reason}</li>)}
          </ul>
        ) : <div className="flex items-center gap-2 text-sm text-emerald-700"><CheckCircle2 size={16} /> Every row was accepted.</div>}
        <DialogFooter><Btn tone="primary" onClick={onClose} data-testid="import-result-close">Done</Btn></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// Runs a request; shows the error (and an optional success message). Returns the response, or null when it failed.
export async function run(fn, ok) {
  try {
    const r = await fn();
    if (ok) toast.success(typeof ok === "function" ? ok(r) : ok);
    return r;
  } catch (e) { toast.error(formatError(e)); return null; }
}

export async function grab(url, name, params) {
  try { await download(url, params, name); } catch (e) { toast.error(await blobError(e)); }
}

export function saveCsv(name, lines) {
  const href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
  const a = document.createElement("a");
  a.href = href; a.download = name; a.click();
  URL.revokeObjectURL(href);
}

// Candidates of one batch with attendance, result, certificate and placement fields.
export function useRoster(page, batchId) {
  const [state, setState] = useState({ rows: [], requirement: null, can: {}, loading: true });
  const reload = useCallback(() => api.get(`/center-ops/batches/${batchId}/roster`, { params: { page } })
    .then((r) => setState({ ...r.data, loading: false }))
    .catch((e) => { toast.error(formatError(e)); setState((s) => ({ ...s, loading: false })); }), [page, batchId]);
  useEffect(() => { reload(); }, [reload]);
  return { ...state, reload };
}

export function useRefs() {
  const [refs, setRefs] = useState({ projects: [], centers: [], companies: [] });
  useEffect(() => {
    const load = (t) => api.get(`/entities/${t}`).then((r) => (r.data || []).filter((x) => x.name)).catch(() => []);
    Promise.all([load("project"), load("center"), load("company")])
      .then(([projects, centers, companies]) => setRefs({ projects, centers, companies }));
  }, []);
  return refs;
}

export function Person({ row }) {
  return (
    <span className="block min-w-[150px]">
      <span className="block font-semibold text-slate-900">{row.name}</span>
      <span className="block text-[11px] text-slate-500 num">{row.candidate_id || row.id.slice(0, 8)}</span>
    </span>
  );
}
