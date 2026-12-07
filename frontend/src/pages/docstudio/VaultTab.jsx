import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Eye, Lock, Search, ShieldAlert, Trash2, Upload } from "lucide-react";
import { DS, dsOpen, fmtWhen, kb, pill } from "./shared";

const TYPES = ["aadhaar", "pan", "bank_statement", "passbook", "marksheet", "certificate",
  "agreement", "other"];
const LABEL = {
  aadhaar: "Aadhaar", pan: "PAN", bank_statement: "Bank statement", passbook: "Passbook",
  marksheet: "Marksheet", certificate: "Certificate", agreement: "Agreement", other: "Other",
};

export function VaultTab() {
  const [rows, setRows] = useState([]);
  const [q, setQ] = useState("");
  const [docType, setDocType] = useState("");
  const [form, setForm] = useState({ person_key: "", person_name: "", doc_type: "aadhaar", file: null });
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try { setRows((await api.get(`${DS}/vault`, { params: { q, doc_type: docType } })).data || []); }
    catch (e) { toast.error(formatError(e)); }
  }, [q, docType]);
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t); }, [load, q]);

  const upload = async () => {
    if (!form.file || !form.person_key.trim()) return toast.error("Choose a file and give the candidate or employee ID it belongs to.");
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", form.file); fd.append("person_key", form.person_key);
      fd.append("person_name", form.person_name); fd.append("doc_type", form.doc_type);
      await api.post(`${DS}/vault`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Stored privately. Only Studio admins of your company can open it.");
      setForm({ person_key: "", person_name: "", doc_type: form.doc_type, file: null });
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const remove = async (row) => {
    if (!window.confirm(`Delete the stored ${LABEL[row.doc_type] || row.doc_type} of ${row.person_key}?`)) return;
    try { await api.delete(`${DS}/vault/${row.id}`); load(); }
    catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-3" data-testid="ds-vault-tab">
      <div className="border-l-4 border-red-500 bg-red-50 p-3 text-xs flex gap-2" data-testid="ds-vault-warning">
        <ShieldAlert size={16} className="shrink-0 mt-0.5 text-red-700" />
        <span>
          <b>Genuine originals only.</b> Mashara never creates or edits an Aadhaar, PAN, bank statement or any other identity
          or banking record. This vault only keeps the real documents a candidate has given you, so they can be found again.
          Every view and download is written to the audit trail.
        </span>
      </div>

      <div className="swiss-card p-3 space-y-2">
        <div className="font-heading text-sm font-bold flex items-center gap-1.5"><Lock size={14} /> Store an original document</div>
        <div className="grid gap-2 sm:grid-cols-4 text-xs">
          <label className="space-y-1">
            <span className="text-[var(--muted)]">Candidate / employee ID</span>
            <Input value={form.person_key} onChange={(e) => setForm({ ...form, person_key: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ds-vault-key" />
          </label>
          <label className="space-y-1">
            <span className="text-[var(--muted)]">Person's name</span>
            <Input value={form.person_name} onChange={(e) => setForm({ ...form, person_name: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ds-vault-person" />
          </label>
          <label className="space-y-1">
            <span className="text-[var(--muted)]">Document</span>
            <select value={form.doc_type} onChange={(e) => setForm({ ...form, doc_type: e.target.value })}
              className="h-8 w-full border border-[var(--border)] px-2" data-testid="ds-vault-type">
              {TYPES.map((t) => <option key={t} value={t}>{LABEL[t]}</option>)}
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-[var(--muted)]">File</span>
            <Input type="file" onChange={(e) => setForm({ ...form, file: e.target.files?.[0] || null })}
              className="h-8 rounded-none text-xs" data-testid="ds-vault-file" />
          </label>
        </div>
        <Button size="sm" className="brand-btn rounded-none gap-1" disabled={busy} onClick={upload} data-testid="ds-vault-upload">
          <Upload size={13} /> {busy ? "Storing…" : "Store privately"}
        </Button>
      </div>

      <div className="flex flex-wrap gap-2">
        <div className="relative">
          <Search size={13} className="absolute left-2 top-2.5 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by ID, name or file"
            className="pl-7 h-8 w-64 rounded-none text-xs" data-testid="ds-vault-search" />
        </div>
        <select value={docType} onChange={(e) => setDocType(e.target.value)}
          className="h-8 border border-[var(--border)] text-xs px-2" data-testid="ds-vault-filter">
          <option value="">All documents</option>
          {TYPES.map((t) => <option key={t} value={t}>{LABEL[t]}</option>)}
        </select>
      </div>

      <div className="swiss-card overflow-x-auto">
        <table className="w-full text-xs" data-testid="ds-vault-table">
          <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-[var(--muted)]">
            <tr>{["Person", "Document", "File", "Stored", "Opened", ""].map((h) => <th key={h} className="px-2 py-2 text-left font-bold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-t border-[var(--border)]" data-testid={`ds-vault-row-${r.id}`}>
                <td className="px-2 py-1.5">{r.person_name || "—"}<div className="text-[10px] text-[var(--muted)]">{r.person_key}</div></td>
                <td className="px-2 py-1.5"><span className={`${pill} bg-slate-100 text-slate-700 border-slate-300`}>{LABEL[r.doc_type] || r.doc_type}</span></td>
                <td className="px-2 py-1.5 max-w-[220px] truncate">{r.filename} <span className="text-[10px] text-[var(--muted)]">{kb(r.size)}</span></td>
                <td className="px-2 py-1.5 whitespace-nowrap">{fmtWhen(r.created_at)}<div className="text-[10px] text-[var(--muted)]">{r.created_by_name}</div></td>
                <td className="px-2 py-1.5">{r.views || 0}×</td>
                <td className="px-2 py-1.5 text-right whitespace-nowrap">
                  <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px] gap-1 mr-1"
                    onClick={() => dsOpen(`/vault/${r.id}/file`)} data-testid={`ds-vault-view-${r.id}`}><Eye size={10} /> Open</Button>
                  <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px] text-red-700"
                    onClick={() => remove(r)} data-testid={`ds-vault-del-${r.id}`}><Trash2 size={10} /></Button>
                </td>
              </tr>
            ))}
            {!rows.length && <tr><td colSpan={6} className="px-3 py-6 text-center text-[var(--muted)]" data-testid="ds-vault-empty">Nothing stored yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
