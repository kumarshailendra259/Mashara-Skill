import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { toast } from "sonner";

export const MISSING_LABEL = {
  any: "Missing FY or Work Order",
  fy: "Missing FY",
  wo: "Missing Work Order",
  placeholder: "Placeholder Work Order",
};

const ROWS = [
  ["missing_fy", "Financial Year missing", "fy"],
  ["missing_wo", "Work Order missing", "wo"],
  ["placeholder_wo", "On a placeholder (DEMO) Work Order", "placeholder"],
];
const WHY = [
  ["wo_auto", "center has exactly one real Work Order — can be filled automatically"],
  ["wo_choose", "center has more than one Work Order — choose by hand"],
  ["wo_no_master", "center has no real Work Order in the master yet"],
  ["wo_no_center", "transaction has no center — set the center first"],
];

// Review of older transactions without a Financial Year / Work Order, with an audited automatic fill.
export function MappingReview({ open, onClose, onChanged, onShow }) {
  const [sum, setSum] = useState(null);
  const [preview, setPreview] = useState(null);
  const [log, setLog] = useState([]);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [s, p, a] = await Promise.all([
        api.get("/transactions/mapping/summary"),
        api.post("/transactions/mapping/auto", { apply: false }),
        api.get("/transactions/mapping/audit", { params: { limit: 15 } }),
      ]);
      setSum(s.data); setPreview(p.data); setLog(a.data || []);
    } catch (e) { toast.error(formatError(e)); }
  }, []);
  useEffect(() => { if (open) { setSum(null); load(); } }, [open, load]);

  const fillable = (preview?.fy_filled || 0) + (preview?.wo_filled || 0);
  const apply = async () => {
    if (!window.confirm(`Fill Financial Year on ${preview.fy_filled} and Work Order on ${preview.wo_filled} transaction(s)? Every change is recorded. Amounts and statuses are not touched.`)) return;
    setBusy(true);
    try {
      const { data } = await api.post("/transactions/mapping/auto", { apply: true });
      toast.success(`Filled: FY on ${data.fy_filled}, Work Order on ${data.wo_filled}`);
      await load(); onChanged();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-lg max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="mapping-review-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading tracking-tight">Financial Year / Work Order Review</DialogTitle>
          <DialogDescription>Older transactions that are not yet mapped. Nothing is deleted or duplicated; only the Financial Year and Work Order fields are filled.</DialogDescription>
        </DialogHeader>
        {!sum ? <div className="py-10 text-center text-sm text-slate-400">Checking transactions…</div> : (
          <div className="space-y-4 text-sm">
            <div className="border border-slate-200 rounded-lg divide-y divide-slate-100">
              {ROWS.map(([key, label, filter]) => (
                <div key={key} className="flex items-center justify-between px-3 py-2">
                  <span>{label}</span>
                  <span className="flex items-center gap-3">
                    <b className="num" data-testid={`mapping-count-${key}`}>{sum[key]}</b>
                    <Button size="sm" variant="outline" className="rounded-lg h-7" disabled={!sum[key]} onClick={() => onShow(filter)} data-testid={`mapping-show-${filter}`}>Show in list</Button>
                  </span>
                </div>
              ))}
            </div>
            <div>
              <div className="overline text-[10px] text-slate-400 mb-1">Why the Work Order is missing</div>
              <ul className="text-xs text-slate-600 space-y-1">
                {WHY.map(([key, label]) => <li key={key} data-testid={`mapping-why-${key}`}><b className="num">{sum[key]}</b> — {label}</li>)}
              </ul>
            </div>
            <div className="bg-slate-50 border border-slate-200 rounded-lg px-3 py-3" data-testid="mapping-auto-box">
              <div className="font-medium text-slate-800">Automatic fill</div>
              <div className="text-xs text-slate-600 mt-1">
                Financial Year from the transaction date: <b data-testid="mapping-auto-fy">{preview?.fy_filled ?? 0}</b>
                {preview?.fy_unreadable_date ? ` (${preview.fy_unreadable_date} have a date that cannot be read)` : ""} · Work Order where there is only one choice: <b data-testid="mapping-auto-wo">{preview?.wo_filled ?? 0}</b>
              </div>
              <Button onClick={apply} disabled={busy || !fillable} className="brand-btn rounded-lg mt-2 h-8" data-testid="mapping-auto-apply">{busy ? "Filling…" : "Fill these now"}</Button>
            </div>
            <div className="text-xs text-slate-500">For the rest: use “Show in list”, tick the rows, then <b>Assign</b> to set the Work Order or Financial Year in bulk.</div>
            {log.length > 0 && (
              <div>
                <div className="overline text-[10px] text-slate-400 mb-1">Latest mapping changes</div>
                <ul className="text-[11px] text-slate-600 space-y-0.5 max-h-32 overflow-y-auto" data-testid="mapping-audit-list">
                  {log.map((x) => <li key={x.id}>{String(x.at).slice(0, 16).replace("T", " ")} · {x.by_name} · {x.field === "financial_year" ? "FY" : "Work Order"}: {x.old || "—"} → {x.new} ({x.mode})</li>)}
                </ul>
              </div>
            )}
          </div>
        )}
        <DialogFooter><Button variant="outline" onClick={onClose} className="rounded-lg" data-testid="mapping-review-close">Close</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
