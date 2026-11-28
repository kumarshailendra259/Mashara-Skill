import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Link2, PlusCircle, Search } from "lucide-react";
import { PORTAL_LABEL, pill } from "./status";

const NONE = "none";
const SUMMARY = [
  ["start_date", "Start"], ["end_date", "End"], ["batch_size", "Size"], ["batch_status", "Status"], ["job_role", "Job role"],
  ["qp_code", "QP"], ["center_name", "Center"], ["gender", "Gender"], ["dob", "DOB"], ["mobile", "Mobile"],
];

function LinkDialog({ rec, onClose, onDone }) {
  const [q, setQ] = useState("");
  const [opts, setOpts] = useState([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!rec) return undefined;
    const t = setTimeout(() => {
      api.get(`/portal-sync/records/${rec.id}/options`, { params: { q } }).then((r) => setOpts(r.data)).catch(() => setOpts([]));
    }, 250);
    return () => clearTimeout(t);
  }, [rec, q]);
  const link = async (id) => {
    setBusy(true);
    try { await api.post(`/portal-sync/records/${rec.id}/link`, { internal_id: id }); toast.success("Linked. Any differences are now in Review."); onDone(); onClose(); }
    catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open={!!rec} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl" data-testid="ps-link-dialog">
        <DialogHeader>
          <DialogTitle>Link to an existing {rec?.kind}</DialogTitle>
          <DialogDescription>{rec && `${PORTAL_LABEL[rec.portal]} ${rec.kind} ${rec.ext_key} · ${rec.payload.batch_name || rec.payload.candidate_name || ""}`}</DialogDescription>
        </DialogHeader>
        <div className="relative">
          <Search size={13} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} className="rounded-none pl-7" placeholder="Search by name or ID" data-testid="ps-link-search" />
        </div>
        <div className="max-h-72 overflow-y-auto border border-[var(--border)]">
          {opts.length === 0 && <div className="p-4 text-xs text-[var(--muted)]">No matching record in the centers this portal account is mapped to.</div>}
          {opts.map((o) => (
            <button key={o.id} disabled={busy || !!o.linked_to} onClick={() => link(o.id)} data-testid={`ps-link-option-${o.id}`}
              className="w-full text-left px-3 py-2 border-b border-slate-100 hover:bg-[var(--brand-soft)] disabled:opacity-50 disabled:hover:bg-white">
              <div className="text-xs font-semibold">{o.label}</div>
              <div className="text-[11px] text-[var(--muted)]">{o.sub}{o.linked_to ? ` · already linked to ${o.linked_to}` : ""}</div>
            </button>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}

function CreateDialog({ rec, onClose, onDone }) {
  const [projects, setProjects] = useState([]);
  const [centers, setCenters] = useState([]);
  const [projectId, setProjectId] = useState("");
  const [centerId, setCenterId] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!rec || rec.kind !== "batch") return;
    api.get("/entities/project").then((r) => setProjects((r.data || []).filter((x) => x.name))).catch(() => {});
    api.get("/entities/center").then((r) => setCenters((r.data || []).filter((x) => x.name))).catch(() => {});
  }, [rec]);
  const create = async () => {
    setBusy(true);
    try {
      await api.post(`/portal-sync/records/${rec.id}/create`, { project_id: projectId || null, center_id: centerId || null });
      toast.success(`New ${rec.kind} created in Mashara and linked.`); onDone(); onClose();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };
  const p = rec?.payload || {};
  return (
    <Dialog open={!!rec} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="ps-create-dialog">
        <DialogHeader>
          <DialogTitle>Create a new {rec?.kind} in Mashara?</DialogTitle>
          <DialogDescription>
            A new {rec?.kind} is created from the portal details below and linked to {rec && PORTAL_LABEL[rec.portal]} ID {rec?.ext_key}. This is recorded in the audit log.
          </DialogDescription>
        </DialogHeader>
        <div className="text-xs border border-[var(--border)] p-3 grid grid-cols-2 gap-x-4 gap-y-1">
          <div><span className="text-[var(--muted)]">Name</span><div className="font-semibold">{p.batch_name || p.candidate_name || rec?.ext_key}</div></div>
          {SUMMARY.filter(([k]) => p[k]).map(([k, l]) => <div key={k}><span className="text-[var(--muted)]">{l}</span><div className="font-semibold">{String(p[k])}</div></div>)}
        </div>
        {rec?.kind === "batch" && (
          <div className="grid grid-cols-2 gap-3">
            {[["Project", projectId, setProjectId, projects, "ps-create-project"], ["Training Center", centerId, setCenterId, centers, "ps-create-center"]].map(([label, val, setVal, list, tid]) => (
              <div key={label}>
                <Label className="overline">{label}</Label>
                <Select value={val || NONE} onValueChange={(v) => setVal(v === NONE ? "" : v)}>
                  <SelectTrigger className="rounded-none" data-testid={tid}><SelectValue /></SelectTrigger>
                  <SelectContent><SelectItem value={NONE}>As mapped on the portal account</SelectItem>{list.map((o) => <SelectItem key={o.id} value={o.id}>{o.name}</SelectItem>)}</SelectContent>
                </Select>
              </div>
            ))}
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" className="rounded-none" onClick={onClose} data-testid="ps-create-cancel">Cancel</Button>
          <Button className="brand-btn rounded-none" disabled={busy} onClick={create} data-testid="ps-create-confirm">{busy ? "Creating…" : `Create ${rec?.kind}`}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// Portal records that could not be matched. Nothing is created automatically.
export function MappingTab({ onChanged }) {
  const [rows, setRows] = useState([]);
  const [total, setTotal] = useState(0);
  const [state, setState] = useState("mapping");
  const [kind, setKind] = useState("all");
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(false);
  const [linkRec, setLinkRec] = useState(null);
  const [createRec, setCreateRec] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = { state, limit: 100 };
      if (kind !== "all") params.kind = kind;
      if (q.trim()) params.q = q.trim();
      const r = await api.get("/portal-sync/records", { params });
      setRows(r.data.rows); setTotal(r.data.total);
    } catch (e) { toast.error(formatError(e)); } finally { setLoading(false); }
  }, [state, kind, q]);
  useEffect(() => { load(); }, [load]);
  const done = () => { load(); onChanged(); };

  const quickLink = async (rec, id) => {
    try { await api.post(`/portal-sync/records/${rec.id}/link`, { internal_id: id }); toast.success("Linked. Any differences are now in Review."); done(); }
    catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-3" data-testid="ps-mapping-tab">
      <div className="flex flex-wrap items-end gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={13} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search portal ID or name" className="rounded-none pl-7" data-testid="ps-mapping-search" />
        </div>
        <Select value={state} onValueChange={setState}>
          <SelectTrigger className="rounded-none w-60" data-testid="ps-mapping-state"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="mapping">Needs mapping</SelectItem>
            <SelectItem value="waiting">Candidates waiting for their batch</SelectItem>
          </SelectContent>
        </Select>
        <Select value={kind} onValueChange={setKind}>
          <SelectTrigger className="rounded-none w-40" data-testid="ps-mapping-kind"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">Batches & candidates</SelectItem><SelectItem value="batch">Batches</SelectItem><SelectItem value="candidate">Candidates</SelectItem></SelectContent>
        </Select>
      </div>
      <p className="text-xs text-[var(--muted)]">
        These were found on a portal but not in Mashara. Link each to an existing record, or approve creating a new one. Map batches first — their candidates follow.
      </p>

      <div className="swiss-card overflow-x-auto">
        <table className="text-xs w-full min-w-max">
          <thead className="bg-gray-50 border-b border-[var(--border)]">
            <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px] [&>th]:whitespace-nowrap">
              <th>Portal</th><th>Type</th><th>Portal ID</th><th>Name</th><th>Portal batch</th><th>Details</th><th>Account</th><th className="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && <tr><td colSpan={8} className="p-4 text-center text-[var(--muted)]">Loading…</td></tr>}
            {!loading && rows.length === 0 && <tr><td colSpan={8} className="p-8 text-center text-[var(--muted)]" data-testid="ps-mapping-empty">Nothing is waiting to be mapped.</td></tr>}
            {rows.map((r) => {
              const p = r.payload;
              return (
                <tr key={r.id} className="border-t border-[var(--border)] [&>td]:p-2 align-top" data-testid={`ps-mapping-row-${r.id}`}>
                  <td><span className={`${pill} bg-[var(--brand-soft)] text-[var(--brand)] border-[#c7d7ff]`}>{PORTAL_LABEL[r.portal]}</span></td>
                  <td className="capitalize">{r.kind}</td>
                  <td className="font-mono font-semibold">{r.ext_key}</td>
                  <td>{p.batch_name || p.candidate_name || "—"}</td>
                  <td className="font-mono">{r.kind === "candidate" ? r.ext_batch_id || "—" : "—"}</td>
                  <td className="max-w-[260px] whitespace-normal text-[11px] text-[var(--muted)]">
                    {SUMMARY.filter(([k]) => p[k]).map(([k, l]) => `${l}: ${p[k]}`).join(" · ") || "—"}
                    {r.match.note && <div className="text-amber-800 mt-0.5">{r.match.note}</div>}
                  </td>
                  <td>{r.account_label}</td>
                  <td className="text-right">
                    {state === "mapping" ? (
                      <div className="inline-flex flex-col items-end gap-1">
                        {(r.match.suggestions || []).map((s) => (
                          <Button key={s.id} size="sm" variant="outline" className="rounded-none h-7 gap-1 text-[11px] border-emerald-300 text-emerald-800" onClick={() => quickLink(r, s.id)} data-testid={`ps-mapping-suggest-${r.id}-${s.id}`}><Link2 size={11} /> Link to {s.label}</Button>
                        ))}
                        <div className="inline-flex gap-1">
                          <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-[11px]" onClick={() => setLinkRec(r)} data-testid={`ps-mapping-link-${r.id}`}><Link2 size={11} /> Link to existing</Button>
                          <Button size="sm" className="brand-btn rounded-none h-7 gap-1 text-[11px]" onClick={() => setCreateRec(r)} data-testid={`ps-mapping-create-${r.id}`}><PlusCircle size={11} /> Create new</Button>
                        </div>
                      </div>
                    ) : <span className="text-[var(--muted)]">Map its batch first</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {total > rows.length && <div className="text-xs text-[var(--muted)]">Showing {rows.length} of {total}. Use search to narrow down.</div>}
      <LinkDialog rec={linkRec} onClose={() => setLinkRec(null)} onDone={done} />
      <CreateDialog rec={createRec} onClose={() => setCreateRec(null)} onDone={done} />
    </div>
  );
}
