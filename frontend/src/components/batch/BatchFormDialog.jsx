import React, { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Plus, X } from "lucide-react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const STATES = ["Draft", "Upcoming", "Active", "Training Completed", "Assessment Pending", "Assessment Completed", "Certification Pending", "Certified", "Placement in Progress"];
const FY_OPTIONS = ["2024-25", "2025-26", "2026-27", "2027-28", "2028-29"];
const EMPTY = {
  target_id: "", project_id: "", center_id: "", company_id: "", name: "", start_date: "", end_date: "", total_beneficiaries: 0,
  description: "", partner_ids: [], job_roles: [], lifecycle_status: "Draft", state: "", territory: "", target_year: "", training_type: "",
  total_target: 0, fy_year: "", category: "", job_role_master_id: "", job_role_hours: 0, num_candidates: 0, uniform_cost: 0, work_order_id: "",
};
const fromTarget = (t) => ({
  target_id: t.id, project_id: t.project_id || "", center_id: t.center_id || "", company_id: t.company_id || "",
  state: t.state || "", territory: t.territory || "", target_year: t.target_year || "", training_type: t.training_type || "",
});

/**
 * Create / edit a batch. Picking the project and center loads the sanctioned target with seats left and the eligible
 * work order; the batch capacity can never exceed the remaining target (the server enforces the same rule).
 */
