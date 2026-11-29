import React, { useMemo, useState } from "react";
import { Award, Download, FileText, Hash, Save, Trash2, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { Input } from "@/components/ui/input";
import CenterShell, { BatchPicker, useCenterPage } from "@/pages/center/CenterShell";
import { Btn, DataTable, StatusBadge, upload } from "@/pages/center/kit";
import { FileBtn, grab, LockNote, Panel, Person, ResultDialog, run, Stats, useRoster } from "@/pages/center/parts";

const DOC_TYPES = ".pdf,.jpg,.jpeg,.png";

function CertificationWorkspace({ batch, can, refresh }) {
  const bid = batch.id;
  const roster = useRoster("certification", bid);
  const editable = can.write && !batch.locked;
  const rows = useMemo(() => roster.rows.filter((r) => r.assessment_status === "passed" || r.certified), [roster.rows]);
  const [drafts, setDrafts] = useState({});
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const done = () => { roster.reload(); refresh(); };

  const saved = (r) => ({ no: r.certificate_no || "", date: r.certificate_date || "" });
  const draft = (r) => drafts[r.id] || saved(r);
  const dirty = (r) => Boolean(drafts[r.id]) && (draft(r).no !== saved(r).no || draft(r).date !== saved(r).date);
  const edit = (r, patch) => setDrafts((cur) => ({ ...cur, [r.id]: { ...draft(r), ...patch } }));
  const save = async (r) => {
    const d = draft(r);
    const ok = await run(() => api.patch(`/center-ops/batches/${bid}/candidates/${r.id}/certificate`, { certificate_no: d.no, certificate_date: d.date }),
      d.no ? "Certificate recorded" : "Certificate number cleared");
    if (ok) { setDrafts((cur) => { const next = { ...cur }; delete next[r.id]; return next; }); done(); }
  };
  const generate = async () => {
    if (!window.confirm(`Give a certificate number to every passed candidate of ${batch.name} who does not have one yet?`)) return;
    setBusy(true);
    const r = await run(() => api.post(`/center-ops/batches/${bid}/certificates/generate`),
      (res) => (res.data.generated ? `${res.data.generated} certificate number(s) generated` : "Every passed candidate already has a certificate number"));
    setBusy(false);
    if (r) done();
  };
  const importFile = async (file) => {
    setBusy(true);
    const r = await run(() => upload(`/center-ops/batches/${bid}/certificates/import`, file));
    setBusy(false);
    if (!r) return;
    setResult({ title: "Certificate number import", summary: `${r.data.updated} certificate number(s) saved from ${file.name}.`, errors: r.data.errors });
    done();
  };
  const fileUrl = (r) => `/center-ops/batches/${bid}/candidates/${r.id}/files/certificate`;
  const attach = async (r, file) => { if (await run(() => upload(fileUrl(r), file), "Certificate uploaded")) done(); };
  const detach = async (r) => {
    if (window.confirm(`Remove the certificate file of ${r.name}?`) && await run(() => api.delete(fileUrl(r)), "Certificate file removed")) done();
  };

  const columns = [
    { key: "name", label: "Candidate", render: (r) => <Person row={r} /> },
    { key: "assessment_status", label: "Result", type: "status" },
    { key: "certificate_no", label: "Certificate No.", render: (r) => (editable
      ? <Input value={draft(r).no} onChange={(e) => edit(r, { no: e.target.value })} placeholder="Not recorded" className="h-8 w-48 text-xs" data-testid={`cert-no-${r.id}`} />
      : <span className="num" data-testid={`cert-no-${r.id}`}>{r.certificate_no || "—"}</span>) },
    { key: "certificate_date", label: "Issued On", render: (r) => (editable
      ? <Input type="date" value={draft(r).date} onChange={(e) => edit(r, { date: e.target.value })} className="h-8 w-[150px] text-xs" data-testid={`cert-date-${r.id}`} />
      : <span>{r.certificate_date || "—"}</span>) },
    { key: "state", label: "Status", render: (r) => <StatusBadge value={r.certificate_no ? "Generated" : "Pending"} tone={r.certificate_no ? "green" : "amber"} testid={`cert-state-${r.id}`} /> },
    { key: "file", label: "Certificate File", sort: false, render: (r) => (r.certificate_file ? (
      <span className="inline-flex items-center gap-1">
        <Btn tone="ghost" icon={FileText} onClick={() => grab(fileUrl(r), r.certificate_file.name)} title={r.certificate_file.name} data-testid={`cert-download-${r.id}`}>Download</Btn>
        {editable && <Btn tone="ghost" icon={Trash2} onClick={() => detach(r)} className="hover:text-red-700" data-testid={`cert-remove-${r.id}`} aria-label="Remove certificate file" />}
      </span>
    ) : editable ? (
      <FileBtn icon={Upload} accept={DOC_TYPES} onFile={(f) => attach(r, f)} disabled={!r.certificate_no} title={r.certificate_no ? "PDF, JPG or PNG up to 5 MB" : "Record the certificate number first"}
        testid={`cert-upload-${r.id}`}>Upload</FileBtn>
    ) : <span className="text-slate-400">Not uploaded</span>) },
  ];

  return (
    <>
      {batch.locked && <LockNote>This batch is closed, so its certificates are read-only. An administrator can reopen it from Batch Closure.</LockNote>}
      <Stats items={[
        { key: "passed", label: "Passed", value: batch.passed }, { key: "eligible", label: "Eligible", value: batch.cert_eligible },
        { key: "generated", label: "Generated", value: batch.cert_done, tone: "green" },
        { key: "pending", label: "Pending", value: batch.cert_pending, tone: batch.cert_pending ? "amber" : undefined },
        { key: "files", label: "Files uploaded", value: batch.cert_files, sub: `${Math.max(0, batch.cert_done - batch.cert_files)} still to upload` },
        { key: "progress", label: "Completed", value: batch.cert_pct == null ? "—" : `${batch.cert_pct}%` },
      ]} />
      <Panel title="Certificates" flush testid="cert-panel"
        hint="Only candidates who passed the assessment are eligible. Record the number issued by the awarding body, or generate internal numbers."
        actions={(
          <>
            <Btn icon={Download} onClick={() => grab(`/center-ops/batches/${bid}/certificates/template.csv`, "certificate_numbers.csv")} data-testid="cert-template">Number sheet</Btn>
            {editable && <FileBtn icon={Upload} onFile={importFile} disabled={busy} testid="cert-import">Import numbers</FileBtn>}
            {editable && <Btn tone="primary" icon={Hash} onClick={generate} disabled={busy || batch.cert_pending === 0} data-testid="cert-generate">Generate numbers</Btn>}
          </>
        )}>
        <DataTable columns={columns} rows={rows} loading={roster.loading} testid="cert-candidates" pageSize={100}
          empty="No candidate of this batch has passed the assessment yet."
          rowActions={editable ? (r) => <Btn tone="primary" icon={Save} onClick={() => save(r)} disabled={!dirty(r)} data-testid={`cert-save-${r.id}`}>Save</Btn> : undefined} />
      </Panel>
      <ResultDialog result={result} onClose={() => setResult(null)} />
    </>
  );
}

export default function CertificationPage() {
  const ctl = useCenterPage("certification");
  const [picker, setPicker] = useState(false);
  const eligible = (ctl.data?.rows || []).filter((r) => r.cert_eligible > 0);
  return (
    <>
      <CenterShell ctl={ctl} title="Certification" subtitle="Certificate numbers and certificate files of candidates who passed" icon={Award}
        onRowClick={(r) => ctl.openBatch(r.id)}
        rowActions={(r) => <Btn tone="ghost" icon={Award} onClick={() => ctl.openBatch(r.id)} data-testid={`cert-open-${r.id}`}>{ctl.data?.can.write ? "Manage" : "View"}</Btn>}
        headerActions={ctl.data?.can.write && <Btn tone="primary" icon={Award} onClick={() => setPicker(true)} data-testid="cert-start">Record Certificates</Btn>}
        workspace={(w) => <CertificationWorkspace {...w} />} />
      <BatchPicker open={picker} onClose={() => setPicker(false)} rows={eligible} onPick={ctl.openBatch}
        title="Certificates of which batch?" hint="Batches at your centers with candidates who passed the assessment." />
    </>
  );
}
