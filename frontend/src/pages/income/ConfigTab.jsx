import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Settings2, History, Save, CheckCircle2, AlertTriangle, Search } from "lucide-react";
import { ALL, Chip, Empty, Field, Loading, SelectBox, inr, pick, useIncomeFilters } from "./common";

const NUM = (v) => (v === "" || v === null || v === undefined ? 0 : Number(v));

const Group = ({ title, children }) => (
  <div className="border border-[var(--border)] p-3">
    <div className="overline mb-2 text-[var(--brand)]">{title}</div>
    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">{children}</div>
  </div>
);

const Toggle = ({ label, value, onChange, testId, hint }) => (
  <div className="flex items-start justify-between gap-2 border border-dashed border-[var(--border)] p-2">
    <div>
      <div className="text-xs font-semibold">{label}</div>
      {hint && <div className="text-[10px] text-[var(--muted)]">{hint}</div>}
    </div>
    <Switch checked={!!value} onCheckedChange={onChange} data-testid={testId} />
  </div>
);

const Num = ({ label, k, form, set, required, hint, step = "0.01" }) => (
  <Field label={label} required={required} hint={hint}>
    <Input type="number" step={step} value={form[k] ?? 0} className="rounded-none num"
      onChange={(e) => set({ [k]: e.target.value })} data-testid={`policy-${k}`} />
  </Field>
);

