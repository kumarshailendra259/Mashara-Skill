import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Building2, FileUp, Plus, RefreshCw, Search, Trash2, Pencil, FileText, Archive } from "lucide-react";
import { DS, pill, fmtWhen, kb } from "./shared";

const BLANK = {
  employer_code: "", name: "", address: "", city: "", state: "", pincode: "",
  contact_person: "", contact_email: "", contact_phone: "", signatory_name: "",
  signatory_designation: "", gstin: "", status: "active",
};

export function EmployersTab({ onChanged }) {
  const [rows, setRows] = useState([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState(null);
  const [sheetFor, setSheetFor] = useState(null);

  const load = useCallback(async () => {
    setBusy(true);
    try { setRows((await api.get(`${DS}/employers`, { params: { q } })).data || []); }
    catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  }, [q]);

  useEffect(() => { const t = setTimeout(load, q ? 350 : 0); return () => clearTimeout(t); }, [load, q]);

  const save = async () => {
    if (!form.employer_code.trim() || !form.name.trim()) return toast.error("Employer ID and name are both needed.");
    try {
      if (form.id) await api.put(`${DS}/employers/${form.id}`, form);
      else await api.post(`${DS}/employers`, form);
      toast.success(form.id ? "Employer updated." : "Employer added.");
      setForm(null); load(); onChanged && onChanged();
    } catch (e) { toast.error(formatError(e)); }
  };

  const archive = async (row) => {
    if (!window.confirm(`Archive ${row.name}? Its templates, letterheads and issued documents are kept.`)) return;
    try {
      await api.delete(`${DS}/employers/${row.id}`);
      toast.success(`${row.name} archived.`);
      load(); onChanged && onChanged();
    } catch (e) { toast.error(formatError(e)); }
  };

  const toggleStatus = async (row) => {
    try {
      await api.put(`${DS}/employers/${row.id}`, { ...row, status: row.status === "active" ? "inactive" : "active" });
      load(); onChanged && onChanged();
    } catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-4" data-testid="ds-employers-tab">
      <div className="flex flex-wrap items-center gap-2 justify-between">
        <div className="relative">
          <Search size={13} className="absolute left-2 top-2.5 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search employer, ID or contact"
            className="pl-7 h-8 w-72 rounded-none text-xs" data-testid="ds-employer-search" />
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" className="rounded-none gap-1" onClick={load} data-testid="ds-employer-refresh">
            <RefreshCw size={13} className={busy ? "animate-spin" : ""} /> Refresh
          </Button>
          <Button size="sm" className="brand-btn rounded-none gap-1" onClick={() => setForm({ ...BLANK })} data-testid="ds-employer-new">
            <Plus size={13} /> New employer
          </Button>
        </div>
      </div>

      <p className="text-xs text-[var(--muted)] max-w-4xl">
        This list belongs to Documents Studio alone. It is separate from the ERP Company Master, so adding an employer
        here never touches your companies, centres, candidates or payroll.
      </p>

      <div className="grid gap-3 lg:grid-cols-2 xl:grid-cols-3">
        {rows.map((e) => (
          <div key={e.id} className="swiss-card p-3 space-y-2" data-testid={`ds-employer-${e.employer_code}`}>
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="font-heading text-base font-bold truncate flex items-center gap-1.5">
                  <Building2 size={14} className="text-blue-700 shrink-0" /> {e.name}
                </div>
                <div className="text-[11px] text-[var(--muted)]">{e.employer_code}{e.city ? ` · ${e.city}` : ""}</div>
              </div>
              <span className={`${pill} ${e.status === "active" ? "bg-emerald-50 text-emerald-800 border-emerald-300"
                : e.status === "archived" ? "bg-slate-100 text-slate-500 border-slate-300"
                  : "bg-amber-50 text-amber-900 border-amber-300"}`}>{e.status}</span>
            </div>
            <div className="text-[11px] text-[var(--muted)] space-y-0.5">
              {e.contact_person && <div>{e.contact_person}{e.contact_phone ? ` · ${e.contact_phone}` : ""}</div>}
              <div>{e.letterheads || 0} letterhead(s) · {e.templates || 0} published template(s)</div>
            </div>
            <div className="flex flex-wrap gap-1.5 pt-1">
              <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] gap-1"
                onClick={() => setSheetFor(e)} data-testid={`ds-employer-sheets-${e.employer_code}`}>
                <FileText size={11} /> Letterheads
              </Button>
              <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] gap-1"
                onClick={() => setForm(e)} data-testid={`ds-employer-edit-${e.employer_code}`}>
                <Pencil size={11} /> Edit
              </Button>
              <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px]"
                onClick={() => toggleStatus(e)} data-testid={`ds-employer-toggle-${e.employer_code}`}>
                {e.status === "active" ? "Deactivate" : "Activate"}
              </Button>
              <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] gap-1 text-red-700"
                onClick={() => archive(e)} data-testid={`ds-employer-archive-${e.employer_code}`}>
                <Archive size={11} /> Archive
              </Button>
            </div>
          </div>
        ))}
        {!rows.length && !busy && (
          <div className="swiss-card p-6 text-sm text-[var(--muted)]" data-testid="ds-employers-empty">
            No employers yet. Add the first one, then upload its blank letterhead PDF.
          </div>
        )}
      </div>

      <Dialog open={!!form} onOpenChange={(o) => !o && setForm(null)}>
        <DialogContent className="max-w-2xl rounded-none" data-testid="ds-employer-dialog">
          <DialogHeader><DialogTitle className="font-heading">{form?.id ? "Edit employer" : "New employer"}</DialogTitle></DialogHeader>
          {form && (
            <div className="grid gap-3 sm:grid-cols-2 text-xs">
              {[["employer_code", "Employer ID *"], ["name", "Employer name *"], ["address", "Address"],
                ["city", "City"], ["state", "State"], ["pincode", "PIN code"],
                ["contact_person", "Contact person"], ["contact_phone", "Contact phone"],
                ["contact_email", "Contact email"], ["signatory_name", "Authorised signatory"],
                ["signatory_designation", "Signatory designation"], ["gstin", "GSTIN"]].map(([k, label]) => (
                  <label key={k} className="space-y-1">
                    <span className="text-[var(--muted)]">{label}</span>
                    <Input value={form[k] || ""} onChange={(ev) => setForm({ ...form, [k]: ev.target.value })}
                      className="h-8 rounded-none text-xs" data-testid={`ds-employer-f-${k}`} />
                  </label>
                ))}
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => setForm(null)}>Cancel</Button>
            <Button className="brand-btn rounded-none" onClick={save} data-testid="ds-employer-save">Save employer</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <LetterheadDialog employer={sheetFor} onClose={() => { setSheetFor(null); load(); }} />
    </div>
  );
}

