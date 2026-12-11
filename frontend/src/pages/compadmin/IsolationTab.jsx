import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { RefreshCw, ShieldAlert, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, formatError } from "@/lib/api";

const dt = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");

export default function IsolationTab() {
  const [summary, setSummary] = useState(null);
  const [rows, setRows] = useState([]);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const [s, v] = await Promise.all([api.get("/tenancy/isolation"), api.get("/tenancy/isolation/violations", { params: { limit: 200 } })]);
      setSummary(s.data); setRows(v.data || []);
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const setMode = async (mode) => {
    if (mode === "strict" && !window.confirm("Switch to STRICT? From now on any request for another company's record is rejected with 403. Make sure the mapping review queue is clear first.")) return;
    try {
      await api.post("/tenancy/isolation/mode", { mode });
      toast.success(`Isolation mode: ${mode}`);
      load();
    } catch (e) { toast.error(formatError(e)); }
  };

  const strict = summary?.mode === "strict";

  return (
    <div className="space-y-4" data-testid="isolation-tab">
      <div className={`border p-3 ${strict ? "border-emerald-300 bg-emerald-50" : "border-amber-300 bg-amber-50"}`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2">
            {strict ? <ShieldCheck size={18} className="mt-0.5 text-emerald-700" /> : <ShieldAlert size={18} className="mt-0.5 text-amber-700" />}
            <div>
              <div className="font-heading text-sm font-bold" data-testid="isolation-mode">
                {strict ? "STRICT — cross-company access is blocked" : "REPORT — cross-company access is recorded, not blocked"}
              </div>
              <div className="text-[11px] text-slate-600">
                {strict
                  ? "Any attempt to open another company's record returns 403. Super Admin is never restricted."
                  : "Nothing is blocked yet. Watch this list for a few days, clear the mapping review queue, then switch to strict."}
              </div>
            </div>
          </div>
          <div className="flex gap-2">
            <Button variant="outline" onClick={load} disabled={busy} className="rounded-none gap-1" data-testid="iso-refresh"><RefreshCw size={14} /> Refresh</Button>
            {strict
              ? <Button variant="outline" onClick={() => setMode("report")} className="rounded-none" data-testid="iso-report">Switch to report mode</Button>
              : <Button onClick={() => setMode("strict")} className="brand-btn rounded-none" data-testid="iso-strict">Switch to strict mode</Button>}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[["Attempts recorded", summary?.total ?? 0], ["Blocked", summary?.blocked ?? 0],
          ["Users involved", new Set(rows.map((r) => r.email)).size], ["Modules touched", new Set(rows.map((r) => r.collection)).size]].map(([l, v]) => (
          <div key={l} className="border border-[var(--border)] bg-white p-3">
            <div className="overline text-[10px] text-slate-500">{l}</div>
            <div className="num mt-1 text-2xl font-black text-slate-900">{v}</div>
          </div>
        ))}
      </div>

      <div className="border border-[var(--border)] bg-white overflow-x-auto">
        <table className="w-full text-xs" data-testid="iso-table">
          <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
            <tr>{["When", "User", "Role", "Tried to open", "Their company", "Record's company", "Outcome"].map((h) => <th key={h} className="px-3 py-2 text-left font-bold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={7} className="px-3 py-10 text-center text-slate-400" data-testid="iso-empty">No cross-company access attempts recorded.</td></tr>}
            {rows.map((r) => (
              <tr key={r.id} className="border-t border-[var(--border)]">
                <td className="px-3 py-2 text-[11px]">{dt(r.at)}</td>
                <td className="px-3 py-2">{r.email}</td>
                <td className="px-3 py-2 uppercase text-[10px]">{r.role}</td>
                <td className="px-3 py-2 font-mono text-[11px]">{r.method} {r.collection}/{(r.record_id || "").slice(0, 8)}</td>
                <td className="px-3 py-2 font-mono text-[10px]">{(r.user_company_id || "").slice(0, 8)}</td>
                <td className="px-3 py-2 font-mono text-[10px]">{(r.record_company_id || "").slice(0, 8)}</td>
                <td className="px-3 py-2">
                  <span className={`border px-1.5 py-0.5 text-[10px] font-bold uppercase ${r.blocked ? "border-red-300 bg-red-50 text-red-700" : "border-amber-300 bg-amber-50 text-amber-800"}`}>
                    {r.blocked ? "blocked" : "logged"}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