export default function ConfigTab() {
  const { fy } = useFY();
  const f = useIncomeFilters();
  const [center, setCenter] = useState(ALL);
  const [configured, setConfigured] = useState(ALL);
  const [q, setQ] = useState("");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(null);      // work order row
  const [detail, setDetail] = useState(null);  // policy payload
  const [form, setForm] = useState(null);
  const [jobRole, setJobRole] = useState("");
  const [saving, setSaving] = useState(false);
  const [versions, setVersions] = useState(null);

  const load = () => {
    setLoading(true);
    api.get("/income/work-orders", { params: { fy, center_id: pick(center), configured: pick(configured), q: q || undefined } })
      .then((r) => setRows(r.data.rows || []))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, center, configured]); // eslint-disable-line react-hooks/exhaustive-deps

  const openWo = async (row, role = "") => {
    setOpen(row); setDetail(null); setForm(null); setVersions(null);
    try {
      const { data } = await api.get(`/income/work-orders/${row.id}/policy`, { params: { job_role: role } });
      setDetail(data);
      const existing = (data.policies || []).find((p) => (p.job_role || "") === (role || "")) || null;
      setJobRole(role || "");
      setForm({ ...data.defaults, ...(existing || {}), job_role: role || "" });
    } catch (e) {
      toast.error(formatError(e));
      setOpen(null);
    }
  };

  const set = (patch) => setForm((p) => ({ ...p, ...patch }));

  const save = async () => {
    setSaving(true);
    try {
      const body = { ...form };
      ["_id", "id", "version", "created_at", "updated_at", "saved_by", "saved_by_name", "saved_at"].forEach((k) => delete body[k]);
      body.work_order_id = open.id;
      [...Object.keys(body)].forEach((k) => {
        if (typeof body[k] === "string" && /pct|rate|fee|amount|percent|days|months|mandays/.test(k)) body[k] = NUM(body[k]);
      });
      const { data } = await api.post(`/income/work-orders/${open.id}/policy`, body);
      toast.success(`Billing configuration saved — version ${data.version}`);
      setOpen(null);
      load();
    } catch (e) {
      toast.error(formatError(e));
    } finally {
      setSaving(false);
    }
  };

  const showVersions = async () => {
    try {
      const { data } = await api.get(`/income/work-orders/${open.id}/policy/versions`);
      setVersions(data.rows || []);
    } catch (e) { toast.error(formatError(e)); }
  };

  const msTotal = useMemo(() => form
    ? NUM(form.milestone_1_pct) + NUM(form.milestone_2_pct) + NUM(form.milestone_3_pct) : 0, [form]);

  return (
    <div className="space-y-4" data-testid="income-config">
      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-4 gap-3 no-print">
        <Field label="Center">
          <SelectBox value={center} onChange={setCenter} testId="cfg-center" allLabel="All centers"
            options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Configuration status">
          <SelectBox value={configured} onChange={setConfigured} testId="cfg-status" allLabel="All work orders"
            options={[{ value: "yes", label: "Configured" }, { value: "no", label: "Not configured" }]} />
        </Field>
        <Field label="Search" className="md:col-span-2">
          <div className="flex gap-2">
            <Input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="WO number, center, project" className="rounded-none" data-testid="cfg-search" />
            <Button variant="outline" className="rounded-none" onClick={load} data-testid="cfg-search-btn"><Search size={14} /></Button>
          </div>
        </Field>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="cfg-wo-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">Work Order</th>
            <th className="text-left p-3">Center / Project</th>
            <th className="text-left p-3">FY</th>
            <th className="text-right p-3">Approved Value</th>
            <th className="text-right p-3">Target</th>
            <th className="text-left p-3">Billing Setup</th>
            <th className="text-right p-3">Action</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={7} />}
            {!loading && !rows.length && <Empty cols={7} label="No work order in this scope" />}
            {!loading && rows.map((r) => (
              <tr key={r.id} className="border-b border-[var(--border)] hover:bg-gray-50" data-testid={`cfg-wo-${r.id}`}>
                <td className="p-3">
                  <div className="font-semibold">{r.wo_number}</div>
                  <div className="text-[10px] text-[var(--muted)]">{r.scheme || "—"} · {r.status}</div>
                </td>
                <td className="p-3 text-xs">
                  {r.center_name || "—"}
                  <div className="text-[10px] text-[var(--muted)]">{r.project_name || "—"}</div>
                </td>
                <td className="p-3 num text-xs">{r.fy}</td>
                <td className="p-3 num text-right">{inr(r.work_order_value)}</td>
                <td className="p-3 num text-right">{r.total_beneficiaries}</td>
                <td className="p-3">
                  {r.configured
                    ? <Chip cls="bg-emerald-50 text-emerald-700 border-emerald-200" testId={`cfg-ok-${r.id}`}>v{r.policy_version} configured</Chip>
                    : <Chip cls="bg-amber-50 text-amber-800 border-amber-200" testId={`cfg-missing-${r.id}`}>Not configured</Chip>}
                </td>
                <td className="p-3 text-right">
                  <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={() => openWo(r)}
                    data-testid={`cfg-open-${r.id}`}>
                    <Settings2 size={13} /> Configure
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={!!open} onOpenChange={(v) => !v && setOpen(null)}>
        <DialogContent className="max-w-5xl max-h-[92vh] overflow-y-auto rounded-none" data-testid="policy-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading flex items-center gap-2">
              <Settings2 size={18} /> Billing Configuration — {open?.wo_number}
            </DialogTitle>
          </DialogHeader>
          {!form && <div className="p-8 text-center overline">Loading configuration…</div>}
          {form && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                <Field label="Applies to job role" hint="Blank = whole work order">
                  <Select value={jobRole || "__wo"} onValueChange={(v) => openWo(open, v === "__wo" ? "" : v)}>
                    <SelectTrigger className="rounded-none" data-testid="policy-jobrole"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="__wo">Whole Work Order</SelectItem>
                      {(detail?.job_roles || []).map((j) => <SelectItem key={j} value={j}>{j}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </Field>
                <Field label="Effective from" hint="Historic bills keep their own rates">
                  <Input type="date" value={(form.effective_from || "").slice(0, 10)} className="rounded-none"
                    onChange={(e) => set({ effective_from: e.target.value })} data-testid="policy-effective-from" />
                </Field>
                <Field label="Department / Scheme">
                  <Input value={form.department_name || ""} className="rounded-none"
                    onChange={(e) => set({ department_name: e.target.value })} data-testid="policy-department" />
                </Field>
                <Field label="Payment due days">
                  <Input type="number" value={form.payment_due_days ?? 30} className="rounded-none num"
                    onChange={(e) => set({ payment_due_days: e.target.value })} data-testid="policy-due-days" />
                </Field>
              </div>

              <Group title="Training value & milestone split">
                <Field label="Billing method">
                  <Select value={form.training_method} onValueChange={(v) => set({ training_method: v })}>
                    <SelectTrigger className="rounded-none" data-testid="policy-method"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="hours_rate">Course hours × cost per hour</SelectItem>
                      <SelectItem value="fixed_per_candidate">Fixed rate per candidate</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
                {form.training_method === "fixed_per_candidate"
                  ? <Num label="Fixed rate per candidate" k="fixed_rate_per_candidate" form={form} set={set} required />
                  : <>
                    <Num label="Course hours" k="training_hours_override" form={form} set={set} />
                    <Num label="Cost per hour" k="training_rate_override" form={form} set={set} />
                  </>}
                <Num label="1st milestone %" k="milestone_1_pct" form={form} set={set} />
                <Num label="2nd milestone %" k="milestone_2_pct" form={form} set={set} />
                <Num label="3rd milestone %" k="milestone_3_pct" form={form} set={set} />
                <div className="md:col-span-3 text-xs flex items-center gap-2" data-testid="policy-ms-total">
                  {Math.abs(msTotal - 100) < 0.01
                    ? <><CheckCircle2 size={14} className="text-emerald-600" /> Milestone split totals 100%</>
                    : <><AlertTriangle size={14} className="text-red-600" /> <span className="text-red-700 font-semibold">Total is {msTotal}% — must be exactly 100%</span></>}
                </div>
              </Group>

              <Group title="Eligibility conditions">
                <Field label="1st milestone requires">
                  <Select value={form.m1_requires} onValueChange={(v) => set({ m1_requires: v })}>
                    <SelectTrigger className="rounded-none" data-testid="policy-m1-requires"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="enrollment">Enrollment only</SelectItem>
                      <SelectItem value="training_started">Training started</SelectItem>
                      <SelectItem value="attendance_min">Minimum attendance</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
                <Num label="1st milestone min attendance %" k="m1_min_attendance_pct" form={form} set={set} />
                <Num label="Assessment min attendance %" k="min_assessment_attendance_pct" form={form} set={set} />
                <Num label="Min training completion %" k="min_training_completion_pct" form={form} set={set} />
                <Num label="Minimum placement %" k="min_placement_pct" form={form} set={set} />
                <Num label="Retention months required" k="placement_retention_months" form={form} set={set} step="1" />
                <Toggle label="Placement verification required" value={form.placement_verification_required}
                  onChange={(v) => set({ placement_verification_required: v })} testId="policy-placement-verify"
                  hint="Employer + joining date proof before 3rd milestone" />
              </Group>

              <Group title="Failed candidate recovery">
                <Toggle label="Recovery applicable" value={form.recovery_applicable}
                  onChange={(v) => set({ recovery_applicable: v })} testId="policy-recovery-on" />
                <Field label="Recover at milestone">
                  <Select value={form.recovery_stage} onValueChange={(v) => set({ recovery_stage: v })}>
                    <SelectTrigger className="rounded-none" data-testid="policy-recovery-stage"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="2nd">2nd milestone</SelectItem>
                      <SelectItem value="3rd">3rd milestone</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
                <Num label="Recovery %" k="recovery_percent" form={form} set={set} />
                <Field label="Recovery basis">
                  <Select value={form.recovery_mode} onValueChange={(v) => set({ recovery_mode: v })}>
                    <SelectTrigger className="rounded-none" data-testid="policy-recovery-mode"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="billed">Whatever was billed earlier</SelectItem>
                      <SelectItem value="paid_only">Only if 1st milestone was received</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
                <Toggle label="Supplementary billing allowed" value={form.supplementary_allowed}
                  onChange={(v) => set({ supplementary_allowed: v })} testId="policy-supplementary" />
              </Group>

              <Group title="Uniform & assessment income">
                <Toggle label="Uniform billing" value={form.uniform_enabled}
                  onChange={(v) => set({ uniform_enabled: v })} testId="policy-uniform-on" />
                <Num label="Uniform rate per candidate" k="uniform_rate" form={form} set={set} required={form.uniform_enabled} />
                <Field label="Uniform billed with">
                  <Select value={form.uniform_milestone} onValueChange={(v) => set({ uniform_milestone: v })}>
                    <SelectTrigger className="rounded-none" data-testid="policy-uniform-ms"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {["1st", "2nd", "3rd"].map((m) => <SelectItem key={m} value={m}>{m} milestone</SelectItem>)}
                    </SelectContent>
                  </Select>
                </Field>
                <Field label="Uniform eligibility">
                  <Select value={form.uniform_eligibility} onValueChange={(v) => set({ uniform_eligibility: v })}>
                    <SelectTrigger className="rounded-none" data-testid="policy-uniform-elig"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all_enrolled">All enrolled</SelectItem>
                      <SelectItem value="all_assessed">All assessed</SelectItem>
                      <SelectItem value="passed">Only passed</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
                <Toggle label="Assessment fee billing" value={form.assessment_enabled}
                  onChange={(v) => set({ assessment_enabled: v })} testId="policy-assessment-on" />
                <Num label="Assessment fee per candidate" k="assessment_fee" form={form} set={set} required={form.assessment_enabled} />
                <Field label="Assessment billed with">
                  <Select value={form.assessment_milestone} onValueChange={(v) => set({ assessment_milestone: v })}>
                    <SelectTrigger className="rounded-none" data-testid="policy-assessment-ms"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {["1st", "2nd", "3rd"].map((m) => <SelectItem key={m} value={m}>{m} milestone</SelectItem>)}
                    </SelectContent>
                  </Select>
                </Field>
                <Field label="Assessment eligibility">
                  <Select value={form.assessment_eligibility} onValueChange={(v) => set({ assessment_eligibility: v })}>
                    <SelectTrigger className="rounded-none" data-testid="policy-assessment-elig"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all_assessed">All assessed</SelectItem>
                      <SelectItem value="passed">Only passed</SelectItem>
                      <SelectItem value="all_enrolled">All enrolled</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
              </Group>

              <Group title="Fooding & residential (attendance based)">
                <Toggle label="Fooding billing" value={form.fooding_enabled}
                  onChange={(v) => set({ fooding_enabled: v })} testId="policy-fooding-on" />
                <Num label="Fooding rate per candidate per day" k="fooding_rate_per_day" form={form} set={set}
                  required={form.fooding_enabled} />
                <Num label="Approved manday limit" k="max_approved_mandays" form={form} set={set} step="1"
                  hint="0 = no cap" />
                <Toggle label="Residential billing" value={form.residential_enabled}
                  onChange={(v) => set({ residential_enabled: v })} testId="policy-residential-on" />
                <Num label="Residential rate per candidate per day" k="residential_rate_per_day" form={form} set={set}
                  required={form.residential_enabled} />
                <Toggle label="Bill declared holidays" value={form.bill_holidays}
                  onChange={(v) => set({ bill_holidays: v })} testId="policy-bill-holidays" />
              </Group>

              <Group title="Tax treatment">
                <Toggle label="GST applicable" value={form.gst_applicable}
                  onChange={(v) => set({ gst_applicable: v })} testId="policy-gst-on" />
                <Num label="GST rate %" k="gst_rate" form={form} set={set} required={form.gst_applicable} />
                <Num label="GST-TDS %" k="gst_tds_rate" form={form} set={set} />
                <Num label="TDS % — training" k="tds_training" form={form} set={set} />
                <Num label="TDS % — uniform" k="tds_uniform" form={form} set={set} />
                <Num label="TDS % — assessment" k="tds_assessment" form={form} set={set} />
                <Num label="TDS % — fooding" k="tds_fooding" form={form} set={set} />
                <Num label="TDS % — residential" k="tds_residential" form={form} set={set} />
                <Toggle label="TDS after recovery adjustment" value={form.tds_base_after_recovery}
                  onChange={(v) => set({ tds_base_after_recovery: v })} testId="policy-tds-after-recovery" />
              </Group>

              <Field label="Notes">
                <Textarea rows={2} value={form.notes || ""} className="rounded-none"
                  onChange={(e) => set({ notes: e.target.value })} data-testid="policy-notes"
                  placeholder="Why this configuration / revision was made" />
              </Field>

              {versions && (
                <div className="border border-[var(--border)] p-3" data-testid="policy-versions">
                  <div className="overline mb-2">Version history</div>
                  <div className="max-h-56 overflow-y-auto text-xs space-y-1">
                    {versions.map((v) => (
                      <div key={`${v.version}-${v.saved_at}`} className="flex justify-between border-b border-dashed py-1">
                        <span>v{v.version} · {v.job_role || "Whole WO"} · {String(v.saved_at || "").slice(0, 16).replace("T", " ")}</span>
                        <span className="text-[var(--muted)]">{v.saved_by_name || ""}</span>
                      </div>
                    ))}
                    {!versions.length && <div className="text-[var(--muted)]">No revision yet</div>}
                  </div>
                </div>
              )}
            </div>
          )}
          <DialogFooter className="gap-2">
            <Button variant="outline" className="rounded-none gap-1" onClick={showVersions} data-testid="policy-versions-btn">
              <History size={13} /> Version history
            </Button>
            <Button className="brand-btn rounded-none gap-1" onClick={save} disabled={saving || !form}
              data-testid="policy-save-btn">
              <Save size={13} /> {saving ? "Saving…" : "Save configuration"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
