import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Checkbox } from "@/components/ui/checkbox";
import { Plus, Save, Trash2 } from "lucide-react";
import { DS, fmtWhen, pill } from "./shared";

export function SettingsTab({ meta, onChanged }) {
  const [s, setS] = useState(null);
  const [cats, setCats] = useState([]);
  const [adding, setAdding] = useState(null);
  const [audit, setAudit] = useState([]);

  const load = useCallback(async () => {
    try {
      const [a, b, c] = await Promise.all([
        api.get(`${DS}/settings`), api.get(`${DS}/categories`), api.get(`${DS}/audit`, { params: { limit: 60 } }),
      ]);
      setS(a.data); setCats(b.data || []); setAudit(c.data || []);
    } catch (e) { toast.error(formatError(e)); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const save = async () => {
    try { setS((await api.put(`${DS}/settings`, s)).data); toast.success("Settings saved."); onChanged && onChanged(); }
    catch (e) { toast.error(formatError(e)); }
  };

  const addCategory = async () => {
    if (!adding.label.trim()) return toast.error("Give the document type a name.");
    try {
      await api.post(`${DS}/categories`, { label: adding.label, financial: adding.financial, fields: [] });
      toast.success("Document type added.");
      setAdding(null); load(); onChanged && onChanged();
    } catch (e) { toast.error(formatError(e)); }
  };

  const toggleCategory = async (c) => {
    try {
      await api.put(`${DS}/categories/${c.id}`, { ...c, status: c.status === "active" ? "inactive" : "active" });
      load(); onChanged && onChanged();
    } catch (e) { toast.error(formatError(e)); }
  };

  const removeCategory = async (c) => {
    if (!window.confirm(`Delete “${c.label}”?`)) return;
    try { await api.delete(`${DS}/categories/${c.id}`); load(); onChanged && onChanged(); }
    catch (e) { toast.error(formatError(e)); }
  };

  if (!s) return <div className="swiss-card p-6 text-sm" data-testid="ds-settings-loading">Loading settings…</div>;

  return (
    <div className="space-y-4" data-testid="ds-settings-tab">
      <div className="grid gap-3 lg:grid-cols-2">
        <div className="swiss-card p-3 space-y-3" data-testid="ds-settings-form">
          <div className="font-heading text-sm font-bold">Studio settings</div>
          <label className="flex items-center justify-between gap-3 text-xs">
            <span>Require approval before anyone can bulk-download a run</span>
            <Switch checked={s.require_approval} onCheckedChange={(v) => setS({ ...s, require_approval: v })} data-testid="ds-set-approval" />
          </label>
          <label className="space-y-1 block text-xs">
            <span className="text-[var(--muted)]">Keep generated files for (days)</span>
            <Input type="number" value={s.retention_days} onChange={(e) => setS({ ...s, retention_days: parseInt(e.target.value || "0", 10) })}
              className="h-8 rounded-none text-xs w-32" data-testid="ds-set-retention" />
          </label>
          <label className="space-y-1 block text-xs">
            <span className="text-[var(--muted)]">File name pattern</span>
            <Input value={s.file_name_pattern} onChange={(e) => setS({ ...s, file_name_pattern: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ds-set-pattern" />
            <span className="text-[10px] text-[var(--muted)]">
              Available: {"{candidate_id} {candidate_name} {employee_id} {employer} {document_type} {salary_month}"}
            </span>
          </label>
          <label className="space-y-1 block text-xs">
            <span className="text-[var(--muted)]">Largest sheet accepted in one run (rows)</span>
            <Input type="number" value={s.max_rows_per_run} onChange={(e) => setS({ ...s, max_rows_per_run: parseInt(e.target.value || "0", 10) })}
              className="h-8 rounded-none text-xs w-32" data-testid="ds-set-maxrows" />
          </label>
          <Button size="sm" className="brand-btn rounded-none gap-1" onClick={save} data-testid="ds-set-save"><Save size={13} /> Save settings</Button>
        </div>

        <div className="swiss-card p-3 space-y-2" data-testid="ds-categories">
          <div className="flex items-center justify-between">
            <div className="font-heading text-sm font-bold">Document types</div>
            <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] gap-1"
              onClick={() => setAdding({ label: "", financial: false })} data-testid="ds-cat-new"><Plus size={11} /> Add</Button>
          </div>
          {adding && (
            <div className="border border-[var(--border)] p-2 space-y-2 text-xs" data-testid="ds-cat-form">
              <Input value={adding.label} onChange={(e) => setAdding({ ...adding, label: e.target.value })}
                placeholder="e.g. Internship Certificate" className="h-8 rounded-none text-xs" data-testid="ds-cat-label" />
              <label className="flex items-center gap-2">
                <Checkbox checked={adding.financial} onCheckedChange={(v) => setAdding({ ...adding, financial: !!v })} data-testid="ds-cat-financial" />
                Carries salary or payment figures (needs employer authorisation)
              </label>
              <div className="flex gap-2">
                <Button size="sm" className="brand-btn rounded-none h-7 text-[11px]" onClick={addCategory} data-testid="ds-cat-save">Add type</Button>
                <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px]" onClick={() => setAdding(null)}>Cancel</Button>
              </div>
            </div>
          )}
          <div className="space-y-1 max-h-72 overflow-auto">
            {cats.map((c) => (
              <div key={c.id} className="flex items-center justify-between gap-2 border border-[var(--border)] p-1.5 text-xs" data-testid={`ds-cat-${c.key}`}>
                <div className="min-w-0">
                  <div className="font-semibold truncate">{c.label}</div>
                  <div className="text-[10px] text-[var(--muted)]">{c.columns?.length || 0} columns · {c.templates} template(s)</div>
                </div>
                <div className="flex items-center gap-1">
                  {c.financial && <span className={`${pill} bg-purple-50 text-purple-800 border-purple-300`}>Money</span>}
                  {c.builtin && <span className={`${pill} bg-slate-100 text-slate-600 border-slate-300`}>Built-in</span>}
                  <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px]" onClick={() => toggleCategory(c)} data-testid={`ds-cat-toggle-${c.key}`}>
                    {c.status === "active" ? "On" : "Off"}
                  </Button>
                  {!c.builtin && (
                    <Button size="sm" variant="outline" className="rounded-none h-6 w-6 p-0 text-red-700" onClick={() => removeCategory(c)} data-testid={`ds-cat-del-${c.key}`}>
                      <Trash2 size={10} />
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="swiss-card p-3 space-y-2" data-testid="ds-audit">
        <div className="font-heading text-sm font-bold">Audit trail</div>
        <div className="max-h-80 overflow-auto border border-[var(--border)]">
          <table className="w-full text-[11px]">
            <thead className="bg-slate-50 sticky top-0">
              <tr>{["When", "Who", "Action", "Detail"].map((h) => <th key={h} className="px-2 py-1.5 text-left font-bold uppercase text-[10px] text-[var(--muted)]">{h}</th>)}</tr>
            </thead>
            <tbody>
              {audit.map((a) => (
                <tr key={a.id} className="border-t border-[var(--border)]" data-testid={`ds-audit-${a.id}`}>
                  <td className="px-2 py-1 whitespace-nowrap">{fmtWhen(a.at)}</td>
                  <td className="px-2 py-1">{a.by_name}<div className="text-[10px] text-[var(--muted)]">{a.by_role}</div></td>
                  <td className="px-2 py-1">{a.action.replace(/_/g, " ")}</td>
                  <td className="px-2 py-1">{a.detail}</td>
                </tr>
              ))}
              {!audit.length && <tr><td colSpan={4} className="px-3 py-4 text-center text-[var(--muted)]" data-testid="ds-audit-empty">Nothing recorded yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
