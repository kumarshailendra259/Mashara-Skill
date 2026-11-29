import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowRight, Check, Layers, Link2, Pencil, Plus, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { inr } from "@/lib/i18n";
import { useAuth } from "@/context/AuthContext";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import CenterShell, { useCenterPage } from "@/pages/center/CenterShell";
import { Btn, fmtDate, num, STEPS } from "@/pages/center/kit";
import { Field, LockNote, Panel, run, Stats, useRefs } from "@/pages/center/parts";
import BatchFormDialog from "@/components/batch/BatchFormDialog";
import BatchBulkDialog from "@/components/batch/BatchBulkDialog";
import { PortalStatusCells, PortalStatusHeaders, usePortalBatchStatus } from "@/components/PortalBatchStatus";

const STAGES = ["Draft", "Upcoming", "Active", "Training Completed", "Assessment Pending", "Assessment Completed",
  "Certification Pending", "Certified", "Placement in Progress", "Closed"];

function Lifecycle({ batch, raw, can, refresh }) {
  const current = raw.lifecycle_status || (batch.status === "Closed" ? "Closed" : "Draft");
  const at = STAGES.indexOf(current);
  const [to, setTo] = useState("");
  const [remarks, setRemarks] = useState("");
  const move = async () => {
    const r = await run(() => api.patch(`/batches/${batch.id}/lifecycle`, null, { params: { to, ...(remarks.trim() ? { remarks: remarks.trim() } : {}) } }),
      `Batch moved to ${to}`);
    if (r) { setTo(""); setRemarks(""); refresh(); }
  };
  return (
    <Panel title="Lifecycle Stage" hint="Where this batch stands between creation and closure" testid="batch-lifecycle">
      <ol className="flex flex-wrap gap-y-2">
        {STAGES.map((s, i) => (
          <li key={s} className="flex items-center" data-testid={`lifecycle-stage-${i}`}>
            <span className={`inline-flex items-center gap-1.5 h-8 px-3 rounded-full text-xs font-semibold border ${i === at ? "erp-accent-bg border-transparent"
              : i < at ? "bg-emerald-50 text-emerald-700 border-emerald-200" : "bg-white text-slate-400 border-slate-200"}`}>
              {i < at && <Check size={12} strokeWidth={3} />}{s}
            </span>
            {i < STAGES.length - 1 && <span className={`w-4 h-px ${i < at ? "bg-emerald-300" : "bg-slate-200"}`} />}
          </li>
        ))}
      </ol>
      {can.write && current !== "Closed" && (
        <div className="mt-4 pt-4 border-t border-slate-100 flex flex-wrap items-end gap-3">
          <Field label="Move to stage" className="w-56">
            <Select value={to || undefined} onValueChange={setTo}>
              <SelectTrigger className="h-9" data-testid="lifecycle-to"><SelectValue placeholder="Choose stage" /></SelectTrigger>
              <SelectContent>{STAGES.filter((s) => s !== current && s !== "Closed").map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
            </Select>
          </Field>
          <Field label="Remarks" className="flex-1 min-w-[200px]">
            <Input value={remarks} onChange={(e) => setRemarks(e.target.value)} className="h-9" placeholder="Optional" data-testid="lifecycle-remarks" />
          </Field>
          <Btn tone="primary" onClick={move} disabled={!to} className="h-9" data-testid="lifecycle-move">Update stage</Btn>
          <span className="text-[11px] text-slate-500 basis-full">Moving back to an earlier stage needs an administrator. A batch is closed from Batch Closure, after its checklist.</span>
        </div>
      )}
    </Panel>
  );
}

function BatchWorkspace({ batch, raw, detail, can, refresh, ctl, onEdit, onDelete }) {
  const open = (key) => detail.pages.includes(key);
  const facts = [
    ["Job role", raw.job_role || batch.job_role || "—"], ["Job role hours", raw.job_role_hours || "—"], ["Category", raw.category || "—"],
    ["Financial year", batch.fy || "—"], ["Training type", raw.training_type || "—"], ["SDMS batch ID", batch.sdms_batch_id || "—"],
    ["Per hour rate", raw.final_rate ? `₹${Number(raw.final_rate).toFixed(2)}` : "—"], ["Work order value", batch.wo_value ? inr(batch.wo_value) : "—"],
    ["Sanctioned target", batch.target_id ? "Linked" : "Legacy batch (no target)"], ["Created on", fmtDate(batch.created_at)],
  ];
  const stats = [
    { key: "capacity", label: "Capacity", value: num(batch.capacity), sub: `${num(batch.available)} seats open` },
    { key: "enrolled", label: "Enrolled", value: num(batch.enrolled), sub: `${batch.fill_pct}% filled`, page: "enrollment" },
    { key: "attendance", label: "Attendance", value: batch.att_pct == null ? "—" : `${batch.att_pct}%`, sub: `${batch.days_marked} day(s) marked`, page: "attendance",
      tone: batch.att_pct != null && batch.att_pct < 75 ? "red" : undefined },
    { key: "passed", label: "Passed", value: num(batch.passed), sub: `${num(batch.appeared)} appeared`, page: "assessment" },
    { key: "certified", label: "Certificates", value: num(batch.cert_done), sub: `${num(batch.cert_pending)} pending`, page: "certification" },
    { key: "placed", label: "Placed", value: num(batch.placed), sub: `${num(batch.unplaced)} unplaced`, page: "placement" },
  ];
  return (
    <>
      {batch.status === "Closed" && <LockNote>This batch is closed{batch.closed_at ? ` (${fmtDate(batch.closed_at)})` : ""}. Its details are locked; an administrator can reopen it from Batch Closure.</LockNote>}
      <Stats items={stats} />
      <Lifecycle batch={batch} raw={raw} can={can} refresh={refresh} />
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2">
          <Panel title="Batch Details" testid="batch-details" actions={(
            <>
              {can.write && <Btn icon={Pencil} onClick={() => onEdit(batch.id)} data-testid="batch-edit">Edit</Btn>}
              {can.admin && <Btn tone="danger" icon={Trash2} onClick={() => onDelete(batch)} data-testid="batch-delete">Delete</Btn>}
            </>
          )}>
            <dl className="grid grid-cols-2 md:grid-cols-3 gap-x-5 gap-y-3">
              {facts.map(([k, v]) => (
                <div key={k} className="min-w-0">
                  <dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">{k}</dt>
                  <dd className="text-[13px] font-medium text-slate-800 truncate" title={String(v)}>{v}</dd>
                </div>
              ))}
            </dl>
          </Panel>
        </div>
        <Panel title="Continue with this batch" testid="batch-next-steps">
          <ul className="space-y-1">
            {STEPS.filter((s) => !["work-orders", "batches"].includes(s.key) && open(s.key)).map((s) => (
              <li key={s.key}>
                <Link to={ctl.linkTo(s.path, { batch: batch.id })} data-testid={`batch-goto-${s.key}`}
                  className="flex items-center gap-2.5 px-2 py-2 -mx-2 rounded-lg text-[13px] font-medium text-slate-700 hover:bg-[var(--mod-soft)] hover:text-[var(--mod)] transition-colors">
                  <s.icon size={15} /><span className="flex-1">{s.label}</span><ArrowRight size={13} className="text-slate-300" />
                </Link>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
      <Panel title="Stage History" testid="batch-history">
        {detail.history.length === 0 ? <div className="text-xs text-slate-400">No stage change has been recorded for this batch.</div> : (
          <ul className="space-y-2.5">
            {[...detail.history].reverse().map((h, i) => (
              <li key={i} className="flex items-start gap-3 text-[13px]">
                <span className="mt-1.5 w-2 h-2 rounded-full shrink-0 bg-[var(--mod)]" />
                <span className="flex-1 min-w-0">
                  <span className="font-semibold text-slate-800">{h.from || "—"} → {h.to}</span>
                  <span className="text-slate-500"> · {h.by_user_name || "System"} · {fmtDate(h.at)}</span>
                  {h.remarks && <span className="block text-xs text-slate-500">{h.remarks}</span>}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </>
  );
}

export default function BatchesPage() {
  const ctl = useCenterPage("batches");
  const { user } = useAuth();
  const refs = useRefs();
  const portal = usePortalBatchStatus();
  const [params] = useSearchParams();
  const can = ctl.data?.can || {};
  const planner = ["admin", "manager", "senior_manager"].includes(user?.role);
  const [form, setForm] = useState({ open: false, initial: null, targetId: "" });
  const [bulk, setBulk] = useState(false);
  const [linking, setLinking] = useState(false);

  // "Create Batch" on a target (Work Orders page) lands here with ?new=1&target=<id>.
  useEffect(() => {
    if (!params.get("new") || !ctl.data) return;
    if (ctl.data.can.write) setForm({ open: true, initial: null, targetId: params.get("target") || "" });
    else toast.error("Your role cannot create batches");
    ctl.go({ new: "", target: "" });
  }, [params, ctl.data]); // eslint-disable-line react-hooks/exhaustive-deps

  const edit = async (id) => {
    const r = await run(() => api.get(`/center-ops/batches/${id}`, { params: { page: "batches" } }));
    if (r) setForm({ open: true, initial: r.data.raw, targetId: "" });
  };
  const remove = async (b) => {
    if (!window.confirm(`Delete batch "${b.name}"? Its target seats are released and its billing entries are removed. This cannot be undone.`)) return;
    if (await run(() => api.delete(`/batches/${b.id}`), "Batch deleted")) { if (ctl.batchId) ctl.closeBatch(); ctl.load(); }
  };
  const linkWorkOrders = async () => {
    if (!window.confirm("Link every batch that has no work order to the matching active work order (same project, center and FY)? Only missing links are filled.")) return;
    setLinking(true);
    const r = await run(() => api.post("/batches/reconcile-work-orders"),
      (res) => `${res.data.linked} batch(es) linked · ${res.data.ambiguous} with more than one match · ${res.data.no_match} without a match`);
    setLinking(false);
    if (r) ctl.load();
  };

  return (
    <>
      <CenterShell ctl={ctl} title="Batch Creation & Tracking" subtitle="Create batches against sanctioned targets and track their dates, capacity and stage" icon={Layers}
        onRowClick={(r) => ctl.openBatch(r.id)}
        extraHead={<PortalStatusHeaders />} extraCells={(r) => <PortalStatusCells status={portal[r.id]} batchId={r.id} />}
        rowActions={(r) => (
          <>
            {can.write && <Btn tone="ghost" icon={Pencil} onClick={() => edit(r.id)} data-testid={`batch-edit-${r.id}`}>Edit</Btn>}
            {can.admin && <Btn tone="ghost" icon={Trash2} onClick={() => remove(r)} className="hover:text-red-700" data-testid={`batch-delete-${r.id}`} aria-label="Delete batch" />}
          </>
        )}
        viewToolbar={() => (can.write && ctl.tab === "no_wo"
          ? <Btn icon={Link2} onClick={linkWorkOrders} disabled={linking} data-testid="batches-link-wo">{linking ? "Linking…" : "Link matching work orders"}</Btn> : null)}
        headerActions={can.write && (
          <>
            {planner && <Btn icon={Upload} onClick={() => setBulk(true)} data-testid="batch-bulk">Bulk Create</Btn>}
            <Btn tone="primary" icon={Plus} onClick={() => setForm({ open: true, initial: null, targetId: "" })} data-testid="batch-add">Create Batch</Btn>
          </>
        )}
        workspace={(w) => <BatchWorkspace {...w} ctl={ctl} onEdit={edit} onDelete={remove} />} />

      <BatchFormDialog open={form.open} initial={form.initial} prefillTargetId={form.targetId} onClose={() => setForm({ open: false, initial: null, targetId: "" })}
        onSaved={ctl.reload}
        projects={refs.projects} centers={refs.centers} companies={refs.companies} />
      <BatchBulkDialog open={bulk} onClose={() => setBulk(false)} onDone={ctl.load} />
    </>
  );
}
