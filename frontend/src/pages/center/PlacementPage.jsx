import React, { useMemo, useState } from "react";
import { BadgeCheck, FileText, Pencil, ShieldCheck, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { inr } from "@/lib/i18n";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import CenterShell, { BatchPicker, useCenterPage } from "@/pages/center/CenterShell";
import { Btn, DataTable, fmtDate, StatusBadge, upload } from "@/pages/center/kit";
import { Field, FileBtn, grab, Panel, Person, run, Stats, useRoster } from "@/pages/center/parts";

const STATUSES = [["pending", "Pending", "amber"], ["placed", "Placed", "green"], ["self-employed", "Self-employed", "blue"], ["declined", "Declined", "slate"]];
const RETENTION = [["retained", "Retained", "bg-emerald-500 text-white"], ["not-retained", "Not retained", "bg-red-500 text-white"], ["pending", "Pending", "bg-amber-400 text-white"]];
const MODES = [["phone", "Phone call"], ["visit", "Workplace visit"], ["document", "Document check"], ["employer", "Employer confirmation"]];
const LETTERS = [["offer_letter", "offer_letter_file", "Offer"], ["joining_letter", "joining_letter_file", "Joining"]];
const DOC_TYPES = ".pdf,.jpg,.jpeg,.png";
const BLANK = { placement_status: "placed", employer: "", job_location: "", designation: "", joining_date: "", ctc: "", retention_month_1: "",
  retention_month_2: "", retention_month_3: "", remarks: "" };

function PlacementWorkspace({ batch, can, refresh }) {
  const bid = batch.id;
  const roster = useRoster("placement", bid);
  const editable = Boolean(can.write);
  const rows = useMemo(() => roster.rows.filter((r) => r.certified), [roster.rows]);
  const [edit, setEdit] = useState(null);
  const [check, setCheck] = useState(null);
  const done = () => { roster.reload(); refresh(); };

  const save = async () => {
    const { cand, ...form } = edit;
    if (form.placement_status === "placed" && !form.employer.trim()) return toast.error("Employer is required for a placed candidate");
    const r = await run(() => api.patch(`/batches/${bid}/candidates/${cand.id}/placement`, { ...form, ctc: Number(form.ctc) || 0 }), "Placement saved");
    if (r) { setEdit(null); done(); }
    return null;
  };
  const fileUrl = (r, kind) => `/center-ops/batches/${bid}/candidates/${r.id}/files/${kind}`;
  const attach = async (r, kind, label, file) => { if (await run(() => upload(fileUrl(r, kind), file), `${label} letter uploaded`)) done(); };
  const detach = async (r, kind, label) => {
    if (window.confirm(`Remove the ${label.toLowerCase()} letter of ${r.name}?`) && await run(() => api.delete(fileUrl(r, kind)), `${label} letter removed`)) done();
  };
  const verify = async () => {
    const r = await run(() => api.post(`/center-ops/batches/${bid}/candidates/${check.cand.id}/placement-verification`, { verified: true, mode: check.mode, remarks: check.remarks }),
      "Placement verified");
    if (r) { setCheck(null); done(); }
  };
  const unverify = async (r) => {
    if (!window.confirm(`Remove the verification of ${r.name}'s placement?`)) return;
    if (await run(() => api.post(`/center-ops/batches/${bid}/candidates/${r.id}/placement-verification`, { verified: false }), "Verification removed")) done();
  };

  const columns = [
    { key: "name", label: "Candidate", render: (r) => <Person row={r} /> },
    { key: "placement_status", label: "Placement", render: (r) => {
      const s = STATUSES.find(([k]) => k === (r.placement_status || "pending")) || STATUSES[0];
      return <StatusBadge value={s[1]} tone={s[2]} testid={`place-status-${r.id}`} />;
    } },
    { key: "employer", label: "Employer", render: (r) => (r.employer ? (
      <span className="block min-w-[140px]"><span className="block font-medium text-slate-800">{r.employer}</span>
        <span className="block text-[11px] text-slate-500">{[r.designation, r.job_location].filter(Boolean).join(" · ") || "—"}</span></span>
    ) : "—") },
    { key: "joining_date", label: "Joining", type: "date" },
    { key: "ctc", label: "CTC / Year", type: "inr" },
    { key: "letters", label: "Offer / Joining Letter", sort: false, render: (r) => (r.placement_status !== "placed" ? <span className="text-slate-400">—</span> : (
      <span className="flex flex-col gap-1">
        {LETTERS.map(([kind, field, label]) => (r[field] ? (
          <span key={kind} className="inline-flex items-center gap-1">
            <Btn tone="ghost" icon={FileText} onClick={() => grab(fileUrl(r, kind), r[field].name)} title={r[field].name} className="h-7" data-testid={`place-${kind}-download-${r.id}`}>{label}</Btn>
            {editable && !r.placement_verified && <Btn tone="ghost" icon={Trash2} onClick={() => detach(r, kind, label)} className="h-7 hover:text-red-700" data-testid={`place-${kind}-remove-${r.id}`} aria-label={`Remove ${label} letter`} />}
          </span>
        ) : editable ? (
          <FileBtn key={kind} icon={Upload} accept={DOC_TYPES} onFile={(f) => attach(r, kind, label, f)} className="h-7 border-dashed text-amber-800" title="PDF, JPG or PNG up to 5 MB"
            testid={`place-${kind}-upload-${r.id}`}>{label} letter</FileBtn>
        ) : <span key={kind} className="text-[11px] text-amber-700">{label} letter pending</span>))}
      </span>
    )) },
    { key: "placement_verified", label: "Verification", render: (r) => {
      if (r.placement_status !== "placed") return <span className="text-slate-400">—</span>;
      if (r.placement_verified) {
        return (
          <span className="inline-flex items-center gap-1" title={`${r.placement_verified_by_name || ""} · ${fmtDate(r.placement_verified_at)} · ${r.placement_verification_mode || ""}`}>
            <StatusBadge value="Verified" tone="green" testid={`place-verified-${r.id}`} />
            {roster.can.verify && <Btn tone="ghost" onClick={() => unverify(r)} className="h-7" data-testid={`place-unverify-${r.id}`}>Undo</Btn>}
          </span>
        );
      }
      return roster.can.verify
        ? <Btn icon={ShieldCheck} onClick={() => setCheck({ cand: r, mode: "phone", remarks: "" })} className="h-7" data-testid={`place-verify-${r.id}`}>Verify</Btn>
        : <StatusBadge value="Pending" tone="amber" testid={`place-verified-${r.id}`} />;
    } },
    { key: "retention", label: "Retention M1 / M2 / M3", sort: false, render: (r) => (
      <span className="flex gap-1">
        {[1, 2, 3].map((m) => {
          const v = r[`retention_month_${m}`];
          const tone = RETENTION.find(([k]) => k === v);
          return <span key={m} title={`Month ${m}: ${tone ? tone[1] : "not recorded"}`} className={`w-6 h-6 rounded-md inline-flex items-center justify-center text-[10px] font-bold ${tone ? tone[2] : "bg-slate-100 text-slate-400"}`}>{v ? v[0].toUpperCase() : "·"}</span>;
        })}
      </span>
    ) },
  ];

  return (
    <>
      <Stats items={[
        { key: "eligible", label: "Eligible", value: batch.certified, sub: "certified candidates" },
        { key: "placed", label: "Placed", value: batch.placed, tone: "green", sub: batch.placement_pct == null ? undefined : `${batch.placement_pct}% of eligible` },
        { key: "unplaced", label: "Unplaced", value: batch.unplaced, tone: batch.unplaced ? "amber" : undefined },
        { key: "verified", label: "Verified", value: batch.verified, sub: `${Math.max(0, batch.placed - batch.verified)} to verify` },
        { key: "docs", label: "Letters pending", value: batch.docs_missing, tone: batch.docs_missing ? "red" : undefined },
        { key: "retention", label: "Retained M1 / M2 / M3", value: `${batch.ret1} / ${batch.ret2} / ${batch.ret3}`, sub: batch.ret_due ? `${batch.ret_due} update(s) due` : batch.avg_ctc ? `Avg CTC ${inr(batch.avg_ctc)}` : undefined },
      ]} />
      <Panel title="Placement & Retention" flush testid="place-panel"
        hint="Only certified candidates are eligible. A placement is verified by HR or a manager once the offer and joining letters are uploaded.">
        <DataTable columns={columns} rows={rows} loading={roster.loading} testid="place-candidates" pageSize={100}
          empty="No candidate of this batch is certified yet."
          rowActions={editable ? (r) => (
            <Btn tone="ghost" icon={Pencil} data-testid={`place-edit-${r.id}`}
              onClick={() => setEdit({ cand: r, ...Object.fromEntries(Object.keys(BLANK).map((k) => [k, r[k] ?? BLANK[k]])), placement_status: r.placement_status || "placed" })}>
              {r.placement_status ? "Update" : "Record"}
            </Btn>
          ) : undefined} />
      </Panel>

      <Dialog open={Boolean(edit)} onOpenChange={(o) => !o && setEdit(null)}>
        <DialogContent className="max-w-2xl" data-testid="place-dialog">
          <DialogHeader><DialogTitle>Placement — {edit?.cand.name}</DialogTitle><DialogDescription>Employer, joining and salary details, and retention after joining.</DialogDescription></DialogHeader>
          {edit && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Field label="Placement status *">
                <Select value={edit.placement_status} onValueChange={(v) => setEdit({ ...edit, placement_status: v })}>
                  <SelectTrigger data-testid="place-field-status"><SelectValue /></SelectTrigger>
                  <SelectContent>{STATUSES.map(([k, label]) => <SelectItem key={k} value={k}>{label}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
              {[["employer", "Employer"], ["designation", "Designation"], ["job_location", "Job location"], ["joining_date", "Joining date", "date"], ["ctc", "CTC (₹ per year)", "number"]].map(([k, label, type]) => (
                <Field key={k} label={label}><Input type={type || "text"} min={0} value={edit[k]} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} data-testid={`place-field-${k}`} /></Field>
              ))}
              {[1, 2, 3].map((m) => (
                <Field key={m} label={`Retention · month ${m}`}>
                  <Select value={edit[`retention_month_${m}`] || undefined} onValueChange={(v) => setEdit({ ...edit, [`retention_month_${m}`]: v })}>
                    <SelectTrigger data-testid={`place-field-retention-${m}`}><SelectValue placeholder="Not recorded" /></SelectTrigger>
                    <SelectContent>{RETENTION.map(([k, label]) => <SelectItem key={k} value={k}>{label}</SelectItem>)}</SelectContent>
                  </Select>
                </Field>
              ))}
              <Field label="Remarks" className="sm:col-span-2"><Input value={edit.remarks} onChange={(e) => setEdit({ ...edit, remarks: e.target.value })} data-testid="place-field-remarks" /></Field>
            </div>
          )}
          <DialogFooter>
            <Btn onClick={() => setEdit(null)} className="h-9 px-4">Cancel</Btn>
            <Btn tone="primary" onClick={save} className="h-9 px-4" data-testid="place-save">Save placement</Btn>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(check)} onOpenChange={(o) => !o && setCheck(null)}>
        <DialogContent className="max-w-md" data-testid="place-verify-dialog">
          <DialogHeader>
            <DialogTitle>Verify Placement — {check?.cand.name}</DialogTitle>
            <DialogDescription>{check ? `${check.cand.employer || "Employer not recorded"} · joined ${fmtDate(check.cand.joining_date)}` : ""}</DialogDescription>
          </DialogHeader>
          {check && (
            <div className="space-y-3">
              <Field label="How was it verified? *">
                <Select value={check.mode} onValueChange={(v) => setCheck({ ...check, mode: v })}>
                  <SelectTrigger data-testid="place-verify-mode"><SelectValue /></SelectTrigger>
                  <SelectContent>{MODES.map(([k, label]) => <SelectItem key={k} value={k}>{label}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
              <Field label="Remarks"><Input value={check.remarks} onChange={(e) => setCheck({ ...check, remarks: e.target.value })} placeholder="Who confirmed, and when" data-testid="place-verify-remarks" /></Field>
            </div>
          )}
          <DialogFooter>
            <Btn onClick={() => setCheck(null)} className="h-9 px-4">Cancel</Btn>
            <Btn tone="primary" icon={ShieldCheck} onClick={verify} className="h-9 px-4" data-testid="place-verify-save">Mark verified</Btn>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

export default function PlacementPage() {
  const ctl = useCenterPage("placement");
  const [picker, setPicker] = useState(false);
  const eligible = (ctl.data?.rows || []).filter((r) => r.certified > 0);
  return (
    <>
      <CenterShell ctl={ctl} title="Placement & Retention" subtitle="Employers, offer and joining letters, verification and retention" icon={BadgeCheck}
        onRowClick={(r) => ctl.openBatch(r.id)}
        rowActions={(r) => <Btn tone="ghost" icon={BadgeCheck} onClick={() => ctl.openBatch(r.id)} data-testid={`place-open-${r.id}`}>{ctl.data?.can.write ? "Manage" : "View"}</Btn>}
        headerActions={ctl.data?.can.write && <Btn tone="primary" icon={BadgeCheck} onClick={() => setPicker(true)} data-testid="place-start">Record Placement</Btn>}
        workspace={(w) => <PlacementWorkspace {...w} />} />
      <BatchPicker open={picker} onClose={() => setPicker(false)} rows={eligible} onPick={ctl.openBatch}
        title="Placements of which batch?" hint="Batches at your centers with certified candidates." />
    </>
  );
}
