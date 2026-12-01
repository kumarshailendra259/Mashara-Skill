import React, { useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import AttachmentUploader from "@/components/AttachmentUploader";
import { Eye, RefreshCw, Send, Trash2, FileSignature, Inbox } from "lucide-react";
import { Link } from "react-router-dom";
import {
  ALL, Chip, DRAFT_STATUS, Empty, Field, Loading, Row, SelectBox, inr, pick, qty, useIncomeFilters,
} from "./common";

const TYPE_LABEL = {
  training_milestone: "Milestone", supplementary: "Supplementary",
  fooding: "Fooding", residential: "Residential",
};

export default function DraftsTab() {
  const { fy } = useFY();
  const f = useIncomeFilters();
  const [status, setStatus] = useState(ALL);
  const [center, setCenter] = useState(ALL);
  const [type, setType] = useState(ALL);
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(null);
  const [busy, setBusy] = useState(false);
  const [remarks, setRemarks] = useState("");
  const [attachments, setAttachments] = useState([]);

  const load = () => {
    setLoading(true);
    api.get("/income/drafts", {
      params: { fy, status: pick(status), center_id: pick(center), billing_type: pick(type) },
    })
      .then((r) => setRows(r.data.rows || []))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, status, center, type]); // eslint-disable-line react-hooks/exhaustive-deps

  const openDraft = async (row) => {
    setOpen({ ...row, loading: true });
    try {
      const { data } = await api.get(`/income/drafts/${row.id}`);
      setOpen(data);
      setRemarks(data.remarks || "");
      setAttachments(data.attachments || []);
    } catch (e) { toast.error(formatError(e)); setOpen(null); }
  };

  const act = async (fn, okMsg) => {
    setBusy(true);
    try {
      await fn();
      toast.success(okMsg);
      setOpen(null);
      load();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const editable = open && ["draft", "sent_back"].includes(open.status);

  return (
    <div className="space-y-4" data-testid="income-drafts">
      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-4 gap-3 no-print">
        <Field label="Status">
          <SelectBox value={status} onChange={setStatus} testId="dr-status" allLabel="All bills"
            options={[
              { value: "draft", label: "Draft" }, { value: "submitted", label: "In approval" },
              { value: "approved", label: "Approved" }, { value: "finalized", label: "Finalized" },
              { value: "sent_back", label: "Sent back" }, { value: "rejected", label: "Rejected" }]} />
        </Field>
        <Field label="Bill type">
          <SelectBox value={type} onChange={setType} testId="dr-type" allLabel="All types"
            options={Object.entries(TYPE_LABEL).map(([v, label]) => ({ value: v, label }))} />
        </Field>
        <Field label="Center">
          <SelectBox value={center} onChange={setCenter} testId="dr-center" allLabel="All centers"
            options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <div className="flex items-end gap-2">
          <Button variant="outline" className="rounded-none gap-1" onClick={load} data-testid="dr-refresh">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} /> Refresh
          </Button>
          <Link to="/pending-approvals" className="text-xs underline text-[var(--brand)] self-center"
            data-testid="dr-approvals-link">Pending approvals</Link>
        </div>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="dr-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">Bill</th>
            <th className="text-left p-3">Batch / Work Order</th>
            <th className="text-right p-3">Candidates</th>
            <th className="text-right p-3">Gross</th>
            <th className="text-right p-3">Recovery</th>
            <th className="text-right p-3">Net</th>
            <th className="text-left p-3">Status</th>
            <th className="text-right p-3">Open</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={8} />}
            {!loading && !rows.length && <Empty cols={8} icon={FileSignature} label="No bill raised yet" />}
            {!loading && rows.map((r) => (
              <tr key={r.id} className="border-b border-[var(--border)] hover:bg-gray-50" data-testid={`dr-row-${r.id}`}>
                <td className="p-3">
                  <div className="font-semibold text-xs">{TYPE_LABEL[r.billing_type] || r.billing_type}
                    {r.milestone_type ? ` · ${r.milestone_type}` : ""}{r.month ? ` · ${r.month}` : ""}</div>
                  <div className="text-[10px] text-[var(--muted)]">{String(r.created_at || "").slice(0, 10)} · {r.created_by_name || ""}</div>
                </td>
                <td className="p-3 text-xs">
                  {r.batch_name}
                  <div className="text-[10px] text-[var(--muted)]">{r.work_order_no} · {r.center_name || ""}</div>
                </td>
                <td className="p-3 num text-right">{qty(r.total_candidates || r.total_mandays || 0)}</td>
                <td className="p-3 num text-right">{inr(r.gross_amount)}</td>
                <td className="p-3 num text-right text-red-700">{r.recovery?.applied ? inr(r.recovery.applied) : "—"}</td>
                <td className="p-3 num text-right font-semibold">{inr(r.net_receivable)}</td>
                <td className="p-3">
                  <Chip cls={DRAFT_STATUS[r.status]} testId={`dr-status-${r.id}`}>{r.status.replace("_", " ")}</Chip>
                  {r.invoice_no && <div className="text-[10px] text-[var(--muted)] mt-1">{r.invoice_no}</div>}
                </td>
                <td className="p-3 text-right">
                  <Button size="sm" variant="outline" className="rounded-none" onClick={() => openDraft(r)}
                    data-testid={`dr-open-${r.id}`}><Eye size={13} /></Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={!!open} onOpenChange={(v) => !v && setOpen(null)}>
        <DialogContent className="max-w-5xl max-h-[92vh] overflow-y-auto rounded-none" data-testid="dr-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading flex items-center gap-2">
              <FileSignature size={18} /> {TYPE_LABEL[open?.billing_type] || "Bill"} — {open?.batch_name}
            </DialogTitle>
          </DialogHeader>
          {open?.loading && <div className="p-8 text-center overline">Loading…</div>}
          {open && !open.loading && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="swiss-card p-3">
                  <div className="overline mb-2">Amounts</div>
                  <Row label="Gross before recovery" value={inr(open.gross_before_recovery || open.gross_amount)} />
                  {!!open.recovery?.applied && <Row label="Recovery adjusted" value={`− ${inr(open.recovery.applied)}`} tone="text-red-700" />}
                  <Row label="Gross bill amount" value={inr(open.gross_amount)} strong />
                  {!!open.gst_amount && <Row label={`GST @ ${open.gst_rate}%`} value={inr(open.gst_amount)} />}
                  <Row label="Expected TDS" value={`− ${inr(open.expected_tds)}`} />
                  <Row label="Net receivable" value={inr(open.net_receivable)} strong tone="text-emerald-700" />
                </div>
                <div className="swiss-card p-3">
                  <div className="overline mb-2">Trail</div>
                  <Row label="Status" value={open.status} />
                  <Row label="Policy version" value={`v${open.policy_version}`} />
                  <Row label="Created by" value={open.created_by_name || "—"} />
                  {open.submitted_at && <Row label="Submitted" value={String(open.submitted_at).slice(0, 16).replace("T", " ")} />}
                  {open.invoice_no && <Row label="Invoice" value={open.invoice_no} strong />}
                  {!!(open.chain_history || []).length && (
                    <div className="mt-2 text-[11px] space-y-1">
                      {open.chain_history.map((h, i) => (
                        <div key={i} className="flex justify-between border-b border-dashed py-0.5">
                          <span>L{h.level} · {h.action} · {h.actor_name || ""}</span>
                          <span className="text-[var(--muted)]">{String(h.at || "").slice(0, 10)}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {!!(open.candidate_lines || []).length && (
                <div className="swiss-card overflow-x-auto max-h-64">
                  <table className="w-full text-xs">
                    <thead className="sticky top-0 bg-gray-50"><tr className="overline border-b">
                      <th className="p-2 text-left">Candidate</th>
                      <th className="p-2 text-left">Components</th>
                      <th className="p-2 text-right">Mandays</th>
                      <th className="p-2 text-right">Amount</th>
                    </tr></thead>
                    <tbody>
                      {open.candidate_lines.map((l) => (
                        <tr key={l.candidate_id} className="border-b">
                          <td className="p-2">{l.candidate_name} <span className="text-[var(--muted)]">{l.candidate_code || ""}</span></td>
                          <td className="p-2">{(l.parts || []).map((p) => p.label).join(" + ") || "—"}</td>
                          <td className="p-2 num text-right">{l.mandays ?? "—"}</td>
                          <td className="p-2 num text-right">{inr(l.amount)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <Field label="Remarks" required>
                <Textarea rows={2} value={remarks} disabled={!editable} className="rounded-none"
                  onChange={(e) => setRemarks(e.target.value)} data-testid="dr-remarks" />
              </Field>
              <Field label="Supporting documents" required>
                {editable
                  ? <AttachmentUploader attachments={attachments} onChange={setAttachments} testId="dr-attach" />
                  : <div className="text-xs text-[var(--muted)]">{(open.attachments || []).length} file(s) attached</div>}
              </Field>
            </div>
          )}
          <DialogFooter className="gap-2">
            {editable && (
              <>
                <Button variant="outline" className="rounded-none gap-1 text-red-700" disabled={busy}
                  onClick={() => act(() => api.delete(`/income/drafts/${open.id}`), "Draft deleted")}
                  data-testid="dr-delete"><Trash2 size={13} /> Delete</Button>
                <Button variant="outline" className="rounded-none" disabled={busy}
                  onClick={() => act(() => api.patch(`/income/drafts/${open.id}`, { remarks, attachments }), "Draft updated")}
                  data-testid="dr-save">Save changes</Button>
                <Button className="brand-btn rounded-none gap-1" disabled={busy}
                  onClick={() => act(async () => {
                    await api.patch(`/income/drafts/${open.id}`, { remarks, attachments });
                    await api.post(`/income/drafts/${open.id}/${open.status === "sent_back" ? "resubmit" : "submit"}`, { remarks });
                  }, "Submitted for approval")}
                  data-testid="dr-submit"><Send size={13} /> Submit for approval</Button>
              </>
            )}
            {open?.status === "rejected" && (
              <Button className="brand-btn rounded-none gap-1" disabled={busy}
                onClick={() => act(() => api.post(`/income/drafts/${open.id}/resubmit`, { remarks }), "Resubmitted")}
                data-testid="dr-resubmit"><Send size={13} /> Resubmit</Button>
            )}
            {open?.status === "submitted" && (
              <Link to="/pending-approvals">
                <Button variant="outline" className="rounded-none gap-1" data-testid="dr-goto-approvals">
                  <Inbox size={13} /> Go to approvals
                </Button>
              </Link>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