function LetterheadDialog({ employer, onClose }) {
  const [rows, setRows] = useState([]);
  const [file, setFile] = useState(null);
  const [name, setName] = useState("");
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!employer) return;
    try { setRows((await api.get(`${DS}/employers/${employer.id}/letterheads`)).data || []); }
    catch (e) { toast.error(formatError(e)); }
  }, [employer]);
  useEffect(() => { load(); }, [load]);

  const upload = async () => {
    if (!file) return toast.error("Choose the employer's blank letterhead PDF.");
    if (!ok) return toast.error("Tick the confirmation that you are authorised to use this letterhead.");
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file); fd.append("name", name || file.name); fd.append("authorised", "true");
      await api.post(`${DS}/employers/${employer.id}/letterheads`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Letterhead stored. You can now design a template on it.");
      setFile(null); setName(""); setOk(false); load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const remove = async (row) => {
    if (!window.confirm(`Delete “${row.name}”?`)) return;
    try { await api.delete(`${DS}/letterheads/${row.id}`); load(); }
    catch (e) { toast.error(formatError(e)); }
  };

  return (
    <Dialog open={!!employer} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl rounded-none" data-testid="ds-letterhead-dialog">
        <DialogHeader><DialogTitle className="font-heading">{employer?.name} — blank letterheads</DialogTitle></DialogHeader>
        <div className="space-y-3">
          <div className="border border-[var(--border)] p-3 space-y-2 bg-[var(--soft,#F8FAFC)]">
            <div className="grid gap-2 sm:grid-cols-2">
              <label className="space-y-1 text-xs">
                <span className="text-[var(--muted)]">Blank letterhead PDF (the employer's own printed paper)</span>
                <Input type="file" accept="application/pdf" onChange={(e) => setFile(e.target.files?.[0] || null)}
                  className="h-8 rounded-none text-xs" data-testid="ds-letterhead-file" />
              </label>
              <label className="space-y-1 text-xs">
                <span className="text-[var(--muted)]">Name it</span>
                <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. A4 printed letterhead"
                  className="h-8 rounded-none text-xs" data-testid="ds-letterhead-name" />
              </label>
            </div>
            <label className="flex items-start gap-2 text-xs">
              <Checkbox checked={ok} onCheckedChange={(v) => setOk(!!v)} data-testid="ds-letterhead-authorised" />
              <span>I confirm {employer?.name} has authorised Mashara to print documents on this letterhead.</span>
            </label>
            <Button size="sm" className="brand-btn rounded-none gap-1" disabled={busy} onClick={upload} data-testid="ds-letterhead-upload">
              <FileUp size={13} /> {busy ? "Uploading…" : "Upload letterhead"}
            </Button>
          </div>

          <div className="space-y-2 max-h-64 overflow-auto">
            {rows.map((l) => (
              <div key={l.id} className="flex items-center justify-between gap-2 border border-[var(--border)] p-2 text-xs" data-testid={`ds-letterhead-row-${l.id}`}>
                <div>
                  <div className="font-semibold">{l.name}</div>
                  <div className="text-[11px] text-[var(--muted)]">
                    {l.page_count} page(s) · {kb(l.size)} · uploaded {fmtWhen(l.created_at)} by {l.created_by_name}
                  </div>
                </div>
                <div className="flex gap-1">
                  <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px]"
                    onClick={() => window.open(`${process.env.REACT_APP_BACKEND_URL}/api/docstudio/letterheads/${l.id}/page/1.png?zoom=1.5`, "_blank", "noopener")}
                    data-testid={`ds-letterhead-view-${l.id}`}>View</Button>
                  <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] text-red-700"
                    onClick={() => remove(l)} data-testid={`ds-letterhead-del-${l.id}`}><Trash2 size={11} /></Button>
                </div>
              </div>
            ))}
            {!rows.length && <div className="text-xs text-[var(--muted)]" data-testid="ds-letterhead-empty">No letterhead uploaded for this employer yet.</div>}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
