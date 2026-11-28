import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Check, X, Search, AlertTriangle, ArrowRight } from "lucide-react";
import { PORTAL_LABEL, pill } from "./status";

const PAGE = 50;

// Portal values next to Mashara's values. Nothing changes in Mashara until an admin approves here.
export function ReviewTab({ onChanged }) {
  const [rows, setRows] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [portal, setPortal] = useState("all");
  const [kind, setKind] = useState("all");
  const [state, setState] = useState("pending");
  const [onlyDiffs, setOnlyDiffs] = useState(false);
  const [q, setQ] = useState("");
  const [skip, setSkip] = useState(0);
  const [sel, setSel] = useState(new Set());
  const [fieldSel, setFieldSel] = useState({});
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = { state, skip, limit: PAGE, only_diffs: onlyDiffs };
      if (portal !== "all") params.portal = portal;
      if (kind !== "all") params.kind = kind;
      if (q.trim()) params.q = q.trim();
      const r = await api.get("/portal-sync/records", { params });
      setRows(r.data.rows); setTotal(r.data.total); setSel(new Set());
    } catch (e) { toast.error(formatError(e)); } finally { setLoading(false); }
  }, [state, skip, onlyDiffs, portal, kind, q]);

  useEffect(() => { load(); }, [load]);

  const chosen = (r) => fieldSel[r.id] ?? r.review.diffs.map((d) => d.field);
  const toggleField = (r, f) => setFieldSel((m) => {
    const cur = new Set(chosen(r));
    if (cur.has(f)) cur.delete(f); else cur.add(f);
    return { ...m, [r.id]: [...cur] };
  });

  const approve = async (ids) => {
    setBusy(true);
    try {
      const fields = {};
      ids.forEach((id) => { if (fieldSel[id]) fields[id] = fieldSel[id]; });
      const r = await api.post("/portal-sync/records/approve", { ids, fields });
      if (r.data.approved) toast.success(`${r.data.approved} record(s) approved and applied.`);
      (r.data.failed || []).slice(0, 4).forEach((f) => toast.error(`${f.ext_key}: ${f.error}`));
      await load(); onChanged();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };
  const reject = async (ids) => {
    setBusy(true);
    try { const r = await api.post("/portal-sync/records/reject", { ids }); toast.success(`${r.data.rejected} record(s) rejected. Mashara's values are kept.`); await load(); onChanged(); }
    catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const allIds = rows.map((r) => r.id);
  const allOn = allIds.length > 0 && allIds.every((id) => sel.has(id));
  const actionable = state === "pending";

  return (
    <div className="space-y-3" data-testid="ps-review-tab">
      <div className="flex flex-wrap items-end gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={13} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => { setQ(e.target.value); setSkip(0); }} placeholder="Search portal ID or name" className="rounded-none pl-7" data-testid="ps-review-search" />
        </div>
        <Select value={state} onValueChange={(v) => { setState(v); setSkip(0); }}>
          <SelectTrigger className="rounded-none w-44" data-testid="ps-review-state"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="pending">Awaiting review</SelectItem>
            <SelectItem value="no_change">Matched, no difference</SelectItem>
            <SelectItem value="rejected">Rejected</SelectItem>
          </SelectContent>
        </Select>
        <Select value={portal} onValueChange={(v) => { setPortal(v); setSkip(0); }}>
          <SelectTrigger className="rounded-none w-36" data-testid="ps-review-portal"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">All portals</SelectItem>{Object.entries(PORTAL_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
        </Select>
        <Select value={kind} onValueChange={(v) => { setKind(v); setSkip(0); }}>
          <SelectTrigger className="rounded-none w-36" data-testid="ps-review-kind"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">Batches & candidates</SelectItem><SelectItem value="batch">Batches</SelectItem><SelectItem value="candidate">Candidates</SelectItem></SelectContent>
        </Select>
        <label className="flex items-center gap-1.5 text-xs h-9 cursor-pointer"><Checkbox checked={onlyDiffs} onCheckedChange={(v) => { setOnlyDiffs(!!v); setSkip(0); }} data-testid="ps-review-only-diffs" /> Only with differences</label>
      </div>

      {actionable && (
        <div className="flex items-center gap-2 bg-slate-50 border border-[var(--border)] px-3 py-2 text-xs" data-testid="ps-review-bulkbar">
          <label className="flex items-center gap-1.5 cursor-pointer"><Checkbox checked={allOn} onCheckedChange={(v) => setSel(v ? new Set(allIds) : new Set())} data-testid="ps-review-select-all" /> Select all on this page</label>
          <span className="text-[var(--muted)]">{sel.size} selected · {total} awaiting review</span>
          <div className="ml-auto flex gap-2">
            <Button size="sm" className="rounded-none h-7 gap-1 bg-emerald-600 hover:bg-emerald-700 text-white" disabled={busy || !sel.size} onClick={() => approve([...sel])} data-testid="ps-review-bulk-approve"><Check size={12} /> Approve selected</Button>
            <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-red-700" disabled={busy || !sel.size} onClick={() => reject([...sel])} data-testid="ps-review-bulk-reject"><X size={12} /> Reject selected</Button>
          </div>
        </div>
      )}

      {loading && <div className="text-xs text-[var(--muted)] p-4">Loading…</div>}
      {!loading && rows.length === 0 && (
        <div className="swiss-card p-8 text-center text-sm text-[var(--muted)]" data-testid="ps-review-empty">
          {state === "pending" ? "Nothing is waiting for review." : "No records here."}
        </div>
      )}

      <div className="space-y-2">
        {rows.map((r) => {
          const p = r.payload;
          const diffs = r.review.diffs || [];
          const on = chosen(r);
          return (
            <div key={r.id} className="swiss-card" data-testid={`ps-review-row-${r.id}`}>
              <div className="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-[var(--border)] bg-gray-50">
                {actionable && <Checkbox checked={sel.has(r.id)} onCheckedChange={(v) => setSel((s) => { const n = new Set(s); if (v) n.add(r.id); else n.delete(r.id); return n; })} data-testid={`ps-review-check-${r.id}`} />}
                <span className={`${pill} bg-[var(--brand-soft)] text-[var(--brand)] border-[#c7d7ff]`}>{PORTAL_LABEL[r.portal]}</span>
                <span className={`${pill} bg-white text-slate-700 border-slate-300`}>{r.kind}</span>
                <span className="text-xs font-mono font-semibold">{r.ext_key}</span>
                <span className="text-xs">{p.batch_name || p.candidate_name || ""}</span>
                <ArrowRight size={12} className="text-[var(--muted)]" />
                <span className="text-xs font-semibold" data-testid={`ps-review-internal-${r.id}`}>{r.match.internal_label || "Mashara record"}</span>
                <span className="text-[10px] text-[var(--muted)]">matched by {String(r.match.by || "").replace("_", " ")} · {r.account_label}</span>
                {actionable && (
                  <div className="ml-auto flex gap-1.5">
                    <Button size="sm" className="rounded-none h-7 gap-1 bg-emerald-600 hover:bg-emerald-700 text-white" disabled={busy} onClick={() => approve([r.id])} data-testid={`ps-review-approve-${r.id}`}><Check size={12} /> Approve</Button>
                    <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-red-700" disabled={busy} onClick={() => reject([r.id])} data-testid={`ps-review-reject-${r.id}`}><X size={12} /> Reject</Button>
                  </div>
                )}
              </div>
              {diffs.length === 0 ? (
                <div className="px-3 py-2 text-xs text-[var(--muted)]" data-testid={`ps-review-nodiff-${r.id}`}>
                  {state === "pending"
                    ? `No differences. Approving links this record to its ${PORTAL_LABEL[r.portal]} ID so future syncs recognise it.`
                    : state === "rejected" ? "Portal values were rejected; Mashara's values are kept until the portal data changes." : "Portal and Mashara agree."}
                </div>
              ) : (
                <table className="w-full text-xs">
                  <thead>
                    <tr className="[&>th]:px-3 [&>th]:py-1.5 [&>th]:text-left [&>th]:overline [&>th]:text-[10px] border-b border-[var(--border)]">
                      {actionable && <th className="w-8">Apply</th>}<th>Field</th><th>{PORTAL_LABEL[r.portal]} value</th><th>Mashara value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {diffs.map((d) => (
                      <tr key={d.field} className="border-b border-slate-100 last:border-0 [&>td]:px-3 [&>td]:py-1.5" data-testid={`ps-review-diff-${r.id}-${d.field}`}>
                        {actionable && <td><Checkbox checked={on.includes(d.field)} onCheckedChange={() => toggleField(r, d.field)} data-testid={`ps-review-field-${r.id}-${d.field}`} /></td>}
                        <td className="font-semibold">
                          {d.label}
                          {d.affects_milestones && <span className="ml-2 inline-flex items-center gap-1 text-[10px] text-amber-800 bg-amber-50 border border-amber-300 px-1.5 py-0.5" title="Changing this value changes the batch's milestone amounts, exactly as a manual edit would."><AlertTriangle size={10} /> Used in milestone calculation</span>}
                        </td>
                        <td><span className="bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 font-mono">{String(d.portal)}</span></td>
                        <td><span className="bg-red-50 border border-red-200 px-1.5 py-0.5 font-mono">{String(d.mashara) || "(blank)"}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          );
        })}
      </div>

      {total > PAGE && (
        <div className="flex items-center justify-end gap-2 text-xs">
          <span className="text-[var(--muted)]">{skip + 1}–{Math.min(skip + PAGE, total)} of {total}</span>
          <Button size="sm" variant="outline" className="rounded-none h-7" disabled={skip === 0} onClick={() => setSkip(Math.max(0, skip - PAGE))} data-testid="ps-review-prev">Previous</Button>
          <Button size="sm" variant="outline" className="rounded-none h-7" disabled={skip + PAGE >= total} onClick={() => setSkip(skip + PAGE)} data-testid="ps-review-next">Next</Button>
        </div>
      )}
    </div>
  );
}
