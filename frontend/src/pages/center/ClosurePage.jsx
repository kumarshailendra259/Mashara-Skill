import React, { useCallback, useEffect, useState } from "react";
import { CalendarClock, Check, CheckCircle2, Download, FileText, Flag, Lock, Plus, RotateCcw, Save, Settings2, ShieldAlert, Trash2, Upload, X, XCircle } from "lucide-react";
import { toast } from "sonner";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import CenterShell, { useCenterPage } from "@/pages/center/CenterShell";
import { Btn, fmtDate, StatusBadge, upload } from "@/pages/center/kit";
import { Field, FileBtn, grab, Panel, run } from "@/pages/center/parts";

const DOC_TYPES = ".pdf,.jpg,.jpeg,.png";
const RULE_ROLES = ["admin", "super_admin", "manager", "senior_manager"];
const REQUEST_ROLES = ["admin", "super_admin", "manager", "senior_manager", "hr", "center_manager"];
const DOC_ROLES = ["center_manager", "hr"];

function ExtensionDialog({ batch, batches, onClose, onDone }) {
  const [d, setD] = useState({ batch_id: "", new_end_date: "", reason: "" });
  const open = Boolean(batch || batches);
  useEffect(() => { if (open) setD({ batch_id: batch?.id || "", new_end_date: "", reason: "" }); }, [open, batch]);
  const chosen = batch || (batches || []).find((b) => b.id === d.batch_id);
  const submit = async () => {
    if (!d.batch_id) return toast.error("Choose a batch");
    if (!d.new_end_date || (chosen?.end_date && d.new_end_date <= chosen.end_date)) return toast.error("The new end date must be after the current end date");
    if (d.reason.trim().length < 3) return toast.error("Give the reason for the extension");
    if (await run(() => api.post("/batch-extension-requests", d), "Extension request sent for approval")) { onClose(); onDone(); }
    return null;
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="extension-dialog">
        <DialogHeader><DialogTitle>Request End-Date Extension</DialogTitle><DialogDescription>An administrator decides the request. The new end date applies once it is approved.</DialogDescription></DialogHeader>
        <div className="space-y-3">
          {batch ? <div className="text-sm font-semibold text-slate-800">{batch.name}</div> : (
            <Field label="Batch *">
              <Select value={d.batch_id || undefined} onValueChange={(v) => setD({ ...d, batch_id: v })}>
                <SelectTrigger data-testid="extension-batch"><SelectValue placeholder="Choose a batch" /></SelectTrigger>
                <SelectContent className="max-h-72">{(batches || []).map((b) => <SelectItem key={b.id} value={b.id}>{b.name} · ends {fmtDate(b.end_date)}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
          )}
          {chosen && <div className="text-xs text-slate-500">Current end date: <b>{fmtDate(chosen.end_date)}</b></div>}
          <Field label="New end date *"><Input type="date" value={d.new_end_date} min={chosen?.end_date} onChange={(e) => setD({ ...d, new_end_date: e.target.value })} data-testid="extension-date" /></Field>
          <Field label="Reason *"><Textarea rows={3} value={d.reason} onChange={(e) => setD({ ...d, reason: e.target.value })} placeholder="e.g. Training days lost to heavy rain" data-testid="extension-reason" /></Field>
        </div>
        <DialogFooter>
          <Btn onClick={onClose} className="h-9 px-4">Cancel</Btn>
          <Btn tone="primary" onClick={submit} className="h-9 px-4" data-testid="extension-submit">Send request</Btn>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Extensions({ data, refresh }) {
  const { user } = useAuth();
  const isAdmin = Boolean(data.can.admin);
  const [status, setStatus] = useState("pending");
  const [rows, setRows] = useState(null);
  const [asking, setAsking] = useState(false);
  const [reject, setReject] = useState(null);
  const load = useCallback(() => api.get("/batch-extension-requests", { params: status === "all" ? {} : { status } })
    .then((r) => setRows(r.data || [])).catch((e) => { toast.error(formatError(e)); setRows([]); }), [status]);
  useEffect(() => { load(); }, [load]);
  const done = () => { load(); refresh(); };
  const open = data.rows.filter((b) => b.closure_state !== "closed" && b.end_date);
  const approve = async (r) => {
    if (!window.confirm(`Extend "${r.batch_name}" from ${fmtDate(r.current_end_date)} to ${fmtDate(r.new_end_date)}?`)) return;
    if (await run(() => api.patch(`/batch-extension-requests/${r.id}/approve`), `End date extended to ${fmtDate(r.new_end_date)}`)) done();
  };
  const doReject = async () => {
    if (!reject.reason.trim()) return toast.error("Give the reason for rejecting");
    if (await run(() => api.patch(`/batch-extension-requests/${reject.row.id}/reject`, { rejection_reason: reject.reason }), "Request rejected")) { setReject(null); done(); }
    return null;
  };
  return (
    <Panel title="End-Date Extension Requests" flush testid="extensions-panel"
      hint="A batch that needs more training days asks for a later end date here, before it is closed"
      actions={(
        <>
          <Select value={status} onValueChange={setStatus}>
            <SelectTrigger className="h-8 w-36 text-xs" data-testid="extensions-status"><SelectValue /></SelectTrigger>
            <SelectContent>{[["pending", "Pending"], ["approved", "Approved"], ["rejected", "Rejected"], ["all", "All"]].map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}</SelectContent>
          </Select>
          {REQUEST_ROLES.includes(user?.role) && <Btn tone="primary" icon={CalendarClock} onClick={() => setAsking(true)} disabled={!open.length} data-testid="extensions-request">Request extension</Btn>}
        </>
      )}>
      <div className="overflow-auto">
        <table className="w-full text-[13px] min-w-max" data-testid="extensions-table">
          <thead className="bg-slate-50">
            <tr className="[&>th]:px-3 [&>th]:py-2.5 [&>th]:text-left [&>th]:text-[11px] [&>th]:font-bold [&>th]:uppercase [&>th]:tracking-wider [&>th]:text-slate-500">
              <th>Batch</th><th>Current End</th><th>Requested End</th><th>Reason</th><th>Requested By</th><th>Status</th><th className="!text-right">Decision</th>
            </tr>
          </thead>
          <tbody>
            {rows === null && <tr><td colSpan={7} className="px-3 py-8 text-center text-slate-400">Loading…</td></tr>}
            {rows?.length === 0 && <tr><td colSpan={7} className="px-3 py-10 text-center text-slate-400" data-testid="extensions-empty">No {status === "all" ? "" : `${status} `}extension request.</td></tr>}
            {(rows || []).map((r) => (
              <tr key={r.id} className="border-t border-slate-100 [&>td]:px-3 [&>td]:py-2.5" data-testid={`extension-row-${r.id}`}>
                <td className="font-semibold text-slate-900">{r.batch_name}</td><td>{fmtDate(r.current_end_date)}</td>
                <td className="font-semibold text-emerald-700">{fmtDate(r.new_end_date)}</td>
                <td className="max-w-xs truncate" title={r.reason}>{r.reason}</td>
                <td>{r.requested_by_name}<span className="block text-[11px] text-slate-500">{fmtDate(r.requested_at)}</span></td>
                <td><StatusBadge value={r.status[0].toUpperCase() + r.status.slice(1)} tone={r.status === "approved" ? "green" : r.status === "rejected" ? "red" : "amber"} /></td>
                <td className="text-right whitespace-nowrap">
                  {r.status === "pending" && isAdmin && (
                    <>
                      <Btn tone="primary" icon={Check} onClick={() => approve(r)} data-testid={`extension-approve-${r.id}`}>Approve</Btn>
                      <Btn tone="danger" icon={X} onClick={() => setReject({ row: r, reason: "" })} className="ml-1.5" data-testid={`extension-reject-${r.id}`}>Reject</Btn>
                    </>
                  )}
                  {r.status === "pending" && !isAdmin && <span className="text-xs text-slate-500">Waiting for an administrator</span>}
                  {r.status === "approved" && <span className="text-xs text-emerald-700">by {r.approved_by_name}</span>}
                  {r.status === "rejected" && <span className="text-xs text-red-700" title={r.rejection_reason}>{r.rejection_reason}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ExtensionDialog batches={asking ? open : null} onClose={() => setAsking(false)} onDone={done} />
      <Dialog open={Boolean(reject)} onOpenChange={(o) => !o && setReject(null)}>
        <DialogContent className="max-w-md" data-testid="extension-reject-dialog">
          <DialogHeader><DialogTitle>Reject Extension Request</DialogTitle><DialogDescription>The requester sees this reason.</DialogDescription></DialogHeader>
          {reject && <Textarea rows={3} value={reject.reason} onChange={(e) => setReject({ ...reject, reason: e.target.value })} placeholder="Reason" data-testid="extension-reject-reason" />}
          <DialogFooter>
            <Btn onClick={() => setReject(null)} className="h-9 px-4">Cancel</Btn>
            <Btn tone="danger" onClick={doReject} className="h-9 px-4" data-testid="extension-reject-confirm">Reject request</Btn>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Panel>
  );
}

function RuleCard({ rule, canEdit, onSaved }) {
  const [r, setR] = useState(rule);
  const [doc, setDoc] = useState("");
  const [saving, setSaving] = useState(false);
  useEffect(() => { setR(rule); }, [rule]);
  const dirty = JSON.stringify(r) !== JSON.stringify(rule);
  const addDoc = () => {
    const name = doc.trim();
    if (name && !r.required_documents.includes(name)) setR({ ...r, required_documents: [...r.required_documents, name] });
    setDoc("");
  };
  const save = async () => {
    setSaving(true);
    const body = { min_attendance_pct: Number(r.min_attendance_pct) || 0, min_placement_pct: Number(r.min_placement_pct) || 0,
      require_assessment: r.require_assessment, require_certification: r.require_certification, required_documents: r.required_documents };
    const ok = await run(() => api.put(`/center-ops/closure-requirements/${rule.project_id}`, body), `Closure conditions of ${rule.project} saved`);
    setSaving(false);
    if (ok) onSaved();
  };
  const pct = (k, label) => (
    <Field label={label}>
      <Input type="number" min={0} max={100} value={r[k]} disabled={!canEdit} onChange={(e) => setR({ ...r, [k]: e.target.value })} className="h-9" data-testid={`rule-${k}-${rule.project_id}`} />
    </Field>
  );
  const flag = (k, label) => (
    <label className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 h-9 text-[13px] text-slate-700">
      {label}<Switch checked={Boolean(r[k])} disabled={!canEdit} onCheckedChange={(v) => setR({ ...r, [k]: v })} data-testid={`rule-${k}-${rule.project_id}`} />
    </label>
  );
  return (
    <div className="erp-card p-4 sm:p-5" data-testid={`rule-card-${rule.project_id}`}>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2 min-w-0">
          <h3 className="text-[15px] font-bold tracking-tight text-slate-900 truncate">{rule.project}</h3>
          <StatusBadge value={rule.is_default ? "Standard conditions" : "Project conditions"} tone={rule.is_default ? "slate" : "blue"} />
        </div>
        {canEdit && <Btn tone="primary" icon={Save} onClick={save} disabled={!dirty || saving} data-testid={`rule-save-${rule.project_id}`}>{saving ? "Saving…" : "Save conditions"}</Btn>}
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {pct("min_attendance_pct", "Minimum attendance %")}
        {pct("min_placement_pct", "Minimum placement %")}
        <Field label="Assessment">{flag("require_assessment", "Results for everyone")}</Field>
        <Field label="Certification">{flag("require_certification", "Certificates recorded")}</Field>
      </div>
      <div className="mt-3">
        <span className="block text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-1">Documents required before closure</span>
        <div className="flex flex-wrap items-center gap-1.5">
          {r.required_documents.length === 0 && <span className="text-xs text-slate-400">No document is required</span>}
          {r.required_documents.map((name) => (
            <span key={name} className="inline-flex items-center gap-1 h-7 pl-2.5 pr-1 rounded-full bg-slate-100 text-xs font-medium text-slate-700">
              {name}
              {canEdit && (
                <button type="button" onClick={() => setR({ ...r, required_documents: r.required_documents.filter((x) => x !== name) })} aria-label={`Remove ${name}`}
                  className="w-5 h-5 rounded-full inline-flex items-center justify-center hover:bg-slate-200" data-testid={`rule-doc-remove-${rule.project_id}-${name}`}><X size={11} /></button>
              )}
            </span>
          ))}
          {canEdit && (
            <span className="inline-flex items-center gap-1">
              <Input value={doc} onChange={(e) => setDoc(e.target.value)} onKeyDown={(e) => e.key === "Enter" && addDoc()} placeholder="e.g. Assessment report" className="h-7 w-48 text-xs" data-testid={`rule-doc-input-${rule.project_id}`} />
              <Btn icon={Plus} onClick={addDoc} className="h-7" data-testid={`rule-doc-add-${rule.project_id}`}>Add</Btn>
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

function Rules({ data, refresh }) {
  const { user } = useAuth();
  const canEdit = RULE_ROLES.includes(user?.role);
  const rules = data.extra.requirements;
  return (
    <div className="space-y-3" data-testid="closure-rules">
      <p className="text-xs text-slate-500">
        A batch can be closed only when every condition of its project is met. {canEdit ? "Change the conditions of a project here; they apply to all its batches that are not yet closed." : "These conditions are set by an administrator or manager."}
      </p>
      {rules.length === 0 && <div className="erp-card p-8 text-center text-sm text-slate-400">No project has a batch for the selected filters.</div>}
      {rules.map((r) => <RuleCard key={r.project_id} rule={r} canEdit={canEdit} onSaved={refresh} />)}
    </div>
  );
}

function ClosureWorkspace({ batch, detail, can, refresh }) {
  const { user } = useAuth();
  const bid = batch.id;
  const closed = batch.status === "Closed";
  const failed = batch.checks.filter((c) => !c.ok);
  const canDocs = !closed && (can.write || DOC_ROLES.includes(user?.role));
  const required = batch.requirement.required_documents;
  const have = Object.fromEntries(batch.closure_documents.map((d) => [d.name, d]));
  const extras = batch.closure_documents.filter((d) => !required.includes(d.name));
  const [remarks, setRemarks] = useState("");
  const [override, setOverride] = useState(null);
  const [reopen, setReopen] = useState(null);
  const [other, setOther] = useState("");
  const [extend, setExtend] = useState(false);
  const [busy, setBusy] = useState(false);
  const ap = batch.closure_approval || {};

  const attach = async (name, file) => {
    if (!name.trim()) return toast.error("Name the document first");
    if (await run(() => upload(`/center-ops/batches/${bid}/closure-documents`, file, { name: name.trim() }), `${name.trim()} uploaded`)) { setOther(""); refresh(); }
    return null;
  };
  const detach = async (d) => {
    if (window.confirm(`Remove "${d.name}"?`) && await run(() => api.delete(`/center-ops/batches/${bid}/closure-documents/${d.id}`), "Document removed")) refresh();
  };
  const close = async (body, ok) => {
    setBusy(true);
    const r = await run(() => api.post(`/center-ops/batches/${bid}/close`, body), ok);
    setBusy(false);
    if (r) { setOverride(null); setRemarks(""); refresh(); }
  };
  const doReopen = async () => {
    if (reopen.trim().length < 5) return toast.error("Give the reason for reopening (at least 5 characters)");
    if (await run(() => api.post(`/center-ops/batches/${bid}/reopen`, { reason: reopen.trim() }), "Batch reopened")) { setReopen(null); refresh(); }
    return null;
  };
  const docRow = (name, d) => (
    <li key={name} className="flex flex-wrap items-center gap-2 py-2" data-testid={`closure-doc-${name}`}>
      <span className={`w-6 h-6 rounded-full inline-flex items-center justify-center shrink-0 ${d ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-600"}`}>{d ? <Check size={13} strokeWidth={3} /> : <X size={13} strokeWidth={3} />}</span>
      <span className="flex-1 min-w-[140px]">
        <span className="block text-[13px] font-medium text-slate-800">{name}</span>
        <span className="block text-[11px] text-slate-500">{d ? `${d.file_name} · ${d.uploaded_by_name || ""} · ${fmtDate(d.uploaded_at)}` : "Not uploaded"}</span>
      </span>
      {d && <Btn tone="ghost" icon={Download} onClick={() => grab(`/center-ops/batches/${bid}/closure-documents/${d.id}`, d.file_name)} data-testid={`closure-doc-download-${name}`}>Download</Btn>}
      {canDocs && <FileBtn icon={Upload} accept={DOC_TYPES} onFile={(f) => attach(name, f)} testid={`closure-doc-upload-${name}`}>{d ? "Replace" : "Upload"}</FileBtn>}
      {d && canDocs && <Btn tone="ghost" icon={Trash2} onClick={() => detach(d)} className="hover:text-red-700" data-testid={`closure-doc-remove-${name}`} aria-label={`Remove ${name}`} />}
    </li>
  );

  return (
    <>
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <div className="lg:col-span-3 space-y-4">
          <Panel title="Closure Checklist" testid="closure-checklist"
            hint={`Conditions of ${batch.project}: attendance ${batch.requirement.min_attendance_pct}% · placement ${batch.requirement.min_placement_pct}%`}
            actions={<StatusBadge value={closed ? "Closed" : failed.length ? `${failed.length} incomplete` : "All complete"} tone={closed ? "slate" : failed.length ? "amber" : "green"} testid="closure-checklist-state" />}>
            <ul className="divide-y divide-slate-100">
              {batch.checks.map((c) => (
                <li key={c.key} className="flex items-start gap-3 py-2.5" data-testid={`closure-check-${c.key}`} data-ok={c.ok ? "yes" : "no"}>
                  <span className={`mt-0.5 w-6 h-6 rounded-full inline-flex items-center justify-center shrink-0 ${c.ok ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-600"}`}>
                    {c.ok ? <Check size={13} strokeWidth={3} /> : <X size={13} strokeWidth={3} />}
                  </span>
                  <span className="min-w-0">
                    <span className="block text-[13px] font-semibold text-slate-800">{c.label}</span>
                    <span className={`block text-xs ${c.ok ? "text-slate-500" : "text-red-700"}`}>{c.note}</span>
                  </span>
                </li>
              ))}
            </ul>
          </Panel>

          <Panel title="Closure Documents" testid="closure-documents" hint="PDF, JPG or PNG, up to 5 MB each">
            {required.length === 0 && extras.length === 0 && <div className="text-xs text-slate-400 mb-2">No document is required for this project.</div>}
            <ul className="divide-y divide-slate-100">
              {required.map((name) => docRow(name, have[name]))}
              {extras.map((d) => docRow(d.name, d))}
            </ul>
            {canDocs && (
              <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-end gap-2">
                <Field label="Another document" className="flex-1 min-w-[200px]"><Input value={other} onChange={(e) => setOther(e.target.value)} placeholder="Document name" className="h-9" data-testid="closure-doc-other-name" /></Field>
                <FileBtn icon={Upload} accept={DOC_TYPES} onFile={(f) => attach(other, f)} disabled={!other.trim()} className="h-9" testid="closure-doc-other-upload">Upload</FileBtn>
              </div>
            )}
          </Panel>
        </div>

        <div className="lg:col-span-2 space-y-4">
          <Panel title={closed ? "Closure" : "Approve Closure"} testid="closure-decision">
            {closed ? (
              <div className="space-y-3">
                <div className="flex items-start gap-2.5 text-[13px] text-slate-700">
                  <Lock size={16} className="mt-0.5 shrink-0 text-slate-500" />
                  <span>Closed on <b>{fmtDate(batch.closed_at)}</b>{batch.closed_by ? <> by <b>{batch.closed_by}</b></> : null}. <span className="text-slate-500">{batch.closed_how}.</span></span>
                </div>
                {ap.override && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900" data-testid="closure-override-note">
                    <b>Closed with an administrator override.</b> Reason: {ap.override_reason}
                    {ap.failed_checks?.length > 0 && <span className="block mt-1">Incomplete at closure: {ap.failed_checks.join(", ")}</span>}
                  </div>
                )}
                {ap.remarks && <div className="text-xs text-slate-500">Remarks: {ap.remarks}</div>}
                {can.admin && <Btn icon={RotateCcw} onClick={() => setReopen("")} data-testid="closure-reopen">Reopen batch</Btn>}
              </div>
            ) : failed.length === 0 ? (
              <div className="space-y-3">
                <div className="flex items-center gap-2 text-[13px] text-emerald-700 font-semibold"><CheckCircle2 size={16} /> Every condition is met. This batch can be closed.</div>
                {can.approve ? (
                  <>
                    <Field label="Remarks"><Input value={remarks} onChange={(e) => setRemarks(e.target.value)} placeholder="Optional" className="h-9" data-testid="closure-remarks" /></Field>
                    <Btn tone="primary" icon={Flag} disabled={busy} className="h-9 px-4" data-testid="closure-approve"
                      onClick={() => window.confirm(`Close batch ${batch.name}? Its training records are locked once it is closed.`) && close({ remarks }, "Batch closed")}>
                      Approve closure
                    </Btn>
                  </>
                ) : <div className="text-xs text-slate-500" data-testid="closure-no-approve">Closure is approved by an administrator, manager or accountant.</div>}
              </div>
            ) : (
              <div className="space-y-3">
                <div className="flex items-start gap-2 text-[13px] text-amber-800" data-testid="closure-blocked">
                  <XCircle size={16} className="mt-0.5 shrink-0" />
                  <span><b>This batch cannot be closed yet.</b> {failed.length} condition{failed.length === 1 ? " is" : "s are"} incomplete: {failed.map((c) => c.label).join(", ")}.</span>
                </div>
                {can.admin
                  ? <Btn tone="danger" icon={ShieldAlert} onClick={() => setOverride("")} data-testid="closure-override">Close with administrator override</Btn>
                  : <div className="text-xs text-slate-500">Complete the conditions above, or ask an administrator to override them.</div>}
              </div>
            )}
            {!closed && batch.end_date && REQUEST_ROLES.includes(user?.role) && (
              <div className="mt-4 pt-3 border-t border-slate-100">
                <Btn icon={CalendarClock} onClick={() => setExtend(true)} data-testid="closure-extend">Request end-date extension</Btn>
              </div>
            )}
          </Panel>

          <Panel title="Closure History" testid="closure-history">
            {detail.closure_history.length === 0 ? <div className="text-xs text-slate-400">This batch has not been closed or reopened through the checklist.</div> : (
              <ul className="space-y-2.5">
                {[...detail.closure_history].reverse().map((h, i) => (
                  <li key={i} className="flex items-start gap-3 text-[13px]">
                    <span className={`mt-1.5 w-2 h-2 rounded-full shrink-0 ${h.action === "closed" ? "bg-slate-700" : "bg-blue-500"}`} />
                    <span className="min-w-0">
                      <span className="font-semibold text-slate-800">{h.action === "closed" ? (h.override ? "Closed with override" : "Closed") : "Reopened"}</span>
                      <span className="text-slate-500"> · {h.by_name} · {fmtDate(h.at)}</span>
                      {h.reason && <span className="block text-xs text-slate-500">{h.reason}</span>}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>

      <Dialog open={override !== null} onOpenChange={(o) => !o && setOverride(null)}>
        <DialogContent className="max-w-lg" data-testid="closure-override-dialog">
          <DialogHeader>
            <DialogTitle>Close with Administrator Override</DialogTitle>
            <DialogDescription>{batch.name} does not meet its closure conditions. The override, your name and the reason are recorded on the batch.</DialogDescription>
          </DialogHeader>
          <ul className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800 space-y-1">
            {failed.map((c) => <li key={c.key}><b>{c.label}:</b> {c.note}</li>)}
          </ul>
          <Field label="Reason for the override * (at least 10 characters)">
            <Textarea rows={3} value={override || ""} onChange={(e) => setOverride(e.target.value)} data-testid="closure-override-reason" />
          </Field>
          <DialogFooter>
            <Btn onClick={() => setOverride(null)} className="h-9 px-4">Cancel</Btn>
            <Btn tone="danger" icon={ShieldAlert} disabled={busy || (override || "").trim().length < 10} className="h-9 px-4" data-testid="closure-override-confirm"
              onClick={() => close({ override: true, override_reason: override.trim(), remarks }, "Batch closed with administrator override")}>Close batch</Btn>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={reopen !== null} onOpenChange={(o) => !o && setReopen(null)}>
        <DialogContent className="max-w-md" data-testid="closure-reopen-dialog">
          <DialogHeader><DialogTitle>Reopen Batch</DialogTitle><DialogDescription>{batch.name} goes back to “Training Completed” and its assessment and placement records can be changed again.</DialogDescription></DialogHeader>
          <Field label="Reason *"><Textarea rows={3} value={reopen || ""} onChange={(e) => setReopen(e.target.value)} data-testid="closure-reopen-reason" /></Field>
          <DialogFooter>
            <Btn onClick={() => setReopen(null)} className="h-9 px-4">Cancel</Btn>
            <Btn tone="primary" icon={RotateCcw} onClick={doReopen} className="h-9 px-4" data-testid="closure-reopen-confirm">Reopen</Btn>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ExtensionDialog batch={extend ? batch : null} onClose={() => setExtend(false)} onDone={refresh} />
    </>
  );
}

export default function ClosurePage() {
  const ctl = useCenterPage("closure");
  const can = ctl.data?.can || {};
  const [running, setRunning] = useState(false);
  const runJob = async () => {
    if (!window.confirm("Mark every batch whose end date has passed as “Training Completed”? No batch is closed by this.")) return;
    setRunning(true);
    const r = await run(() => api.post("/batches/auto-close/run"), (res) => `${res.data.completed_count} batch(es) marked Training Completed`);
    setRunning(false);
    if (r) ctl.load();
  };
  return (
    <CenterShell ctl={ctl} title="Batch Closure" subtitle="Closure checklist, documents, approval and end-date extensions" icon={Flag}
      views={[
        { key: "register", label: "Closure Register", table: "main" },
        { key: "history", label: "Closed Batches", table: "history", onRowClick: (r) => ctl.openBatch(r.id) },
        { key: "extensions", label: "Extension Requests", render: ({ data, refresh }) => <Extensions data={data} refresh={refresh} /> },
        { key: "requirements", label: "Closure Conditions", render: ({ data, refresh }) => <Rules data={data} refresh={refresh} /> },
      ]}
      onRowClick={(r) => ctl.openBatch(r.id)}
      rowActions={(r) => <Btn tone="ghost" icon={FileText} onClick={() => ctl.openBatch(r.id)} data-testid={`closure-open-${r.id}`}>Checklist</Btn>}
      headerActions={(
        <>
          <Btn icon={Settings2} onClick={() => ctl.setView("requirements")} data-testid="closure-goto-rules">Closure Conditions</Btn>
          {can.admin && <Btn icon={CalendarClock} onClick={runJob} disabled={running} data-testid="closure-run-job">{running ? "Checking…" : "Check ended batches"}</Btn>}
        </>
      )}
      workspace={(w) => <ClosureWorkspace {...w} />} />
  );
}
