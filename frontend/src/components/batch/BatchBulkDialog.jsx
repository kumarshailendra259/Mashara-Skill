import React, { useEffect, useState } from "react";
import { toast } from "sonner";
import { AlertTriangle, CheckCircle2, Download, Upload } from "lucide-react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const HEADERS = ["batch_name", "project", "center", "company", "start_date", "end_date", "total_beneficiaries", "fy_year", "category",
  "job_role", "job_role_hours", "num_candidates", "training_type"];
const SAMPLE = ["Ramgarh-BOCWW-JR12", "BOCWW", "Ramgarh Skill Centre", "Emergent Skills Pvt Ltd", "2026-04-01", "2026-06-30", "30", "2026-27", "I",
  "Electrician", "8", "30", "STT"];

// Create many batches from a CSV / XLSX: check the file first, then create the valid rows.
export default function BatchBulkDialog({ open, onClose, onDone }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (open) { setFile(null); setPreview(null); setResult(null); } }, [open]);

  const template = () => {
    const href = URL.createObjectURL(new Blob([[HEADERS.join(","), SAMPLE.join(",")].join("\n")], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = href; a.download = "batches_bulk_template.csv"; a.click();
    URL.revokeObjectURL(href);
  };
  const check = async () => {
    if (!file) return toast.error("Choose a CSV or XLSX file first");
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await api.post("/batches/bulk-upload", fd, { headers: { "Content-Type": "multipart/form-data" } });
      setPreview(r.data); setResult(null);
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };
  const commit = async () => {
    setBusy(true);
    try {
      const r = await api.post("/batches/bulk-commit", { rows: preview.valid });
      setResult(r.data);
      toast.success(`${r.data.inserted} of ${r.data.total} batches created`);
      onDone();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-4xl max-h-[92vh] overflow-y-auto" data-testid="batch-bulk-dialog">
        <DialogHeader>
          <DialogTitle>Create Batches in Bulk</DialogTitle>
          <DialogDescription>Upload a CSV or XLSX. Every row is checked first; nothing is created until you confirm.</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" onClick={template} className="gap-1 text-xs" data-testid="batch-bulk-template"><Download size={13} /> Download template</Button>
            <input type="file" accept=".csv,.xlsx" onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-xs" data-testid="batch-bulk-file" />
            <Button onClick={check} disabled={!file || busy} className="erp-accent-bg gap-1 text-xs" data-testid="batch-bulk-check"><Upload size={13} /> {busy ? "Checking…" : "Check file"}</Button>
            {preview && !result && (
              <Button onClick={commit} disabled={busy || !preview.valid.length} className="erp-accent-bg gap-1 text-xs ml-auto" data-testid="batch-bulk-commit">
                <CheckCircle2 size={13} /> Create {preview.valid.length} batches
              </Button>
            )}
          </div>

          {preview && (
            <div className="flex flex-wrap gap-2 text-xs font-semibold" data-testid="batch-bulk-counts">
              <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">{preview.counts.total_parsed} rows read</span>
              <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">{preview.counts.valid} valid</span>
              {preview.counts.errors > 0 && <span className="px-2 py-0.5 rounded-full bg-red-100 text-red-800 inline-flex items-center gap-1"><AlertTriangle size={11} /> {preview.counts.errors} with errors</span>}
            </div>
          )}

          {preview?.errors?.length > 0 && (
            <ul className="rounded-lg border border-red-200 bg-red-50 p-3 max-h-52 overflow-y-auto text-xs text-red-800 space-y-1" data-testid="batch-bulk-errors">
              {preview.errors.map((e, i) => <li key={i}><b>Row {e.row}:</b> {(e.reasons || []).join(" · ")} <i>({e.data?.batch_name || "—"})</i></li>)}
            </ul>
          )}

          {preview?.valid?.length > 0 && !result && (
            <div className="overflow-auto rounded-lg border border-slate-200 max-h-80">
              <table className="w-full text-xs">
                <thead className="bg-slate-50 sticky top-0">
                  <tr className="[&>th]:px-2 [&>th]:py-1.5 [&>th]:text-left [&>th]:text-[10px] [&>th]:uppercase [&>th]:tracking-wider [&>th]:text-slate-500">
                    <th>Row</th><th>Batch</th><th>Project</th><th>Center</th><th>Capacity</th><th>FY</th><th>Category</th><th>Rate</th><th>Work Order Value</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.valid.slice(0, 100).map((r) => (
                    <tr key={r.row} className="border-t border-slate-100 [&>td]:px-2 [&>td]:py-1.5">
                      <td className="num">{r.row}</td><td className="font-semibold">{r.name}</td><td>{r.project_name || "—"}</td>
                      <td>{r.center_name || "—"}{r.is_lwe && <span className="ml-1 text-amber-700 font-bold">LWE</span>}</td>
                      <td className="num">{r.total_beneficiaries}</td><td>{r.fy_year || "—"}</td><td>{r.category || "—"}</td>
                      <td className="num">{r.final_rate ? `₹${r.final_rate}` : "—"}</td>
                      <td className="num font-bold text-emerald-700">{r.work_order_value ? `₹${Number(r.work_order_value).toLocaleString("en-IN")}` : "—"}</td>
                    </tr>
                  ))}
                  {preview.valid.length > 100 && <tr><td colSpan={9} className="p-2 text-center text-slate-400">… and {preview.valid.length - 100} more</td></tr>}
                </tbody>
              </table>
            </div>
          )}

          {result && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3" data-testid="batch-bulk-result">
              <div className="font-bold text-emerald-800 flex items-center gap-2"><CheckCircle2 size={18} /> {result.inserted} of {result.total} batches created</div>
              {result.failed?.length > 0 && (
                <ul className="mt-2 text-xs text-red-800 space-y-0.5">{result.failed.map((f, i) => <li key={i}>Row {f.row}: {f.reason}</li>)}</ul>
              )}
            </div>
          )}
        </div>
        <DialogFooter><Button variant="outline" onClick={onClose} data-testid="batch-bulk-close">Close</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
