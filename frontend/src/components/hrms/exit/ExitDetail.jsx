import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Download, FileSignature, Handshake } from "lucide-react";
import { toast } from "sonner";
import { StatusPill, Timeline, inr } from "@/components/hrms/common";
import StaffPicker from "@/components/hrms/StaffPicker";

export const ExitDetail = ({ id, staff = [], onClose, onChanged }) => {
  const navigate = useNavigate();
  const [row, setRow] = useState(null);
  const [remarks, setRemarks] = useState("");
  const [approve, setApprove] = useState({ approved_lwd: "", notice_period_days: "", notice_waived_days: 0,
    waiver_remarks: "", rehire_eligible: true });
  const [handover, setHandover] = useState({ to_staff_id: null, notes: "" });
  const [interview, setInterview] = useState({ reason_for_leaving: "", experience_rating: "", feedback: "",
    improvement_suggestions: "", rehire_eligible: true });
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const r = await api.get(`/hrms/resignations/${id}`);
      setRow(r.data);
      setApprove((p) => ({ ...p, approved_lwd: p.approved_lwd || r.data.approved_lwd || r.data.proposed_lwd || "",
        notice_period_days: p.notice_period_days || r.data.notice_period_days || "" }));
    } catch (e) { toast.error(formatError(e)); onClose(); }
  }, [id, onClose]);
  useEffect(() => { load(); }, [load]);

  const can = row?.can || {};
  const act = async (fn, msg) => {
    setBusy(true);
    try { await fn(); toast.success(msg); await load(); onChanged?.(); }
    catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const setClearance = (key, patch) =>
    setRow((p) => ({ ...p, clearance: p.clearance.map((c) => (c.key === key ? { ...c, ...patch } : c)) }));

  const saveClearance = (item) => act(() => api.put(`/hrms/resignations/${id}/clearance/${item.key}`, {
    status: item.status, remarks: item.remarks || "", recovery_amount: Number(item.recovery_amount || 0),
  }), `${item.label}: ${item.status}`);

  const startSettlement = () => act(async () => {
    const r = await api.post("/hrms/settlements", { resignation_id: id, remarks: "Initiated from exit record" });
    navigate(`/hrms/settlement?open=${r.data.id}`);
  }, "Settlement initiated");

  const letter = (kind) => act(async () => {
    const r = await api.post(`/hrms/resignations/${id}/letters`, {}, { params: { kind } });
    if (!r.data.generated) throw new Error(r.data.reason === "no_template_uploaded"
      ? "Upload the template first in HR Policy & Letters" : r.data.reason);
  }, "Letter generated");

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-5xl max-h-[92vh] overflow-y-auto" data-testid="exit-detail">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 flex-wrap">
            <span className="font-mono text-xs">{row?.code}</span>
            <span>{row?.staff_name}</span>
            <StatusPill status={row?.status} label={row?.status_label} testId="exit-detail-status" />
          </DialogTitle>
        </DialogHeader>

        {!row ? <div className="py-10 text-center text-sm text-[var(--muted)]">Loading…</div> : (
          <div className="space-y-4">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
              <div><div className="text-[11px] text-[var(--muted)]">Separation type</div>
                <span className="capitalize">{String(row.separation_type || "").replace(/_/g, " ")}</span></div>
              <div><div className="text-[11px] text-[var(--muted)]">Submitted</div>{row.submitted_date || "—"}</div>
              <div><div className="text-[11px] text-[var(--muted)]">Proposed LWD</div>{row.proposed_lwd || "—"}</div>
              <div><div className="text-[11px] text-[var(--muted)]">Approved LWD</div>
                <span className="font-semibold" style={{ color: "var(--mod)" }}>{row.approved_lwd || "—"}</span></div>
              <div><div className="text-[11px] text-[var(--muted)]">Notice period</div>{row.notice_period_days ?? "—"} days</div>
              <div><div className="text-[11px] text-[var(--muted)]">Notice served</div>{row.notice_served_days ?? "—"} days</div>
              <div><div className="text-[11px] text-[var(--muted)]">Waived</div>{row.notice_waived_days ?? 0} days</div>
              <div><div className="text-[11px] text-[var(--muted)]">Shortfall</div>
                <span className={row.notice_shortfall_days ? "text-rose-600 font-medium" : ""}>{row.notice_shortfall_days ?? 0} days</span></div>
            </div>

            <div className="swiss-card p-3 text-sm">
              <div className="text-[11px] uppercase text-[var(--muted)]">Reason</div>
              {row.reason}
              {row.reason_category && <span className="text-[11px] text-[var(--muted)]"> · {row.reason_category}</span>}
            </div>

            {can.clearance && (
              <div className="swiss-card overflow-x-auto" data-testid="exit-clearance">
                <div className="px-3 pt-3 text-[11px] uppercase text-[var(--muted)]">Department clearance</div>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Item</TableHead>
                      <TableHead className="w-[140px]">Status</TableHead>
                      <TableHead>Remarks</TableHead>
                      <TableHead className="w-[130px] text-right">Recovery</TableHead>
                      <TableHead className="w-[80px]" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {(row.clearance || []).map((c) => (
                      <TableRow key={c.key} data-testid={`clearance-row-${c.key}`}>
                        <TableCell className="font-medium text-sm">{c.label}
                          {c.by_name && <div className="text-[11px] text-[var(--muted)]">{c.by_name}</div>}</TableCell>
                        <TableCell>
                          <Select value={c.status} onValueChange={(v) => setClearance(c.key, { status: v })}>
                            <SelectTrigger className="h-8" data-testid={`clearance-status-${c.key}`}><SelectValue /></SelectTrigger>
                            <SelectContent>
                              <SelectItem value="pending">Pending</SelectItem>
                              <SelectItem value="cleared">Cleared</SelectItem>
                              <SelectItem value="blocked">Blocked</SelectItem>
                            </SelectContent>
                          </Select>
                        </TableCell>
                        <TableCell><Input className="h-8" value={c.remarks || ""}
                          onChange={(e) => setClearance(c.key, { remarks: e.target.value })}
                          data-testid={`clearance-remarks-${c.key}`} /></TableCell>
                        <TableCell><Input className="h-8 text-right" type="number" min="0" value={c.recovery_amount || 0}
                          onChange={(e) => setClearance(c.key, { recovery_amount: e.target.value })}
                          data-testid={`clearance-amount-${c.key}`} /></TableCell>
                        <TableCell>
                          <Button size="sm" variant="outline" disabled={busy} onClick={() => saveClearance(c)}
                            data-testid={`clearance-save-${c.key}`}>Save</Button>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}

            {can.approve && (
              <div className="swiss-card p-3 space-y-3" data-testid="exit-approve-form">
                <div className="text-[11px] uppercase text-[var(--muted)]">Management approval</div>
                <div className="grid md:grid-cols-4 gap-3">
                  <div><Label>Approved LWD *</Label>
                    <Input type="date" value={approve.approved_lwd}
                      onChange={(e) => setApprove({ ...approve, approved_lwd: e.target.value })} data-testid="exit-approved-lwd" /></div>
                  <div><Label>Notice period (days)</Label>
                    <Input type="number" min="0" value={approve.notice_period_days}
                      onChange={(e) => setApprove({ ...approve, notice_period_days: e.target.value })} data-testid="exit-notice-days" /></div>
                  <div><Label>Notice waived (days)</Label>
                    <Input type="number" min="0" value={approve.notice_waived_days}
                      onChange={(e) => setApprove({ ...approve, notice_waived_days: e.target.value })} data-testid="exit-waived-days" /></div>
                  <div className="flex items-end gap-2 pb-1">
                    <Switch checked={approve.rehire_eligible} onCheckedChange={(v) => setApprove({ ...approve, rehire_eligible: v })}
                      data-testid="exit-rehire-switch" />
                    <span className="text-sm">Rehire eligible</span>
                  </div>
                </div>
                <div><Label>Waiver remarks</Label>
                  <Input value={approve.waiver_remarks} onChange={(e) => setApprove({ ...approve, waiver_remarks: e.target.value })}
                    data-testid="exit-waiver-remarks" /></div>
                <p className="text-[11px] text-[var(--muted)]">
                  The approved last working day locks the login and stops attendance from that date. Any notice shortfall is recovered in the Full &amp; Final.
                </p>
              </div>
            )}

            {can.handover && (
              <div className="swiss-card p-3 space-y-3" data-testid="exit-handover-form">
                <div className="text-[11px] uppercase text-[var(--muted)]">Work handover</div>
                <div className="grid md:grid-cols-2 gap-3">
                  <div><Label>Handed over to</Label>
                    <StaffPicker staff={staff} value={handover.to_staff_id}
                      onChange={(v) => setHandover({ ...handover, to_staff_id: v })} testId="exit-handover-picker" /></div>
                  <div><Label>Handover notes *</Label>
                    <Input value={handover.notes} onChange={(e) => setHandover({ ...handover, notes: e.target.value })}
                      placeholder="Pending work, files, access" data-testid="exit-handover-notes" /></div>
                </div>
              </div>
            )}

            {can.exit_interview && (
              <div className="swiss-card p-3 space-y-3" data-testid="exit-interview-form">
                <div className="text-[11px] uppercase text-[var(--muted)]">Exit interview</div>
                <div className="grid md:grid-cols-3 gap-3">
                  <div><Label>Reason for leaving</Label>
                    <Input value={interview.reason_for_leaving}
                      onChange={(e) => setInterview({ ...interview, reason_for_leaving: e.target.value })} data-testid="exit-interview-reason" /></div>
                  <div><Label>Experience rating (0-5)</Label>
                    <Input type="number" min="0" max="5" step="0.5" value={interview.experience_rating}
                      onChange={(e) => setInterview({ ...interview, experience_rating: e.target.value })} data-testid="exit-interview-rating" /></div>
                  <div className="flex items-end gap-2 pb-1">
                    <Switch checked={interview.rehire_eligible}
                      onCheckedChange={(v) => setInterview({ ...interview, rehire_eligible: v })} data-testid="exit-interview-rehire" />
                    <span className="text-sm">Rehire eligible</span>
                  </div>
                </div>
                <div><Label>Feedback</Label>
                  <Textarea rows={2} value={interview.feedback}
                    onChange={(e) => setInterview({ ...interview, feedback: e.target.value })} data-testid="exit-interview-feedback" /></div>
                <div><Label>Improvement suggestions</Label>
                  <Textarea rows={2} value={interview.improvement_suggestions}
                    onChange={(e) => setInterview({ ...interview, improvement_suggestions: e.target.value })}
                    data-testid="exit-interview-suggestions" /></div>
              </div>
            )}

            {row.exit_interview && !can.exit_interview && (
              <div className="swiss-card p-3 text-sm" data-testid="exit-interview-record">
                <div className="text-[11px] uppercase text-[var(--muted)]">Exit interview</div>
                <div>Rating: {row.exit_interview.experience_rating ?? "—"} · Rehire: {row.rehire_eligible ? "Yes" : "No"}</div>
                <div className="text-xs text-[var(--muted)]">{row.exit_interview.feedback}</div>
              </div>
            )}

            {row.handover && (
              <div className="swiss-card p-3 text-sm" data-testid="exit-handover-record">
                <div className="text-[11px] uppercase text-[var(--muted)]">Handover</div>
                <div>{row.handover.to_name ? `To ${row.handover.to_name} · ` : ""}{row.handover.notes}</div>
              </div>
            )}

            {(row.letters || []).length > 0 && (
              <div className="swiss-card p-3 space-y-2" data-testid="exit-letters">
                <div className="text-[11px] uppercase text-[var(--muted)]">Letters issued</div>
                {row.letters.map((l) => (
                  <div key={l.id} className="flex items-center justify-between text-sm">
                    <span>{l.label} · {new Date(l.generated_at).toLocaleDateString("en-IN")}</span>
                    <Button size="sm" variant="outline" data-testid={`exit-letter-${l.id}`}
                      onClick={() => window.open(`${api.defaults.baseURL}/hrms/letters/${l.id}/download`, "_blank")}>
                      <Download size={14} /> Download
                    </Button>
                  </div>
                ))}
              </div>
            )}

            <div>
              <Label>Remarks</Label>
              <Textarea rows={2} value={remarks} onChange={(e) => setRemarks(e.target.value)}
                placeholder="Mandatory for approvals, rejection and withdrawal" data-testid="exit-remarks" />
            </div>

            <div>
              <div className="text-[11px] uppercase text-[var(--muted)] mb-2">Activity</div>
              <Timeline history={row.history} testId="exit-timeline" />
            </div>
          </div>
        )}

        <DialogFooter className="flex-wrap gap-2">
          <Button variant="outline" onClick={onClose} data-testid="exit-close">Close</Button>
          {can.manager_review && (
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
              onClick={() => act(() => api.post(`/hrms/resignations/${id}/manager-review`, { remarks }), "Sent to HR")}
              data-testid="exit-manager-review">Recommend to HR</Button>
          )}
          {can.hr_review && (
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
              onClick={() => act(() => api.post(`/hrms/resignations/${id}/hr-review`, { remarks }), "Sent for management approval")}
              data-testid="exit-hr-review">Send for approval</Button>
          )}
          {can.approve && (
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
              onClick={() => act(() => api.post(`/hrms/resignations/${id}/approve`, {
                approved_lwd: approve.approved_lwd,
                notice_period_days: approve.notice_period_days ? Number(approve.notice_period_days) : null,
                notice_waived_days: Number(approve.notice_waived_days || 0),
                waiver_remarks: approve.waiver_remarks, rehire_eligible: approve.rehire_eligible, remarks,
              }), "Separation approved")} data-testid="exit-approve">Approve separation</Button>
          )}
          {can.handover && (
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
              onClick={() => act(() => api.post(`/hrms/resignations/${id}/handover`, handover), "Handover recorded")}
              data-testid="exit-record-handover"><Handshake size={14} /> Record handover</Button>
          )}
          {can.exit_interview && (
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
              onClick={() => act(() => api.post(`/hrms/resignations/${id}/exit-interview`, {
                ...interview, experience_rating: interview.experience_rating ? Number(interview.experience_rating) : null,
              }), "Exit interview saved")} data-testid="exit-save-interview">Save exit interview</Button>
          )}
          {can.settlement && (
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy}
              onClick={startSettlement} data-testid="exit-start-settlement">Start Full &amp; Final</Button>
          )}
          {row?.approved_lwd && (
            <>
              <Button variant="outline" disabled={busy} onClick={() => letter("relieving")} data-testid="exit-letter-relieving">
                <FileSignature size={14} /> Relieving letter
              </Button>
              <Button variant="outline" disabled={busy} onClick={() => letter("experience")} data-testid="exit-letter-experience">
                <FileSignature size={14} /> Experience certificate
              </Button>
            </>
          )}
          {can.withdraw && (
            <Button variant="outline" className="text-rose-600" disabled={busy}
              onClick={() => {
                if (remarks.trim().length < 3) { toast.error("Remarks are required to withdraw"); return; }
                act(() => api.post(`/hrms/resignations/${id}/withdraw`, { remarks }), "Request withdrawn");
              }} data-testid="exit-withdraw">Withdraw</Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default ExitDetail;
