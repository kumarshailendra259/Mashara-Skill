import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { CreateMasterPanel } from "./CreateMasterPanel";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Link2, RefreshCw, Search, SkipForward } from "lucide-react";
import { PORTAL_THEME, pill } from "./importshared";

const OPTIONAL = new Set(["job_role", "partner", "state", "district", "status", "fy", "company", "project"]);

export function PickDialog({ group, onClose, onDone }) {
  const [q, setQ] = useState("");
  const [opts, setOpts] = useState([]);
  const [sug, setSug] = useState({ reason: "", suggestions: [] });
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!group) return undefined;
    const t = setTimeout(() => {
      api.get("/portal-import/pending/options", { params: { kind: group.kind, q, portal: group.portal } })
        .then((r) => setOpts(r.data)).catch(() => setOpts([]));
    }, 250);
    return () => clearTimeout(t);
  }, [group, q]);
  useEffect(() => {
    setSug({ reason: "", suggestions: [] });
    if (!group) return;
    api.get("/portal-import/pending/suggest", { params: { kind: group.kind, value: group.value, portal: group.portal } })
      .then((r) => setSug(r.data)).catch(() => {});
  }, [group]);
  const link = async (id) => {
    setBusy(true);
    try {
      const r = await api.post("/portal-import/pending/link", { kind: group.kind, source_value: group.value, internal_id: id, portal: group.portal });
      toast.success(`Linked to ${r.data.linked}. ${r.data.cleared} waiting row(s) cleared.`);
      onDone(); onClose();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open={!!group} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl" data-testid="pi-pending-dialog">
        <DialogHeader>
          <DialogTitle>Link {group?.kind_label} “{group?.value}”</DialogTitle>
          <DialogDescription>
            Choose the Mashara record this portal value stands for. {group?.rows} waiting row(s) are re-checked straight away —
            you do not need to upload the file again. No new master record is created here.
          </DialogDescription>
        </DialogHeader>
        <div className="text-xs border-l-4 border-amber-400 bg-amber-50 p-2" data-testid="pi-pending-reason">
          {(sug.reason || group?.reason) === "ambiguous"
            ? "More than one record in your scope answers to this value, so Mashara will not choose for you."
            : "This value matches no record in your master data, so nothing was guessed."}
        </div>
        {sug.suggestions?.length > 0 && (
          <div className="space-y-1" data-testid="pi-pending-suggestions">
            <div className="overline">Close matches — check before you pick one</div>
            <div className="flex flex-wrap gap-1">
              {sug.suggestions.map((o) => (
                <button key={o.id} disabled={busy} onClick={() => link(o.id)} data-testid={`pi-pending-suggest-${o.id}`}
                  className={`${pill} bg-white hover:bg-[var(--brand-soft)] border-slate-300 disabled:opacity-50`}>
                  {o.label}{o.sub ? ` · ${o.sub}` : ""}{o.score ? ` · ${Math.round(o.score * 100)}%` : ""}
                </button>
              ))}
            </div>
          </div>
        )}
        {["job_role", "project", "center"].includes(group?.kind) && (
          <CreateMasterPanel kind={group.kind} value={group.value} portal={group.portal}
            reportKey={(group.reports || [])[0] || ""} onDone={() => { onDone?.(); onClose(); }} />
        )}
        <div className="relative">
          <Search size={13} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} className="rounded-none pl-7" placeholder="Search by name or ID" data-testid="pi-pending-search" />
        </div>
        <div className="max-h-72 overflow-y-auto border border-[var(--border)]">
          {opts.length === 0 && <div className="p-4 text-xs text-[var(--muted)]">Nothing matches inside the company and centres you are mapped to.</div>}
          {opts.map((o) => (
            <button key={o.id} disabled={busy} onClick={() => link(o.id)} data-testid={`pi-pending-option-${o.id}`}
              className="w-full text-left px-3 py-2 border-b border-slate-100 hover:bg-[var(--brand-soft)] disabled:opacity-50">
              <div className="text-xs font-semibold">{o.label}</div>
              <div className="text-[11px] text-[var(--muted)]">{o.sub}</div>
            </button>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function PendingImportPanel({ onChanged }) {
  const [rows, setRows] = useState([]);
  const [group, setGroup] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try { const r = await api.get("/portal-import/pending"); setRows(r.data.rows); }
    catch (e) { toast.error(formatError(e)); } finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const done = () => { load(); onChanged?.(); };

  const ignore = async (g) => {
    try {
      const r = await api.post("/portal-import/pending/ignore", { kind: g.kind, source_value: g.value, internal_id: "", portal: g.portal });
      toast.success(`Rows will be imported without this value. ${r.data.cleared} row(s) cleared.`);
      done();
    } catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-3" data-testid="pi-pending-panel">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-[var(--muted)] max-w-3xl">
          Values an uploaded report refers to that Mashara could not match on its own. Point each one at an existing record —
          imports never create a master record by themselves. Rows waiting on a parent record (a batch or a work order) clear
          by themselves as soon as that record is imported.
        </p>
        <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={async () => {
          try { const r = await api.post("/portal-import/pending/revalidate", {}); toast.success(`${r.data.checked} row(s) re-checked, ${r.data.cleared} cleared.`); done(); }
          catch (e) { toast.error(formatError(e)); }
        }} data-testid="pi-pending-recheck"><RefreshCw size={13} /> Re-check waiting rows</Button>
      </div>
      <div className="swiss-card overflow-x-auto">
        <table className="text-xs w-full min-w-max">
          <thead className="bg-gray-50 border-b border-[var(--border)]">
            <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px]">
              <th>What is missing</th><th>Portal</th><th>Portal value</th><th>Column</th><th>Rows waiting</th><th>Reports</th><th>Examples</th><th className="text-right">Action</th>
            </tr>
          </thead>
          <tbody>
            {loading && <tr><td colSpan={8} className="p-4 text-center text-[var(--muted)]">Loading…</td></tr>}
            {!loading && rows.length === 0 && <tr><td colSpan={8} className="p-8 text-center text-[var(--muted)]" data-testid="pi-pending-empty">Nothing from an Excel import is waiting to be mapped.</td></tr>}
            {rows.map((g) => (
              <tr key={`${g.kind}-${g.portal}-${g.value}`} className="border-t border-[var(--border)] [&>td]:p-2 align-top" data-testid={`pi-pending-row-${g.kind}-${g.value}`}>
                <td><span className={`${pill} bg-amber-50 text-amber-900 border-amber-300`}>Unmapped {g.kind_label}</span></td>
                <td>{PORTAL_THEME[g.portal]?.label || g.portal}</td>
                <td className="font-mono font-semibold">{g.value}</td>
                <td>{g.field_label}<div className="text-[10px] text-[var(--muted)]">{g.reason === "ambiguous" ? "more than one match" : "no match found"}</div></td>
                <td className="font-semibold">{g.rows}</td>
                <td className="max-w-[200px] whitespace-normal">{g.reports.join(", ")}</td>
                <td className="max-w-[220px] whitespace-normal text-[10px] text-[var(--muted)]">{g.examples.join(" · ")}</td>
                <td className="text-right whitespace-nowrap">
                  <div className="inline-flex gap-1">
                    <Button size="sm" className="brand-btn rounded-none h-7 gap-1 text-[11px]" onClick={() => setGroup(g)} data-testid={`pi-pending-link-${g.value}`}><Link2 size={11} /> Link to existing</Button>
                    {OPTIONAL.has(g.kind) && (
                      <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-[11px]" onClick={() => ignore(g)} data-testid={`pi-pending-ignore-${g.value}`}><SkipForward size={11} /> Import without it</Button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <PickDialog group={group} onClose={() => setGroup(null)} onDone={done} />
    </div>
  );
}
