import React, { useMemo, useState } from "react";
import { CalendarClock, ClipboardCheck, Download, RefreshCw, Save, Upload, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import CenterShell, { BatchPicker, useCenterPage } from "@/pages/center/CenterShell";
import { Btn, DataTable, fmtDate, Progress, StatusBadge, upload } from "@/pages/center/kit";
import { Field, FileBtn, grab, LockNote, Panel, Person, ResultDialog, run, Stats, useRoster } from "@/pages/center/parts";

const OUTCOMES = [
  ["absent", "Absent", "bg-slate-200 text-slate-800 border-slate-300"], ["present", "Appeared", "bg-blue-100 text-blue-800 border-blue-300"],
  ["passed", "Passed", "bg-emerald-100 text-emerald-800 border-emerald-300"], ["failed", "Failed", "bg-red-100 text-red-800 border-red-300"],
];
const RESULTS = [["passed", "Passed"], ["failed", "Failed"], ["absent", "Absent"]];
const BATCH_STATUSES = ["SDMS Not Received", "More Than 20%", "Assessment Done Result Pending", "SDMS Done Assessment not Done", "Bill Generated",
  "Completed But Bill Not Generated"];
const META = ["sdms_batch_id", "assessment_agency", "assessor_name", "assessor_contact", "assessment_date", "assessment_status"];

function Schedule({ batch, raw, editable, refresh }) {
  const [m, setM] = useState(() => Object.fromEntries(META.map((k) => [k, raw[k] || ""])));
  const [saving, setSaving] = useState(false);
  const text = (k, label, props = {}) => (
    <Field label={label}><Input value={m[k]} disabled={!editable} onChange={(e) => setM({ ...m, [k]: e.target.value })} className="h-9" data-testid={`assess-${k}`} {...props} /></Field>
  );
  const save = async () => {
    setSaving(true);
    const r = await run(() => api.patch(`/batches/${batch.id}/assessment`, m), "Assessment schedule saved");
    setSaving(false);
    if (r) refresh();
  };
  return (
    <Panel title="Assessment Schedule & Agency" testid="assess-schedule" hint="When the batch is assessed, and by whom"
      actions={editable && <Btn tone="primary" icon={Save} onClick={save} disabled={saving} data-testid="assess-schedule-save">{saving ? "Saving…" : "Save schedule"}</Btn>}>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {text("assessment_date", "Assessment date", { type: "date" })}
        {text("assessment_agency", "Assessment agency")}
        {text("sdms_batch_id", "SDMS batch ID")}
        {text("assessor_name", "Assessor name")}
        {text("assessor_contact", "Assessor contact")}
        <Field label="Billing status of the batch">
          <Select value={m.assessment_status || undefined} onValueChange={(v) => setM({ ...m, assessment_status: v })} disabled={!editable}>
            <SelectTrigger className="h-9" data-testid="assess-assessment_status"><SelectValue placeholder="Select" /></SelectTrigger>
            <SelectContent>{BATCH_STATUSES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
          </Select>
        </Field>
      </div>
    </Panel>
  );
}

function Results({ batch, roster, editable, done }) {
  const bid = batch.id;
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = async (c, status) => {
    if (await run(() => api.post(`/batches/${bid}/candidates/${c.id}/assessment`, { status, certified: status === "passed" }))) done();
  };
  const all = async (status, label) => {
    if (!window.confirm(`Mark all ${roster.rows.length} candidates as ${label.toLowerCase()}?`)) return;
    const rows = roster.rows.map((c) => ({ candidate_id: c.id, status, certified: status === "passed" }));
    if (await run(() => api.post(`/batches/${bid}/candidates/assessment/bulk`, { rows }), (r) => `${r.data.updated} candidate(s) updated`)) done();
  };
  const importFile = async (file) => {
    setBusy(true);
    const r = await run(() => upload(`/center-ops/batches/${bid}/assessment/results-upload`, file));
    setBusy(false);
    if (!r) return;
    setResult({ title: "Result upload", summary: `${r.data.updated} result(s) saved from ${file.name}.`, errors: r.data.errors });
    done();
  };
  const columns = [
    { key: "name", label: "Candidate", render: (r) => <Person row={r} /> },
    { key: "att_pct", label: "Attendance", type: "progress" },
    { key: "eligible", label: "Eligibility", render: (r) => <StatusBadge value={r.eligible ? "Eligible" : "Short attendance"} tone={r.eligible ? "green" : "red"} testid={`assess-eligible-${r.id}`} /> },
    { key: "assessment_status", label: "Result", render: (r) => (
      <span className="flex gap-1">
        {OUTCOMES.map(([k, label, tone]) => (
          <button key={k} type="button" disabled={!editable} onClick={() => set(r, k)} data-testid={`assess-result-${r.id}-${k}`}
            className={`px-2 h-7 rounded-md text-[11px] font-bold border transition-colors ${r.assessment_status === k ? `${tone} ring-2 ring-offset-1 ring-slate-300`
              : "bg-white border-slate-200 text-slate-500 hover:bg-slate-50"} ${editable ? "" : "cursor-default opacity-70"}`}>{label}</button>
        ))}
      </span>
    ) },
    { key: "assessment_marks", label: "Marks", type: "num" },
    { key: "attempts", label: "Attempts", render: (r) => <span className="num">{(r.assessment_attempts || []).length + (r.assessment_status ? 1 : 0) || "—"}</span> },
  ];
  return (
    <>
      <Panel title="Candidate Results" flush testid="assess-results"
        hint={roster.requirement ? `Eligible means attendance of at least ${roster.requirement.min_attendance_pct}% (the rule of this project)` : undefined}
        actions={(
          <>
            <Btn icon={Download} onClick={() => grab(`/center-ops/batches/${bid}/assessment/results-template.csv`, "assessment_results.csv")} data-testid="assess-template">Result sheet</Btn>
            {editable && <FileBtn icon={Upload} onFile={importFile} disabled={busy} tone="primary" testid="assess-upload">{busy ? "Uploading…" : "Upload results"}</FileBtn>}
          </>
        )}>
        {editable && roster.rows.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 px-4 py-2.5 border-b border-slate-100 text-xs" data-testid="assess-bulk">
            <span className="font-semibold text-slate-500">Mark everyone:</span>
            {OUTCOMES.map(([k, label]) => <Btn key={k} onClick={() => all(k, label)} className="h-7" data-testid={`assess-bulk-${k}`}>{label}</Btn>)}
          </div>
        )}
        <DataTable columns={columns} rows={roster.rows} loading={roster.loading} testid="assess-candidates" pageSize={100}
          empty="No candidate is enrolled in this batch yet." />
      </Panel>
      <ResultDialog result={result} onClose={() => setResult(null)} />
    </>
  );
}

function Reassessment({ batch, roster, editable, done }) {
  const bid = batch.id;
  const rows = useMemo(() => roster.rows.filter((r) => ["failed", "absent"].includes(r.assessment_status) || r.reassessment_status === "scheduled"), [roster.rows]);
  const [picked, setPicked] = useState([]);
  const [plan, setPlan] = useState(null);
  const [entry, setEntry] = useState(null);
  const toggle = (id) => setPicked((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));
  const schedule = async () => {
    if (!plan.date) return toast.error("Choose the reassessment date");
    const r = await run(() => api.post(`/center-ops/batches/${bid}/reassessment/schedule`, { candidate_ids: picked, ...plan }),
      (res) => `Reassessment scheduled for ${res.data.scheduled} candidate(s)`);
    if (r) { setPlan(null); setPicked([]); done(); }
    return null;
  };
  const record = async () => {
    const body = { status: entry.status, remarks: entry.remarks, marks: entry.marks === "" ? null : Number(entry.marks) };
    if (await run(() => api.post(`/center-ops/batches/${bid}/candidates/${entry.cand.id}/reassessment/result`, body), "Reassessment result recorded")) { setEntry(null); done(); }
  };
  const cancel = async (c) => {
    if (await run(() => api.post(`/center-ops/batches/${bid}/candidates/${c.id}/reassessment/cancel`), "Reassessment cancelled")) done();
  };
  const columns = [
    { key: "pick", label: "", sort: false, render: (r) => (r.reassessment_status === "scheduled" || !editable ? null
      : <Checkbox checked={picked.includes(r.id)} onCheckedChange={() => toggle(r.id)} data-testid={`reassess-pick-${r.id}`} aria-label={`Select ${r.name}`} />) },
    { key: "name", label: "Candidate", render: (r) => <Person row={r} /> },
    { key: "assessment_status", label: "Last Result", type: "status" },
    { key: "attempts", label: "Attempts So Far", render: (r) => <span className="num">{(r.assessment_attempts || []).length + 1}</span> },
    { key: "reassessment_status", label: "Reassessment", render: (r) => (r.reassessment_status === "scheduled"
      ? <StatusBadge value={`Scheduled · ${fmtDate(r.reassessment_date)}`} tone="blue" testid={`reassess-state-${r.id}`} />
      : <StatusBadge value="To schedule" tone="amber" testid={`reassess-state-${r.id}`} />) },
    { key: "reassessment_agency", label: "Agency" },
  ];
  return (
    <>
      <Panel title="Reassessment" flush testid="assess-reassessment"
        hint="Candidates who failed or were absent. Schedule a reassessment, then record its result; the earlier attempt is kept in the history."
        actions={editable && (
          <Btn tone="primary" icon={CalendarClock} disabled={!picked.length} onClick={() => setPlan({ date: "", agency: batch.assessment_agency || "", remarks: "" })} data-testid="reassess-schedule">
            Schedule reassessment{picked.length ? ` (${picked.length})` : ""}
          </Btn>
        )}>
        <DataTable columns={columns} rows={rows} loading={roster.loading} testid="reassess-candidates" pageSize={100}
          empty="No candidate needs a reassessment."
          rowActions={editable ? (r) => (r.reassessment_status === "scheduled" ? (
            <>
              <Btn icon={ClipboardCheck} onClick={() => setEntry({ cand: r, status: "passed", marks: "", remarks: "" })} data-testid={`reassess-result-${r.id}`}>Record result</Btn>
              <Btn tone="ghost" icon={X} onClick={() => cancel(r)} data-testid={`reassess-cancel-${r.id}`}>Cancel</Btn>
            </>
          ) : null) : undefined} />
      </Panel>

      <Dialog open={Boolean(plan)} onOpenChange={(o) => !o && setPlan(null)}>
        <DialogContent className="max-w-md" data-testid="reassess-dialog">
          <DialogHeader><DialogTitle>Schedule Reassessment</DialogTitle><DialogDescription>{picked.length} candidate(s) selected.</DialogDescription></DialogHeader>
          {plan && (
            <div className="space-y-3">
              <Field label="Reassessment date *"><Input type="date" value={plan.date} onChange={(e) => setPlan({ ...plan, date: e.target.value })} data-testid="reassess-date" /></Field>
              <Field label="Assessment agency"><Input value={plan.agency} onChange={(e) => setPlan({ ...plan, agency: e.target.value })} data-testid="reassess-agency" /></Field>
              <Field label="Remarks"><Input value={plan.remarks} onChange={(e) => setPlan({ ...plan, remarks: e.target.value })} data-testid="reassess-remarks" /></Field>
            </div>
          )}
          <DialogFooter>
            <Btn onClick={() => setPlan(null)} className="h-9 px-4">Cancel</Btn>
            <Btn tone="primary" onClick={schedule} className="h-9 px-4" data-testid="reassess-save">Schedule</Btn>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(entry)} onOpenChange={(o) => !o && setEntry(null)}>
        <DialogContent className="max-w-md" data-testid="reassess-result-dialog">
          <DialogHeader><DialogTitle>Reassessment Result — {entry?.cand.name}</DialogTitle><DialogDescription>This replaces the candidate's current result; the earlier attempt stays in the history.</DialogDescription></DialogHeader>
          {entry && (
            <div className="space-y-3">
              <Field label="Result *">
                <Select value={entry.status} onValueChange={(v) => setEntry({ ...entry, status: v })}>
                  <SelectTrigger data-testid="reassess-result-status"><SelectValue /></SelectTrigger>
                  <SelectContent>{RESULTS.map(([k, label]) => <SelectItem key={k} value={k}>{label}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
              <Field label="Marks"><Input type="number" min={0} value={entry.marks} onChange={(e) => setEntry({ ...entry, marks: e.target.value })} data-testid="reassess-result-marks" /></Field>
              <Field label="Remarks"><Input value={entry.remarks} onChange={(e) => setEntry({ ...entry, remarks: e.target.value })} data-testid="reassess-result-remarks" /></Field>
            </div>
          )}
          <DialogFooter>
            <Btn onClick={() => setEntry(null)} className="h-9 px-4">Cancel</Btn>
            <Btn tone="primary" onClick={record} className="h-9 px-4" data-testid="reassess-result-save">Save result</Btn>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function AssessmentWorkspace({ batch, raw, can, refresh }) {
  const roster = useRoster("assessment", batch.id);
  const editable = can.write && !batch.locked;
  const done = () => { roster.reload(); refresh(); };
  return (
    <>
      {batch.locked && <LockNote>This batch is closed, so its assessment records are read-only. An administrator can reopen it from Batch Closure.</LockNote>}
      <Stats items={[
        { key: "enrolled", label: "Enrolled", value: batch.enrolled }, { key: "eligible", label: "Eligible", value: batch.eligible, sub: "meets attendance rule" },
        { key: "appeared", label: "Appeared", value: batch.appeared }, { key: "passed", label: "Passed", value: batch.passed, tone: "green", sub: batch.pass_pct == null ? undefined : `${batch.pass_pct}% of appeared` },
        { key: "failed", label: "Failed / Absent", value: batch.failed + batch.absent, tone: batch.failed + batch.absent ? "red" : undefined },
        { key: "pending", label: "Result pending", value: batch.unmarked, tone: batch.unmarked ? "amber" : undefined },
      ]} />
      <Schedule batch={batch} raw={raw} editable={editable} refresh={refresh} />
      <Results batch={batch} roster={roster} editable={editable} done={done} />
      <Reassessment batch={batch} roster={roster} editable={editable} done={done} />
    </>
  );
}

export default function AssessmentPage() {
  const ctl = useCenterPage("assessment");
  const [picker, setPicker] = useState(false);
  const due = (ctl.data?.rows || []).filter((r) => r.enrolled > 0);
  return (
    <>
      <CenterShell ctl={ctl} title="Assessment & Results" subtitle="Assessment scheduling, agencies, results and reassessment" icon={ClipboardCheck}
        onRowClick={(r) => ctl.openBatch(r.id)}
        rowActions={(r) => <Btn tone="ghost" icon={ClipboardCheck} onClick={() => ctl.openBatch(r.id)} data-testid={`assess-open-${r.id}`}>{ctl.data?.can.write ? "Manage" : "View"}</Btn>}
        headerActions={ctl.data?.can.write && (
          <>
            <Btn icon={RefreshCw} onClick={() => ctl.setTab("reassess")} data-testid="assess-goto-reassess">Reassessment</Btn>
            <Btn tone="primary" icon={Upload} onClick={() => setPicker(true)} data-testid="assess-start">Schedule / Upload Result</Btn>
          </>
        )}
        workspace={(w) => <AssessmentWorkspace {...w} />} />
      <BatchPicker open={picker} onClose={() => setPicker(false)} rows={due} onPick={ctl.openBatch}
        title="Assessment of which batch?" hint="Batches at your centers that have candidates enrolled." />
    </>
  );
}
