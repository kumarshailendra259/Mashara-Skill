import React, { useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { ApprovalDialog, ApprovalBody } from "@/components/ApprovalDialog";
import { toast } from "sonner";
import { Check, X, Bell } from "lucide-react";

const inr = (n) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(n || 0);

const STATE_STYLES = {
  done: "bg-green-100 text-green-700",
  rejected: "bg-red-100 text-red-700",
  current: "bg-[var(--brand)] text-white",
  skipped: "bg-gray-200 text-gray-600",
  pending: "bg-gray-100 text-gray-500",
};
const STATE_ICONS = { done: "✓", rejected: "✗", current: "→", skipped: "⟳", pending: "·" };

/**
 * Reusable approval-workflow timeline modal.
 * Props:
 *   - type: "reimbursement" | "leave" | "transaction"
 *   - requestId: string | null  (null = modal closed)
 *   - onClose: () => void
 *   - canAct: bool (if true, shows Approve/Reject inline at current step)
 *   - onAfterAct: () => void (parent reload after approve/reject/nudge)
 */
export default function ApprovalTimelineModal({ type, requestId, onClose, canAct = false, onAfterAct }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [actOpen, setActOpen] = useState(null);  // "approve" | "reject" | null
  const [remarks, setRemarks] = useState("");
  const [busy, setBusy] = useState(false);

  const reload = async () => {
    if (!requestId) { setData(null); return; }
    setLoading(true);
    try { const r = await api.get(`/approvals/${type}/${requestId}/timeline`); setData(r.data); }
    catch (e) { toast.error(formatError(e)); onClose(); }
    finally { setLoading(false); }
  };

  useEffect(() => { reload(); }, [type, requestId]);

  if (!requestId) return null;

  const submitAct = async () => {
    if (remarks.trim().length < 3) { toast.error("Remarks required (min 3 chars)"); return; }
    setBusy(true);
    try {
      await api.post("/approvals/act", { request_type: type, request_id: requestId, action: actOpen, remarks: remarks.trim() });
      toast.success(actOpen === "approve" ? "Approved" : "Rejected");
      setActOpen(null); setRemarks("");
      onAfterAct?.();
      reload();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const nudge = async () => {
    try {
      await api.post(`/approvals/${type}/${requestId}/nudge`);
      toast.success("Approver nudged");
      onAfterAct?.();
    } catch (e) { toast.error(formatError(e)); }
  };

  return (
    <ApprovalDialog
      open={!!requestId}
      onOpenChange={(o) => { if (!o) { onClose(); setActOpen(null); setRemarks(""); } }}
      size="compact"
      testId="approval-timeline-dialog"
      title="Approval Workflow"
      meta={data && (
        <>
          <span className="border border-slate-300 bg-slate-50 px-1.5 py-0.5 font-mono text-slate-700">ID: {String(requestId).slice(0, 10)}</span>
          <span className="border border-slate-300 bg-slate-50 px-1.5 py-0.5 uppercase text-slate-700">{type}</span>
          <span className="border border-amber-300 bg-amber-50 px-1.5 py-0.5 font-bold uppercase text-amber-900">
            {data.status} · L{data.current_level}/{data.total_levels}
          </span>
          {data.amount ? <span className="num border border-emerald-300 bg-emerald-50 px-1.5 py-0.5 font-bold text-emerald-800">{inr(data.amount)}</span> : null}
        </>
      )}
      footer={data && (
        actOpen ? (
          <div className="space-y-2">
            <div className="overline text-[10px] text-[var(--brand)]">{actOpen === "approve" ? "Approve" : "Reject"} — remarks required (min 3 chars)</div>
            <Textarea value={remarks} onChange={(e) => setRemarks(e.target.value)} placeholder="Enter at least 3 characters…" className="rounded-none resize-none" rows={2} data-testid="timeline-remarks" autoFocus />
            <div className="flex justify-end gap-2">
              <Button size="sm" variant="outline" onClick={() => { setActOpen(null); setRemarks(""); }} className="rounded-none">Cancel</Button>
              <Button size="sm" onClick={submitAct} disabled={busy || remarks.trim().length < 3} className="brand-btn rounded-none" data-testid="timeline-submit">{busy ? "Saving…" : "Submit"}</Button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button size="sm" variant="outline" onClick={onClose} className="rounded-none" data-testid="timeline-close">Close</Button>
            {!["paid", "approved", "rejected"].includes(data.status) && (
              <>
                {canAct && (
                  <>
                    <Button size="sm" variant="outline" onClick={() => setActOpen("reject")} className="rounded-none gap-1 border-red-300 text-[var(--danger)] hover:bg-red-50" data-testid="timeline-reject"><X size={14} /> Reject</Button>
                    <Button size="sm" onClick={() => setActOpen("approve")} className="brand-btn rounded-none gap-1" data-testid="timeline-approve"><Check size={14} /> Approve</Button>
                  </>
                )}
                {!canAct && data.current_level > 0 && (
                  <Button size="sm" variant="outline" onClick={nudge} className="rounded-none gap-1" data-testid="timeline-nudge"><Bell size={14} /> Nudge approver</Button>
                )}
              </>
            )}
          </div>
        )
      )}
    >
      <ApprovalBody>
        {loading || !data ? (
          <div className="overline text-center py-8 text-[var(--muted)]">Loading…</div>
        ) : (
          <ol className="space-y-3">
            {data.timeline.map((s) => (
              <li key={s.level} className="flex items-start gap-3">
                <div className={`w-8 h-8 flex items-center justify-center font-bold shrink-0 ${STATE_STYLES[s.state] || STATE_STYLES.pending}`}>{STATE_ICONS[s.state] || "·"}</div>
                <div className="flex-1 text-sm">
                  <div className="font-medium">L{s.level} — {s.label}</div>
                  <div className="text-[10px] text-[var(--muted)]">
                    {s.state === "current" && "Pending with: "}
                    {s.state === "pending" && "Will go to: "}
                    {s.state === "done" && "Approved by: "}
                    {s.state === "rejected" && "Rejected by: "}
                    {s.history.length > 0
                      ? s.history.map((h) => h.by).join(", ")
                      : (s.approver_names.slice(0, 3).join(", ") + (s.approver_names.length > 3 ? ` +${s.approver_names.length - 3}` : ""))}
                  </div>
                  {s.history.map((h, i) => (
                    <div key={i} className="text-[11px] mt-1 bg-gray-50 border border-[var(--border)] p-1.5">
                      <span className="capitalize font-medium">{h.action}</span> · {new Date(h.at).toLocaleString()}
                      {h.remarks && <div className="text-[var(--muted)] mt-0.5 italic">&ldquo;{h.remarks}&rdquo;</div>}
                    </div>
                  ))}
                </div>
              </li>
            ))}
          </ol>
        )}
      </ApprovalBody>
    </ApprovalDialog>
  );
}
