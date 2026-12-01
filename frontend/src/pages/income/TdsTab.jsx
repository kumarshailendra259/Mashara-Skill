import React, { useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import AttachmentUploader from "@/components/AttachmentUploader";
import { Download, Receipt, RefreshCw } from "lucide-react";
import {
  ALL, Chip, Empty, Field, Kpi, Loading, SelectBox, downloadCsv, inr, inr0, pick, qty, today, useIncomeFilters,
} from "./common";

const ACCT_ROLES = ["admin", "super_admin", "company_admin", "accountant"];
const STATUS_CLS = {
  pending: "bg-amber-50 text-amber-800 border-amber-200",
  reconciled: "bg-emerald-50 text-emerald-700 border-emerald-200",
  mismatch: "bg-red-50 text-red-700 border-red-200",
};

export default function TdsTab() {
  const { user } = useAuth();
  const { fy } = useFY();
  const f = useIncomeFilters();
  const canEdit = ACCT_ROLES.includes(user?.role);
  const [center, setCenter] = useState(ALL);
  const [quarter, setQuarter] = useState(ALL);
  const [status, setStatus] = useState(ALL);
  const [data, setData] = useState({ rows: [], totals: {} });
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(null);
  const [form, setForm] = useState({});
  const [busy, setBusy] = useState(false);

  const load = () => {
    setLoading(true);
    api.get("/income/tds-receivable", {
      params: { fy, center_id: pick(center), quarter: pick(quarter), status: pick(status) },
    })
      .then((r) => setData(r.data))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, center, quarter, status]); // eslint-disable-line react-hooks/exhaustive-deps

  const edit = (row) => {
    setOpen(row);
    setForm({
      form_26as_status: row.form_26as_status || "pending",
      form_16a_received: !!row.form_16a_received,
      deductor_tan: row.deductor_tan || "",
      reconciliation_date: row.reconciliation_date || today(),
      remarks: row.remarks || "",
      form_16a_attachments: row.form_16a_attachments || [],
    });
  };

  const save = async () => {
    setBusy(true);
    try {
      await api.patch(`/income/tds-receivable/${open.id}`, form);
      toast.success("TDS entry reconciled");
      setOpen(null);
      load();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const t = data.totals || {};
  return (
    <div className="space-y-4" data-testid="income-tds">
      <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
        <Kpi label="Expected TDS" value={inr0(t.expected)} testId="tds-kpi-expected" />
        <Kpi label="Actual Deducted" value={inr0(t.actual)} tone="brand" testId="tds-kpi-actual" />
        <Kpi label="GST TDS" value={inr0(t.gst_tds)} testId="tds-kpi-gst" />
        <Kpi label="Difference" value={inr0(t.difference)} tone="amber" testId="tds-kpi-diff" />
        <Kpi label="Reconciled in 26AS" value={inr0(t.reconciled)} tone="green" testId="tds-kpi-reconciled" />
      </div>

      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-4 gap-3 no-print">
        <Field label="Center">
          <SelectBox value={center} onChange={setCenter} testId="tds-center" allLabel="All centers"
            options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Quarter">
          <SelectBox value={quarter} onChange={setQuarter} testId="tds-quarter" allLabel="All quarters"
            options={["Q1", "Q2", "Q3", "Q4"].map((q) => ({ value: q, label: q }))} />
        </Field>
        <Field label="26AS status">
          <SelectBox value={status} onChange={setStatus} testId="tds-status" allLabel="All"
            options={[{ value: "pending", label: "Pending" }, { value: "reconciled", label: "Reconciled" },
              { value: "mismatch", label: "Mismatch" }]} />
        </Field>
        <div className="flex items-end gap-2">
          <Button variant="outline" className="rounded-none gap-1" onClick={load} data-testid="tds-refresh">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
          </Button>
          <Button variant="outline" className="rounded-none gap-1" data-testid="tds-export"
            onClick={() => downloadCsv("tds_receivable", { fy, center_id: pick(center) })}>
            <Download size={13} /> CSV
          </Button>
        </div>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="tds-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">Invoice / Receipt</th>
            <th className="text-left p-3">Deductor</th>
            <th className="text-left p-3">Payment date</th>
            <th className="text-left p-3">Quarter</th>
            <th className="text-right p-3">Expected</th>
            <th className="text-right p-3">Actual</th>
            <th className="text-right p-3">Difference</th>
            <th className="text-left p-3">Form 16A</th>
            <th className="text-left p-3">26AS</th>
            <th className="text-right p-3">Action</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={10} />}
            {!loading && !data.rows.length && <Empty cols={10} icon={Receipt} label="No TDS deducted on income receipts yet" />}
            {!loading && data.rows.map((r) => (
              <tr key={r.id} className="border-b border-[var(--border)] hover:bg-gray-50" data-testid={`tds-row-${r.id}`}>
                <td className="p-3 text-xs font-semibold">{r.invoice_no}
                  <div className="text-[10px] text-[var(--muted)]">{r.receipt_no}</div>
                </td>
                <td className="p-3 text-xs">{r.department || "—"}
                  <div className="text-[10px] text-[var(--muted)]">{r.deductor_tan || "TAN not captured"}</div>
                </td>
                <td className="p-3 num text-xs">{r.payment_date}</td>
                <td className="p-3 text-xs">{r.quarter}</td>
                <td className="p-3 num text-right">{inr(r.expected_tds)}</td>
                <td className="p-3 num text-right font-semibold">{inr(r.actual_tds)}</td>
                <td className="p-3 num text-right" >
                  <span className={Math.abs(Number(r.difference || 0)) > 0.01 ? "text-amber-700 font-semibold" : ""}>
                    {inr(r.difference)}
                  </span>
                </td>
                <td className="p-3 text-xs">{r.form_16a_received ? "Received" : "Pending"}</td>
                <td className="p-3">
                  <Chip cls={STATUS_CLS[r.form_26as_status || "pending"]}>{r.form_26as_status || "pending"}</Chip>
                </td>
                <td className="p-3 text-right">
                  {canEdit && (
                    <Button size="sm" variant="outline" className="rounded-none" onClick={() => edit(r)}
                      data-testid={`tds-edit-${r.id}`}>Reconcile</Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={!!open} onOpenChange={(v) => !v && setOpen(null)}>
        <DialogContent className="max-w-lg rounded-none" data-testid="tds-dialog">
          <DialogHeader><DialogTitle className="font-heading">TDS reconciliation — {open?.invoice_no}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <div className="text-xs text-[var(--muted)]">
              Expected <span className="num font-bold">{inr(open?.expected_tds)}</span> ·
              Actual <span className="num font-bold">{inr(open?.actual_tds)}</span> ·
              Difference <span className="num font-bold">{inr(open?.difference)}</span>
            </div>
            <Field label="26AS status">
              <Select value={form.form_26as_status} onValueChange={(v) => setForm({ ...form, form_26as_status: v })}>
                <SelectTrigger className="rounded-none" data-testid="tds-form-status"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="pending">Pending</SelectItem>
                  <SelectItem value="reconciled">Reconciled with 26AS</SelectItem>
                  <SelectItem value="mismatch">Mismatch — follow up with deductor</SelectItem>
                </SelectContent>
              </Select>
            </Field>
            <div className="flex items-center justify-between border border-dashed p-2">
              <span className="text-xs font-semibold">Form 16A received</span>
              <Switch checked={!!form.form_16a_received} data-testid="tds-form16a"
                onCheckedChange={(v) => setForm({ ...form, form_16a_received: v })} />
            </div>
            <Field label="Deductor TAN">
              <Input value={form.deductor_tan} className="rounded-none" data-testid="tds-tan"
                onChange={(e) => setForm({ ...form, deductor_tan: e.target.value })} />
            </Field>
            <Field label="Reconciliation date">
              <Input type="date" value={form.reconciliation_date} className="rounded-none" data-testid="tds-date"
                onChange={(e) => setForm({ ...form, reconciliation_date: e.target.value })} />
            </Field>
            <Field label="Form 16A copy">
              <AttachmentUploader attachments={form.form_16a_attachments} testId="tds-attach"
                onChange={(a) => setForm({ ...form, form_16a_attachments: a })} />
            </Field>
            <Field label="Remarks">
              <Input value={form.remarks} className="rounded-none" data-testid="tds-remarks"
                onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
            </Field>
          </div>
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => setOpen(null)}>Cancel</Button>
            <Button className="brand-btn rounded-none" disabled={busy} onClick={save} data-testid="tds-save">Save</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
