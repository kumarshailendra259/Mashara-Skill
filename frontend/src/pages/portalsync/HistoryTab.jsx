import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Download, RefreshCw, ChevronDown, ChevronRight, Columns3 } from "lucide-react";
import { COUNTER_LABELS, PORTAL_LABEL, RUN_STATUS, SOURCE_LABEL, fmtWhen, pill } from "./status";

export function HistoryTab({ onNeedColumns, refreshKey }) {
  const [runs, setRuns] = useState([]);
  const [portal, setPortal] = useState("all");
  const [open, setOpen] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try { setRuns((await api.get("/portal-sync/runs", { params: portal === "all" ? {} : { portal } })).data); }
    catch (e) { toast.error(formatError(e)); } finally { setLoading(false); }
  }, [portal]);
  useEffect(() => { load(); }, [load, refreshKey]);

  const download = async (run) => {
    try {
      const r = await api.get(`/portal-sync/runs/${run.id}/report.xlsx`, { responseType: "blob" });
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url; a.download = `sync-report-${PORTAL_LABEL[run.portal]}-${(run.started_at || "").slice(0, 10)}.xlsx`;
      a.click(); URL.revokeObjectURL(url);
    } catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-3" data-testid="ps-history-tab">
      <div className="flex items-center gap-2">
        <Select value={portal} onValueChange={setPortal}>
          <SelectTrigger className="rounded-none w-40" data-testid="ps-history-portal"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">All portals</SelectItem>{Object.entries(PORTAL_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
        </Select>
        <Button variant="outline" size="sm" className="rounded-none gap-1" onClick={load} data-testid="ps-history-refresh"><RefreshCw size={13} className={loading ? "animate-spin" : ""} /> Refresh</Button>
      </div>
      <div className="swiss-card overflow-x-auto">
        <table className="text-xs w-full min-w-max">
          <thead className="bg-gray-50 border-b border-[var(--border)]">
            <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px] [&>th]:whitespace-nowrap">
              <th></th><th>Started</th><th>Portal</th><th>Account</th><th>How</th><th>Result</th>
              {COUNTER_LABELS.map(([k, l]) => <th key={k} className="text-right">{l}</th>)}<th className="text-right">Report</th>
            </tr>
          </thead>
          <tbody>
            {!loading && runs.length === 0 && <tr><td colSpan={13} className="p-8 text-center text-[var(--muted)]" data-testid="ps-history-empty">No sync has run yet.</td></tr>}
            {runs.map((r) => {
              const st = RUN_STATUS[r.status] || { label: r.status, cls: "" };
              const errs = r.errors || [];
              return (
                <React.Fragment key={r.id}>
                  <tr className="border-t border-[var(--border)] [&>td]:p-2 [&>td]:whitespace-nowrap hover:bg-gray-50" data-testid={`ps-history-row-${r.id}`}>
                    <td>{errs.length > 0 && <button onClick={() => setOpen(open === r.id ? null : r.id)} data-testid={`ps-history-expand-${r.id}`}>{open === r.id ? <ChevronDown size={13} /> : <ChevronRight size={13} />}</button>}</td>
                    <td>{fmtWhen(r.started_at)}</td>
                    <td className="font-semibold">{PORTAL_LABEL[r.portal]}</td>
                    <td>{r.account_label}</td>
                    <td>{SOURCE_LABEL[r.source] || r.source}</td>
                    <td><span className={`${pill} ${st.cls}`} data-testid={`ps-history-status-${r.id}`}>{st.label}</span>{errs.length > 0 && <span className="ml-1.5 text-red-700">{errs.length} note(s)</span>}</td>
                    {COUNTER_LABELS.map(([k]) => <td key={k} className="text-right tabular-nums">{r.counters?.[k] ?? 0}</td>)}
                    <td className="text-right">
                      {r.pending_import_id && <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-[11px] mr-1 border-amber-300 text-amber-900" onClick={() => onNeedColumns(r.pending_import_id)} data-testid={`ps-history-columns-${r.id}`}><Columns3 size={11} /> Match columns</Button>}
                      <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-[11px]" onClick={() => download(r)} data-testid={`ps-history-download-${r.id}`}><Download size={11} /> Excel</Button>
                    </td>
                  </tr>
                  {open === r.id && (
                    <tr className="bg-red-50/40"><td></td><td colSpan={12} className="p-2">
                      <div className="space-y-1" data-testid={`ps-history-errors-${r.id}`}>
                        {errs.map((e, i) => <div key={i} className="text-xs"><span className="text-[var(--muted)]">{fmtWhen(e.at)}</span> · {e.message}{e.where ? <span className="text-[var(--muted)]"> ({e.where})</span> : null}</div>)}
                      </div>
                    </td></tr>
                  )}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function AuditTab() {
  const [rows, setRows] = useState([]);
  useEffect(() => { api.get("/portal-sync/audit").then((r) => setRows(r.data)).catch((e) => toast.error(formatError(e))); }, []);
  const ACTION = { approve: "Approved", reject: "Rejected", map: "Linked", create: "Created new" };
  return (
    <div className="swiss-card overflow-x-auto" data-testid="ps-audit-tab">
      <table className="text-xs w-full min-w-max">
        <thead className="bg-gray-50 border-b border-[var(--border)]">
          <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px]"><th>When</th><th>Who</th><th>Action</th><th>Portal</th><th>Record</th><th>Field · before → after</th></tr>
        </thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={6} className="p-8 text-center text-[var(--muted)]" data-testid="ps-audit-empty">No approvals or mappings yet.</td></tr>}
          {rows.map((a) => (
            <tr key={a.id} className="border-t border-[var(--border)] [&>td]:p-2 align-top" data-testid={`ps-audit-row-${a.id}`}>
              <td className="whitespace-nowrap">{fmtWhen(a.at)}</td>
              <td>{a.by_name}</td>
              <td className="font-semibold">{ACTION[a.action] || a.action}</td>
              <td>{PORTAL_LABEL[a.portal]}</td>
              <td><span className="capitalize">{a.entity}</span> <span className="font-mono">{a.ext_key}</span></td>
              <td className="space-y-0.5">
                {(a.changes || []).length === 0 && <span className="text-[var(--muted)]">—</span>}
                {(a.changes || []).map((c, i) => (
                  <div key={i}>
                    <span className="font-semibold">{c.label}</span>: <span className="font-mono">{String(c.before) || "(blank)"}</span> → <span className="font-mono">{String(c.after) || "(blank)"}</span>
                    {c.portal_value_not_applied !== undefined && <span className="text-[var(--muted)]"> (portal value {String(c.portal_value_not_applied)} not applied)</span>}
                  </div>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
