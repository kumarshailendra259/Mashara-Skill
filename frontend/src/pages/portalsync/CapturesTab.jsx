import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Download, Eye, Search, Trash2 } from "lucide-react";
import { PORTAL_LABEL } from "./status";

const PAGE = 50;
const when = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—");
const csvCell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;

function downloadCsv(c) {
  const lines = c.kind === "details"
    ? [["Field", "Value"], ...c.headers.map((h, i) => [h, c.rows[0]?.[i] ?? ""])]
    : [c.headers, ...c.rows];
  const blob = new Blob(["\ufeff" + lines.map((r) => r.map(csvCell).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${(c.name || "portal-page").replace(/[^\w.-]+/g, "_").slice(0, 50)}${c.ext_batch_id ? `_${c.ext_batch_id}` : ""}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function CaptureView({ id, onClose }) {
  const [c, setC] = useState(null);
  useEffect(() => {
    setC(null);
    if (id) api.get(`/portal-sync/captures/${id}`).then((r) => setC(r.data)).catch((e) => { toast.error(formatError(e)); onClose(); });
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Dialog open={!!id} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-5xl w-[95vw] max-h-[88vh] flex flex-col" data-testid="ps-capture-view">
        <DialogTitle className="text-base font-bold">{c ? c.name : "Loading…"}</DialogTitle>
        <DialogDescription className="text-xs text-[var(--muted)]">
          {c ? `${PORTAL_LABEL[c.portal] || c.portal} · ${c.account_label || ""} · ${c.title}${c.ext_batch_id ? ` · Portal batch ${c.ext_batch_id}` : ""} · last read ${when(c.last_seen_at)}` : ""}
        </DialogDescription>
        {c && (
          <div className="overflow-auto space-y-4">
            {c.kind === "details" && c.headers.length > 0 && (
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-x-6 gap-y-3" data-testid="ps-capture-fields">
                {c.headers.map((h, i) => (
                  <div key={`${h}-${i}`} className="border-b border-slate-100 pb-1.5">
                    <div className="text-[11px] uppercase tracking-wider text-[var(--muted)]">{h}</div>
                    <div className="text-sm font-medium break-words">{c.rows[0]?.[i] || "—"}</div>
                  </div>
                ))}
              </div>
            )}
            {c.kind === "table" && (
              <table className="w-full text-xs border border-[var(--border)]" data-testid="ps-capture-table">
                <thead className="bg-slate-50 sticky top-0">
                  <tr>{c.headers.map((h, i) => <th key={`${h}-${i}`} className="text-left font-semibold px-2 py-1.5 border-b border-[var(--border)] whitespace-nowrap">{h}</th>)}</tr>
                </thead>
                <tbody>
                  {c.rows.map((r, ri) => (
                    <tr key={ri} className="border-b border-slate-100">{r.map((v, ci) => <td key={ci} className="px-2 py-1.5 align-top">{v}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            )}
            {c.text && (
              <details className="text-xs" open={c.headers.length === 0} data-testid="ps-capture-text">
                <summary className="cursor-pointer font-semibold">Everything written on the page</summary>
                <pre className="whitespace-pre-wrap bg-slate-50 border border-[var(--border)] p-3 mt-2 font-sans">{c.text}</pre>
              </details>
            )}
          </div>
        )}
        {c && (
          <div className="flex justify-end gap-2 pt-2">
            {c.headers.length > 0 && <Button variant="outline" className="rounded-none gap-1" onClick={() => downloadCsv(c)} data-testid="ps-capture-download"><Download size={14} /> Download (Excel / CSV)</Button>}
            <Button className="brand-btn rounded-none" onClick={onClose} data-testid="ps-capture-close">Close</Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

// Portal screens kept exactly as they were read, for data Mashara has no module for yet.
export function CapturesTab({ onChanged, refreshKey }) {
  const [rows, setRows] = useState([]);
  const [total, setTotal] = useState(0);
  const [portal, setPortal] = useState("all");
  const [q, setQ] = useState("");
  const [skip, setSkip] = useState(0);
  const [viewId, setViewId] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = { skip, limit: PAGE };
      if (portal !== "all") params.portal = portal;
      if (q.trim()) params.q = q.trim();
      const r = await api.get("/portal-sync/captures", { params });
      setRows(r.data.rows); setTotal(r.data.total);
    } catch (e) { toast.error(formatError(e)); } finally { setLoading(false); }
  }, [skip, portal, q]);

  useEffect(() => { load(); }, [load, refreshKey]);

  const remove = async (c) => {
    if (!window.confirm(`Remove the saved page "${c.name}"? The portal itself is not changed.`)) return;
    try { await api.delete(`/portal-sync/captures/${c.id}`); toast.success("Saved page removed."); await load(); onChanged(); }
    catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-3" data-testid="ps-captures-tab">
      <p className="text-xs text-[var(--muted)] max-w-4xl">
        Portal screens that Mashara has no module for are kept here exactly as they were read. They are for viewing and download only;
        nothing in Mashara changes because of them. Reading the same screen again updates its entry instead of adding a new one.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <Select value={portal} onValueChange={(v) => { setPortal(v); setSkip(0); }}>
          <SelectTrigger className="rounded-none h-9 w-40" data-testid="ps-captures-portal"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All portals</SelectItem>
            {Object.entries(PORTAL_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
          </SelectContent>
        </Select>
        <div className="relative">
          <Search size={13} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => { setQ(e.target.value); setSkip(0); }} placeholder="Page, batch ID or account" className="rounded-none h-9 pl-7 w-64" data-testid="ps-captures-search" />
        </div>
        <span className="text-xs text-[var(--muted)] ml-auto" data-testid="ps-captures-total">{total} saved page(s)</span>
      </div>

      <div className="swiss-card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-[11px] uppercase tracking-wider text-[var(--muted)]">
            <tr>
              <th className="px-3 py-2">What was read</th><th className="px-3 py-2">Portal page</th><th className="px-3 py-2">Portal / account</th>
              <th className="px-3 py-2">Portal batch</th><th className="px-3 py-2">Size</th><th className="px-3 py-2">Last read</th><th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id} className="border-t border-[var(--border)]" data-testid={`ps-capture-row-${c.id}`}>
                <td className="px-3 py-2 font-medium max-w-[280px] truncate" title={c.name}>{c.name}</td>
                <td className="px-3 py-2 max-w-[240px] truncate text-[var(--muted)]" title={c.url}>{c.title}</td>
                <td className="px-3 py-2 whitespace-nowrap">{PORTAL_LABEL[c.portal] || c.portal}<span className="text-[var(--muted)]"> · {c.account_label}</span></td>
                <td className="px-3 py-2 font-mono text-xs">{c.ext_batch_id || "—"}</td>
                <td className="px-3 py-2 whitespace-nowrap text-xs">{c.kind === "details" ? `${c.headers.length} field(s)` : `${c.n_rows} row(s) × ${c.headers.length}`}</td>
                <td className="px-3 py-2 whitespace-nowrap text-xs">{when(c.last_seen_at)}</td>
                <td className="px-3 py-2 whitespace-nowrap text-right">
                  <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 mr-1" onClick={() => setViewId(c.id)} data-testid={`ps-capture-open-${c.id}`}><Eye size={12} /> View</Button>
                  <Button size="icon" variant="ghost" className="h-7 w-7 text-red-600" onClick={() => remove(c)} title="Remove" data-testid={`ps-capture-delete-${c.id}`}><Trash2 size={13} /></Button>
                </td>
              </tr>
            ))}
            {!loading && rows.length === 0 && (
              <tr><td colSpan={7} className="px-3 py-8 text-center text-sm text-[var(--muted)]" data-testid="ps-captures-empty">
                No page has been saved yet. Open the portal window and browse — tables that Mashara has no module for appear here.
              </td></tr>
            )}
          </tbody>
        </table>
      </div>

      {total > PAGE && (
        <div className="flex items-center justify-end gap-2 text-xs">
          <Button size="sm" variant="outline" className="rounded-none h-7" disabled={skip === 0} onClick={() => setSkip(Math.max(0, skip - PAGE))} data-testid="ps-captures-prev">Previous</Button>
          <span>{skip + 1}–{Math.min(skip + PAGE, total)} of {total}</span>
          <Button size="sm" variant="outline" className="rounded-none h-7" disabled={skip + PAGE >= total} onClick={() => setSkip(skip + PAGE)} data-testid="ps-captures-next">Next</Button>
        </div>
      )}
      <CaptureView id={viewId} onClose={() => setViewId(null)} />
    </div>
  );
}
