import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, Download, Pencil, Plus, Trash2, Upload, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { api, formatError } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import CenterShell, { BatchPicker, useCenterPage } from "@/pages/center/CenterShell";
import { Btn, DataTable, num, Progress, StatusBadge, upload } from "@/pages/center/kit";
import { Field, FileBtn, grab, LockNote, Panel, Person, run, saveCsv } from "@/pages/center/parts";

const FIELDS = [["name", "Name *"], ["mobile", "Mobile"], ["email", "Email"], ["gender", "Gender (M / F / O)"], ["dob", "Date of birth", "date"],
  ["aadhaar", "Aadhaar"], ["father_name", "Father's name"], ["address", "Address"], ["job_role", "Job role"]];
const EMPTY = Object.fromEntries(FIELDS.map(([k]) => [k, ""]));
const TEMPLATE = [FIELDS.map(([k]) => k).join(","),
  'Ramesh Kumar,9876543210,ramesh@example.com,M,2000-05-15,111122223333,Suresh Kumar,"Ranchi, Jharkhand",Electrician'];
const COLUMNS = [
  { key: "name", label: "Candidate", render: (r) => <Person row={r} /> }, { key: "mobile", label: "Mobile" }, { key: "gender", label: "Gender" },
  { key: "aadhaar", label: "Aadhaar" }, { key: "father_name", label: "Father's Name" }, { key: "job_role", label: "Job Role" },
  { key: "created_at", label: "Enrolled On", type: "date" }, { key: "status", label: "Status", type: "status" },
];

