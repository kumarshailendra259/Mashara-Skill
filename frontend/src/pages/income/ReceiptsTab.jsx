import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import AttachmentUploader from "@/components/AttachmentUploader";
import { Banknote, Download, Plus, RefreshCw, Search, Undo2 } from "lucide-react";
import {
  ALL, Chip, Empty, Field, Kpi, Loading, Row, SelectBox, downloadCsv, inr, inr0, pick, qty,
  today, useIncomeFilters,
} from "./common";

const ACCT_ROLES = ["admin", "super_admin", "company_admin", "accountant"];
const MODES = [["neft", "NEFT / RTGS"], ["cheque", "Cheque"], ["dd", "Demand Draft"],
  ["upi", "UPI"], ["cash", "Cash"], ["adjustment", "Book adjustment"]];

const blank = () => ({
  payment_date: today(), amount: "", payment_mode: "neft", utr: "", bank_account_id: "",
  department_name: "", deductor_tan: "", remarks: "", attachments: [],
});

export default function ReceiptsTab() {
  const { user } = useAuth();
  const { fy } = useFY();
  const f = useIncomeFilters();
  const canPost = ACCT_ROLES.includes(user?.role);
  const [center, setCenter] = useState(ALL);
  const [q, setQ] = useState("");
  const [data, setData] = useState({ rows: [], totals: {} });
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(blank());
  const [invoices, setInvoices] = useState([]);
  const [alloc, setAlloc] = useState({});
  const [busy, setBusy] = useState(false);
  const [reverse, setReverse] = useState(null);
  const [reason, setReason] = useState("");

  const load = () => {
    setLoading(true);
    api.get("/income/receipts", { params: { fy, center_id: pick(center), q: q || undefined } })
      .then((r) => setData(r.data))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, center]); // eslint-disable-line react-hooks/exhaustive-deps

  const openNew = async () => {
    setForm(blank()); setAlloc({}); setOpen(true);
    try {
      const { data: d } = await api.get("/income/invoices", { params: { fy, center_id: pick(center) } });
      setInvoices((d.rows || []).filter((r) => r.status !== "cancelled" && r.outstanding_amount > 0.01));
    } catch (e) { toast.error(formatError(e)); }
  };

  const toggleInv = (inv, on) => {
    setAlloc((p) => {
      const next = { ...p };
      if (!on) { delete next[inv.id]; return next; }
      const pendingTds = Math.max(0, Number(inv.expected_tds || 0) - Number(inv.actual_tds || 0));
      const tds = Math.min(pendingTds, Number(inv.outstanding_amount || 0));
      next[inv.id] = {
        amount: Math.max(0, Number(inv.outstanding_amount || 0) - tds).toFixed(2),
        income_tax_tds: tds.toFixed(2), gst_tds: "0", other_deductions: "0", remarks: "",
      };
      return next;
    });
  };

  const setAl = (id, patch) => setAlloc((p) => ({ ...p, [id]: { ...p[id], ...patch } }));

  const allocatedBank = useMemo(() => Object.values(alloc)
    .reduce((s, a) => s + Number(a.amount || 0), 0), [alloc]);
  const allocatedTds = useMemo(() => Object.values(alloc)
    .reduce((s, a) => s + Number(a.income_tax_tds || 0) + Number(a.gst_tds || 0) + Number(a.other_deductions || 0), 0), [alloc]);

  useEffect(() => {
    if (Object.keys(alloc).length) setForm((p) => ({ ...p, amount: allocatedBank.toFixed(2) }));
  }, [allocatedBank]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = async () => {
    setBusy(true);
    try {
      const body = {
        ...form, amount: Number(form.amount || 0),
        bank_account_id: form.bank_account_id || null,
        allocations: Object.entries(alloc).map(([invoice_id, a]) => ({
          invoice_id, amount: Number(a.amount || 0), income_tax_tds: Number(a.income_tax_tds || 0),
          gst_tds: Number(a.gst_tds || 0), other_deductions: Number(a.other_deductions || 0),
          remarks: a.remarks || "",
        })),
      };
      const { data: rc } = await api.post("/income/receipts", body);
      toast.success(`Receipt ${rc.receipt_no} posted`);
      setOpen(false);
      load();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const doReverse = async () => {
    setBusy(true);
    try {
      await api.post(`/income/receipts/${reverse.id}/reverse`, { reason });
      toast.success("Receipt reversed");
      setReverse(null); setReason("");
      load();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const t = data.totals || {};
  return (
    <div className="space-y-4" data-testid="income-receipts">
      <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
        <Kpi label="Receipts" value={qty(data.total)} testId="rc-kpi-count" />
        <Kpi label="Bank Received" value={inr0(t.amount)} tone="green" testId="rc-kpi-amount" />
        <Kpi label="Income Tax TDS" value={inr0(t.income_tax_tds)} testId="rc-kpi-tds" />
        <Kpi label="GST TDS" value={inr0(t.gst_tds)} testId="rc-kpi-gsttds" />
        <Kpi label="Unallocated" value={inr0(t.unallocated)} tone="amber" testId="rc-kpi-unallocated" />
      </div>

      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-4 gap-3 no-print">
        <Field label="Center">
          <SelectBox value={center} onChange={setCenter} testId="rc-center" allLabel="All centers"
            options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Search" className="md:col-span-2">
          <div className="flex gap-2">
            <Input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Receipt no, UTR, invoice no" className="rounded-none" data-testid="rc-search" />
            <Button variant="outline" className="rounded-none" onClick={load} data-testid="rc-search-btn"><Search size={14} /></Button>
            <Button variant="outline" className="rounded-none" data-testid="rc-export"
              onClick={() => downloadCsv("payments_received", { fy, center_id: pick(center) })}><Download size={14} /></Button>
          </div>
        </Field>
        <div className="flex items-end">
          {canPost && (
            <Button className="brand-btn rounded-none gap-1 w-full" onClick={openNew} data-testid="rc-new">
              <Plus size={14} /> Record Payment Received
            </Button>
          )}
        </div>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="rc-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">Receipt</th>
            <th className="text-left p-3">Date / UTR</th>
            <th className="text-left p-3">Center</th>
            <th className="text-left p-3">Invoices</th>
            <th className="text-right p-3">Bank Amount</th>
            <th className="text-right p-3">TDS</th>
            <th className="text-left p-3">Status</th>
            <th className="text-right p-3">Action</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={8} />}
            {!loading && !data.rows.length && <Empty cols={8} icon={Banknote} label="No payment recorded yet" />}
            {!loading && data.rows.map((r) => (
              <tr key={r.id} className={`border-b border-[var(--border)] ${r.status !== "posted" ? "opacity-50" : ""}`}
                data-testid={`rc-row-${r.id}`}>
                <td className="p-3 font-semibold text-xs">{r.receipt_no}
                  <div className="text-[10px] text-[var(--muted)]">{r.payment_mode}</div>
                </td>
                <td className="p-3 text-xs num">{r.payment_date}
                  <div className="text-[10px] text-[var(--muted)]">{r.utr || "—"}</div>
                </td>
                <td className="p-3 text-xs">{r.center_name || "—"}</td>
                <td className="p-3 text-xs">
                  {(r.allocations || []).map((a) => a.invoice_no).join(", ") || "Unallocated"}
                </td>
                <td className="p-3 num text-right font-semibold">{inr(r.amount)}</td>
                <td className="p-3 num text-right">{inr(r.income_tax_tds)}</td>
                <td className="p-3">
                  <Chip cls={r.status === "posted" ? "bg-emerald-50 text-emerald-700 border-emerald-200" : "bg-gray-100 text-gray-500 border-gray-300"}>
                    {r.status}
                  </Chip>
                </td>
                <td className="p-3 text-right">
                  {canPost && r.status === "posted" && (
                    <Button size="sm" variant="ghost" className="rounded-none text-red-700" onClick={() => setReverse(r)}
                      data-testid={`rc-reverse-${r.id}`}><Undo2 size={13} /></Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-5xl max-h-[92vh] overflow-y-auto rounded-none" data-testid="rc-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading flex items-center gap-2">
              <Banknote size={18} /> Record Payment Received
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
              <Field label="Payment date" required>
                <Input type="date" value={form.payment_date} className="rounded-none" data-testid="rc-date"
                  onChange={(e) => setForm({ ...form, payment_date: e.target.value })} />
              </Field>
              <Field label="Payment mode" required>
                <Select value={form.payment_mode} onValueChange={(v) => setForm({ ...form, payment_mode: v })}>
                  <SelectTrigger className="rounded-none" data-testid="rc-mode"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {MODES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
                  </SelectContent>
                </Select>
              </Field>
              <Field label="UTR / reference" required={form.payment_mode !== "cash"}>
                <Input value={form.utr} className="rounded-none" data-testid="rc-utr"
                  onChange={(e) => setForm({ ...form, utr: e.target.value })} />
              </Field>
              <Field label="Bank account credited">
                <Select value={form.bank_account_id || "__none"}
                  onValueChange={(v) => setForm({ ...form, bank_account_id: v === "__none" ? "" : v })}>
                  <SelectTrigger className="rounded-none" data-testid="rc-bank"><SelectValue placeholder="—" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__none">— Not specified —</SelectItem>
                    {f.bank_accounts.map((b) => (
                      <SelectItem key={b.id} value={b.id}>{b.bank_name} · {b.account_no}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
            </div>

            <div className="swiss-card overflow-x-auto max-h-72" data-testid="rc-invoice-picker">
              <table className="w-full text-xs">
                <thead className="sticky top-0 bg-gray-50"><tr className="overline border-b">
                  <th className="p-2 w-8"></th>
                  <th className="p-2 text-left">Invoice</th>
                  <th className="p-2 text-right">Gross</th>
                  <th className="p-2 text-right">Outstanding</th>
                  <th className="p-2 text-right">Bank amount</th>
                  <th className="p-2 text-right">Income tax TDS</th>
                  <th className="p-2 text-right">GST TDS</th>
                  <th className="p-2 text-right">Other deduction</th>
                </tr></thead>
                <tbody>
                  {invoices.map((inv) => {
                    const a = alloc[inv.id];
                    return (
                      <tr key={inv.id} className="border-b" data-testid={`rc-inv-${inv.id}`}>
                        <td className="p-2">
                          <Checkbox checked={!!a} onCheckedChange={(v) => toggleInv(inv, !!v)}
                            data-testid={`rc-pick-${inv.id}`} />
                        </td>
                        <td className="p-2">
                          <div className="font-semibold">{inv.invoice_no}</div>
                          <div className="text-[10px] text-[var(--muted)]">{inv.batch_no || inv.batch_name} · {inv.work_order_no}</div>
                        </td>
                        <td className="p-2 num text-right">{inr0(inv.gross_payment)}</td>
                        <td className="p-2 num text-right font-semibold">{inr0(inv.outstanding_amount)}</td>
                        {["amount", "income_tax_tds", "gst_tds", "other_deductions"].map((k) => (
                          <td key={k} className="p-2 text-right">
                            <Input type="number" step="0.01" disabled={!a} value={a?.[k] ?? ""}
                              className="rounded-none num h-7 text-right w-28" data-testid={`rc-${k}-${inv.id}`}
                              onChange={(e) => setAl(inv.id, { [k]: e.target.value })} />
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                  {!invoices.length && (
                    <tr><td colSpan={8} className="p-6 text-center text-[var(--muted)]">
                      No outstanding invoice in this scope.
                    </td></tr>
                  )}
                </tbody>
              </table>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="swiss-card p-3">
                <div className="overline mb-2">Receipt summary</div>
                <Row label="Allocated to invoices" value={inr(allocatedBank)} />
                <Row label="Deductions recorded" value={inr(allocatedTds)} />
                <Row label="Total settled" value={inr(allocatedBank + allocatedTds)} strong />
              </div>
              <Field label="Bank credit amount" required hint="Must match the bank statement">
                <Input type="number" step="0.01" value={form.amount} className="rounded-none num"
                  data-testid="rc-amount" onChange={(e) => setForm({ ...form, amount: e.target.value })} />
                {Number(form.amount || 0) < allocatedBank - 0.01 && (
                  <div className="text-[10px] text-red-700 mt-1">Receipt amount is less than the allocated amount</div>
                )}
              </Field>
              <Field label="Department / deductor">
                <Input value={form.department_name} className="rounded-none" data-testid="rc-department"
                  onChange={(e) => setForm({ ...form, department_name: e.target.value })} />
                <Input value={form.deductor_tan} placeholder="Deductor TAN" className="rounded-none mt-2"
                  data-testid="rc-tan" onChange={(e) => setForm({ ...form, deductor_tan: e.target.value })} />
              </Field>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <Field label="Remarks" required>
                <Textarea rows={2} value={form.remarks} className="rounded-none" data-testid="rc-remarks"
                  placeholder="e.g. 2nd milestone payment credited by DRDA against sanction no 1123"
                  onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
              </Field>
              <Field label="Payment proof" required hint="Bank advice / statement / sanction letter">
                <AttachmentUploader attachments={form.attachments} testId="rc-attach"
                  onChange={(a) => setForm({ ...form, attachments: a })} />
              </Field>
            </div>
          </div>
          <DialogFooter className="gap-2">
            <Button variant="outline" className="rounded-none" onClick={() => setOpen(false)} data-testid="rc-cancel">Cancel</Button>
            <Button className="brand-btn rounded-none" disabled={busy || !Object.keys(alloc).length}
              onClick={save} data-testid="rc-save">{busy ? "Posting…" : "Post receipt"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!reverse} onOpenChange={(v) => !v && setReverse(null)}>
        <DialogContent className="max-w-md rounded-none" data-testid="rc-reverse-dialog">
          <DialogHeader><DialogTitle className="font-heading">Reverse receipt {reverse?.receipt_no}</DialogTitle></DialogHeader>
          <div className="text-xs text-[var(--muted)]">
            The invoice balances, TDS entries and the finance transaction created by this receipt will be rolled back.
          </div>
          <Field label="Reason" required>
            <Textarea rows={2} value={reason} className="rounded-none" data-testid="rc-reverse-reason"
              onChange={(e) => setReason(e.target.value)} />
          </Field>
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => setReverse(null)}>Cancel</Button>
            <Button className="rounded-none bg-red-700 hover:bg-red-800 text-white" disabled={busy || !reason.trim()}
              onClick={doReverse} data-testid="rc-reverse-confirm">Reverse</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
