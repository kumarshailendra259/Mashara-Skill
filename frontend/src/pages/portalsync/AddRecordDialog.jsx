import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Plus } from "lucide-react";

const BLANK = "__blank__";

function MasterPicker({ kind, portal, value, onChange, testid }) {
  const [opts, setOpts] = useState([]);
  const [q, setQ] = useState("");
  useEffect(() => {
    const t = setTimeout(() => {
      api.get("/portal-import/pending/options", { params: { kind, q, portal } })
        .then((r) => setOpts(r.data)).catch(() => setOpts([]));
    }, 250);
    return () => clearTimeout(t);
  }, [kind, portal, q]);
  return (
    <div className="space-y-1">
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search…" className="rounded-none h-7 text-xs" data-testid={`${testid}-search`} />
      <select className="w-full border border-[var(--border)] h-8 text-xs px-1 bg-white" value={value || BLANK}
        onChange={(e) => onChange(e.target.value === BLANK ? "" : e.target.value)} data-testid={testid}>
        <option value={BLANK}>— choose —</option>
        {opts.map((o) => <option key={o.id} value={o.sub || o.id}>{o.label}{o.sub ? ` · ${o.sub}` : ""}</option>)}
      </select>
    </div>
  );
}

export function AddRecordDialog({ jobId, report, prefill, onClose, onDone }) {
  const [vals, setVals] = useState({});
  const [busy, setBusy] = useState(false);
  const [showAll, setShowAll] = useState(false);
  useEffect(() => { setVals({ ...(prefill || {}) }); setShowAll(false); }, [prefill, report?.key]);

  const fields = useMemo(() => (report?.fields || []).filter((f) => showAll || f.required || prefill?.[f.key] !== undefined || ["loi_number", "issue_date", "expiry_date", "work_order_value", "status"].includes(f.key)), [report, showAll, prefill]);
  if (!report) return null;

  const set = (k, v) => setVals((o) => ({ ...o, [k]: v }));
  const save = async () => {
    setBusy(true);
    try {
      const r = await api.post(`/portal-import/jobs/${jobId}/rows/add`, { report_key: report.key, data: vals });
      const st = r.data.row?.status;
      toast[st === "invalid" || st === "pending_mapping" ? "warning" : "success"](
        st === "new" || st === "update" ? `Added to this import. ${r.data.cleared} waiting row(s) cleared.`
          : `Added, but the row still needs attention (${st}).`);
      onDone?.(r.data); onClose();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="pi-add-record-dialog">
        <DialogHeader>
          <DialogTitle>Add {report.label} to this import</DialogTitle>
          <DialogDescription>
            Nothing is saved to {report.module} yet — this row joins the preview, and the rows waiting on it
            are re-checked straight away. Approve the import to save them together.
          </DialogDescription>
        </DialogHeader>
        <div className="grid sm:grid-cols-2 gap-3">
          {fields.map((f) => (
            <div key={f.key}>
              <Label className="overline">{f.label}{f.required && <span className="text-red-600"> *</span>}</Label>
              {f.master ? (
                <MasterPicker kind={f.master} portal={report.portal} value={vals[f.key] || ""} onChange={(v) => set(f.key, v)} testid={`pi-add-${f.key}`} />
              ) : f.enum?.length ? (
                <select className="w-full border border-[var(--border)] h-8 text-xs px-1 bg-white" value={vals[f.key] || BLANK}
                  onChange={(e) => set(f.key, e.target.value === BLANK ? "" : e.target.value)} data-testid={`pi-add-${f.key}`}>
                  <option value={BLANK}>— choose —</option>
                  {f.enum.map((o) => <option key={o} value={o}>{o}</option>)}
                </select>
              ) : (
                <Input type={f.type === "date" ? "date" : ["int", "decimal"].includes(f.type) ? "number" : "text"}
                  value={vals[f.key] ?? ""} onChange={(e) => set(f.key, e.target.value)} placeholder={f.example || ""}
                  className="rounded-none h-8 text-xs" data-testid={`pi-add-${f.key}`} />
              )}
            </div>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button className="brand-btn rounded-none gap-1" disabled={busy} onClick={save} data-testid="pi-add-record-save"><Plus size={13} /> {busy ? "Adding…" : "Add to import"}</Button>
          <Button variant="outline" className="rounded-none" onClick={() => setShowAll((v) => !v)} data-testid="pi-add-record-toggle">
            {showAll ? "Show only the key columns" : "Show every column"}
          </Button>
          <Button variant="ghost" className="rounded-none" onClick={onClose} data-testid="pi-add-record-cancel">Cancel</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