function ImportPreview({ preview, busy, onCommit, onCancel }) {
  return (
    <Panel title={`File check — ${preview.file}`} testid="import-preview"
      hint="Rows with errors are left out. Nothing is enrolled until you confirm."
      actions={(
        <>
          {preview.counts.errors > 0 && (
            <Btn icon={Download} onClick={() => grab(`/center-ops/imports/${preview.import_id}/rejected.csv`, "rejected_rows.csv")} data-testid="import-preview-rejected">Rejected rows</Btn>
          )}
          <Btn onClick={onCancel} data-testid="import-preview-cancel">Cancel</Btn>
          <Btn tone="primary" icon={CheckCircle2} onClick={onCommit} disabled={busy || !preview.valid.length} data-testid="import-preview-commit">
            Enroll {preview.valid.length} candidate{preview.valid.length === 1 ? "" : "s"}
          </Btn>
        </>
      )}>
      <div className="flex flex-wrap gap-2 text-xs font-semibold mb-3" data-testid="import-preview-counts">
        <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">{preview.counts.total_parsed} rows read</span>
        <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">{preview.counts.valid} ready to enroll</span>
        {preview.counts.errors > 0 && <span className="px-2 py-0.5 rounded-full bg-red-100 text-red-800">{preview.counts.errors} rejected</span>}
        {preview.warnings?.length > 0 && <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">{preview.warnings.length} possible duplicate{preview.warnings.length === 1 ? "" : "s"}</span>}
      </div>
      {preview.errors.length > 0 && (
        <ul className="rounded-lg border border-red-200 bg-red-50 p-3 max-h-40 overflow-y-auto text-xs text-red-800 space-y-0.5 mb-3" data-testid="import-preview-errors">
          {preview.errors.slice(0, 100).map((e, i) => <li key={i}><b>Row {e.row}:</b> {e.reason}{e.data?.name ? ` (${e.data.name})` : ""}</li>)}
          {preview.errors.length > 100 && <li>… and {preview.errors.length - 100} more — download the rejected rows for the full list</li>}
        </ul>
      )}
      {preview.warnings?.length > 0 && (
        <ul className="rounded-lg border border-amber-200 bg-amber-50 p-3 max-h-32 overflow-y-auto text-xs text-amber-900 space-y-0.5 mb-3" data-testid="import-preview-warnings">
          {preview.warnings.map((w, i) => <li key={i}><AlertTriangle size={11} className="inline mr-1" /><b>Row {w.row}:</b> {w.name} — {w.reason}. It will still be enrolled.</li>)}
        </ul>
      )}
      {preview.valid.length > 0 && (
        <div className="overflow-auto rounded-lg border border-slate-200 max-h-64">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 sticky top-0">
              <tr className="[&>th]:px-2 [&>th]:py-1.5 [&>th]:text-left [&>th]:text-[10px] [&>th]:uppercase [&>th]:tracking-wider [&>th]:text-slate-500">
                <th>Row</th><th>Name</th><th>Mobile</th><th>Aadhaar</th><th>Job Role</th>
              </tr>
            </thead>
            <tbody>
              {preview.valid.slice(0, 50).map((r) => (
                <tr key={r.row} className="border-t border-slate-100 [&>td]:px-2 [&>td]:py-1.5">
                  <td className="num">{r.row}</td><td className="font-semibold">{r.name}</td><td>{r.mobile || "—"}</td><td className="num">{r.aadhaar || "—"}</td><td>{r.job_role || "—"}</td>
                </tr>
              ))}
              {preview.valid.length > 50 && <tr><td colSpan={5} className="p-2 text-center text-slate-400">… and {preview.valid.length - 50} more</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

function EnrollmentWorkspace({ batch, can, refresh }) {
  const bid = batch.id;
  const editable = can.write && batch.status !== "Closed";
  const [state, setState] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState(null);
  const load = useCallback(() => api.get(`/batches/${bid}/candidates`).then((r) => setState(r.data)).catch((e) => toast.error(formatError(e))), [bid]);
  useEffect(() => { load(); }, [load]);
  const done = () => { load(); refresh(); };

  const check = async (file) => {
    setBusy(true);
    const r = await run(() => upload(`/batches/${bid}/candidates/bulk-upload`, file));
    setBusy(false);
    if (r) setPreview({ ...r.data, file: file.name });
  };
  const commit = async () => {
    setBusy(true);
    const r = await run(() => api.post(`/batches/${bid}/candidates/bulk-commit`, { rows: preview.valid, import_id: preview.import_id }),
      (res) => `${res.data.inserted} candidate(s) enrolled · ${res.data.capacity_state.available} seat(s) left`);
    setBusy(false);
    if (r) { setPreview(null); done(); }
  };
  const save = async () => {
    if (!form.name.trim()) return toast.error("Name is required");
    const r = await run(() => (form.id ? api.patch(`/batches/${bid}/candidates/${form.id}`, form) : api.post(`/batches/${bid}/candidates`, form)),
      form.id ? "Candidate updated" : "Candidate enrolled");
    if (r) { setForm(null); done(); }
    return null;
  };
  const remove = async (c) => {
    if (!window.confirm(`Remove ${c.name} from this batch?`)) return;
    if (await run(() => api.delete(`/batches/${bid}/candidates/${c.id}`), "Candidate removed")) done();
  };

  const cap = state?.capacity ?? batch.capacity;
  const enrolled = state?.enrolled ?? batch.enrolled;
  const available = state?.available ?? batch.available;
  const full = available <= 0;

  return (
    <>
      {batch.status === "Closed" && <LockNote>This batch is closed, so enrollment is read-only.</LockNote>}
      <div className="erp-card p-4 sm:p-5 flex flex-wrap items-center gap-x-8 gap-y-3" data-testid="enroll-capacity">
        {[["Capacity", cap], ["Enrolled", enrolled], ["Seats available", available]].map(([k, v]) => (
          <div key={k}>
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">{k}</div>
            <div className={`num text-2xl font-black ${k === "Seats available" && full ? "text-red-700" : "text-slate-900"}`} data-testid={`enroll-${k.toLowerCase().replace(/ /g, "-")}`}>{num(v)}</div>
          </div>
        ))}
        <div className="flex-1 min-w-[200px]"><Progress value={cap ? Math.round((enrolled / cap) * 100) : 0} /></div>
        {full && <StatusBadge value="Batch full" tone="red" testid="enroll-full" />}
      </div>

      {preview && <ImportPreview preview={preview} busy={busy} onCommit={commit} onCancel={() => setPreview(null)} />}

      <Panel title="Enrolled Candidates" flush testid="enroll-roster"
        hint="Aadhaar is checked for duplicates inside the batch; a match in another running batch is shown as a warning"
        actions={(
          <>
            <Btn icon={Download} onClick={() => saveCsv("batch_candidates_template.csv", TEMPLATE)} data-testid="enroll-template">Template</Btn>
            {editable && !full && <FileBtn icon={Upload} onFile={check} disabled={busy} testid="enroll-upload">{busy ? "Checking…" : "Bulk import"}</FileBtn>}
            {editable && !full && <Btn tone="primary" icon={Plus} onClick={() => setForm({ ...EMPTY })} data-testid="enroll-add">Add candidate</Btn>}
          </>
        )}>
        <DataTable columns={COLUMNS} rows={state?.rows || []} loading={!state} testid="enroll-candidates" pageSize={50}
          empty="No candidate is enrolled in this batch yet. Import a file or add a candidate."
          rowActions={editable ? (c) => (
            <>
              <Btn tone="ghost" icon={Pencil} onClick={() => setForm({ ...EMPTY, ...Object.fromEntries(FIELDS.map(([k]) => [k, c[k] || ""])), id: c.id })} data-testid={`enroll-edit-${c.id}`}>Edit</Btn>
              <Btn tone="ghost" icon={Trash2} onClick={() => remove(c)} className="hover:text-red-700" data-testid={`enroll-remove-${c.id}`} aria-label="Remove candidate" />
            </>
          ) : undefined} />
      </Panel>
      <p className="text-xs text-slate-500">
        Documents, photographs and the full candidate profile are managed in <Link to="/candidates" className="erp-accent font-semibold hover:underline" data-testid="enroll-open-candidates">Candidate Management</Link>.
      </p>

      <Dialog open={Boolean(form)} onOpenChange={(o) => !o && setForm(null)}>
        <DialogContent className="max-w-2xl" data-testid="enroll-dialog">
          <DialogHeader>
            <DialogTitle>{form?.id ? "Edit Candidate" : "Add Candidate"} — {batch.name}</DialogTitle>
            <DialogDescription>The same Aadhaar cannot be enrolled twice in one batch.</DialogDescription>
          </DialogHeader>
          {form && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {FIELDS.map(([k, label, type]) => (
                <Field key={k} label={label}>
                  <Input type={type || "text"} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} data-testid={`enroll-field-${k}`} />
                </Field>
              ))}
            </div>
          )}
          <DialogFooter>
            <Btn onClick={() => setForm(null)} className="h-9 px-4">Cancel</Btn>
            <Btn tone="primary" onClick={save} className="h-9 px-4" data-testid="enroll-save">{form?.id ? "Save changes" : "Enroll"}</Btn>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function ImportDialog({ id, onClose }) {
  const [log, setLog] = useState(null);
  useEffect(() => {
    setLog(null);
    if (id) api.get(`/center-ops/imports/${id}`).then((r) => setLog(r.data)).catch((e) => { toast.error(formatError(e)); onClose(); });
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Dialog open={Boolean(id)} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl" data-testid="import-dialog">
        <DialogHeader>
          <DialogTitle>Import — {log?.file_name || "file"}</DialogTitle>
          <DialogDescription>{log ? `${log.batch} · uploaded by ${log.by_name || "—"} on ${log.at.slice(0, 16).replace("T", " ")}` : "Loading…"}</DialogDescription>
        </DialogHeader>
        {log && (
          <>
            <div className="grid grid-cols-4 gap-3 text-center" data-testid="import-dialog-counts">
              {[["Rows", log.total], ["Valid", log.valid], ["Enrolled", log.inserted], ["Rejected", log.rejected]].map(([k, v]) => (
                <div key={k} className="rounded-lg border border-slate-200 py-2">
                  <div className="num text-xl font-black text-slate-900">{num(v || 0)}</div>
                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">{k}</div>
                </div>
              ))}
            </div>
            {log.status !== "committed" && <p className="text-xs text-amber-800">This file was checked but its rows were not enrolled.</p>}
            {log.errors?.length > 0 ? (
              <div className="overflow-auto rounded-lg border border-slate-200 max-h-64">
                <table className="w-full text-xs" data-testid="import-dialog-rejected">
                  <thead className="bg-slate-50 sticky top-0">
                    <tr className="[&>th]:px-2 [&>th]:py-1.5 [&>th]:text-left [&>th]:text-[10px] [&>th]:uppercase [&>th]:tracking-wider [&>th]:text-slate-500">
                      <th>Row</th><th>Name</th><th>Mobile</th><th>Aadhaar</th><th>Why it was rejected</th>
                    </tr>
                  </thead>
                  <tbody>
                    {log.errors.slice(0, 200).map((e, i) => (
                      <tr key={i} className="border-t border-slate-100 [&>td]:px-2 [&>td]:py-1.5">
                        <td className="num">{e.row}</td><td>{e.name || "—"}</td><td>{e.mobile || "—"}</td><td className="num">{e.aadhaar || "—"}</td><td className="text-red-700">{e.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <div className="flex items-center gap-2 text-sm text-emerald-700"><CheckCircle2 size={16} /> No row was rejected.</div>}
          </>
        )}
        <DialogFooter>
          {log?.errors?.length > 0 && <Btn icon={Download} onClick={() => grab(`/center-ops/imports/${id}/rejected.csv`, "rejected_rows.csv")} className="h-9 px-4" data-testid="import-dialog-download">Download rejected rows</Btn>}
          <Btn tone="primary" onClick={onClose} className="h-9 px-4" data-testid="import-dialog-close">Close</Btn>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function EnrollmentPage() {
  const ctl = useCenterPage("enrollment");
  const [picker, setPicker] = useState(false);
  const [importId, setImportId] = useState("");
  const open = (ctl.data?.rows || []).filter((r) => (r._tags || []).includes("open"));
  return (
    <>
      <CenterShell ctl={ctl} title="Enrollment & Bulk Import" subtitle="Enroll candidates into batches, one by one or from a file" icon={UserPlus}
        views={[
          { key: "register", label: "Batch Enrollment", table: "main" },
          { key: "imports", label: "Import History", table: "imports", onRowClick: (r) => setImportId(r.id),
            rowActions: (r) => (r.rejected > 0
              ? <Btn tone="ghost" icon={Download} onClick={() => grab(`/center-ops/imports/${r.id}/rejected.csv`, "rejected_rows.csv")} data-testid={`import-rejected-${r.id}`}>Rejected rows</Btn> : null) },
        ]}
        onRowClick={(r) => ctl.openBatch(r.id)}
        rowActions={(r) => <Btn tone="ghost" icon={UserPlus} onClick={() => ctl.openBatch(r.id)} data-testid={`enroll-open-${r.id}`}>{ctl.data?.can.write ? "Enroll" : "View"}</Btn>}
        headerActions={ctl.data?.can.write && <Btn tone="primary" icon={UserPlus} onClick={() => setPicker(true)} data-testid="enroll-start">Enroll Candidates</Btn>}
        workspace={(w) => <EnrollmentWorkspace {...w} />} />
      <BatchPicker open={picker} onClose={() => setPicker(false)} rows={open} onPick={ctl.openBatch}
        title="Enroll into which batch?" hint="Batches at your centers that still have seats available." />
      <ImportDialog id={importId} onClose={() => setImportId("")} />
    </>
  );
}
