import React, { useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ClipboardPaste, Download, Plus, Trash2, Upload, Users } from "lucide-react";
import { IO, ioDownload, parsePaste, pill } from "./shared";

const PAGE = 50;

export function CandidateGrid({ rows, setRows, batchId, disabled }) {
  const [paste, setPaste] = useState("");
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState(false);

  const dupes = useMemo(() => {
    const seen = new Map();
    const bad = new Set();
    rows.forEach((r, i) => {
      const key = (r.code || "").trim().toLowerCase();
      if (!key) return;
      if (seen.has(key)) bad.add(i); else seen.set(key, i);
    });
    return bad;
  }, [rows]);
  const incomplete = rows.filter((r) => !r.code?.trim() || !r.name?.trim()).length;

  const addPasted = (text) => {
    const parsed = parsePaste(text);
    if (!parsed.length) return toast.error("Nothing could be read from that text.");
    setRows([...rows, ...parsed]);
    setPaste("");
    toast.success(`${parsed.length} trainee(s) added.`);
  };

  const upload = async (file) => {
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await api.post(`${IO}/candidates/parse`, fd,
        { headers: { "Content-Type": "multipart/form-data" } });
      setRows([...rows, ...r.data.rows.map((x) => ({ code: x.code, name: x.name, absent_days: x.absent_days }))]);
      toast.success(`${r.data.rows.length} trainee(s) read from ${file.name}.`);
      if (r.data.duplicates.length) toast.message(`${r.data.duplicates.length} duplicate code(s) found — they are highlighted.`);
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const importBatch = async () => {
    if (!batchId) return toast.error("Pick an ERP batch in the configuration first.");
    try {
      const r = await api.get(`${IO}/masters/candidates`, { params: { batch_id: batchId } });
      if (!r.data.rows.length) return toast.message("That batch has no enrolled candidate yet.");
      setRows(r.data.rows.map((x) => ({ code: x.code, name: x.name })));
      toast.success(`${r.data.rows.length} trainee(s) imported from the batch.`);
    } catch (e) { toast.error(formatError(e)); }
  };

  const edit = (index, patch) => setRows(rows.map((r, i) => (i === index ? { ...r, ...patch } : r)));
  const remove = (index) => setRows(rows.filter((_, i) => i !== index));
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const view = rows.slice((page - 1) * PAGE, page * PAGE);

  return (
    <div className="swiss-card p-3 space-y-3" data-testid="ior-grid">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="font-heading text-sm font-bold flex items-center gap-1.5">
          <Users size={14} /> 2 · Trainees
          <span className={`${pill} ml-2 bg-slate-100 text-slate-700 border-slate-300`} data-testid="ior-row-count">
            {rows.length} row(s)
          </span>
          {!!dupes.size && <span className={`${pill} bg-red-50 text-red-700 border-red-300`} data-testid="ior-dupe-count">{dupes.size} duplicate code(s)</span>}
          {!!incomplete && <span className={`${pill} bg-amber-50 text-amber-900 border-amber-300`} data-testid="ior-incomplete-count">{incomplete} incomplete</span>}
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Button size="sm" variant="outline" className="rounded-none gap-1" disabled={disabled}
            onClick={importBatch} data-testid="ior-import-batch"><Users size={12} /> Import candidates</Button>
          <label className="inline-flex">
            <Input type="file" accept=".xlsx,.xls,.csv" className="hidden" disabled={disabled}
              onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} data-testid="ior-upload-input" />
            <Button size="sm" variant="outline" className="rounded-none gap-1" disabled={disabled || busy}
              onClick={(e) => e.currentTarget.previousSibling.click()} data-testid="ior-upload">
              <Upload size={12} /> {busy ? "Reading…" : "Excel / CSV"}
            </Button>
          </label>
          <Button size="sm" variant="outline" className="rounded-none gap-1"
            onClick={() => ioDownload("/candidate-template.xlsx", "Mashara_IN_OUT_Candidates.xlsx")}
            data-testid="ior-download-template"><Download size={12} /> Blank sheet</Button>
          <Button size="sm" variant="outline" className="rounded-none gap-1" disabled={disabled}
            onClick={() => setRows([...rows, { code: "", name: "" }])} data-testid="ior-add-row">
            <Plus size={12} /> Add row
          </Button>
          <Button size="sm" variant="outline" className="rounded-none gap-1 text-red-700" disabled={disabled || !rows.length}
            onClick={() => { if (window.confirm("Clear the whole trainee list?")) setRows([]); }}
            data-testid="ior-clear-rows"><Trash2 size={12} /> Clear</Button>
        </div>
      </div>

      <div className="space-y-1">
        <div className="text-[11px] text-[var(--muted)] flex items-center gap-1">
          <ClipboardPaste size={12} /> Copy the Beneficiary Code and Name columns in Excel and paste them here
        </div>
        <Textarea value={paste} disabled={disabled} rows={2} placeholder={"BC-0001\tRamesh Kumar\nBC-0002\tSita Devi"}
          onChange={(e) => setPaste(e.target.value)}
          onPaste={(e) => { const t = e.clipboardData.getData("text"); if (t) { e.preventDefault(); addPasted(t); } }}
          className="rounded-none text-xs font-mono" data-testid="ior-paste" />
        {!!paste.trim() && (
          <Button size="sm" className="brand-btn rounded-none gap-1" onClick={() => addPasted(paste)} data-testid="ior-paste-add">
            Add pasted rows
          </Button>
        )}
      </div>

      <div className="border border-[var(--border)] max-h-96 overflow-auto">
        <table className="w-full text-[11px]" data-testid="ior-grid-table">
          <thead className="bg-slate-50 sticky top-0">
            <tr>{["Sr. No.", "Beneficiary Code", "Name of Trainees", "Absent days", ""].map((h) => (
              <th key={h} className="px-2 py-1.5 text-left font-bold uppercase text-[10px] text-[var(--muted)]">{h}</th>))}
            </tr>
          </thead>
          <tbody>
            {view.map((row, i) => {
              const index = (page - 1) * PAGE + i;
              const dup = dupes.has(index);
              return (
                <tr key={index} className={`border-t border-[var(--border)] ${dup ? "bg-red-50" : ""}`} data-testid={`ior-row-${index}`}>
                  <td className="px-2 py-1 w-14">{index + 1}</td>
                  <td className="px-2 py-1 w-44">
                    <Input value={row.code || ""} disabled={disabled} onChange={(e) => edit(index, { code: e.target.value })}
                      className="h-6 rounded-none text-[11px] px-1" data-testid={`ior-code-${index}`} />
                  </td>
                  <td className="px-2 py-1">
                    <Input value={row.name || ""} disabled={disabled} onChange={(e) => edit(index, { name: e.target.value })}
                      className="h-6 rounded-none text-[11px] px-1" data-testid={`ior-name-${index}`} />
                  </td>
                  <td className="px-2 py-1 w-24">
                    <Input type="number" min="0" value={row.absent_days ?? ""} disabled={disabled}
                      placeholder="default" onChange={(e) => edit(index, { absent_days: e.target.value === "" ? null : Number(e.target.value) })}
                      className="h-6 rounded-none text-[11px] px-1" data-testid={`ior-absent-${index}`} />
                  </td>
                  <td className="px-2 py-1 w-10 text-right">
                    <button type="button" disabled={disabled} onClick={() => remove(index)} className="text-red-700"
                      data-testid={`ior-remove-${index}`}><Trash2 size={11} /></button>
                  </td>
                </tr>
              );
            })}
            {!rows.length && (
              <tr><td colSpan={5} className="px-3 py-6 text-center text-[var(--muted)]" data-testid="ior-grid-empty">
                No trainee yet — paste from Excel, upload a sheet, or import the batch.
              </td></tr>
            )}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="flex items-center gap-2 text-[11px]">
          <Button size="sm" variant="outline" className="rounded-none h-7" disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)} data-testid="ior-grid-prev">Previous</Button>
          <span>Page {page} of {pages}</span>
          <Button size="sm" variant="outline" className="rounded-none h-7" disabled={page >= pages}
            onClick={() => setPage((p) => p + 1)} data-testid="ior-grid-next">Next</Button>
        </div>
      )}
    </div>
  );
}
