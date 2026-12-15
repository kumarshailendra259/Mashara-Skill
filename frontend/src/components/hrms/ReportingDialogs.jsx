import React, { useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { History } from "lucide-react";
import { toast } from "sonner";
import { StaffPicker } from "@/components/hrms/StaffPicker";

const FIELDS = [
  ["reports_to_id", "Primary Reporting Manager *", "Approves leave, attendance, reimbursement and appraisal"],
  ["secondary_reports_to_id", "Secondary Reporting Manager", "Acts when the primary manager is unavailable"],
  ["functional_reports_to_id", "Functional Reporting Manager", "Functional / dotted-line reporting"],
  ["escalation_staff_id", "Escalation Manager", "Receives escalations when an approval is overdue"],
];

export const ReportingEditDialog = ({ row, staff, open, onClose, onSaved }) => {
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (row) {
      setForm({
        reports_to_id: row.reports_to_id || null,
        secondary_reports_to_id: row.secondary_reports_to_id || null,
        functional_reports_to_id: row.functional_reports_to_id || null,
        escalation_staff_id: row.escalation_staff_id || null,
        effective_from: row.reporting_effective_from || new Date().toISOString().slice(0, 10),
        effective_to: row.reporting_effective_to || "",
        reason: "",
      });
    }
  }, [row]);

  const save = async () => {
    setSaving(true);
    try {
      await api.put(`/hrms/reporting/${row.id}`, { ...form, effective_to: form.effective_to || null });
      toast.success("Reporting hierarchy updated");
      onSaved?.(); onClose();
    } catch (e) { toast.error(formatError(e)); }
    finally { setSaving(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto" data-testid="reporting-edit-dialog">
        <DialogHeader>
          <DialogTitle>Reporting hierarchy · {row?.name}</DialogTitle>
        </DialogHeader>
        <div className="space-y-3">
          <div className="text-xs text-[var(--muted)]">
            {[row?.employee_code, row?.designation, row?.department_name, row?.center_name].filter(Boolean).join(" · ")}
          </div>
          {FIELDS.map(([key, label, hint]) => (
            <div key={key}>
              <Label>{label}</Label>
              <StaffPicker staff={staff} value={form[key]} exclude={[row?.id]}
                onChange={(v) => setForm((f) => ({ ...f, [key]: v }))} testId={`reporting-${key}`} />
              <p className="text-[11px] text-[var(--muted)] mt-0.5">{hint}</p>
            </div>
          ))}
          <div>
            <Label>Department Head</Label>
            <Input value={row?.department_head_name || "— set on the department master —"} disabled
              data-testid="reporting-dept-head" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Effective From</Label>
              <Input type="date" value={form.effective_from || ""}
                onChange={(e) => setForm({ ...form, effective_from: e.target.value })} data-testid="reporting-eff-from" />
            </div>
            <div>
              <Label>Effective To</Label>
              <Input type="date" value={form.effective_to || ""}
                onChange={(e) => setForm({ ...form, effective_to: e.target.value })} data-testid="reporting-eff-to" />
            </div>
          </div>
          <div>
            <Label>Reason / Remarks</Label>
            <Textarea rows={2} value={form.reason || ""} placeholder="Why is the hierarchy changing?"
              onChange={(e) => setForm({ ...form, reason: e.target.value })} data-testid="reporting-reason" />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={saving}
            onClick={save} data-testid="reporting-save-btn">{saving ? "Saving…" : "Save"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export const ReportingHistoryDialog = ({ staffId, name, open, onClose }) => {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!open || !staffId) return;
    setLoading(true);
    api.get(`/hrms/reporting/${staffId}/history`)
      .then((r) => setRows(r.data || []))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  }, [open, staffId]);

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-xl max-h-[85vh] overflow-y-auto" data-testid="reporting-history-dialog">
        <DialogHeader><DialogTitle>Reporting change history · {name}</DialogTitle></DialogHeader>
        {loading && <div className="text-sm text-[var(--muted)] py-6 text-center">Loading…</div>}
        {!loading && rows.length === 0 && (
          <div className="py-8 text-center" data-testid="reporting-history-empty">
            <History size={20} className="mx-auto mb-2 opacity-40" />
            <div className="text-sm">No change recorded yet</div>
          </div>
        )}
        <div className="space-y-2">
          {rows.map((r) => (
            <div key={r.id} className="border-l-2 pl-3 py-1" style={{ borderColor: "var(--mod)" }}
              data-testid={`reporting-history-row-${r.id}`}>
              <div className="text-sm font-medium">{r.field_label}</div>
              <div className="text-xs">
                {r.from_name || "—"} <span className="text-[var(--muted)]">→</span> <b>{r.to_name || "cleared"}</b>
              </div>
              <div className="text-[11px] text-[var(--muted)]">
                Effective {r.effective_from}{r.effective_to ? ` – ${r.effective_to}` : ""} ·
                by {r.changed_by_name || "—"} on {new Date(r.changed_at).toLocaleString("en-IN")}
                {r.reason ? ` · ${r.reason}` : ""}
              </div>
            </div>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
};

export const DelegationDialog = ({ row, staff, open, onClose, onSaved }) => {
  const [form, setForm] = useState({ delegate_to_staff_id: null, delegate_from: "", delegate_to: "", reason: "" });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (row) setForm({
      delegate_to_staff_id: row.delegate_to_staff_id || null,
      delegate_from: row.delegate_from || new Date().toISOString().slice(0, 10),
      delegate_to: row.delegate_to || "", reason: "",
    });
  }, [row]);

  const save = async () => {
    if (!form.delegate_to_staff_id || !form.delegate_from || !form.delegate_to) {
      toast.error("Delegate, start date and end date are required"); return;
    }
    setSaving(true);
    try {
      await api.post(`/hrms/reporting/${row.id}/delegate`, form);
      toast.success("Delegation saved");
      onSaved?.(); onClose();
    } catch (e) { toast.error(formatError(e)); }
    finally { setSaving(false); }
  };

  const clear = async () => {
    try {
      await api.delete(`/hrms/reporting/${row.id}/delegate`);
      toast.success("Delegation cleared");
      onSaved?.(); onClose();
    } catch (e) { toast.error(formatError(e)); }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-md" data-testid="delegation-dialog">
        <DialogHeader><DialogTitle>Temporary delegation · {row?.name}</DialogTitle></DialogHeader>
        <p className="text-xs text-[var(--muted)]">
          While the delegation is active the delegate sees this manager's team and may act on their approvals.
        </p>
        <div className="space-y-3">
          <div>
            <Label>Delegate To *</Label>
            <StaffPicker staff={staff} value={form.delegate_to_staff_id} exclude={[row?.id]}
              onChange={(v) => setForm({ ...form, delegate_to_staff_id: v })} testId="delegate-picker" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>From *</Label>
              <Input type="date" value={form.delegate_from}
                onChange={(e) => setForm({ ...form, delegate_from: e.target.value })} data-testid="delegate-from" />
            </div>
            <div>
              <Label>To *</Label>
              <Input type="date" value={form.delegate_to}
                onChange={(e) => setForm({ ...form, delegate_to: e.target.value })} data-testid="delegate-to" />
            </div>
          </div>
          <div>
            <Label>Reason</Label>
            <Input value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })}
              placeholder="e.g. Annual leave" data-testid="delegate-reason" />
          </div>
        </div>
        <DialogFooter className="gap-2">
          {row?.delegate_to_staff_id && (
            <Button variant="outline" className="text-rose-600" onClick={clear} data-testid="delegate-clear">Remove</Button>
          )}
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={saving}
            onClick={save} data-testid="delegate-save">{saving ? "Saving…" : "Save"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export const BulkReportingDialog = ({ ids, staff, open, onClose, onSaved }) => {
  const [form, setForm] = useState({ reports_to_id: null, secondary_reports_to_id: null, effective_from: new Date().toISOString().slice(0, 10), reason: "" });
  const [saving, setSaving] = useState(false);

  const save = async () => {
    if (!form.reports_to_id && !form.secondary_reports_to_id) { toast.error("Pick at least one manager"); return; }
    setSaving(true);
    try {
      const r = await api.post("/hrms/reporting/bulk", { ...form, staff_ids: ids });
      toast.success(`${r.data.updated} employee(s) mapped`);
      (r.data.failed || []).slice(0, 3).forEach((f) => toast.error(f.error));
      onSaved?.(); onClose();
    } catch (e) { toast.error(formatError(e)); }
    finally { setSaving(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-md" data-testid="bulk-reporting-dialog">
        <DialogHeader><DialogTitle>Bulk reporting mapping · {ids.length} employee(s)</DialogTitle></DialogHeader>
        <div className="space-y-3">
          <div>
            <Label>Primary Reporting Manager</Label>
            <StaffPicker staff={staff} value={form.reports_to_id} exclude={ids}
              onChange={(v) => setForm({ ...form, reports_to_id: v })} testId="bulk-primary-picker" />
          </div>
          <div>
            <Label>Secondary Reporting Manager</Label>
            <StaffPicker staff={staff} value={form.secondary_reports_to_id} exclude={ids}
              onChange={(v) => setForm({ ...form, secondary_reports_to_id: v })} testId="bulk-secondary-picker" />
          </div>
          <div>
            <Label>Effective From</Label>
            <Input type="date" value={form.effective_from}
              onChange={(e) => setForm({ ...form, effective_from: e.target.value })} data-testid="bulk-eff-from" />
          </div>
          <div>
            <Label>Reason</Label>
            <Input value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })}
              placeholder="e.g. Centre restructuring" data-testid="bulk-reason" />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={saving}
            onClick={save} data-testid="bulk-save">{saving ? "Saving…" : "Apply to selected"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
