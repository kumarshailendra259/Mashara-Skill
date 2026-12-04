import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Trash2 } from "lucide-react";
import { PORTAL_THEME, fmtWhen, pill } from "./importshared";

export function RulesTab({ meta, onChanged }) {
  const [profiles, setProfiles] = useState([]);
  const [links, setLinks] = useState([]);
  const [priority, setPriority] = useState([]);
  const [auto, setAuto] = useState([]);
  const [mode, setMode] = useState("auto");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [p, l] = await Promise.all([api.get("/portal-import/profiles"), api.get("/portal-import/master-links")]);
      setProfiles(p.data); setLinks(l.data);
    } catch (e) { toast.error(formatError(e)); }
  }, []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    setPriority(meta?.settings?.portal_priority || ["jsdms", "sidh", "sankalp"]);
    setAuto(meta?.settings?.auto_approve_reports || []);
    setMode(meta?.settings?.import_mode || "auto");
  }, [meta]);

  const saveSettings = async () => {
    setBusy(true);
    try {
      await api.put("/portal-import/settings", { portal_priority: priority, field_priority: meta?.settings?.field_priority || {}, auto_approve_reports: auto, import_mode: mode });
      toast.success("Import settings saved.");
      onChanged?.();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const remove = async (path, id, label) => {
    try { await api.delete(`/portal-import/${path}/${id}`); toast.success(`${label} removed.`); load(); }
    catch (e) { toast.error(formatError(e)); }
  };

  const lowRisk = (meta?.reports || []).filter((r) => !r.financial && r.key !== "jsdms_bg");

  return (
    <div className="space-y-5" data-testid="pi-rules-tab">
      <div>
        <h3 className="font-heading text-lg font-bold">Saved mapping rules</h3>
        <p className="text-xs text-[var(--muted)] max-w-4xl mb-2">
          Once an administrator confirms how a portal's columns line up with Mashara, that layout is remembered per portal,
          per report and per column arrangement. The next upload of the same layout is recognised with no questions asked.
        </p>
        <div className="swiss-card overflow-x-auto">
          <table className="text-xs w-full min-w-max">
            <thead className="bg-gray-50 border-b border-[var(--border)]">
              <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px]"><th>Rule</th><th>Portal</th><th>Report</th><th>Columns mapped</th><th>Format version</th><th>Confirmed by</th><th /></tr>
            </thead>
            <tbody>
              {profiles.length === 0 && <tr><td colSpan={7} className="p-6 text-center text-[var(--muted)]" data-testid="pi-rules-empty">No mapping rule saved yet. Tick “remember this mapping” the first time you confirm a portal report's columns.</td></tr>}
              {profiles.map((p) => (
                <tr key={p.id} className="border-t border-[var(--border)] [&>td]:p-2" data-testid={`pi-rule-${p.id}`}>
                  <td className="font-semibold">{p.name}</td>
                  <td><span className={`${pill} ${PORTAL_THEME[p.portal]?.soft} ${PORTAL_THEME[p.portal]?.text} ${PORTAL_THEME[p.portal]?.border}`}>{PORTAL_THEME[p.portal]?.label}</span></td>
                  <td>{p.report_label}</td>
                  <td>{p.fields_mapped}</td>
                  <td className="font-mono text-[10px]">{p.format_version}</td>
                  <td>{p.confirmed_by_name}<div className="text-[10px] text-[var(--muted)]">{fmtWhen(p.confirmed_at)}</div></td>
                  <td className="text-right">{meta?.can_configure && <Button size="sm" variant="outline" className="rounded-none h-7 text-red-700 border-red-300" onClick={() => remove("profiles", p.id, "Mapping rule")} data-testid={`pi-rule-del-${p.id}`}><Trash2 size={12} /></Button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div>
        <h3 className="font-heading text-lg font-bold">Confirmed master links</h3>
        <p className="text-xs text-[var(--muted)] max-w-4xl mb-2">
          Portal values an administrator has pointed at a Mashara master record. Every later import reuses these, so the same
          centre, work order or candidate is never created twice.
        </p>
        <div className="swiss-card overflow-x-auto">
          <table className="text-xs w-full min-w-max">
            <thead className="bg-gray-50 border-b border-[var(--border)]">
              <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px]"><th>Type</th><th>Portal</th><th>Portal value</th><th>Mashara record</th><th>Linked by</th><th /></tr>
            </thead>
            <tbody>
              {links.length === 0 && <tr><td colSpan={6} className="p-6 text-center text-[var(--muted)]" data-testid="pi-links-empty">No master link saved yet.</td></tr>}
              {links.map((l) => (
                <tr key={l.id} className="border-t border-[var(--border)] [&>td]:p-2" data-testid={`pi-link-${l.id}`}>
                  <td>{l.kind_label}</td>
                  <td>{l.portal ? PORTAL_THEME[l.portal]?.label || l.portal : "Any"}</td>
                  <td className="font-mono">{l.source_value}</td>
                  <td className="font-semibold">{l.internal_label}</td>
                  <td>{l.created_by_name}<div className="text-[10px] text-[var(--muted)]">{fmtWhen(l.created_at)}</div></td>
                  <td className="text-right">{meta?.can_configure && <Button size="sm" variant="outline" className="rounded-none h-7 text-red-700 border-red-300" onClick={() => remove("master-links", l.id, "Link")} data-testid={`pi-link-del-${l.id}`}><Trash2 size={12} /></Button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {meta?.can_configure && (
        <div className="swiss-card p-4 space-y-3" data-testid="pi-settings">
          <h3 className="font-heading text-lg font-bold">Import settings</h3>
          <div>
            <Label className="overline">What happens after a file is uploaded</Label>
            <div className="grid sm:grid-cols-2 gap-2 mt-1">
              {[["auto", "Save automatically", "Every valid row is written into its module as soon as the file passes validation. Milestone, Payment and Bank Guarantee reports still wait for a person."],
                ["review", "Review before saving", "Nothing is saved until somebody opens the Import Preview and approves it."]].map(([k, t, d]) => (
                <button key={k} onClick={() => setMode(k)} data-testid={`pi-mode-${k}`}
                  className={`text-left border p-2 ${mode === k ? "border-[var(--brand)] bg-[var(--brand-soft)]" : "border-[var(--border)] bg-white"}`}>
                  <div className="text-xs font-semibold">{t}</div>
                  <div className="text-[11px] text-[var(--muted)] mt-0.5">{d}</div>
                </button>
              ))}
            </div>
          </div>
          <div>
            <Label className="overline">Which portal wins when two portals disagree</Label>
            <div className="flex flex-wrap gap-2 mt-1">
              {[0, 1, 2].map((i) => (
                <Select key={i} value={priority[i] || ""} onValueChange={(v) => setPriority((p) => { const n = [...p]; n[i] = v; return n; })}>
                  <SelectTrigger className="rounded-none w-44 h-8 text-xs" data-testid={`pi-priority-${i}`}><SelectValue placeholder={`Choice ${i + 1}`} /></SelectTrigger>
                  <SelectContent>{Object.entries(PORTAL_THEME).map(([k, th]) => <SelectItem key={k} value={k}>{i + 1}. {th.label}</SelectItem>)}</SelectContent>
                </Select>
              ))}
            </div>
            <p className="text-[11px] text-[var(--muted)] mt-1">A value from a lower-priority portal is never written over one a higher-priority portal already supplied — the row is shown as conflicting for a person to decide.</p>
          </div>
          <div>
            <Label className="overline">In Review mode, still save these reports without asking</Label>
            <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-1 mt-1">
              {lowRisk.map((r) => (
                <label key={r.key} className="flex items-center gap-2 text-xs">
                  <Checkbox checked={auto.includes(r.key)} onCheckedChange={(v) => setAuto((a) => (v ? [...a, r.key] : a.filter((x) => x !== r.key)))} data-testid={`pi-auto-${r.key}`} />
                  {PORTAL_THEME[r.portal]?.label} · {r.label}
                </label>
              ))}
            </div>
            <p className="text-[11px] text-[var(--muted)] mt-1">Milestone, Payment and Bank Guarantee reports always need a person to approve them, and a conflicting or unmatched row is never approved automatically.</p>
          </div>
          <Button className="brand-btn rounded-none" disabled={busy} onClick={saveSettings} data-testid="pi-save-settings">{busy ? "Saving…" : "Save settings"}</Button>
        </div>
      )}
    </div>
  );
}
