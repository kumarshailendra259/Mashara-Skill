import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Download, FileSpreadsheet, FolderOpen, RefreshCw, Trash2 } from "lucide-react";
import { IO, MONTHS, fmtWhen, ioDownload, pill } from "./shared";

export function HistoryTab({ onOpen }) {
  const [rows, setRows] = useState([]);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    try { setRows((await api.get(`${IO}/reports`, { params: { status } })).data || []); }
    catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  }, [status]);
  useEffect(() => { load(); }, [load]);

  const drop = async (row) => {
    if (!window.confirm("Delete this draft?")) return;
    try { await api.delete(`${IO}/reports/${row.id}`); load(); }
    catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-3" data-testid="ior-history">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <select value={status} onChange={(e) => setStatus(e.target.value)}
          className="h-8 border border-[var(--border)] text-xs px-2" data-testid="ior-history-filter">
          <option value="">All reports</option>
          <option value="generated">Generated</option>
          <option value="draft">Drafts</option>
        </select>
        <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={load} data-testid="ior-history-refresh">
          <RefreshCw size={13} className={busy ? "animate-spin" : ""} /> Refresh
        </Button>
      </div>

      <div className="swiss-card overflow-x-auto">
        <table className="w-full text-xs" data-testid="ior-history-table">
          <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-[var(--muted)]">
            <tr>{["Report ID", "Centre / Batch", "Month", "Trainees", "Source", "Version",
                  "Generated", "State", ""].map((h) => (
                    <th key={h} className="px-2 py-2 text-left font-bold">{h}</th>))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-t border-[var(--border)]" data-testid={`ior-history-row-${r.id}`}>
                <td className="px-2 py-1.5 whitespace-nowrap">{r.report_no}</td>
                <td className="px-2 py-1.5">{r.config?.center_name || "—"}
                  <div className="text-[10px] text-[var(--muted)]">{r.config?.batch_label || r.batch_id || "—"}</div>
                </td>
                <td className="px-2 py-1.5 whitespace-nowrap">{r.month ? `${MONTHS[r.month - 1]} ${r.year}` : "—"}</td>
                <td className="px-2 py-1.5">{r.candidate_count}</td>
                <td className="px-2 py-1.5 max-w-[160px] truncate">{r.source || "—"}</td>
                <td className="px-2 py-1.5">v{r.version}</td>
                <td className="px-2 py-1.5 whitespace-nowrap">{fmtWhen(r.generated_at || r.created_at)}
                  <div className="text-[10px] text-[var(--muted)]">{r.generated_by_name || r.created_by_name}</div>
                </td>
                <td className="px-2 py-1.5">
                  <span className={`${pill} ${r.status === "generated"
                    ? "bg-emerald-50 text-emerald-800 border-emerald-300"
                    : "bg-amber-50 text-amber-900 border-amber-300"}`}>{r.status}</span>
                  {r.verification_status === "verified" && (
                    <span className={`${pill} ml-1 bg-blue-50 text-blue-800 border-blue-300`}>verified</span>
                  )}
                  {r.config?.demo && <span className={`${pill} ml-1 bg-red-50 text-red-700 border-red-300`}>demo</span>}
                </td>
                <td className="px-2 py-1.5 text-right whitespace-nowrap">
                  <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px] gap-1 mr-1"
                    onClick={() => onOpen(r.id)} data-testid={`ior-history-open-${r.id}`}>
                    <FolderOpen size={10} /> Open
                  </Button>
                  {r.status === "generated" && (
                    <>
                      <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px] gap-1 mr-1"
                        onClick={() => ioDownload(`/reports/${r.id}/pdf?download=true`, r.pdf?.filename)}
                        data-testid={`ior-history-pdf-${r.id}`}><Download size={10} /> PDF</Button>
                      <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px] gap-1"
                        onClick={() => ioDownload(`/reports/${r.id}/excel`, r.xlsx?.filename)}
                        data-testid={`ior-history-excel-${r.id}`}><FileSpreadsheet size={10} /></Button>
                    </>
                  )}
                  {r.status !== "generated" && (
                    <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px] text-red-700"
                      onClick={() => drop(r)} data-testid={`ior-history-del-${r.id}`}><Trash2 size={10} /></Button>
                  )}
                </td>
              </tr>
            ))}
            {!rows.length && (
              <tr><td colSpan={9} className="px-3 py-6 text-center text-[var(--muted)]" data-testid="ior-history-empty">
                No report yet.
              </td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
