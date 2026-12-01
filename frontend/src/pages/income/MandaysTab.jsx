import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import AttachmentUploader from "@/components/AttachmentUploader";
import { CalendarCheck, Download, RefreshCw, Send, ShieldCheck, UtensilsCrossed } from "lucide-react";
import {
  ALL, Chip, Empty, Field, Kpi, Loading, MonthInput, Row, SelectBox, downloadCsv, inr, inr0,
  pick, qty, thisMonth, useIncomeFilters,
} from "./common";

const STATUS_CLS = {
  Billed: "bg-emerald-50 text-emerald-700 border-emerald-200",
  "Partly billed": "bg-amber-50 text-amber-800 border-amber-200",
  "Not billed": "bg-gray-100 text-gray-600 border-gray-300",
};

function BatchRegister({ batch, month, component, onClose, onDone }) {
  const [reg, setReg] = useState(null);
  const [calc, setCalc] = useState(null);
  const [sel, setSel] = useState({});
  const [remarks, setRemarks] = useState("");
  const [attachments, setAttachments] = useState([]);
  const [busy, setBusy] = useState(false);

  const loadReg = async () => {
    try {
      const { data } = await api.get(`/income/batches/${batch.batch_id}/mandays`, { params: { month, component } });
      setReg(data);
      setSel(Object.fromEntries((data.rows || []).filter((r) => r.marked && !r.verified).map((r) => [r.date, true])));
      const c = await api.get(`/income/batches/${batch.batch_id}/fooding/compute`, { params: { month, component } })
        .then((r) => r.data).catch(() => null);
      setCalc(c);
    } catch (e) {
      toast.error(formatError(e));
      onClose();
    }
  };
  useEffect(() => { loadReg(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const dates = Object.keys(sel).filter((d) => sel[d]);
  const verify = async (unverify = false) => {
    if (!dates.length) { toast.error("Select at least one date"); return; }
    setBusy(true);
    try {
      await api.post(`/income/batches/${batch.batch_id}/mandays/verify`, { month, dates, component, unverify });
      toast.success(unverify ? "Verification removed" : `${dates.length} day(s) verified`);
      await loadReg();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const raise = async (submit) => {
    if (!remarks.trim()) { toast.error("Remarks are mandatory on every bill"); return; }
    if (!attachments.length) { toast.error("Attach the verified attendance / fooding register"); return; }
    setBusy(true);
    try {
      const { data } = await api.post("/income/fooding-drafts", {
        batch_id: batch.batch_id, month, component, remarks, attachments,
      });
      if (submit) await api.post(`/income/drafts/${data.id}/submit`, { remarks });
      toast.success(submit ? "Fooding bill submitted for approval" : "Draft bill created");
      onDone?.();
      onClose();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-6xl max-h-[92vh] overflow-y-auto rounded-none" data-testid="mandays-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading flex items-center gap-2">
            <CalendarCheck size={18} /> Daily Mandays — {batch.batch_name} · {month} · {component}
          </DialogTitle>
        </DialogHeader>

        {!reg && <div className="p-10 text-center overline">Loading register…</div>}
        {reg && (
          <div className="space-y-3">
            <div className="grid grid-cols-2 md:grid-cols-6 gap-2">
              <Kpi label="Eligible Days" value={qty(reg.eligible_days)} testId="md-days" />
              <Kpi label="Max Possible Mandays" value={qty(reg.max_possible_mandays)} testId="md-max" />
              <Kpi label="Actual Mandays" value={qty(reg.actual_mandays)} tone="green" testId="md-actual" />
              <Kpi label="Absent Mandays" value={qty(reg.absent_mandays)} tone="red" testId="md-absent" />
              <Kpi label="Attendance" value={`${reg.attendance_pct}%`} testId="md-pct" />
              <Kpi label="Rate / day" value={inr(reg.rate)} testId="md-rate" />
            </div>

            <div className="flex flex-wrap gap-2 items-center no-print">
              <Button size="sm" className="brand-btn rounded-none gap-1" disabled={busy || !dates.length}
                onClick={() => verify(false)} data-testid="md-verify">
                <ShieldCheck size={13} /> Verify {dates.length} day(s)
              </Button>
              <Button size="sm" variant="outline" className="rounded-none" disabled={busy || !dates.length}
                onClick={() => verify(true)} data-testid="md-unverify">Remove verification</Button>
              <span className="text-[11px] text-[var(--muted)]">
                Only verified days can be billed — {reg.verified_days} of {reg.eligible_days} verified
              </span>
            </div>

            <div className="swiss-card overflow-x-auto max-h-72">
              <table className="w-full text-xs">
                <thead className="sticky top-0 bg-gray-50"><tr className="overline border-b border-[var(--border)]">
                  <th className="p-2 w-8"></th>
                  <th className="p-2 text-left">Date</th>
                  <th className="p-2 text-right">Eligible</th>
                  <th className="p-2 text-right">Present</th>
                  <th className="p-2 text-right">Absent</th>
                  <th className="p-2 text-right">Billable</th>
                  <th className="p-2 text-right">Unbilled</th>
                  <th className="p-2 text-right">Amount</th>
                  <th className="p-2 text-left">Verified</th>
                  <th className="p-2 text-left">Status</th>
                </tr></thead>
                <tbody>
                  {(reg.rows || []).map((r) => (
                    <tr key={r.date} className="border-b border-[var(--border)]" data-testid={`md-row-${r.date}`}>
                      <td className="p-2">
                        <Checkbox checked={!!sel[r.date]} disabled={!r.marked}
                          onCheckedChange={(v) => setSel((p) => ({ ...p, [r.date]: !!v }))} />
                      </td>
                      <td className="p-2 num">{r.date}</td>
                      <td className="p-2 num text-right">{r.eligible}</td>
                      <td className="p-2 num text-right">{r.present}</td>
                      <td className="p-2 num text-right">{r.absent}</td>
                      <td className="p-2 num text-right">{r.mandays}</td>
                      <td className="p-2 num text-right font-semibold">{r.unbilled_mandays}</td>
                      <td className="p-2 num text-right">{inr0(r.amount)}</td>
                      <td className="p-2">{r.verified ? <span className="text-emerald-700">✓</span> : (r.marked ? "—" : <span className="text-[var(--muted)]">no attendance</span>)}</td>
                      <td className="p-2"><Chip cls={STATUS_CLS[r.billing_status]}>{r.billing_status}</Chip></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {calc && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="swiss-card p-3">
                  <div className="overline mb-2">Bill calculation</div>
                  <Row label="Billable mandays (verified, unbilled)" value={qty(calc.total_mandays)} />
                  <Row label="Rate per manday" value={inr(calc.rate)} />
                  <Row label="Gross amount" value={inr(calc.gross_amount)} strong />
                  <Row label="Maximum possible (full attendance)" value={inr(calc.max_possible_amount)} />
                  <Row label="Shortfall due to absence" value={inr(calc.shortfall_amount)} tone="text-red-700" />
                  {!!calc.expected_tds && <Row label={`TDS @ ${calc.tds_rate}%`} value={`− ${inr(calc.expected_tds)}`} />}
                  <Row label="Net receivable" value={inr(calc.net_receivable)} strong tone="text-emerald-700" />
                  {!!calc.previously_billed && <Row label="Already billed for this batch" value={inr(calc.previously_billed)} />}
                  {calc.cap_note && <div className="text-[11px] text-amber-700 mt-2" data-testid="md-cap-note">{calc.cap_note}</div>}
                  {!!calc.unverified_dates?.length && (
                    <div className="text-[11px] text-red-700 mt-2" data-testid="md-unverified-note">
                      {calc.unverified_dates.length} day(s) with attendance are still unverified and will not be billed.
                    </div>
                  )}
                </div>
                <div className="space-y-3">
                  <Field label="Remarks / justification" required>
                    <Textarea rows={3} value={remarks} onChange={(e) => setRemarks(e.target.value)}
                      className="rounded-none" data-testid="md-remarks"
                      placeholder={`e.g. ${component} bill for ${month} — verified attendance register attached`} />
                  </Field>
                  <Field label="Supporting documents" required>
                    <AttachmentUploader attachments={attachments} onChange={setAttachments} testId="md-attach" />
                  </Field>
                </div>
              </div>
            )}
          </div>
        )}

        <DialogFooter className="gap-2">
          <Button variant="outline" className="rounded-none" onClick={onClose} data-testid="md-cancel">Close</Button>
          <Button variant="outline" className="rounded-none" disabled={busy || !calc?.total_mandays}
            onClick={() => raise(false)} data-testid="md-draft">Save as draft</Button>
          <Button className="brand-btn rounded-none gap-1" disabled={busy || !calc?.total_mandays}
            onClick={() => raise(true)} data-testid="md-submit">
            <Send size={13} /> Submit for approval
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function MandaysTab() {
  const { fy } = useFY();
  const f = useIncomeFilters();
  const [month, setMonth] = useState(thisMonth());
  const [component, setComponent] = useState("fooding");
  const [center, setCenter] = useState(ALL);
  const [wo, setWo] = useState(ALL);
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(null);

  const load = () => {
    setLoading(true);
    api.get("/income/mandays-register", {
      params: { month, component, fy, center_id: pick(center), work_order_id: pick(wo) },
    })
      .then((r) => setRows(r.data.rows || []))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [month, component, fy, center, wo]); // eslint-disable-line react-hooks/exhaustive-deps

  const woOptions = useMemo(() => f.work_orders
    .filter((w) => center === ALL || w.center_id === center)
    .map((w) => ({ value: w.id, label: `${w.wo_number} · ${w.fy || ""}` })), [f.work_orders, center]);

  const totals = rows.reduce((a, r) => ({
    actual: a.actual + Number(r.actual_mandays || 0),
    unbilled: a.unbilled + Number(r.unbilled_mandays || 0),
    amount: a.amount + Number(r.amount || 0),
  }), { actual: 0, unbilled: 0, amount: 0 });

  return (
    <div className="space-y-4" data-testid="income-mandays">
      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-5 gap-3 no-print">
        <Field label="Month">
          <MonthInput value={month} onChange={setMonth} testId="mdr-month" />
        </Field>
        <Field label="Component">
          <SelectBox value={component} onChange={setComponent} testId="mdr-component" allLabel="Fooding"
            options={[{ value: "fooding", label: "Fooding" }, { value: "residential", label: "Residential" }]} />
        </Field>
        <Field label="Center">
          <SelectBox value={center} onChange={(v) => { setCenter(v); setWo(ALL); }} testId="mdr-center"
            allLabel="All centers" options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Work Order">
          <SelectBox value={wo} onChange={setWo} testId="mdr-wo" allLabel="All work orders" options={woOptions} />
        </Field>
        <div className="flex items-end gap-2">
          <Button variant="outline" className="rounded-none gap-1" onClick={load} data-testid="mdr-refresh">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
          </Button>
          <Button variant="outline" className="rounded-none gap-1" data-testid="mdr-export"
            onClick={() => downloadCsv("daily_mandays", { fy, month, center_id: pick(center), work_order_id: pick(wo) })}>
            <Download size={13} /> CSV
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
        <Kpi label="Batches in month" value={qty(rows.length)} testId="mdr-kpi-batches" />
        <Kpi label="Actual Mandays" value={qty(totals.actual)} tone="green" testId="mdr-kpi-actual" />
        <Kpi label="Unbilled Mandays" value={qty(totals.unbilled)} tone="amber" testId="mdr-kpi-unbilled" />
        <Kpi label="Value at full attendance" value={inr0(totals.amount)} testId="mdr-kpi-amount" />
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="mdr-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">Batch</th>
            <th className="text-left p-3">Center</th>
            <th className="text-right p-3">Days</th>
            <th className="text-right p-3">Max Mandays</th>
            <th className="text-right p-3">Actual</th>
            <th className="text-right p-3">Absent</th>
            <th className="text-right p-3">Att %</th>
            <th className="text-right p-3">Unbilled</th>
            <th className="text-right p-3">Verified</th>
            <th className="text-right p-3">Action</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={10} />}
            {!loading && !rows.length && (
              <Empty cols={10} icon={UtensilsCrossed}
                label="No batch with fooding billing for this month — check the Work Order billing setup" />
            )}
            {!loading && rows.map((r) => (
              <tr key={r.batch_id} className="border-b border-[var(--border)] hover:bg-gray-50" data-testid={`mdr-row-${r.batch_id}`}>
                <td className="p-3 font-semibold">{r.batch_name}</td>
                <td className="p-3 text-xs">{r.center_name || "—"}</td>
                <td className="p-3 num text-right">{r.eligible_days}</td>
                <td className="p-3 num text-right">{qty(r.max_possible_mandays)}</td>
                <td className="p-3 num text-right text-emerald-700 font-semibold">{qty(r.actual_mandays)}</td>
                <td className="p-3 num text-right text-red-700">{qty(r.absent_mandays)}</td>
                <td className="p-3 num text-right">{r.attendance_pct}%</td>
                <td className="p-3 num text-right font-semibold">{qty(r.unbilled_mandays)}</td>
                <td className="p-3 num text-right text-xs">{r.verified_days}/{r.eligible_days}</td>
                <td className="p-3 text-right">
                  <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={() => setOpen(r)}
                    data-testid={`mdr-open-${r.batch_id}`}>
                    <CalendarCheck size={13} /> Register
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {open && (
        <BatchRegister batch={open} month={month} component={component}
          onClose={() => setOpen(null)} onDone={load} />
      )}
    </div>
  );
}
