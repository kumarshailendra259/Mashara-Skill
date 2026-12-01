import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import { Switch } from "@/components/ui/switch";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import AttachmentUploader from "@/components/AttachmentUploader";
import { AlertTriangle, FileSignature, Send, Info } from "lucide-react";
import { Chip, Field, Row, inr, qty } from "./common";

const MILESTONES = [
  { v: "1st", label: "1st Milestone" },
  { v: "2nd", label: "2nd Milestone" },
  { v: "3rd", label: "3rd Milestone" },
];

export default function BillWizard({ batch, onClose, onDone }) {
  const [milestone, setMilestone] = useState("1st");
  const [calc, setCalc] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState({});
  const [remarks, setRemarks] = useState("");
  const [attachments, setAttachments] = useState([]);
  const [supplementary, setSupplementary] = useState(false);
  const [busy, setBusy] = useState(false);
  const [showSkipped, setShowSkipped] = useState(false);

  useEffect(() => {
    setLoading(true); setError(""); setCalc(null);
    api.get(`/income/batches/${batch.batch_id}/milestone/${milestone}/compute`)
      .then((r) => {
        setCalc(r.data);
        setSelected(Object.fromEntries((r.data.candidate_lines || []).map((l) => [l.candidate_id, true])));
      })
      .catch((e) => setError(formatError(e)))
      .finally(() => setLoading(false));
  }, [batch.batch_id, milestone]);

  const lines = calc?.candidate_lines || [];
  const chosen = lines.filter((l) => selected[l.candidate_id]);
  const indicative = useMemo(() => chosen.reduce((s, l) => s + Number(l.amount || 0), 0), [chosen]);
  const allOn = lines.length > 0 && chosen.length === lines.length;

  const create = async (submit) => {
    if (!remarks.trim()) { toast.error("Remarks are mandatory on every bill"); return; }
    if (submit && !attachments.length) { toast.error("Attach the supporting document before submitting"); return; }
    setBusy(true);
    try {
      const body = {
        batch_id: batch.batch_id, milestone, remarks, attachments, supplementary,
        candidate_ids: allOn ? null : chosen.map((l) => l.candidate_id),
      };
      const { data } = await api.post("/income/drafts", body);
      if (submit) {
        await api.post(`/income/drafts/${data.id}/submit`, { remarks });
        toast.success(`Bill ${inr(data.gross_amount)} submitted for approval`);
      } else {
        toast.success("Draft bill created");
      }
      onDone?.();
      onClose();
    } catch (e) {
      toast.error(formatError(e));
    } finally {
      setBusy(false);
    }
  };

  const guard = calc?.work_order_guard;

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-6xl max-h-[92vh] overflow-y-auto rounded-none" data-testid="bill-wizard">
        <DialogHeader>
          <DialogTitle className="font-heading flex items-center gap-2">
            <FileSignature size={18} /> Raise Bill — {batch.batch_name}
          </DialogTitle>
        </DialogHeader>

        <div className="flex flex-wrap gap-2 items-center no-print">
          {MILESTONES.map((m) => (
            <Button key={m.v} size="sm" onClick={() => setMilestone(m.v)}
              className={`rounded-none ${milestone === m.v ? "brand-btn" : ""}`}
              variant={milestone === m.v ? "default" : "outline"} data-testid={`wizard-ms-${m.v}`}>
              {m.label}
            </Button>
          ))}
          <div className="flex items-center gap-2 ml-auto text-xs">
            <span className="text-[var(--muted)]">Supplementary bill</span>
            <Switch checked={supplementary} onCheckedChange={setSupplementary} data-testid="wizard-supplementary" />
          </div>
        </div>

        {loading && <div className="p-10 text-center overline">Computing eligibility…</div>}
        {error && (
          <div className="border border-red-200 bg-red-50 p-3 text-sm text-red-800 flex gap-2" data-testid="wizard-error">
            <AlertTriangle size={16} /> {error}
          </div>
        )}

        {calc && (
          <div className="space-y-3">
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
              <div className="swiss-card p-3 lg:col-span-2">
                <div className="overline mb-2">Calculation — policy v{calc.policy_version}</div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-x-6">
                  <div>
                    <Row label="Per candidate training value" value={inr(calc.per_candidate_training_value?.value)} />
                    <Row label={`${milestone} milestone share`} value={`${calc.milestone_percent}%`} />
                    <Row label="Eligible candidates" value={qty(calc.eligible_count)} />
                    <Row label="Training amount" value={inr(calc.components?.training)} />
                    {!!calc.components?.uniform && <Row label={`Uniform (${calc.uniform_count})`} value={inr(calc.components.uniform)} />}
                    {!!calc.components?.assessment && <Row label={`Assessment fee (${calc.assessment_count})`} value={inr(calc.components.assessment)} />}
                  </div>
                  <div>
                    {!!calc.recovery?.total && (
                      <Row label={`Recovery — failed candidates (${calc.recovery.lines?.length || 0})`}
                        value={`− ${inr(calc.recovery.applied)}`} tone="text-red-700" />
                    )}
                    {!!calc.recovery?.carry_forward && (
                      <Row label="Recovery carried forward" value={inr(calc.recovery.carry_forward)} tone="text-amber-700" />
                    )}
                    <Row label="Gross bill amount" value={inr(calc.gross_amount)} strong />
                    {!!calc.gst_amount && <Row label={`GST @ ${calc.gst_rate}%`} value={inr(calc.gst_amount)} />}
                    {(calc.tds_rows || []).map((t) => (
                      <Row key={t.component} label={`TDS ${t.component} @ ${t.rate}%`} value={`− ${inr(t.amount)}`} />
                    ))}
                    <Row label="Net receivable" value={inr(calc.net_receivable)} strong tone="text-emerald-700" />
                  </div>
                </div>
              </div>

              <div className="swiss-card p-3">
                <div className="overline mb-2">Work Order control</div>
                <Row label="Approved value" value={inr(guard?.approved_value)} />
                <Row label="Already billed" value={inr(guard?.already_billed)} />
                <Row label="This bill" value={inr(calc.gross_before_recovery)} />
                <Row label="Remaining after this bill"
                  value={inr(Number(guard?.remaining || 0) - Number(calc.gross_before_recovery || 0))}
                  strong tone={guard?.exceeds ? "text-red-700" : "text-emerald-700"} />
                {guard?.exceeds && (
                  <div className="mt-2 text-[11px] text-red-700 flex gap-1" data-testid="wizard-wo-exceeds">
                    <AlertTriangle size={13} /> This bill exceeds the approved Work Order value. Get a revised Work Order first.
                  </div>
                )}
              </div>
            </div>

            {!!calc.recovery?.pending_credit_notes?.length && (
              <div className="border border-amber-200 bg-amber-50 p-3 text-xs" data-testid="wizard-credit-note-note">
                <div className="font-bold flex items-center gap-1 mb-1"><Info size={13} /> Credit note required</div>
                {calc.recovery.pending_credit_notes.map((c) => (
                  <div key={c.candidate_id}>{c.candidate_name} — {c.reason}</div>
                ))}
              </div>
            )}

            <div className="swiss-card overflow-x-auto max-h-72" data-testid="wizard-candidates">
              <table className="w-full text-xs">
                <thead className="sticky top-0 bg-gray-50"><tr className="overline border-b border-[var(--border)]">
                  <th className="p-2 text-left w-8">
                    <Checkbox checked={allOn} data-testid="wizard-select-all"
                      onCheckedChange={(v) => setSelected(Object.fromEntries(lines.map((l) => [l.candidate_id, !!v])))} />
                  </th>
                  <th className="p-2 text-left">Candidate</th>
                  <th className="p-2 text-left">Stage</th>
                  <th className="p-2 text-right">Attendance</th>
                  <th className="p-2 text-left">Result</th>
                  <th className="p-2 text-left">Components</th>
                  <th className="p-2 text-right">Amount</th>
                </tr></thead>
                <tbody>
                  {lines.map((l) => (
                    <tr key={l.candidate_id} className="border-b border-[var(--border)]" data-testid={`wizard-cand-${l.candidate_id}`}>
                      <td className="p-2">
                        <Checkbox checked={!!selected[l.candidate_id]}
                          onCheckedChange={(v) => setSelected((p) => ({ ...p, [l.candidate_id]: !!v }))} />
                      </td>
                      <td className="p-2">
                        <div className="font-semibold">{l.candidate_name}</div>
                        <div className="text-[10px] text-[var(--muted)]">{l.candidate_code || "—"}</div>
                      </td>
                      <td className="p-2">{l.stage}</td>
                      <td className="p-2 num text-right">{l.attendance_pct}%</td>
                      <td className="p-2">{l.assessment_result || "—"}</td>
                      <td className="p-2">{(l.parts || []).map((p) => p.label).join(" + ")}</td>
                      <td className="p-2 num text-right font-semibold">{inr(l.amount)}</td>
                    </tr>
                  ))}
                  {!lines.length && (
                    <tr><td colSpan={7} className="p-6 text-center text-[var(--muted)]">
                      No candidate is eligible for this bill right now.
                    </td></tr>
                  )}
                </tbody>
              </table>
            </div>

            {!!calc.skipped?.length && (
              <div className="border border-[var(--border)]">
                <button onClick={() => setShowSkipped(!showSkipped)} data-testid="wizard-skipped-toggle"
                  className="w-full text-left p-2 overline hover:bg-gray-50">
                  {calc.skipped.length} candidate(s) not eligible — {showSkipped ? "hide" : "show reasons"}
                </button>
                {showSkipped && (
                  <div className="max-h-48 overflow-y-auto text-xs divide-y">
                    {calc.skipped.map((s) => (
                      <div key={s.candidate_id} className="flex justify-between gap-3 p-2">
                        <span>{s.candidate_name} <span className="text-[var(--muted)]">({s.candidate_code || "—"})</span></span>
                        <span className="text-[var(--muted)] text-right">{s.reason}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <Field label="Remarks / justification" required
                hint="Recorded on the bill, the approval trail and the audit log">
                <Textarea rows={3} value={remarks} onChange={(e) => setRemarks(e.target.value)}
                  className="rounded-none" data-testid="wizard-remarks"
                  placeholder="e.g. 1st milestone bill for 30 enrolled candidates — attendance sheet attached" />
              </Field>
              <Field label="Supporting documents" required hint="Mandatory before submitting for approval">
                <AttachmentUploader attachments={attachments} onChange={setAttachments} testId="wizard-attach" />
              </Field>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] pt-3">
              <div className="text-sm">
                <Chip cls="bg-blue-50 text-blue-700 border-blue-200" testId="wizard-selected-count">
                  {chosen.length} / {lines.length} selected
                </Chip>
                <span className="num font-black text-lg ml-2" data-testid="wizard-indicative">{inr(indicative)}</span>
                <span className="text-[10px] text-[var(--muted)] ml-1">indicative (before recovery &amp; tax)</span>
              </div>
            </div>
          </div>
        )}

        <DialogFooter className="gap-2">
          <Button variant="outline" className="rounded-none" onClick={onClose} data-testid="wizard-cancel">Cancel</Button>
          <Button variant="outline" className="rounded-none" disabled={busy || !chosen.length}
            onClick={() => create(false)} data-testid="wizard-save-draft">Save as draft</Button>
          <Button className="brand-btn rounded-none gap-1" disabled={busy || !chosen.length || guard?.exceeds}
            onClick={() => create(true)} data-testid="wizard-submit">
            <Send size={13} /> {busy ? "Working…" : "Submit for approval"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
