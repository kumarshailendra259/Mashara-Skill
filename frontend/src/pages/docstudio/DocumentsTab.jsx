import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Download, Eye, FileArchive, Search } from "lucide-react";
import { DS, dsDownload, dsOpen, fmtWhen, kb, pill } from "./shared";

export function DocumentsTab({ meta, employers }) {
  const [data, setData] = useState({ rows: [], total: 0 });
  const [q, setQ] = useState("");
  const [employerId, setEmployerId] = useState("");
  const [categoryKey, setCategoryKey] = useState("");
  const [page, setPage] = useState(1);

  const load = useCallback(async () => {
    try {
      setData((await api.get(`${DS}/documents`, {
        params: { q, employer_id: employerId, category_key: categoryKey, page, limit: 25 },
      })).data);
    } catch (e) { toast.error(formatError(e)); }
  }, [q, employerId, categoryKey, page]);

  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t); }, [load, q]);

  const zip = async () => {
    if (!employerId && !categoryKey && !q) return toast.error("Narrow the list down first — pick an employer or a document type.");
    try {
      const r = await api.post(`${DS}/documents/zip`, { employer_id: employerId, category_key: categoryKey });
      dsDownload(`/zips/${r.data.id}/file`, r.data.filename);
      toast.success(`${r.data.documents} document(s) packed.`);
    } catch (e) { toast.error(formatError(e)); }
  };

  const pages = Math.max(1, Math.ceil(data.total / 25));

  return (
    <div className="space-y-3" data-testid="ds-documents-tab">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          <div className="relative">
            <Search size={13} className="absolute left-2 top-2.5 text-[var(--muted)]" />
            <Input value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Candidate name, ID or file"
              className="pl-7 h-8 w-64 rounded-none text-xs" data-testid="ds-docs-search" />
          </div>
          <select value={employerId} onChange={(e) => { setEmployerId(e.target.value); setPage(1); }}
            className="h-8 border border-[var(--border)] text-xs px-2" data-testid="ds-docs-employer">
            <option value="">All employers</option>
            {employers.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
          </select>
          <select value={categoryKey} onChange={(e) => { setCategoryKey(e.target.value); setPage(1); }}
            className="h-8 border border-[var(--border)] text-xs px-2" data-testid="ds-docs-category">
            <option value="">All document types</option>
            {(meta?.categories || []).map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
          </select>
        </div>
        <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={zip} data-testid="ds-docs-zip">
          <FileArchive size={13} /> Download this selection
        </Button>
      </div>

      <div className="swiss-card overflow-x-auto">
        <table className="w-full text-xs" data-testid="ds-docs-table">
          <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-[var(--muted)]">
            <tr>{["Candidate", "Document", "Employer", "Template", "Made", "Size", ""].map((h) => <th key={h} className="px-2 py-2 text-left font-bold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {data.rows.map((d) => (
              <tr key={d.id} className="border-t border-[var(--border)]" data-testid={`ds-doc-${d.id}`}>
                <td className="px-2 py-1.5">{d.candidate_name}<div className="text-[10px] text-[var(--muted)]">{d.candidate_id}</div></td>
                <td className="px-2 py-1.5">{d.category_label}{d.draft && <span className={`${pill} ml-1 bg-amber-50 text-amber-900 border-amber-300`}>Draft</span>}</td>
                <td className="px-2 py-1.5">{d.employer_name}</td>
                <td className="px-2 py-1.5">{d.template_name} <span className="text-[10px] text-[var(--muted)]">v{d.template_version}</span></td>
                <td className="px-2 py-1.5 whitespace-nowrap">{fmtWhen(d.created_at)}</td>
                <td className="px-2 py-1.5">{kb(d.size)}</td>
                <td className="px-2 py-1.5 text-right whitespace-nowrap">
                  <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px] gap-1 mr-1"
                    onClick={() => dsOpen(`/documents/${d.id}/file`)} data-testid={`ds-doc-open-${d.id}`}><Eye size={10} /> View</Button>
                  <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px]"
                    onClick={() => dsDownload(`/documents/${d.id}/file?download=true`, d.file_name)} data-testid={`ds-doc-download-${d.id}`}><Download size={10} /></Button>
                </td>
              </tr>
            ))}
            {!data.rows.length && <tr><td colSpan={7} className="px-3 py-6 text-center text-[var(--muted)]" data-testid="ds-docs-empty">No document matches this search.</td></tr>}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="flex items-center gap-2 text-[11px]">
          <Button size="sm" variant="outline" className="rounded-none h-7" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} data-testid="ds-docs-prev">Previous</Button>
          <span>Page {page} of {pages} · {data.total} documents</span>
          <Button size="sm" variant="outline" className="rounded-none h-7" disabled={page >= pages} onClick={() => setPage((p) => p + 1)} data-testid="ds-docs-next">Next</Button>
        </div>
      )}
    </div>
  );
}
