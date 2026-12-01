import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import { Clock, Download, MessageSquare, RefreshCw } from "lucide-react";
import {
  ALL, BUCKETS, Chip, Empty, Field, Kpi, Loading, SelectBox, downloadCsv, inr, inr0, pick,
  qty, today, useIncomeFilters,
} from "./common";

const BUCKET_CLS = {
  not_due: "bg-gray-100 text-gray-600 border-gray-300",
  "0_30": "bg-blue-50 text-blue-700 border-blue-200",
  "31_60": "bg-amber-50 text-amber-800 border-amber-200",
  "61_90": "bg-orange-50 text-orange-800 border-orange-200",
  "91_180": "bg-red-50 text-red-700 border-red-200",
  "180_plus": "bg-red-100 text-red-800 border-red-300",
};

export default function OutstandingTab() {
  const { fy } = useFY();
  const f = useIncomeFilters();
  const [center, setCenter] = useState(ALL);
  const [wo, setWo] = useState(ALL);
  const [bucket, setBucket] = useState(ALL);
  const [data, setData] = useState({ rows: [], buckets: {} });
  const [loading, setLoading] = useState(true);
  const [fu, setFu] = useState(null);
  const [form, setForm] = useState({ remarks: "", next_followup_date: "" });
  const [busy, setBusy] = useState(false);

  const load = () => {
    setLoading(true);
    api.get("/income/outstanding", {
      params: { fy, center_id: pick(center), work_order_id: pick(wo), bucket: pick(bucket) },
    })
      .then((r) => setData(r.data))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, center, wo, bucket]); // eslint-disable-line react-hooks/exhaustive-deps

  const woOptions = useMemo(() => f.work_orders
    .filter((w) => center === ALL || w.center_id === center)
    .map((w) => ({ value: w.id, label: `${w.wo_number} · ${w.fy || ""}` })), [f.work_orders, center]);

  const save = async () => {
    if (!form.remarks.trim()) { toast.error("Follow-up remarks are mandatory"); return; }
    setBusy(true);
    try {
      await api.post(`/income/invoices/${fu.invoice_id}/followup`, form);
      toast.success("Follow-up recorded");
      setFu(null); setForm({ remarks: "", next_followup_date: "" });
      load();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-4" data-testid="income-outstanding">
      <div className="grid grid-cols-2 md:grid-cols-7 gap-2">
        <Kpi label="Total Outstanding" value={inr0(data.total_outstanding)} tone="red" testId="os-kpi-total" />
        {Object.entries(BUCKETS).map(([k, label]) => (
          <Kpi key={k} label={label} testId={`os-kpi-${k}`} onClick={() => setBucket(bucket === k ? ALL : k)}
            value={inr0(data.buckets?.[k]?.amount)} sub={`${data.buckets?.[k]?.count || 0} invoice(s)`}
            tone={["91_180", "180_plus"].includes(k) ? "red" : "slate"} />
        ))}
      </div>

      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-4 gap-3 no-print">
        <Field label="Center">
          <SelectBox value={center} onChange={(v) => { setCenter(v); setWo(ALL); }} testId="os-center"
            allLabel="All centers" options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Work Order">
          <SelectBox value={wo} onChange={setWo} testId="os-wo" allLabel="All work orders" options={woOptions} />
        </Field>
        <Field label="Aging bucket">
          <SelectBox value={bucket} onChange={setBucket} testId="os-bucket" allLabel="All buckets"
            options={Object.entries(BUCKETS).map(([value, label]) => ({ value, label }))} />
        </Field>
        <div className="flex items-end gap-2">
          <Button variant="outline" className="rounded-none gap-1" onClick={load} data-testid="os-refresh">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
          </Button>
          <Button variant="outline" className="rounded-none gap-1" data-testid="os-export"
            onClick={() => downloadCsv("outstanding", { fy, center_id: pick(center), work_order_id: pick(wo) })}>
            <Download size={13} /> CSV
          </Button>
          <Button variant="outline" className="rounded-none gap-1" data-testid="os-aging-export"
            onClick={() => downloadCsv("aging", { fy, center_id: pick(center) })}>
            <Download size={13} /> Aging
          </Button>
        </div>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="os-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">Invoice</th>
            <th className="text-left p-3">Department / Work Order</th>
            <th className="text-left p-3">Center</th>
            <th className="text-left p-3">Invoice / Due</th>
            <th className="text-right p-3">Gross</th>
            <th className="text-right p-3">Received</th>
            <th className="text-right p-3">Outstanding</th>
            <th className="text-left p-3">Aging</th>
            <th className="text-left p-3">Last follow-up</th>
            <th className="text-right p-3">Action</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={10} />}
            {!loading && !data.rows.length && <Empty cols={10} icon={Clock} label="Nothing outstanding — every bill is settled" />}
            {!loading && data.rows.map((r) => (
              <tr key={r.invoice_id} className="border-b border-[var(--border)] hover:bg-gray-50" data-testid={`os-row-${r.invoice_id}`}>
                <td className="p-3 text-xs font-semibold">{r.invoice_no}
                  <div className="text-[10px] text-[var(--muted)]">{r.batch_no || "—"}</div>
                </td>
                <td className="p-3 text-xs">{r.department || "—"}
                  <div className="text-[10px] text-[var(--muted)]">{r.work_order_no || "—"}</div>
                </td>
                <td className="p-3 text-xs">{r.center_name || "—"}</td>
                <td className="p-3 text-xs num">{r.invoice_date}
                  <div className="text-[10px] text-[var(--muted)]">due {r.due_date || "—"}</div>
                </td>
                <td className="p-3 num text-right">{inr0(r.gross_amount)}</td>
                <td className="p-3 num text-right text-emerald-700">{inr0(r.received_amount)}</td>
                <td className="p-3 num text-right font-bold text-red-700">{inr0(r.outstanding_amount)}</td>
                <td className="p-3">
                  <Chip cls={BUCKET_CLS[r.bucket]}>{BUCKETS[r.bucket]}</Chip>
                  {r.overdue_days > 0 && <div className="text-[10px] text-red-700 mt-0.5">{qty(r.overdue_days)} days</div>}
                </td>
                <td className="p-3 text-xs">
                  {r.last_followup_at ? String(r.last_followup_at).slice(0, 10) : "—"}
                  {r.next_followup_date && <div className="text-[10px] text-blue-700">next {r.next_followup_date}</div>}
                </td>
                <td className="p-3 text-right">
                  <Button size="sm" variant="outline" className="rounded-none gap-1" data-testid={`os-followup-${r.invoice_id}`}
                    onClick={() => { setFu(r); setForm({ remarks: "", next_followup_date: "" }); }}>
                    <MessageSquare size={13} />
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={!!fu} onOpenChange={(v) => !v && setFu(null)}>
        <DialogContent className="max-w-lg rounded-none" data-testid="os-followup-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading">Follow-up — {fu?.invoice_no}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="text-xs text-[var(--muted)]">
              Outstanding <span className="num font-bold text-red-700">{inr(fu?.outstanding_amount)}</span>
              {fu?.overdue_days ? ` · ${fu.overdue_days} days overdue` : ""}
            </div>
            {!!(fu?.followups || []).length && (
              <div className="border border-[var(--border)] p-2 text-xs max-h-32 overflow-y-auto">
                {fu.followups.slice().reverse().map((h, i) => (
                  <div key={i} className="border-b border-dashed py-1">
                    <span className="text-[var(--muted)]">{String(h.at).slice(0, 10)}</span> — {h.remarks}
                  </div>
                ))}
              </div>
            )}
            <Field label="What happened" required>
              <Textarea rows={3} value={form.remarks} className="rounded-none" data-testid="os-fu-remarks"
                placeholder="e.g. Met DPM, bill forwarded to treasury on 12th"
                onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
            </Field>
            <Field label="Next follow-up date">
              <Input type="date" min={today()} value={form.next_followup_date} className="rounded-none"
                data-testid="os-fu-date" onChange={(e) => setForm({ ...form, next_followup_date: e.target.value })} />
            </Field>
          </div>
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => setFu(null)}>Cancel</Button>
            <Button className="brand-btn rounded-none" disabled={busy} onClick={save} data-testid="os-fu-save">Save</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
