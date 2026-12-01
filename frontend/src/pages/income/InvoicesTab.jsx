import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import AttachmentUploader from "@/components/AttachmentUploader";
import PrintButton from "@/components/PrintButton";
import {
  Download, Eye, FileText, RefreshCw, Search, Ban, StickyNote, Landmark, MessageSquare,
} from "lucide-react";
import {
  ALL, BUCKETS, Chip, Empty, Field, Kpi, Loading, PAY_STATUS, Row, SelectBox, downloadCsv,
  inr, inr0, pick, qty, today, useIncomeFilters,
} from "./common";

const CFG_ROLES = ["admin", "super_admin", "company_admin", "accountant"];

export default function InvoicesTab() {
  const { user } = useAuth();
  const { fy } = useFY();
  const f = useIncomeFilters();
  const [center, setCenter] = useState(ALL);
  const [wo, setWo] = useState(ALL);
  const [ptype, setPtype] = useState(ALL);
  const [itype, setItype] = useState(ALL);
  const [q, setQ] = useState("");
  const [data, setData] = useState({ rows: [], totals: {} });
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(null);
  const [busy, setBusy] = useState(false);
  const [sub, setSub] = useState({ stage: "submitted", submission_ref: "", remarks: "", attachments: [] });
  const [note, setNote] = useState({ note_type: "credit_note", amount: "", reason: "" });
  const [followup, setFollowup] = useState({ remarks: "", next_followup_date: "" });
  const [cancelReason, setCancelReason] = useState("");

  const isCfg = CFG_ROLES.includes(user?.role);

  const load = () => {
    setLoading(true);
    api.get("/income/invoices", {
      params: {
        fy, center_id: pick(center), work_order_id: pick(wo),
        payment_status: pick(ptype), invoice_type: pick(itype), q: q || undefined,
      },
    })
      .then((r) => setData(r.data))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, center, wo, ptype, itype]); // eslint-disable-line react-hooks/exhaustive-deps

  const woOptions = useMemo(() => f.work_orders
    .filter((w) => center === ALL || w.center_id === center)
    .map((w) => ({ value: w.id, label: `${w.wo_number} · ${w.fy || ""}` })), [f.work_orders, center]);

  const openInv = async (row) => {
    setOpen({ ...row, loading: true });
    setSub({ stage: "submitted", submission_ref: "", remarks: "", attachments: [] });
    setNote({ note_type: "credit_note", amount: "", reason: "" });
    setFollowup({ remarks: "", next_followup_date: "" });
    setCancelReason("");
    try {
      const { data: d } = await api.get(`/income/invoices/${row.id}`);
      setOpen(d);
    } catch (e) { toast.error(formatError(e)); setOpen(null); }
  };

  const act = async (fn, msg, keepOpen) => {
    setBusy(true);
    try {
      await fn();
      toast.success(msg);
      if (!keepOpen) setOpen(null);
      else await openInv(open);
      load();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const t = data.totals || {};
  return (
    <div className="space-y-4" data-testid="income-invoices">
      <div className="grid grid-cols-2 md:grid-cols-6 gap-2">
        <Kpi label="Invoices" value={qty(data.total)} testId="inv-kpi-count" />
        <Kpi label="Gross Billed" value={inr0(t.gross)} testId="inv-kpi-gross" />
        <Kpi label="Expected TDS" value={inr0(t.expected_tds)} testId="inv-kpi-tds" />
        <Kpi label="Net Receivable" value={inr0(t.net)} testId="inv-kpi-net" />
        <Kpi label="Received" value={inr0(t.received)} tone="green" testId="inv-kpi-received" />
        <Kpi label="Outstanding" value={inr0(t.outstanding)} tone="red" testId="inv-kpi-outstanding" />
      </div>

      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-6 gap-3 no-print">
        <Field label="Center">
          <SelectBox value={center} onChange={(v) => { setCenter(v); setWo(ALL); }} testId="inv-center"
            allLabel="All centers" options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Work Order">
          <SelectBox value={wo} onChange={setWo} testId="inv-wo" allLabel="All work orders" options={woOptions} />
        </Field>
        <Field label="Bill type">
          <SelectBox value={itype} onChange={setItype} testId="inv-type" allLabel="All types"
            options={[["milestone", "Milestone"], ["fooding", "Fooding"], ["residential", "Residential"],
              ["credit_note", "Credit note"], ["debit_note", "Debit note"]].map(([value, label]) => ({ value, label }))} />
        </Field>
        <Field label="Payment status">
          <SelectBox value={ptype} onChange={setPtype} testId="inv-paystatus" allLabel="All"
            options={Object.entries(PAY_STATUS).map(([value, v]) => ({ value, label: v.label }))} />
        </Field>
        <Field label="Search" className="md:col-span-2">
          <div className="flex gap-2">
            <Input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Invoice no, batch, work order" className="rounded-none" data-testid="inv-search" />
            <Button variant="outline" className="rounded-none" onClick={load} data-testid="inv-search-btn"><Search size={14} /></Button>
            <Button variant="outline" className="rounded-none" data-testid="inv-export"
              onClick={() => downloadCsv("invoice_register", { fy, center_id: pick(center), work_order_id: pick(wo) })}>
              <Download size={14} />
            </Button>
          </div>
        </Field>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="inv-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">Invoice</th>
            <th className="text-left p-3">Batch / Work Order</th>
            <th className="text-left p-3">Type</th>
            <th className="text-right p-3">Gross</th>
            <th className="text-right p-3">Net</th>
            <th className="text-right p-3">Received</th>
            <th className="text-right p-3">Outstanding</th>
            <th className="text-left p-3">Aging</th>
            <th className="text-left p-3">Status</th>
            <th className="text-right p-3">Open</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={10} />}
            {!loading && !data.rows.length && <Empty cols={10} icon={FileText} label="No income invoice yet" />}
            {!loading && data.rows.map((r) => (
              <tr key={r.id} className={`border-b border-[var(--border)] hover:bg-gray-50 ${r.status === "cancelled" ? "opacity-50" : ""}`}
                data-testid={`inv-row-${r.id}`}>
                <td className="p-3">
                  <div className="font-semibold text-xs">{r.invoice_no}</div>
                  <div className="text-[10px] text-[var(--muted)]">{String(r.created_at || "").slice(0, 10)}</div>
                </td>
                <td className="p-3 text-xs">{r.batch_no || r.batch_name || "—"}
                  <div className="text-[10px] text-[var(--muted)]">{r.work_order_no} · {r.center_name || ""}</div>
                </td>
                <td className="p-3 text-xs">{r.invoice_type}{r.milestone_type ? ` · ${r.milestone_type}` : ""}</td>
                <td className="p-3 num text-right">{inr0(r.gross_payment)}</td>
                <td className="p-3 num text-right">{inr0(r.net_payable)}</td>
                <td className="p-3 num text-right text-emerald-700">{inr0(r.received_amount)}</td>
                <td className="p-3 num text-right font-semibold text-red-700">{inr0(r.outstanding_amount)}</td>
                <td className="p-3 text-xs">
                  {BUCKETS[r.bucket] || "—"}
                  {r.overdue_days > 0 && <div className="text-[10px] text-red-700">{r.overdue_days}d overdue</div>}
                </td>
                <td className="p-3">
                  {r.status === "cancelled"
                    ? <Chip cls="bg-gray-100 text-gray-500 border-gray-300">cancelled</Chip>
                    : <Chip cls={PAY_STATUS[r.payment_status]?.cls} testId={`inv-pay-${r.id}`}>
                      {PAY_STATUS[r.payment_status]?.label || r.payment_status}</Chip>}
                </td>
                <td className="p-3 text-right">
                  <Button size="sm" variant="outline" className="rounded-none" onClick={() => openInv(r)}
                    data-testid={`inv-open-${r.id}`}><Eye size={13} /></Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={!!open} onOpenChange={(v) => !v && setOpen(null)}>
        <DialogContent className="max-w-5xl max-h-[92vh] overflow-y-auto rounded-none" data-testid="inv-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading flex items-center gap-2">
              <FileText size={18} /> {open?.invoice_no}
            </DialogTitle>
          </DialogHeader>
          {open?.loading && <div className="p-8 text-center overline">Loading invoice…</div>}
          {open && !open.loading && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div className="swiss-card p-3">
                  <div className="overline mb-2">Bill</div>
                  <Row label="Batch" value={open.batch_no || open.batch_name || "—"} />
                  <Row label="Work Order" value={open.work_order_no || "—"} />
                  <Row label="Center" value={open.center_name || "—"} />
                  <Row label="Department" value={open.department_name || "—"} />
                  <Row label="Candidates / Mandays" value={qty(open.total_candidates || open.total_mandays || 0)} />
                  <Row label="Financial Year" value={open.financial_year || "—"} />
                </div>
                <div className="swiss-card p-3">
                  <div className="overline mb-2">Amounts</div>
                  <Row label="Gross" value={inr(open.gross_payment)} strong />
                  {!!open.recovery_amount && <Row label="Recovery adjusted" value={`− ${inr(open.recovery_amount)}`} tone="text-red-700" />}
                  {!!open.gst_amount && <Row label="GST" value={inr(open.gst_amount)} />}
                  <Row label="Expected TDS" value={`− ${inr(open.expected_tds)}`} />
                  <Row label="Net payable" value={inr(open.net_payable)} strong />
                  <Row label="Received" value={inr(open.received_amount)} tone="text-emerald-700" />
                  <Row label="Actual TDS deducted" value={inr(open.actual_tds)} />
                  <Row label="Outstanding" value={inr(open.outstanding_amount)} strong tone="text-red-700" />
                </div>
                <div className="swiss-card p-3">
                  <div className="overline mb-2">Receivable</div>
                  <Row label="Due date" value={open.due_date || "—"} />
                  <Row label="Aging" value={BUCKETS[open.bucket] || "—"} />
                  <Row label="Overdue days" value={qty(open.overdue_days)} />
                  <Row label="Submitted to dept"
                    value={String(((open.stages || {}).submitted || {}).timestamp || "").slice(0, 10) || "Not submitted"} />
                  <Row label="Dept approval"
                    value={String(((open.stages || {}).approved || {}).timestamp || "").slice(0, 10) || "Pending"} />
                  <Row label="Last follow-up" value={String(open.last_followup_at || "").slice(0, 10) || "—"} />
                </div>
              </div>

              {!!(open.receipts || []).length && (
                <div className="swiss-card p-3">
                  <div className="overline mb-2">Payments received</div>
                  <table className="w-full text-xs">
                    <thead><tr className="overline border-b"><th className="p-1 text-left">Receipt</th>
                      <th className="p-1 text-left">Date</th><th className="p-1 text-left">UTR</th>
                      <th className="p-1 text-right">Allocated</th><th className="p-1 text-right">TDS</th></tr></thead>
                    <tbody>
                      {open.receipts.map((rc) => {
                        const al = (rc.allocations || []).find((a) => a.invoice_id === open.id) || {};
                        return (
                          <tr key={rc.id} className="border-b" data-testid={`inv-receipt-${rc.id}`}>
                            <td className="p-1">{rc.receipt_no}</td>
                            <td className="p-1 num">{rc.payment_date}</td>
                            <td className="p-1">{rc.utr || "—"}</td>
                            <td className="p-1 num text-right">{inr(al.amount)}</td>
                            <td className="p-1 num text-right">{inr(al.income_tax_tds)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              {!!(open.notes || []).length && (
                <div className="swiss-card p-3" data-testid="inv-notes">
                  <div className="overline mb-2">Credit / debit notes</div>
                  {open.notes.map((n) => (
                    <Row key={n.id} label={`${n.invoice_no} · ${n.invoice_type}`} value={inr(n.net_payable)} />
                  ))}
                </div>
              )}

              {!!(open.followups || []).length && (
                <div className="swiss-card p-3" data-testid="inv-followups">
                  <div className="overline mb-2">Follow-up history</div>
                  <div className="space-y-1 text-xs max-h-32 overflow-y-auto">
                    {open.followups.slice().reverse().map((fu, i) => (
                      <div key={i} className="border-b border-dashed py-1">
                        <span className="text-[var(--muted)]">{String(fu.at).slice(0, 10)} · {fu.by_name}</span> — {fu.remarks}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {open.status !== "cancelled" && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div className="border border-[var(--border)] p-3 space-y-2">
                    <div className="overline flex items-center gap-1"><Landmark size={13} /> Department submission</div>
                    <div className="grid grid-cols-2 gap-2">
                      <Field label="Stage">
                        <Select value={sub.stage} onValueChange={(v) => setSub({ ...sub, stage: v })}>
                          <SelectTrigger className="rounded-none" data-testid="inv-stage"><SelectValue /></SelectTrigger>
                          <SelectContent>
                            <SelectItem value="submitted">Submitted to department</SelectItem>
                            <SelectItem value="processing">Under processing</SelectItem>
                            <SelectItem value="approved">Approved / sanctioned</SelectItem>
                          </SelectContent>
                        </Select>
                      </Field>
                      <Field label="Reference no">
                        <Input value={sub.submission_ref} className="rounded-none" data-testid="inv-subref"
                          onChange={(e) => setSub({ ...sub, submission_ref: e.target.value })} />
                      </Field>
                    </div>
                    <AttachmentUploader attachments={sub.attachments} testId="inv-sub-attach"
                      onChange={(a) => setSub({ ...sub, attachments: a })} />
                    <Button size="sm" className="brand-btn rounded-none w-full" disabled={busy}
                      onClick={() => act(() => api.patch(`/income/invoices/${open.id}/submission`, sub), "Submission recorded", true)}
                      data-testid="inv-submission-save">Record submission</Button>
                  </div>

                  <div className="border border-[var(--border)] p-3 space-y-2">
                    <div className="overline flex items-center gap-1"><MessageSquare size={13} /> Payment follow-up</div>
                    <Textarea rows={2} value={followup.remarks} className="rounded-none" data-testid="inv-followup-remarks"
                      placeholder="Spoke to DPM office, file at treasury" onChange={(e) => setFollowup({ ...followup, remarks: e.target.value })} />
                    <Input type="date" value={followup.next_followup_date} className="rounded-none" data-testid="inv-followup-date"
                      min={today()} onChange={(e) => setFollowup({ ...followup, next_followup_date: e.target.value })} />
                    <Button size="sm" variant="outline" className="rounded-none w-full" disabled={busy}
                      onClick={() => act(() => api.post(`/income/invoices/${open.id}/followup`, followup), "Follow-up recorded", true)}
                      data-testid="inv-followup-save">Add follow-up</Button>
                  </div>

                  {isCfg && (
                    <>
                      <div className="border border-amber-200 bg-amber-50/50 p-3 space-y-2">
                        <div className="overline flex items-center gap-1"><StickyNote size={13} /> Credit / debit note</div>
                        <div className="grid grid-cols-2 gap-2">
                          <Select value={note.note_type} onValueChange={(v) => setNote({ ...note, note_type: v })}>
                            <SelectTrigger className="rounded-none" data-testid="inv-note-type"><SelectValue /></SelectTrigger>
                            <SelectContent>
                              <SelectItem value="credit_note">Credit note (reduce)</SelectItem>
                              <SelectItem value="debit_note">Debit note (add)</SelectItem>
                            </SelectContent>
                          </Select>
                          <Input type="number" value={note.amount} placeholder="Amount" className="rounded-none num"
                            data-testid="inv-note-amount" onChange={(e) => setNote({ ...note, amount: e.target.value })} />
                        </div>
                        <Input value={note.reason} placeholder="Reason (mandatory)" className="rounded-none"
                          data-testid="inv-note-reason" onChange={(e) => setNote({ ...note, reason: e.target.value })} />
                        <Button size="sm" variant="outline" className="rounded-none w-full" disabled={busy}
                          onClick={() => act(() => api.post(`/income/invoices/${open.id}/note`,
                            { ...note, amount: Number(note.amount || 0) }), "Note raised", true)}
                          data-testid="inv-note-save">Raise note</Button>
                      </div>

                      <div className="border border-red-200 bg-red-50/50 p-3 space-y-2">
                        <div className="overline flex items-center gap-1 text-red-700"><Ban size={13} /> Cancel invoice</div>
                        <div className="text-[11px] text-red-700">
                          Only an invoice with no payment can be cancelled. Candidate claims are released so the batch can be billed again.
                        </div>
                        <Input value={cancelReason} placeholder="Cancellation reason (mandatory)" className="rounded-none"
                          data-testid="inv-cancel-reason" onChange={(e) => setCancelReason(e.target.value)} />
                        <Button size="sm" variant="outline" className="rounded-none w-full text-red-700" disabled={busy}
                          onClick={() => act(() => api.post(`/income/invoices/${open.id}/cancel`, { reason: cancelReason }), "Invoice cancelled")}
                          data-testid="inv-cancel-btn">Cancel invoice</Button>
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>
          )}
          <DialogFooter>
            <PrintButton />
            <Button variant="outline" className="rounded-none gap-1" onClick={load} data-testid="inv-dialog-refresh">
              <RefreshCw size={13} /> Refresh list
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