export default function BatchFormDialog({ open, initial, prefillTargetId, onClose, onSaved, projects, centers, companies }) {
  const [b, setB] = useState(EMPTY);
  const [targets, setTargets] = useState([]);
  const [wos, setWos] = useState([]);
  const [jobRoles, setJobRoles] = useState([]);
  const [rate, setRate] = useState(null);
  const [saving, setSaving] = useState(false);
  const [roleDraft, setRoleDraft] = useState(null);
  const isEdit = Boolean(b.id);
  const closed = isEdit && (initial?.closed || initial?.lifecycle_status === "Closed");
  const set = (patch) => setB((cur) => ({ ...cur, ...patch }));

  useEffect(() => {
    if (!open) return;
    setB(initial ? { ...EMPTY, ...initial } : EMPTY);
    setRate(null);
    Promise.all([
      api.get("/batch-targets").then((r) => r.data || []).catch(() => []),
      api.get("/work-orders", { params: { include_inactive: true } }).then((r) => r.data || []).catch(() => []),
      api.get("/job-role-master").then((r) => r.data || []).catch(() => []),
    ]).then(([t, w, j]) => {
      setTargets(t); setWos(w); setJobRoles(j);
      const pre = !initial && prefillTargetId ? t.find((x) => x.id === prefillTargetId) : null;
      if (pre) setB((cur) => ({ ...cur, ...fromTarget(pre) }));
    });
  }, [open, initial, prefillTargetId]);

  const target = useMemo(() => targets.find((t) => t.id === b.target_id) || null, [targets, b.target_id]);
  // Targets with seats left for the chosen project / center (a pooled target has no center).
  const eligibleTargets = useMemo(() => targets.filter((t) => t.id === b.target_id || ((t.remaining || 0) > 0
    && (!b.project_id || t.project_id === b.project_id) && (!b.center_id || !t.center_id || t.center_id === b.center_id))), [targets, b.target_id, b.project_id, b.center_id]);
  const eligibleWos = useMemo(() => wos.filter((w) => w.id === b.work_order_id || ((!b.project_id || w.project_id === b.project_id)
    && (!b.center_id || w.center_id === b.center_id) && (isEdit || w.effective_status === "active"))), [wos, b.work_order_id, b.project_id, b.center_id, isEdit]);
  const wo = useMemo(() => wos.find((w) => w.id === b.work_order_id) || null, [wos, b.work_order_id]);
  const courses = wo?.courses || [];
  const remaining = target ? (target.remaining || 0) + (isEdit && initial?.target_id === target.id ? Number(initial.total_beneficiaries) || 0 : 0) : null;
  const over = remaining != null && Number(b.total_beneficiaries) > remaining;

  // New batch: once project + center are known, link the only matching target and the only active work order.
  useEffect(() => {
    if (!open || isEdit || !b.project_id || !b.center_id) return;
    setB((cur) => {
      const patch = {};
      const ts = targets.filter((t) => (t.remaining || 0) > 0 && t.project_id === cur.project_id && (!t.center_id || t.center_id === cur.center_id));
      if (!cur.target_id && ts.length === 1) Object.assign(patch, fromTarget(ts[0]), { center_id: cur.center_id });
      const ws = wos.filter((w) => w.effective_status === "active" && w.project_id === cur.project_id && w.center_id === cur.center_id && (!cur.fy_year || w.fy === cur.fy_year));
      if (!cur.work_order_id && ws.length === 1) patch.work_order_id = ws[0].id;
      return Object.keys(patch).length ? { ...cur, ...patch } : cur;
    });
  }, [open, isEdit, b.project_id, b.center_id, targets, wos]); // eslint-disable-line react-hooks/exhaustive-deps

  // A linked work order supplies the FY and, when it has one course, the job role details.
  useEffect(() => {
    if (!open || !wo) return;
    setB((cur) => {
      const patch = {};
      if (wo.fy && cur.fy_year !== wo.fy) patch.fy_year = wo.fy;
      if (wo.courses?.length === 1 && cur.wo_course_index == null) Object.assign(patch, courseFields(wo.courses[0], cur), { wo_course_index: 0 });
      return Object.keys(patch).length ? { ...cur, ...patch } : cur;
    });
  }, [open, wo]);

  useEffect(() => {
    if (!open || !b.fy_year || !b.category) { setRate(null); return undefined; }
    const timer = setTimeout(() => {
      api.post("/work-order/calculate", { fy_year: b.fy_year, category: b.category, num_candidates: Number(b.num_candidates || 0),
        job_role_hours: Number(b.job_role_hours || 0), ...(b.center_id ? { district_id: b.center_id } : {}) })
        .then((r) => setRate(r.data)).catch(() => setRate(null));
    }, 250);
    return () => clearTimeout(timer);
  }, [open, b.fy_year, b.category, b.center_id, b.num_candidates, b.job_role_hours]);

  const save = async () => {
    if (!isEdit && !b.target_id) return toast.error("Choose a sanctioned target — a batch is created against a target");
    if (!b.project_id) return toast.error("Project is required");
    if (!b.name?.trim()) return toast.error("Batch ID / name is required");
    if (!(Number(b.total_beneficiaries) > 0)) return toast.error("Batch capacity must be above 0");
    if (over) return toast.error(`Batch capacity is more than the remaining target (${remaining})`);
    setSaving(true);
    try {
      if (isEdit) await api.put(`/batches/${b.id}`, b);
      else await api.post("/batches", b);
      toast.success(isEdit ? "Batch updated" : "Batch created and target seats allocated");
      onSaved();
      onClose();
    } catch (e) { toast.error(formatError(e)); } finally { setSaving(false); }
  };

  const addRole = async () => {
    if (!roleDraft.name.trim()) return toast.error("Job role name is required");
    try {
      const r = await api.post("/job-role-master", { ...roleDraft, name: roleDraft.name.trim(), default_hours: Number(roleDraft.default_hours) || 0 });
      setJobRoles((cur) => [...cur, r.data].sort((x, y) => x.name.localeCompare(y.name)));
      set({ job_role_master_id: r.data.id, job_role: r.data.name, job_role_hours: r.data.default_hours });
      setRoleDraft(null);
      toast.success(`Job role '${r.data.name}' added`);
    } catch (e) { toast.error(formatError(e)); }
  };

  const entity = (key, label, list, testid, disabled) => (
    <div>
      <Label className="overline text-[10px]">{label}</Label>
      <Select value={b[key] || undefined} onValueChange={(v) => set({ [key]: v })} disabled={disabled}>
        <SelectTrigger data-testid={testid}><SelectValue placeholder="Select" /></SelectTrigger>
        <SelectContent className="max-h-72">{list.map((o) => <SelectItem key={o.id} value={o.id}>{o.name}</SelectItem>)}</SelectContent>
      </Select>
    </div>
  );
  const field = (key, label, testid, props = {}) => (
    <div>
      <Label className="overline text-[10px]">{label}</Label>
      <Input value={b[key] ?? ""} data-testid={testid} {...props}
        onChange={(e) => set({ [key]: props.type === "number" ? Number(e.target.value) || 0 : e.target.value })} />
    </div>
  );

  return (
    <>
      <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
        <DialogContent className="max-w-4xl max-h-[92vh] overflow-y-auto" data-testid="batch-dialog">
          <DialogHeader>
            <DialogTitle>{isEdit ? "Edit Batch" : "Create New Batch"}</DialogTitle>
            <DialogDescription>Choose the project and center — the sanctioned target with seats left and the eligible work order load automatically.</DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {entity("project_id", "Project *", projects, "batch-project", Boolean(target?.project_id))}
              {entity("center_id", "Center *", centers, "batch-center", Boolean(target?.center_id))}
              {entity("company_id", "Company", companies, "batch-company")}
            </div>

            <div className="rounded-xl border border-[var(--mod-border)] bg-[var(--mod-soft)] p-3 space-y-2" data-testid="batch-target-panel">
              <div className="flex items-end gap-2">
                <div className="flex-1">
                  <Label className="overline text-[10px]">Sanctioned target {isEdit ? "" : "*"}</Label>
                  <Select value={b.target_id || undefined} onValueChange={(v) => { const t = targets.find((x) => x.id === v); if (t) set({ ...fromTarget(t), center_id: t.center_id || b.center_id }); }}>
                    <SelectTrigger className="bg-white" data-testid="batch-target"><SelectValue placeholder={eligibleTargets.length ? "Select a target with seats left" : "No target with seats left for this project / center"} /></SelectTrigger>
                    <SelectContent className="max-h-72">
                      {eligibleTargets.map((t) => (
                        <SelectItem key={t.id} value={t.id} data-testid={`batch-target-option-${t.id}`}>{t.project_name} · {t.target_year} · {t.center_name || "All centers"} — {t.remaining} seats left</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                {!isEdit && b.target_id && <Button variant="outline" size="icon" onClick={() => set({ target_id: "" })} title="Choose a different target" data-testid="batch-target-clear"><X size={14} /></Button>}
              </div>
              {target && (
                <div className="text-xs text-slate-700" data-testid="batch-target-summary">
                  Sanctioned <b className="num">{target.total_target}</b> · Allocated <b className="num">{target.allocated}</b> · <b className="erp-accent">Available for this batch <span className="num">{remaining}</span></b>
                </div>
              )}
              {!isEdit && b.project_id && eligibleTargets.length === 0 && (
                <div className="text-xs text-amber-800" data-testid="batch-no-target">Allocate a target for this project under Work Orders &amp; Target Allocation before creating a batch.</div>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {field("name", "Batch ID / Name *", "batch-name", { placeholder: "e.g. Ramgarh-BOCWW-JR12" })}
              <div>
                <Label className="overline text-[10px]">Batch Capacity *</Label>
                <Input type="number" min={1} max={remaining ?? undefined} value={b.total_beneficiaries ?? ""} data-testid="batch-capacity"
                  onChange={(e) => set({ total_beneficiaries: Number(e.target.value) || 0 })} className={over ? "border-red-400" : ""} />
                {over && <div className="text-[11px] text-red-700 mt-1" data-testid="batch-capacity-error">More than the remaining target ({remaining})</div>}
              </div>
              <div>
                <Label className="overline text-[10px]">Batch Status</Label>
                <Select value={closed ? "Closed" : b.lifecycle_status || "Draft"} onValueChange={(v) => set({ lifecycle_status: v })} disabled={closed}>
                  <SelectTrigger data-testid="batch-status"><SelectValue /></SelectTrigger>
                  <SelectContent>{(closed ? ["Closed"] : STATES).map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
                </Select>
                <div className="text-[10px] text-slate-500 mt-1">A batch is closed from Batch Closure once its checklist is complete.</div>
              </div>
              {field("start_date", "Start Date", "batch-start", { type: "date" })}
              {field("end_date", "End Date", "batch-end", { type: "date" })}
              {field("training_type", "Training Type", "batch-training", { readOnly: true, className: "bg-slate-50" })}
            </div>

            <div className="rounded-xl border border-slate-200 p-3 space-y-3">
              <div className="overline text-[10px] border-b border-slate-200 pb-1">Work order &amp; rate</div>
              <div>
                <Label className="overline text-[10px]">Linked Work Order</Label>
                <Select value={b.work_order_id || "none"} onValueChange={(v) => set({ work_order_id: v === "none" ? "" : v, wo_course_index: null })}>
                  <SelectTrigger data-testid="batch-wo"><SelectValue /></SelectTrigger>
                  <SelectContent className="max-h-72">
                    <SelectItem value="none">— No Work Order —</SelectItem>
                    {eligibleWos.map((w) => (
                      <SelectItem key={w.id} value={w.id} data-testid={`batch-wo-option-${w.id}`}>{w.wo_number} — {w.center_name || "—"} — {w.fy}{w.effective_status !== "active" ? ` (${w.effective_status})` : ""}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <div className="text-[10px] text-slate-500 mt-1">{isEdit ? "Work orders" : "Active work orders"} of the selected project and center.</div>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div>
                  <Label className="overline text-[10px]">FY Year *</Label>
                  <Select value={b.fy_year || undefined} onValueChange={(v) => set({ fy_year: v })}>
                    <SelectTrigger data-testid="batch-fy"><SelectValue placeholder="Select FY" /></SelectTrigger>
                    <SelectContent>{FY_OPTIONS.map((y) => <SelectItem key={y} value={y}>{y}</SelectItem>)}</SelectContent>
                  </Select>
                </div>
                <div>
                  <Label className="overline text-[10px]">Category *</Label>
                  <Select value={b.category || undefined} onValueChange={(v) => set({ category: v })}>
                    <SelectTrigger data-testid="batch-category"><SelectValue placeholder="I / II / III" /></SelectTrigger>
                    <SelectContent>{["I", "II", "III"].map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
                  </Select>
                </div>
                <div>
                  <Label className="overline text-[10px]">Job Role{courses.length ? " · from work order" : ""}</Label>
                  {courses.length ? (
                    <Select value={b.wo_course_index != null ? String(b.wo_course_index) : undefined} onValueChange={(v) => set({ ...courseFields(courses[Number(v)], {}), wo_course_index: Number(v) })}>
                      <SelectTrigger data-testid="batch-jobrole"><SelectValue placeholder="Select from work order" /></SelectTrigger>
                      <SelectContent>{courses.map((c, i) => <SelectItem key={i} value={String(i)}>{c.course || c.qp_code || `Role ${i + 1}`}{c.course_hours ? ` · ${c.course_hours}h` : ""}</SelectItem>)}</SelectContent>
                    </Select>
                  ) : (
                    <div className="flex gap-1">
                      <Select value={b.job_role_master_id || undefined} onValueChange={(v) => { const r = jobRoles.find((x) => x.id === v); set({ job_role_master_id: v, job_role: r?.name || b.job_role, job_role_hours: r?.training_hours || r?.default_hours || b.job_role_hours, category: r?.category ? String(r.category) : b.category }); }}>
                        <SelectTrigger className="flex-1" data-testid="batch-jobrole"><SelectValue placeholder="Select" /></SelectTrigger>
                        <SelectContent className="max-h-72">{jobRoles.map((r) => <SelectItem key={r.id} value={r.id}>{r.name}</SelectItem>)}</SelectContent>
                      </Select>
                      <Button type="button" size="icon" variant="outline" onClick={() => setRoleDraft({ name: "", default_hours: 8, nsqf_level: "" })} title="Add job role" data-testid="batch-jobrole-add"><Plus size={13} /></Button>
                    </div>
                  )}
                </div>
                {field("job_role_hours", "Job Role Hours", "batch-hours", { type: "number", min: 0, step: "0.5" })}
                {field("num_candidates", "No. of Candidates *", "batch-candidates", { type: "number", min: 1 })}
                {field("uniform_cost", "Uniform Cost / Candidate", "batch-uniform", { type: "number", min: 0 })}
                <div>
                  <Label className="overline text-[10px]">Per Hour Rate (auto)</Label>
                  <Input value={rate ? `₹${Number(rate.final_rate).toFixed(2)}` : "—"} readOnly className="bg-slate-50 num" data-testid="batch-rate" />
                </div>
                <div className="md:col-span-2">
                  <Label className="overline text-[10px]">Work Order Value of this batch (auto)</Label>
                  <Input value={rate ? `₹${Number(rate.work_order_value).toLocaleString("en-IN")}` : "—"} readOnly className="bg-slate-50 num font-bold text-emerald-700" data-testid="batch-value" />
                </div>
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={onClose}>Cancel</Button>
            <Button onClick={save} disabled={saving || over} className="erp-accent-bg" data-testid="batch-save">{saving ? "Saving…" : isEdit ? "Save Changes" : "Create Batch"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(roleDraft)} onOpenChange={(o) => !o && setRoleDraft(null)}>
        <DialogContent className="max-w-md" data-testid="jobrole-dialog">
          <DialogHeader><DialogTitle>Add Job Role</DialogTitle><DialogDescription>Added to the job role master and selected for this batch.</DialogDescription></DialogHeader>
          {roleDraft && (
            <div className="space-y-3">
              <div><Label className="overline text-[10px]">Job Role Name *</Label><Input autoFocus value={roleDraft.name} onChange={(e) => setRoleDraft({ ...roleDraft, name: e.target.value })} data-testid="jobrole-name" /></div>
              <div className="grid grid-cols-2 gap-2">
                <div><Label className="overline text-[10px]">Default Hours</Label><Input type="number" min={0} value={roleDraft.default_hours} onChange={(e) => setRoleDraft({ ...roleDraft, default_hours: e.target.value })} data-testid="jobrole-hours" /></div>
                <div><Label className="overline text-[10px]">NSQF Level</Label><Input value={roleDraft.nsqf_level} onChange={(e) => setRoleDraft({ ...roleDraft, nsqf_level: e.target.value })} data-testid="jobrole-nsqf" /></div>
              </div>
            </div>
          )}
          <DialogFooter><Button variant="outline" onClick={() => setRoleDraft(null)}>Cancel</Button><Button onClick={addRole} className="erp-accent-bg" data-testid="jobrole-save">Add</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function courseFields(c, cur) {
  return {
    job_role: c.course || c.qp_code || "", category: cur.category || c.category || "",
    job_role_hours: cur.job_role_hours || Number(c.course_hours) || 0, num_candidates: cur.num_candidates || Number(c.beneficiaries) || 0,
    uniform_cost: cur.uniform_cost || Number(c.uniform_cost) || 0,
  };
}
