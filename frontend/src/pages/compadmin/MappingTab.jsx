import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { RefreshCw, PlayCircle, AlertTriangle, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectTrigger, SelectContent, SelectItem, SelectValue } from "@/components/ui/select";
import { api, formatError } from "@/lib/api";

const dt = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");

export default function MappingTab() {
  const [report, setReport] = useState(null);
  const [runs, setRuns] = useState([]);
  const [queue, setQueue] = useState([]);
  const [companies, setCompanies] = useState([]);
  const [pending, setPending] = useState(0);
  const [busy, setBusy] = useState("");

  const load = useCallback(async () => {
    setBusy("analyze");
    try {
      const [a, r, q, c] = await Promise.all([
        api.get("/tenancy/analyze"),
        api.get("/tenancy/runs"),
        api.get("/tenancy/review", { params: { status: "pending", limit: 300 } }),
        api.get("/entities/company"),
      ]);
      setReport(a.data); setRuns(r.data || []); setQueue(q.data || []); setCompanies(c.data || []);
      try { setPending((await api.get("/tenancy/review/count")).data.pending || 0); } catch { setPending((q.data || []).length); }
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(""); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const apply = async () => {
    if (!window.confirm("Assign company to every record that can be derived from its relationships? Records that cannot be derived go to the review queue. This does not delete or change anything else.")) return;
    setBusy("apply");
    try {
      const r = await api.post("/tenancy/apply", {});
      toast.success(`Mapped ${r.data.mapped_total} records · ${r.data.queued_total} queued for review`);
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(""); }
  };

  const resolveOne = async (item, company_id) => {
    try {
      await api.post(`/tenancy/review/${item.id}/resolve`, { company_id });
      setQueue((qs) => qs.filter((x) => x.id !== item.id));
      toast.success("Record assigned");
    } catch (e) { toast.error(formatError(e)); }
  };

  const t = report?.totals;

  return (
    <div className="space-y-4" data-testid="mapping-tab">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" onClick={load} disabled={!!busy} className="rounded-none gap-1" data-testid="map-refresh">
          <RefreshCw size={14} /> {busy === "analyze" ? "Analysing…" : "Re-run dry analysis"}
        </Button>
        <Button onClick={apply} disabled={!!busy} className="brand-btn rounded-none gap-1" data-testid="map-apply">
          <PlayCircle size={14} /> {busy === "apply" ? "Applying…" : "Apply company mapping"}
        </Button>
      </div>

      {t && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" data-testid="map-totals">
          {[["Records scanned", t.total, "text-slate-900"], ["Already mapped", t.already, "text-emerald-700"],
            ["Can be derived", t.resolvable, "text-[var(--brand)]"], ["Needs review", t.unresolved, "text-amber-700"]].map(([l, v, cls]) => (
            <div key={l} className="border border-[var(--border)] bg-white p-3">
              <div className="overline text-[10px] text-slate-500">{l}</div>
              <div className={`num mt-1 text-2xl font-black ${cls}`}>{v}</div>
            </div>
          ))}
        </div>
      )}

      <div className="border border-[var(--border)] bg-white overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
            <tr>{["Collection", "Total", "Mapped", "Derivable", "Needs review", "Derived from"].map((h) => <th key={h} className="px-3 py-2 text-left font-bold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {(report?.collections || []).map((r) => (
              <tr key={r.collection} className="border-t border-[var(--border)]" data-testid={`map-row-${r.collection}`}>
                <td className="px-3 py-2 font-semibold">{r.collection}</td>
                <td className="num px-3 py-2">{r.total}</td>
                <td className="num px-3 py-2 text-emerald-700">{r.already_mapped}</td>
                <td className="num px-3 py-2 text-[var(--brand)]">{r.resolvable}</td>
                <td className="num px-3 py-2 text-amber-700">{r.unresolved}</td>
                <td className="px-3 py-2 text-[11px] text-slate-500">
                  {Object.entries(r.by_hop || {}).map(([k, v]) => `${k.replace("via_", "")} ${v}`).join(" · ") || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div>
        <div className="overline mb-1 flex items-center gap-1 text-amber-800"><AlertTriangle size={13} /> Review queue — {pending} record(s) with no derivable company{pending > queue.length ? ` · showing latest ${queue.length}` : ""}</div>
        <div className="max-h-[360px] space-y-1 overflow-y-auto border border-[var(--border)] bg-white p-2" data-testid="map-review-queue">
          {queue.length === 0 && <div className="flex items-center gap-1 px-2 py-6 text-xs text-emerald-700"><CheckCircle2 size={14} /> Nothing pending — every record has a company.</div>}
          {queue.map((item) => (
            <div key={item.id} className="flex flex-wrap items-center gap-2 border border-slate-200 px-2 py-1.5 text-xs" data-testid={`review-${item.id}`}>
              <span className="min-w-[110px] font-semibold text-slate-700">{item.collection}</span>
              <span className="min-w-0 flex-1 truncate text-slate-600">{item.label || item.record_id}</span>
              <Select onValueChange={(v) => resolveOne(item, v)}>
                <SelectTrigger className="h-7 w-[220px] rounded-none text-[11px]" data-testid={`review-select-${item.id}`}><SelectValue placeholder="Assign company…" /></SelectTrigger>
                <SelectContent>
                  {companies.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}{c.company_code ? ` (${c.company_code})` : ""}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          ))}
        </div>
      </div>

      <div>
        <div className="overline mb-1 text-slate-600">Migration runs</div>
        <div className="space-y-1 text-xs" data-testid="map-runs">
          {runs.length === 0 && <div className="border border-[var(--border)] bg-white px-2 py-4 text-center text-slate-400">No migration has been applied yet.</div>}
          {runs.map((r) => (
            <div key={r.id} className="border border-[var(--border)] bg-white px-2.5 py-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-slate-800">{r.mapped_total} mapped · {r.queued_total} queued</span>
                <span className="text-[11px] text-slate-500">{dt(r.at)} · {r.by_email}</span>
              </div>
              <div className="text-[11px] text-slate-500">
                {(r.collections || []).filter((c) => c.mapped).map((c) => `${c.collection} ${c.mapped}`).join(" · ")}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
