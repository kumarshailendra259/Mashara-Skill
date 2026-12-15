import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Download, FileSignature, IndianRupee, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { StatusPill, Timeline, inr } from "@/components/hrms/common";

export const SettlementDetail = ({ id, onClose, onChanged }) => {
  const [row, setRow] = useState(null);
  const [overrides, setOverrides] = useState({});
  const [notes, setNotes] = useState({});
  const [remarks, setRemarks] = useState("");
  const [payOpen, setPayOpen] = useState(false);
  const [pay, setPay] = useState({ amount: "", payment_date: new Date().toISOString().slice(0, 10),
    payment_mode: "bank_transfer", bank_txn_ref: "", remarks: "" });
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const r = await api.get(`/hrms/settlements/${id}`);
      setRow(r.data); setOverrides({}); setNotes({});
      setPay((p) => ({ ...p, amount: String(r.data.outstanding || "") }));
    } catch (e) { toast.error(formatError(e)); onClose(); }
  }, [id, onClose]);
  useEffect(() => { load(); }, [load]);

  const can = row?.can || {};
  const eff = row?.effective || { earnings: [], deductions: [], gross: 0, total_deductions: 0 };
  const basis = (row?.computed || {}).basis || {};

  const act = async (fn, msg) => {
    setBusy(true);
    try { await fn(); toast.success(msg); await load(); onChanged?.(); }
    catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const saveAdjust = () => {
    if (!Object.keys(overrides).length) { toast.error("Change at least one amount"); return; }
    if (remarks.trim().length < 3) { toast.error("Remarks are required for an adjustment"); return; }
    return act(() => api.put(`/hrms/settlements/${id}/adjust`, {
      overrides: Object.fromEntries(Object.entries(overrides).map(([k, v]) => [k, Number(v || 0)])),
      notes, remarks,
    }), "Settlement adjusted");
  };

  const doPay = () => act(async () => {
    await api.post(`/hrms/settlements/${id}/pay`, { ...pay, amount: Number(pay.amount || 0) });
    setPayOpen(false);
  }, "Payment recorded");

  const line = (x, editable) => (
    <TableRow key={x.key} data-testid={`fnf-line-${x.key}`}>
      <TableCell>
        <div className="text-sm font-medium">{x.label}{x.overridden && <span className="text-[11px] text-amber-600"> · edited</span>}</div>
        <div className="text-[11px] text-[var(--muted)]">{x.note || x.source}</div>
      </TableCell>
      <TableCell className="text-right w-[170px]">
        {editable
          ? <Input className="h-8 text-right" type="number" min="0"
              value={overrides[x.key] ?? x.amount}
              onChange={(e) => setOverrides({ ...overrides, [x.key]: e.target.value })}
              data-testid={`fnf-input-${x.key}`} />
          : <span className="text-sm">{inr(x.amount)}</span>}
      </TableCell>
    </TableRow>
  );

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-5xl max-h-[92vh] overflow-y-auto" data-testid="settlement-detail">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 flex-wrap">
            <span className="font-mono text-xs">{row?.code}</span>
            <span>{row?.staff_name}</span>
            <StatusPill status={row?.status} label={row?.status_label} testId="settlement-detail-status" />
          </DialogTitle>
        </DialogHeader>

        {!row ? <div className="py-10 text-center text-sm text-[var(--muted)]">Loading…</div> : (
          <div className="space-y-4">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
              <div><div className="text-[11px] text-[var(--muted)]">Last working day</div>{basis.last_working_day || "—"}</div>
              <div><div className="text-[11px] text-[var(--muted)]">Service</div>{basis.service_years ?? "—"} years</div>
              <div><div className="text-[11px] text-[var(--muted)]">Monthly salary</div>{inr(basis.monthly_salary)}</div>
              <div><div className="text-[11px] text-[var(--muted)]">Financial year</div>{row.fy || "—"}</div>
            </div>

            <div className="grid md:grid-cols-2 gap-4">
              <div className="swiss-card overflow-hidden">
                <div className="px-3 py-2 text-[11px] uppercase text-[var(--muted)]">Earnings</div>
                <Table><TableBody>{eff.earnings.map((x) => line(x, can.adjust))}</TableBody></Table>
                <div className="px-3 py-2 flex justify-between text-sm font-semibold border-t" style={{ borderColor: "var(--mod-border)" }}>
                  <span>Gross</span><span data-testid="fnf-gross">{inr(eff.gross)}</span>
                </div>
              </div>
              <div className="swiss-card overflow-hidden">
                <div className="px-3 py-2 text-[11px] uppercase text-[var(--muted)]">Deductions &amp; recovery</div>
                <Table><TableBody>{eff.deductions.map((x) => line(x, can.adjust))}</TableBody></Table>
                <div className="px-3 py-2 flex justify-between text-sm font-semibold border-t" style={{ borderColor: "var(--mod-border)" }}>
                  <span>Total deductions</span><span data-testid="fnf-deductions">{inr(eff.total_deductions)}</span>
                </div>
              </div>
            </div>

            <div className="swiss-card p-3 grid grid-cols-3 gap-3 text-center">
              <div><div className="text-[11px] uppercase text-[var(--muted)]">Net payable</div>
                <div className="text-xl font-heading font-bold" style={{ color: "var(--mod)" }} data-testid="fnf-net">{inr(row.net_payable)}</div></div>
              <div><div className="text-[11px] uppercase text-[var(--muted)]">Paid</div>
                <div className="text-xl font-heading font-bold" data-testid="fnf-paid">{inr(row.paid_amount)}</div></div>
              <div><div className="text-[11px] uppercase text-[var(--muted)]">Outstanding</div>
                <div className="text-xl font-heading font-bold text-rose-600" data-testid="fnf-outstanding">{inr(row.outstanding)}</div></div>
            </div>

            {(row.payments || []).length > 0 && (
              <div className="swiss-card overflow-x-auto" data-testid="fnf-payments">
                <div className="px-3 pt-3 text-[11px] uppercase text-[var(--muted)]">Payments</div>
                <Table>
                  <TableHeader><TableRow>
                    <TableHead>Date</TableHead><TableHead>Mode</TableHead><TableHead>Reference</TableHead>
                    <TableHead className="text-right">Amount</TableHead><TableHead>By</TableHead>
                  </TableRow></TableHeader>
                  <TableBody>
                    {row.payments.map((p, i) => (
                      <TableRow key={i} data-testid={`fnf-payment-${i}`}>
                        <TableCell className="text-sm">{p.payment_date}</TableCell>
                        <TableCell className="capitalize text-sm">{String(p.payment_mode || "").replace(/_/g, " ")}</TableCell>
                        <TableCell className="font-mono text-xs">{p.bank_txn_ref}</TableCell>
                        <TableCell className="text-right">{inr(p.amount)}</TableCell>
                        <TableCell className="text-sm">{p.by_name || "—"}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}

            {(row.letters || []).length > 0 && (
              <div className="swiss-card p-3 space-y-2" data-testid="fnf-letters">
                <div className="text-[11px] uppercase text-[var(--muted)]">Documents</div>
                {row.letters.map((l) => (
                  <div key={l.id} className="flex items-center justify-between text-sm">
                    <span>{l.label} · {new Date(l.generated_at).toLocaleDateString("en-IN")}</span>
                    <Button size="sm" variant="outline" data-testid={`fnf-letter-${l.id}`}
                      onClick={() => window.open(`${api.defaults.baseURL}/hrms/letters/${l.id}/download`, "_blank")}>
                      <Download size={14} /> Download
                    </Button>
                  </div>
                ))}
              </div>
            )}

            <div>
              <Label>Remarks</Label>
              <Textarea rows={2} value={remarks} onChange={(e) => setRemarks(e.target.value)}
                placeholder="Mandatory for adjustment, verification and approval" data-testid="fnf-remarks" />
            </div>

            <div>
              <div className="text-[11px] uppercase text-[var(--muted)] mb-2">Activity</div>
              <Timeline history={row.history} testId="fnf-timeline" />
            </div>
          </div>
        )}

        <DialogFooter className="flex-wrap gap-2">
          <Button variant="outline" onClick={onClose} data-testid="fnf-close">Close</Button>
          {can.adjust && (
            <>
              <Button variant="outline" disabled={busy} data-testid="fnf-recalculate"
                onClick={() => act(() => api.post(`/hrms/settlements/${id}/recalculate`), "Recalculated from payroll and attendance")}>
                <RefreshCw size={14} /> Recalculate
              </Button>
              <Button variant="outline" disabled={busy} onClick={saveAdjust} data-testid="fnf-adjust">Save adjustment</Button>
            </>
          )}
          {can.hr_verify && (
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy} data-testid="fnf-hr-verify"
              onClick={() => act(() => api.post(`/hrms/settlements/${id}/hr-verify`, { remarks }), "HR verified")}>
              HR verify
            </Button>
          )}
          {can.finance_verify && (
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy} data-testid="fnf-finance-verify"
              onClick={() => act(() => api.post(`/hrms/settlements/${id}/finance-verify`, { remarks }), "Finance verified")}>
              Finance verify
            </Button>
          )}
          {can.approve && (
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy} data-testid="fnf-approve"
              onClick={() => act(() => api.post(`/hrms/settlements/${id}/approve`, { remarks }), "Approved for payment")}>
              Approve payment
            </Button>
          )}
          {can.pay && (
            <Button className="brand-btn" style={{ background: "var(--mod)" }} onClick={() => setPayOpen(true)}
              data-testid="fnf-pay-btn"><IndianRupee size={14} /> Record payment</Button>
          )}
          {can.close && (
            <Button variant="outline" disabled={busy} data-testid="fnf-close-settlement"
              onClick={() => {
                if (remarks.trim().length < 3) { toast.error("Remarks are required to close"); return; }
                act(() => api.post(`/hrms/settlements/${id}/close`, { remarks }), "Settlement closed");
              }}>Close settlement</Button>
          )}
          <Button variant="outline" disabled={busy} data-testid="fnf-statement"
            onClick={() => act(async () => {
              const r = await api.post(`/hrms/settlements/${id}/statement`);
              if (!r.data.generated) throw new Error(r.data.reason === "no_template_uploaded"
                ? "Upload the F&F statement template in HR Policy & Letters" : r.data.reason);
            }, "Statement generated")}>
            <FileSignature size={14} /> F&amp;F statement
          </Button>
        </DialogFooter>

        <Dialog open={payOpen} onOpenChange={setPayOpen}>
          <DialogContent className="max-w-md" data-testid="fnf-pay-dialog">
            <DialogHeader><DialogTitle>Record Settlement Payment</DialogTitle></DialogHeader>
            <div className="space-y-3">
              <div><Label>Amount *</Label>
                <Input type="number" min="0" value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })}
                  data-testid="fnf-pay-amount" />
                <p className="text-[11px] text-[var(--muted)] mt-1">Outstanding {inr(row?.outstanding)} — a part payment keeps the settlement open.</p></div>
              <div className="grid grid-cols-2 gap-3">
                <div><Label>Payment date *</Label>
                  <Input type="date" value={pay.payment_date} onChange={(e) => setPay({ ...pay, payment_date: e.target.value })}
                    data-testid="fnf-pay-date" /></div>
                <div><Label>Mode</Label>
                  <Select value={pay.payment_mode} onValueChange={(v) => setPay({ ...pay, payment_mode: v })}>
                    <SelectTrigger className="h-9" data-testid="fnf-pay-mode"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="bank_transfer">Bank transfer</SelectItem>
                      <SelectItem value="cheque">Cheque</SelectItem>
                      <SelectItem value="upi">UPI</SelectItem>
                      <SelectItem value="cash">Cash</SelectItem>
                    </SelectContent>
                  </Select></div>
              </div>
              <div><Label>Bank / UTR reference *</Label>
                <Input value={pay.bank_txn_ref} onChange={(e) => setPay({ ...pay, bank_txn_ref: e.target.value })}
                  placeholder="UTR / cheque number" data-testid="fnf-pay-ref" /></div>
              <div><Label>Remarks</Label>
                <Input value={pay.remarks} onChange={(e) => setPay({ ...pay, remarks: e.target.value })}
                  data-testid="fnf-pay-remarks" /></div>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setPayOpen(false)}>Cancel</Button>
              <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy} onClick={doPay}
                data-testid="fnf-pay-confirm">{busy ? "Saving…" : "Record payment"}</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </DialogContent>
    </Dialog>
  );
};

export default SettlementDetail;
