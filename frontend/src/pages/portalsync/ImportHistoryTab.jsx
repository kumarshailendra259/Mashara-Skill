import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Download, Search } from "lucide-react";
import { JOB_STATUS, PORTAL_THEME, download, fmtWhen, money, pill } from "./importshared";

export function ImportHistoryTab({ onOpenJob, refreshKey, portal: initialPortal }) {
  const [rows, setRows] = useState([]);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState("all");
  const [portal, setPortal] = useState(initialPortal || "all");
  const [q, setQ] = useState("");
  const [view, setView] = useState("history");
  const [recon, setRecon] = useState(null);

  const load = useCallback(async () => {
    try {
      const params = { limit: 60 };
      if (status !== "all") params.status = status;
      if (portal !== "all") params.portal = portal;
      if (q.trim()) params.q = q.trim();
      const r = await api.get("/portal-import/jobs", { params });
      setRows(r.data.rows); setTotal(r.data.total);
    } catch (e) { toast.error(formatError(e)); }
  }, [status, portal, q]);
  useEffect(() => { load(); }, [load, refreshKey]);
  useEffect(() => {
    if (view !== "recon") return;
    api.get("/portal-import/reconciliation", { params: { limit: 100 } }).then((r) => setRecon(r.data)).catch((e) => toast.error(formatError(e)));
  }, [view, refreshKey]);

  return (
    <div className="space-y-3" data-testid="pi-history-tab">
      <div className="flex flex-wrap items-end gap-2">
        <Select value={view} onValueChange={setView}>
          <SelectTrigger className="rounded-none w-60" data-testid="pi-history-view"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="history">Import history</SelectItem>
            <SelectItem value="recon">Financial reconciliation</SelectItem>
          </SelectContent>
        </Select>
        {view === "history" && <>
          <div className="relative flex-1 min-w-[200px]">
            <Search size={13} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search file name or person" className="rounded-none pl-7" data-testid="pi-history-search" />
          </div>
          <Select value={portal} onValueChange={setPortal}>
            <SelectTrigger className="rounded-none w-40" data-testid="pi-history-portal"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="all">All portals</SelectItem>{Object.entries(PORTAL_THEME).map(([k, th]) => <SelectItem key={k} value={k}>{th.label}</SelectItem>)}</SelectContent>
          </Select>
          <Select value={status} onValueChange={setStatus}>
            <SelectTrigger className="rounded-none w-52" data-testid="pi-history-status"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Every status</SelectItem>
              {Object.entries(JOB_STATUS).map(([k, v]) => <SelectItem key={k} value={k}>{v.label}</SelectItem>)}
            </SelectContent>
          </Select>
        </>}
        {view === "recon" && (
          <Button variant="outline" className="rounded-none gap-1" onClick={() => download("/portal-import/reconciliation.csv", "import-reconciliation.csv")} data-testid="pi-recon-export"><Download size={14} /> Export</Button>
        )}
      </div>

      {view === "history" ? (
        <div className="swiss-card overflow-x-auto">
          <table className="text-xs w-full min-w-max">
            <thead className="bg-gray-50 border-b border-[var(--border)]">
              <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px]">
                <th>Job</th><th>Uploaded</th><th>Files</th><th>Rows</th><th>Created</th><th>Updated</th><th>Failed</th><th>Status</th><th>Uploaded by</th><th>Approved by</th><th />
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 && <tr><td colSpan={11} className="p-8 text-center text-[var(--muted)]" data-testid="pi-history-empty">No import has been run yet.</td></tr>}
              {rows.map((j) => (
                <tr key={j.id} className="border-t border-[var(--border)] [&>td]:p-2 align-top" data-testid={`pi-job-${j.id}`}>
                  <td className="font-mono text-[10px]">{j.id.slice(0, 8)}</td>
                  <td className="whitespace-nowrap">{fmtWhen(j.created_at)}</td>
                  <td className="max-w-[260px] whitespace-normal">
                    {(j.files || []).map((f) => (
                      <div key={f.idx}>{f.filename}{f.report_label ? ` · ${f.report_label}` : ""}</div>
                    ))}
                    {!j.files?.length && "—"}
                  </td>
                  <td>{j.counters?.rows || 0}</td>
                  <td className="text-emerald-700 font-semibold">{j.counters?.created || 0}</td>
                  <td className="text-blue-700 font-semibold">{j.counters?.updated || 0}</td>
                  <td className={j.counters?.failed ? "text-red-700 font-semibold" : ""}>{j.counters?.failed || 0}</td>
                  <td><span className={`${pill} ${JOB_STATUS[j.status]?.cls || ""}`}>{JOB_STATUS[j.status]?.label || j.status}</span></td>
                  <td>{j.created_by_name}</td>
                  <td>{j.approved_by_name || "—"}</td>
                  <td className="text-right whitespace-nowrap">
                    <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px]" onClick={() => onOpenJob(j.id)} data-testid={`pi-history-open-${j.id}`}>Open</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="space-y-2">
          <p className="text-xs text-[var(--muted)] max-w-4xl">
            Milestone and payment figures read from JSDMS, compared with what Mashara has itself billed and received.
            Nothing here posts an invoice, a receipt or an accounting entry — differences are for finance to act on in
            Income &amp; Billing.
          </p>
          {recon && (
            <div className="flex flex-wrap gap-2 text-xs">
              <span className={`${pill} bg-slate-100 text-slate-700 border-slate-300`}>Portal total {money(recon.sums.portal)}</span>
              <span className={`${pill} bg-slate-100 text-slate-700 border-slate-300`}>Mashara total {money(recon.sums.mashara)}</span>
              <span className={`${pill} ${Math.abs(recon.sums.difference) > 1 ? "bg-red-50 text-red-700 border-red-300" : "bg-emerald-50 text-emerald-800 border-emerald-300"}`}>Difference {money(recon.sums.difference)}</span>
            </div>
          )}
          <div className="swiss-card overflow-x-auto">
            <table className="text-xs w-full min-w-max">
              <thead className="bg-gray-50 border-b border-[var(--border)]">
                <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px]">
                  <th>Portal</th><th>Type</th><th>Reference</th><th>Milestone</th><th>Date</th><th className="text-right">Portal amount</th><th className="text-right">Mashara amount</th><th className="text-right">Difference</th><th>Mashara reference</th><th>Status</th>
                </tr>
              </thead>
              <tbody>
                {(!recon || recon.rows.length === 0) && <tr><td colSpan={10} className="p-8 text-center text-[var(--muted)]" data-testid="pi-recon-empty">No milestone or payment report has been imported yet.</td></tr>}
                {(recon?.rows || []).map((x) => (
                  <tr key={x.id} className="border-t border-[var(--border)] [&>td]:p-2" data-testid={`pi-recon-${x.id}`}>
                    <td>{PORTAL_THEME[x.portal]?.label || x.portal}</td>
                    <td className="capitalize">{x.entity}</td>
                    <td className="font-mono">{x.portal_reference || x.external_id}</td>
                    <td>{x.milestone || "—"}</td>
                    <td>{x.portal_date || "—"}</td>
                    <td className="text-right">{money(x.portal_amount)}</td>
                    <td className="text-right">{money(x.mashara_amount)}</td>
                    <td className={`text-right font-semibold ${Math.abs(x.difference) > 1 ? "text-red-700" : "text-emerald-700"}`}>{money(x.difference)}</td>
                    <td>{x.mashara_reference || "—"}</td>
                    <td><span className={`${pill} ${x.status === "matched" ? "bg-emerald-50 text-emerald-800 border-emerald-300" : x.status === "withdrawn" ? "bg-slate-100 text-slate-600 border-slate-300" : "bg-red-50 text-red-700 border-red-300"}`}>{x.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {view === "history" && total > rows.length && <div className="text-xs text-[var(--muted)]">Showing {rows.length} of {total}.</div>}
    </div>
  );
}
