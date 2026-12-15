import React, { useCallback, useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Download, Send, Undo2 } from "lucide-react";
import { toast } from "sonner";
import { StatusPill, Timeline, inr } from "@/components/hrms/common";

const OUTCOMES = [
  ["no_change", "No change"], ["increment", "Increment"], ["promotion", "Promotion"],
  ["designation_change", "Designation change"], ["bonus", "Bonus only"],
  ["training", "Training recommended"], ["pip", "Performance improvement plan"],
  ["rating_only", "Rating only"],
];

export const AppraisalDetail = ({ id, onClose, onChanged, designations = [] }) => {
  const [row, setRow] = useState(null);
  const [items, setItems] = useState([]);
  const [remarks, setRemarks] = useState("");
  const [rec, setRec] = useState({ recommended_outcome: "increment", recommended_increment_pct: "" });
  const [outcome, setOutcome] = useState({ outcome: "increment", increment_pct: "", increment_amount: "",
    new_monthly_salary: "", new_designation_id: "", final_rating: "", effective_from: "", bonus_amount: "",
    training_requirement: "", pip_notes: "" });
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const r = await api.get(`/hrms/appraisals/${id}`);
      setRow(r.data); setItems(r.data.items || []);
    } catch (e) { toast.error(formatError(e)); onClose(); }
  }, [id, onClose]);
  useEffect(() => { load(); }, [load]);

  const can = row?.can || {};
  const scale = row?.rating_scale || 5;
  const setItem = (kpiId, patch) =>
    setItems((prev) => prev.map((it) => (it.kpi_id === kpiId ? { ...it, ...patch } : it)));

  const act = async (fn, msg) => {
    setBusy(true);
    try { await fn(); toast.success(msg); await load(); onChanged?.(); }
    catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const saveSelf = (submit) => act(() => api.put(`/hrms/appraisals/${id}/self`, {
    items: items.map((i) => ({ kpi_id: i.kpi_id, achieved: i.achieved || "",
      self_rating: i.self_rating === "" || i.self_rating === null ? null : Number(i.self_rating),
      self_remarks: i.self_remarks || "" })),
    overall_remarks: remarks || row?.overall_remarks || "", submit,
  }), submit ? "Self-appraisal submitted" : "Draft saved");

  const managerReview = () => act(() => api.post(`/hrms/appraisals/${id}/manager-review`, {
    items: items.map((i) => ({ kpi_id: i.kpi_id,
      manager_rating: i.manager_rating === "" || i.manager_rating === null ? null : Number(i.manager_rating),
      manager_remarks: i.manager_remarks || "" })),
    remarks, recommended_outcome: rec.recommended_outcome,
    recommended_increment_pct: rec.recommended_increment_pct ? Number(rec.recommended_increment_pct) : null,
  }), "Review submitted to HR");

  const approve = () => act(() => api.post(`/hrms/appraisals/${id}/approve`, {
    outcome: outcome.outcome,
    final_rating: outcome.final_rating ? Number(outcome.final_rating) : null,
    increment_pct: Number(outcome.increment_pct || 0),
    increment_amount: Number(outcome.increment_amount || 0),
    new_monthly_salary: outcome.new_monthly_salary ? Number(outcome.new_monthly_salary) : null,
    new_designation_id: outcome.new_designation_id || null,
    bonus_amount: Number(outcome.bonus_amount || 0),
    training_requirement: outcome.training_requirement, pip_notes: outcome.pip_notes,
    effective_from: outcome.effective_from || null, remarks,
  }), "Appraisal approved");

  const sendBack = () => {
    if (remarks.trim().length < 3) { toast.error("Remarks are required to send an appraisal back"); return; }
    return act(() => api.post(`/hrms/appraisals/${id}/reject`, { remarks }), "Sent back with remarks");
  };

  const editSelf = can.self, editMgr = can.manager_review;
  const totalWeight = useMemo(() => items.reduce((a, b) => a + Number(b.weightage || 0), 0), [items]);

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-5xl max-h-[92vh] overflow-y-auto" data-testid="appraisal-detail">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 flex-wrap">
            <span className="font-mono text-xs">{row?.code}</span>
            <span>{row?.staff_name}</span>
            <StatusPill status={row?.status} label={row?.status_label} testId="appraisal-detail-status" />
          </DialogTitle>
        </DialogHeader>

        {!row ? <div className="py-10 text-center text-sm text-[var(--muted)]">Loading…</div> : (
          <div className="space-y-4">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
              <div><div className="text-[11px] text-[var(--muted)]">Cycle</div>{row.cycle_name || "—"}</div>
              <div><div className="text-[11px] text-[var(--muted)]">Designation</div>{row.designation || "—"}</div>
              <div><div className="text-[11px] text-[var(--muted)]">Self / Manager rating</div>
                {row.self_rating_overall ?? "—"} / {row.manager_rating_overall ?? "—"}</div>
              <div><div className="text-[11px] text-[var(--muted)]">Final rating</div>
                <span className="font-semibold" style={{ color: "var(--mod)" }}>{row.final_rating ?? "—"}</span></div>
            </div>

            {row.last_rejection_remarks && (
              <div className="text-xs p-2 rounded-md bg-rose-50 text-rose-700 border border-rose-200" data-testid="appraisal-sendback-note">
                Sent back: {row.last_rejection_remarks}
              </div>
            )}

            <div className="swiss-card overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>KPI / KRA</TableHead>
                    <TableHead className="text-right">Weight</TableHead>
                    <TableHead>Target</TableHead>
                    <TableHead>Achieved</TableHead>
                    <TableHead className="w-[90px]">Self</TableHead>
                    <TableHead className="w-[90px]">Manager</TableHead>
                    <TableHead>Remarks</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.length === 0 && (
                    <TableRow><TableCell colSpan={7} className="text-center py-6 text-sm text-[var(--muted)]">
                      No KPI mapped — add KPIs to the master and relaunch the cycle.
                    </TableCell></TableRow>
                  )}
                  {items.map((it) => (
                    <TableRow key={it.kpi_id} data-testid={`appraisal-item-${it.kpi_id}`}>
                      <TableCell>
                        <div className="font-medium text-sm">{it.name}</div>
                        <div className="text-[11px] uppercase text-[var(--muted)]">{it.kind}{it.unit ? ` · ${it.unit}` : ""}</div>
                      </TableCell>
                      <TableCell className="text-right">{it.weightage}</TableCell>
                      <TableCell className="text-sm">{it.target || "—"}</TableCell>
                      <TableCell>
                        {editSelf
                          ? <Input className="h-8" value={it.achieved || ""} onChange={(e) => setItem(it.kpi_id, { achieved: e.target.value })}
                              data-testid={`item-achieved-${it.kpi_id}`} />
                          : <span className="text-sm">{it.achieved || "—"}</span>}
                      </TableCell>
                      <TableCell>
                        {editSelf
                          ? <Input className="h-8" type="number" min="0" max={scale} step="0.5" value={it.self_rating ?? ""}
                              onChange={(e) => setItem(it.kpi_id, { self_rating: e.target.value })}
                              data-testid={`item-self-rating-${it.kpi_id}`} />
                          : <span className="text-sm">{it.self_rating ?? "—"}</span>}
                      </TableCell>
                      <TableCell>
                        {editMgr
                          ? <Input className="h-8" type="number" min="0" max={scale} step="0.5" value={it.manager_rating ?? ""}
                              onChange={(e) => setItem(it.kpi_id, { manager_rating: e.target.value })}
                              data-testid={`item-manager-rating-${it.kpi_id}`} />
                          : <span className="text-sm">{it.manager_rating ?? "—"}</span>}
                      </TableCell>
                      <TableCell className="min-w-[180px]">
                        {editSelf && <Input className="h-8" placeholder="Your remarks" value={it.self_remarks || ""}
                          onChange={(e) => setItem(it.kpi_id, { self_remarks: e.target.value })} data-testid={`item-self-remarks-${it.kpi_id}`} />}
                        {editMgr && <Input className="h-8" placeholder="Manager remarks" value={it.manager_remarks || ""}
                          onChange={(e) => setItem(it.kpi_id, { manager_remarks: e.target.value })} data-testid={`item-manager-remarks-${it.kpi_id}`} />}
                        {!editSelf && !editMgr && (
                          <span className="text-xs text-[var(--muted)]">{it.manager_remarks || it.self_remarks || "—"}</span>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              {items.length > 0 && (
                <div className="px-3 py-2 text-[11px] text-[var(--muted)]">Total weightage: {totalWeight}</div>
              )}
            </div>

            {(can.self || can.manager_review || can.hr_review || can.approve || can.acknowledge) && (
              <div className="space-y-3">
                <div>
                  <Label>Remarks</Label>
                  <Textarea rows={2} value={remarks} onChange={(e) => setRemarks(e.target.value)}
                    placeholder="Your remarks for this stage" data-testid="appraisal-remarks" />
                </div>

                {can.manager_review && (
                  <div className="grid md:grid-cols-2 gap-3">
                    <div>
                      <Label>Recommended outcome</Label>
                      <Select value={rec.recommended_outcome} onValueChange={(v) => setRec({ ...rec, recommended_outcome: v })}>
                        <SelectTrigger className="h-9" data-testid="appraisal-rec-outcome"><SelectValue /></SelectTrigger>
                        <SelectContent>{OUTCOMES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent>
                      </Select>
                    </div>
                    <div>
                      <Label>Recommended increment %</Label>
                      <Input type="number" min="0" step="0.5" value={rec.recommended_increment_pct}
                        onChange={(e) => setRec({ ...rec, recommended_increment_pct: e.target.value })}
                        data-testid="appraisal-rec-pct" />
                    </div>
                  </div>
                )}

                {can.approve && (
                  <div className="swiss-card p-3 space-y-3" data-testid="appraisal-approve-form">
                    <div className="grid md:grid-cols-3 gap-3">
                      <div>
                        <Label>Outcome *</Label>
                        <Select value={outcome.outcome} onValueChange={(v) => setOutcome({ ...outcome, outcome: v })}>
                          <SelectTrigger className="h-9" data-testid="appraisal-outcome"><SelectValue /></SelectTrigger>
                          <SelectContent>{OUTCOMES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent>
                        </Select>
                      </div>
                      <div>
                        <Label>Final rating</Label>
                        <Input type="number" min="0" max={scale} step="0.1" value={outcome.final_rating}
                          onChange={(e) => setOutcome({ ...outcome, final_rating: e.target.value })}
                          placeholder={String(row.manager_rating_overall ?? "")} data-testid="appraisal-final-rating" />
                      </div>
                      <div>
                        <Label>Effective from</Label>
                        <Input type="date" value={outcome.effective_from}
                          onChange={(e) => setOutcome({ ...outcome, effective_from: e.target.value })}
                          data-testid="appraisal-effective-from" />
                      </div>
                    </div>
                    {["increment", "promotion"].includes(outcome.outcome) && (
                      <div className="grid md:grid-cols-3 gap-3">
                        <div>
                          <Label>Increment %</Label>
                          <Input type="number" min="0" step="0.5" value={outcome.increment_pct}
                            onChange={(e) => setOutcome({ ...outcome, increment_pct: e.target.value })} data-testid="appraisal-increment-pct" />
                        </div>
                        <div>
                          <Label>or Increment amount</Label>
                          <Input type="number" min="0" value={outcome.increment_amount}
                            onChange={(e) => setOutcome({ ...outcome, increment_amount: e.target.value })} data-testid="appraisal-increment-amount" />
                        </div>
                        <div>
                          <Label>or Revised monthly salary</Label>
                          <Input type="number" min="0" value={outcome.new_monthly_salary}
                            onChange={(e) => setOutcome({ ...outcome, new_monthly_salary: e.target.value })} data-testid="appraisal-new-salary" />
                        </div>
                      </div>
                    )}
                    {["promotion", "designation_change"].includes(outcome.outcome) && (
                      <div>
                        <Label>New designation *</Label>
                        <Select value={outcome.new_designation_id || "none"}
                          onValueChange={(v) => setOutcome({ ...outcome, new_designation_id: v === "none" ? "" : v })}>
                          <SelectTrigger className="h-9" data-testid="appraisal-new-designation"><SelectValue placeholder="Select" /></SelectTrigger>
                          <SelectContent>
                            <SelectItem value="none">Select designation</SelectItem>
                            {designations.filter((x) => x.active !== false).map((x) => <SelectItem key={x.id} value={x.id}>{x.name}</SelectItem>)}
                          </SelectContent>
                        </Select>
                      </div>
                    )}
                    {outcome.outcome === "bonus" && (
                      <div><Label>Bonus amount</Label>
                        <Input type="number" min="0" value={outcome.bonus_amount}
                          onChange={(e) => setOutcome({ ...outcome, bonus_amount: e.target.value })} data-testid="appraisal-bonus" /></div>
                    )}
                    {outcome.outcome === "training" && (
                      <div><Label>Training requirement</Label>
                        <Input value={outcome.training_requirement}
                          onChange={(e) => setOutcome({ ...outcome, training_requirement: e.target.value })} data-testid="appraisal-training" /></div>
                    )}
                    {outcome.outcome === "pip" && (
                      <div><Label>Improvement plan</Label>
                        <Textarea rows={2} value={outcome.pip_notes}
                          onChange={(e) => setOutcome({ ...outcome, pip_notes: e.target.value })} data-testid="appraisal-pip" /></div>
                    )}
                    <p className="text-[11px] text-[var(--muted)]">
                      An increment or promotion creates a salary revision from its effective date — finalised payroll is never rewritten.
                    </p>
                  </div>
                )}
              </div>
            )}

            {row.outcome && (
              <div className="swiss-card p-3 text-sm" data-testid="appraisal-outcome-card">
                <div className="text-[11px] uppercase text-[var(--muted)] mb-1">Approved outcome</div>
                <div className="capitalize">{String(row.outcome.outcome || "").replace(/_/g, " ")}
                  {row.outcome.new_monthly_salary ? ` · ${inr(row.outcome.previous_monthly_salary)} → ${inr(row.outcome.new_monthly_salary)}` : ""}
                  {row.outcome.effective_from ? ` · effective ${row.outcome.effective_from}` : ""}</div>
                {row.letter_id && (
                  <Button size="sm" variant="outline" className="mt-2"
                    onClick={() => window.open(`${api.defaults.baseURL}/hrms/letters/${row.letter_id}/download`, "_blank")}
                    data-testid="appraisal-letter-download"><Download size={14} /> Letter</Button>
                )}
              </div>
            )}

            <div>
              <div className="text-[11px] uppercase text-[var(--muted)] mb-2">Activity</div>
              <Timeline history={row.history} testId="appraisal-timeline" />
            </div>
          </div>
        )}

        <DialogFooter className="flex-wrap gap-2">
          <Button variant="outline" onClick={onClose} data-testid="appraisal-close">Close</Button>
          {can.self && <Button variant="outline" disabled={busy} onClick={() => saveSelf(false)} data-testid="appraisal-save-draft">Save draft</Button>}
          {can.self && <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
            onClick={() => saveSelf(true)} data-testid="appraisal-submit-self"><Send size={14} /> Submit self-appraisal</Button>}
          {can.manager_review && <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
            onClick={managerReview} data-testid="appraisal-submit-review">Submit review</Button>}
          {can.hr_review && <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
            onClick={() => act(() => api.post(`/hrms/appraisals/${id}/hr-review`, { remarks }), "Sent for management approval")}
            data-testid="appraisal-hr-review">Forward to management</Button>}
          {can.approve && <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
            onClick={approve} data-testid="appraisal-approve">Approve outcome</Button>}
          {can.acknowledge && <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
            onClick={() => act(() => api.post(`/hrms/appraisals/${id}/acknowledge`, { remarks: remarks || "Acknowledged" }), "Acknowledged")}
            data-testid="appraisal-acknowledge">Acknowledge</Button>}
          {(can.manager_review || can.hr_review || can.approve) && (
            <Button variant="outline" className="text-rose-600" disabled={busy} onClick={sendBack}
              data-testid="appraisal-send-back"><Undo2 size={14} /> Send back</Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default AppraisalDetail;
