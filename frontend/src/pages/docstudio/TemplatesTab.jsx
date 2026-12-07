import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Copy, Eye, FileText, History, LayoutTemplate, Plus, Star, Trash2, Upload } from "lucide-react";
import { DS, dsOpen, fmtWhen, pill } from "./shared";

export function TemplatesTab({ meta, employers, onDesign, onChanged }) {
  const [rows, setRows] = useState([]);
  const [employerId, setEmployerId] = useState("");
  const [categoryKey, setCategoryKey] = useState("");
  const [create, setCreate] = useState(null);
  const [letterheads, setLetterheads] = useState([]);
  const [versionsFor, setVersionsFor] = useState(null);
  const [versions, setVersions] = useState([]);

  const load = useCallback(async () => {
    try {
      setRows((await api.get(`${DS}/templates`, { params: { employer_id: employerId, category_key: categoryKey } })).data || []);
    } catch (e) { toast.error(formatError(e)); }
  }, [employerId, categoryKey]);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!create?.employer_id) return setLetterheads([]);
    api.get(`${DS}/employers/${create.employer_id}/letterheads`).then((r) => setLetterheads(r.data || [])).catch(() => setLetterheads([]));
  }, [create?.employer_id]);

  const doCreate = async () => {
    if (!create.employer_id || !create.category_key || !create.letterhead_id || !create.name.trim())
      return toast.error("Employer, category, letterhead and a name are all needed.");
    try {
      const r = await api.post(`${DS}/templates`, create);
      toast.success("Template created — place the fields on the letterhead.");
      setCreate(null); load(); onChanged && onChanged();
      onDesign(r.data.id);
    } catch (e) { toast.error(formatError(e)); }
  };

  const act = async (t, what) => {
    try {
      if (what === "default") await api.post(`${DS}/templates/${t.id}/default`);
      if (what === "duplicate") await api.post(`${DS}/templates/${t.id}/duplicate`);
      if (what === "publish") await api.post(`${DS}/templates/${t.id}/publish`);
      if (what === "delete") {
        if (!window.confirm(`Delete “${t.name}”?`)) return;
        await api.delete(`${DS}/templates/${t.id}`);
      }
      toast.success("Done.");
      load(); onChanged && onChanged();
    } catch (e) { toast.error(formatError(e)); }
  };

  const openVersions = async (t) => {
    setVersionsFor(t);
    try { setVersions((await api.get(`${DS}/templates/${t.id}/versions`)).data || []); }
    catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-4" data-testid="ds-templates-tab">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          <select value={employerId} onChange={(e) => setEmployerId(e.target.value)}
            className="h-8 border border-[var(--border)] text-xs px-2" data-testid="ds-tpl-filter-employer">
            <option value="">All employers</option>
            {employers.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
          </select>
          <select value={categoryKey} onChange={(e) => setCategoryKey(e.target.value)}
            className="h-8 border border-[var(--border)] text-xs px-2" data-testid="ds-tpl-filter-category">
            <option value="">All document types</option>
            {(meta?.categories || []).map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
          </select>
        </div>
        <Button size="sm" className="brand-btn rounded-none gap-1"
          onClick={() => setCreate({ employer_id: employers[0]?.id || "", category_key: meta?.categories?.[0]?.key || "", name: "", letterhead_id: "" })}
          data-testid="ds-tpl-new"><Plus size={13} /> New template</Button>
      </div>

      <div className="grid gap-3 lg:grid-cols-2 xl:grid-cols-3">
        {rows.map((t) => (
          <div key={t.id} className="swiss-card p-3 space-y-2" data-testid={`ds-tpl-${t.id}`}>
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="font-heading text-base font-bold truncate flex items-center gap-1.5">
                  <LayoutTemplate size={14} className="text-blue-700 shrink-0" /> {t.name}
                </div>
                <div className="text-[11px] text-[var(--muted)] truncate">{t.employer_name} · {t.category_label}</div>
              </div>
              <div className="flex flex-col items-end gap-1">
                <span className={`${pill} ${t.status === "published" ? "bg-emerald-50 text-emerald-800 border-emerald-300" : "bg-amber-50 text-amber-900 border-amber-300"}`}>
                  {t.status === "published" ? `v${t.version}` : "Draft"}
                </span>
                {t.is_default && <span className={`${pill} bg-blue-50 text-blue-800 border-blue-300`}>Default</span>}
              </div>
            </div>
            <div className="text-[11px] text-[var(--muted)]">
              {t.placeholder_count} field(s) placed · {t.pages?.length || 1} page(s) · {t.documents} document(s) issued
              <div>Updated {fmtWhen(t.updated_at || t.created_at)}</div>
            </div>
            <div className="flex flex-wrap gap-1.5 pt-1">
              <Button size="sm" className="brand-btn rounded-none h-7 text-[11px] gap-1" onClick={() => onDesign(t.id)} data-testid={`ds-tpl-design-${t.id}`}>
                <LayoutTemplate size={11} /> Design
              </Button>
              <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] gap-1" onClick={() => dsOpen(`/templates/${t.id}/preview.pdf`)} data-testid={`ds-tpl-preview-${t.id}`}>
                <Eye size={11} /> Preview
              </Button>
              {t.status !== "published" && (
                <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] gap-1" onClick={() => act(t, "publish")} data-testid={`ds-tpl-publish-${t.id}`}>
                  <Upload size={11} /> Publish
                </Button>
              )}
              {t.status === "published" && !t.is_default && (
                <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] gap-1" onClick={() => act(t, "default")} data-testid={`ds-tpl-default-${t.id}`}>
                  <Star size={11} /> Make default
                </Button>
              )}
              <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] gap-1" onClick={() => act(t, "duplicate")} data-testid={`ds-tpl-copy-${t.id}`}><Copy size={11} /></Button>
              <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] gap-1" onClick={() => openVersions(t)} data-testid={`ds-tpl-versions-${t.id}`}><History size={11} /></Button>
              <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] text-red-700" onClick={() => act(t, "delete")} data-testid={`ds-tpl-delete-${t.id}`}><Trash2 size={11} /></Button>
            </div>
          </div>
        ))}
        {!rows.length && (
          <div className="swiss-card p-6 text-sm text-[var(--muted)]" data-testid="ds-templates-empty">
            No template yet. Upload an employer's blank letterhead first, then create a template on it.
          </div>
        )}
      </div>

      <Dialog open={!!create} onOpenChange={(o) => !o && setCreate(null)}>
        <DialogContent className="max-w-lg rounded-none" data-testid="ds-tpl-dialog">
          <DialogHeader><DialogTitle className="font-heading">New template</DialogTitle></DialogHeader>
          {create && (
            <div className="space-y-3 text-xs">
              <label className="space-y-1 block">
                <span className="text-[var(--muted)]">Employer</span>
                <select value={create.employer_id} onChange={(e) => setCreate({ ...create, employer_id: e.target.value, letterhead_id: "" })}
                  className="h-8 w-full border border-[var(--border)] px-2" data-testid="ds-tpl-employer">
                  <option value="">Choose…</option>
                  {employers.filter((e) => e.status === "active").map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
                </select>
              </label>
              <label className="space-y-1 block">
                <span className="text-[var(--muted)]">Blank letterhead</span>
                <select value={create.letterhead_id} onChange={(e) => setCreate({ ...create, letterhead_id: e.target.value })}
                  className="h-8 w-full border border-[var(--border)] px-2" data-testid="ds-tpl-letterhead">
                  <option value="">Choose…</option>
                  {letterheads.map((l) => <option key={l.id} value={l.id}>{l.name} ({l.page_count} page)</option>)}
                </select>
                {!letterheads.length && create.employer_id && (
                  <span className="text-[11px] text-amber-700 flex items-center gap-1"><FileText size={11} /> Upload this employer's letterhead in the Employers tab first.</span>
                )}
              </label>
              <label className="space-y-1 block">
                <span className="text-[var(--muted)]">Document type</span>
                <select value={create.category_key} onChange={(e) => setCreate({ ...create, category_key: e.target.value })}
                  className="h-8 w-full border border-[var(--border)] px-2" data-testid="ds-tpl-category">
                  {(meta?.categories || []).filter((c) => c.status === "active").map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
                </select>
              </label>
              <label className="space-y-1 block">
                <span className="text-[var(--muted)]">Template name</span>
                <Input value={create.name} onChange={(e) => setCreate({ ...create, name: e.target.value })}
                  placeholder="e.g. Offer Letter A4" className="h-8 rounded-none" data-testid="ds-tpl-name" />
              </label>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => setCreate(null)}>Cancel</Button>
            <Button className="brand-btn rounded-none" onClick={doCreate} data-testid="ds-tpl-create">Create and design</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!versionsFor} onOpenChange={(o) => !o && setVersionsFor(null)}>
        <DialogContent className="max-w-lg rounded-none" data-testid="ds-tpl-versions-dialog">
          <DialogHeader><DialogTitle className="font-heading">{versionsFor?.name} — published versions</DialogTitle></DialogHeader>
          <div className="space-y-1 text-xs max-h-72 overflow-auto">
            {versions.map((v) => (
              <div key={v.id} className="border border-[var(--border)] p-2" data-testid={`ds-tpl-version-${v.version}`}>
                <b>Version {v.version}</b> · {(v.placeholders || []).length} field(s) · {fmtWhen(v.snapshot_at)} by {v.snapshot_by_name}
              </div>
            ))}
            {!versions.length && <div className="text-[var(--muted)]">This template has not been published yet.</div>}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
