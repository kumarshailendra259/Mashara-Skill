import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Download, FileSignature, BookOpen, RefreshCw } from "lucide-react";
import {
  ALL, Chip, Empty, Field, Kpi, Loading, SelectBox, downloadCsv, inr, inr0, pick, qty, useIncomeFilters,
} from "./common";
import BillWizard from "./BillWizard";

const BADGE_CLS = (b) => {
  if (b.includes("Ready")) return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (b.includes("Billed")) return "bg-blue-50 text-blue-700 border-blue-200";
  if (b.includes("Pending")) return "bg-amber-50 text-amber-800 border-amber-200";
  return "bg-gray-100 text-gray-600 border-gray-300";
};

const BADGES = ["1st Milestone Ready", "2nd Milestone Ready", "3rd Milestone Ready", "Recovery Pending",
  "Placement Verification Pending", "Result Awaited", "Assessment Eligible"];

export default function ReadinessTab() {
  const { fy } = useFY();
  const f = useIncomeFilters();
  const [center, setCenter] = useState(ALL);
  const [wo, setWo] = useState(ALL);
  const [badge, setBadge] = useState(ALL);
  const [data, setData] = useState({ rows: [], totals: {} });
  const [loading, setLoading] = useState(true);
  const [wizard, setWizard] = useState(null);
  const [ledger, setLedger] = useState(null);

  const load = () => {
    setLoading(true);
    api.get("/income/readiness", {
      params: { fy, center_id: pick(center), work_order_id: pick(wo), badge: pick(badge) },
    })
      .then((r) => setData(r.data))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, center, wo, badge]); // eslint-disable-line react-hooks/exhaustive-deps

  const woOptions = useMemo(() => f.work_orders
    .filter((w) => center === ALL || w.center_id === center)
    .map((w) => ({ value: w.id, label: `${w.wo_number} · ${w.fy || ""}` })), [f.work_orders, center]);

  const openLedger = async (row) => {
    setLedger({ batch: row, rows: null });
    try {
      const { data: d } = await api.get(`/income/batches/${row.batch_id}/ledger`);
      setLedger({ batch: row, rows: d.rows || [], policy: d.policy, training_value: d.training_value });
    } catch (e) {
      toast.error(formatError(e));
      setLedger(null);
    }
  };

  const t = data.totals || {};
  return (
    <div className="space-y-4" data-testid="income-readiness">
      <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
        <Kpi label="Total Eligible Income" value={inr0(t.eligible_total)} testId="rd-kpi-eligible" />
        <Kpi label="Billed" value={inr0(t.billed_total)} tone="brand" testId="rd-kpi-billed" />
        <Kpi label="Unbilled Eligible" value={inr0(t.unbilled_total)} tone="amber" testId="rd-kpi-unbilled" />
        <Kpi label="Received" value={inr0(t.received_total)} tone="green" testId="rd-kpi-received" />
        <Kpi label="Recovery Pending" value={inr0(t.recovery_pending)} tone="red" testId="rd-kpi-recovery" />
      </div>

      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-5 gap-3 no-print">
        <Field label="Center">
          <SelectBox value={center} onChange={(v) => { setCenter(v); setWo(ALL); }} testId="rd-center"
            allLabel="All centers" options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Work Order">
          <SelectBox value={wo} onChange={setWo} testId="rd-wo" allLabel="All work orders" options={woOptions} />
        </Field>
        <Field label="Readiness">
          <SelectBox value={badge} onChange={setBadge} testId="rd-badge" allLabel="All batches"
            options={BADGES.map((b) => ({ value: b, label: b }))} />
        </Field>
        <div className="flex items-end gap-2 md:col-span-2">
          <Button variant="outline" className="rounded-none gap-1" onClick={load} data-testid="rd-refresh">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} /> Refresh
          </Button>
          <Button variant="outline" className="rounded-none gap-1" data-testid="rd-export"
            onClick={() => downloadCsv("unbilled", { fy, center_id: pick(center), work_order_id: pick(wo) })}>
            <Download size={13} /> Unbilled CSV
          </Button>
        </div>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="rd-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">Batch</th>
            <th className="text-left p-3">Center / Work Order</th>
            <th className="text-right p-3">Enrolled</th>
            <th className="text-left p-3">Readiness</th>
            <th className="text-right p-3">Eligible</th>
            <th className="text-right p-3">Billed</th>
            <th className="text-right p-3">Unbilled</th>
            <th className="text-left p-3">Next Action</th>
            <th className="text-right p-3">Billing</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={9} />}
            {!loading && !data.rows.length && <Empty cols={9} label="No batch in this scope" />}
            {!loading && data.rows.map((r) => (
              <tr key={r.batch_id} className="border-b border-[var(--border)] hover:bg-gray-50" data-testid={`rd-row-${r.batch_id}`}>
                <td className="p-3">
                  <div className="font-semibold">{r.batch_name}</div>
                  <div className="text-[10px] text-[var(--muted)]">{r.job_role || "—"} · {r.fy || "—"}</div>
                </td>
                <td className="p-3 text-xs">
                  {r.center_name || "—"}
                  <div className="text-[10px] text-[var(--muted)]">{r.work_order_no || "No work order"}</div>
                </td>
                <td className="p-3 num text-right">
                  {qty(r.enrolled)}
                  <div className="text-[10px] text-[var(--muted)]">P {r.passed} / F {r.failed}</div>
                </td>
                <td className="p-3">
                  <div className="flex flex-wrap gap-1 max-w-xs">
                    {(r.badges || []).slice(0, 3).map((b) => <Chip key={b} cls={BADGE_CLS(b)}>{b}</Chip>)}
                    {(r.badges || []).length > 3 && <Chip>+{r.badges.length - 3}</Chip>}
                  </div>
                  {!!r.pending_conditions?.length && (
                    <div className="text-[10px] text-amber-700 mt-1">{r.pending_conditions[0]}</div>
                  )}
                </td>
                <td className="p-3 num text-right">{inr0(r.eligible_total)}</td>
                <td className="p-3 num text-right">{inr0(r.billed_total)}</td>
                <td className="p-3 num text-right font-semibold text-amber-700">{inr0(r.unbilled_total)}</td>
                <td className="p-3 text-xs">{r.next_action}
                  {!!r.open_drafts && <div className="text-[10px] text-blue-700">{r.open_drafts} bill(s) in approval</div>}
                </td>
                <td className="p-3 text-right whitespace-nowrap">
                  <Button size="sm" variant="ghost" className="rounded-none gap-1" onClick={() => openLedger(r)}
                    data-testid={`rd-ledger-${r.batch_id}`}><BookOpen size={13} /></Button>
                  <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={() => setWizard(r)}
                    disabled={!r.work_order_id} data-testid={`rd-bill-${r.batch_id}`}>
                    <FileSignature size={13} /> Bill
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {wizard && <BillWizard batch={wizard} onClose={() => setWizard(null)} onDone={load} />}

      <Dialog open={!!ledger} onOpenChange={(v) => !v && setLedger(null)}>
        <DialogContent className="max-w-6xl max-h-[92vh] overflow-y-auto rounded-none" data-testid="rd-ledger-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading">Candidate Billing Ledger — {ledger?.batch?.batch_name}</DialogTitle>
          </DialogHeader>
          {!ledger?.rows && <div className="p-8 text-center overline">Building ledger…</div>}
          {ledger?.rows && (
            <div className="overflow-x-auto">
              <div className="text-xs text-[var(--muted)] mb-2">
                Per candidate training value <span className="num font-bold">{inr(ledger.training_value?.value)}</span>
                {ledger.training_value?.basis ? ` · ${ledger.training_value.basis}` : ""}
              </div>
              <table className="w-full text-xs">
                <thead><tr className="overline bg-gray-50 border-b border-[var(--border)]">
                  <th className="p-2 text-left">Candidate</th>
                  <th className="p-2 text-left">Stage</th>
                  <th className="p-2 text-right">Att %</th>
                  <th className="p-2 text-left">Result</th>
                  <th className="p-2 text-left">Placement</th>
                  <th className="p-2 text-right">M1</th>
                  <th className="p-2 text-right">M2</th>
                  <th className="p-2 text-right">M3</th>
                  <th className="p-2 text-right">Uniform</th>
                  <th className="p-2 text-right">Assessment</th>
                  <th className="p-2 text-right">Recovery</th>
                </tr></thead>
                <tbody>
                  {ledger.rows.map((r) => (
                    <tr key={r.candidate_id} className="border-b border-[var(--border)]" data-testid={`ledger-row-${r.candidate_id}`}>
                      <td className="p-2">
                        <div className="font-semibold">{r.candidate_name}</div>
                        <div className="text-[10px] text-[var(--muted)]">{r.candidate_code || "—"}</div>
                      </td>
                      <td className="p-2">{r.stage}</td>
                      <td className="p-2 num text-right">{r.attendance_pct}%</td>
                      <td className="p-2">{r.assessment_result || "—"}</td>
                      <td className="p-2">{r.placement_status || "—"}{r.placement_verified ? " ✓" : ""}</td>
                      {["m1", "m2", "m3", "uniform", "assessment"].map((k) => (
                        <td key={k} className="p-2 num text-right">
                          {Number(r[`${k}_billed`]) > 0
                            ? <span className="text-emerald-700 font-semibold">{inr0(r[`${k}_billed`])}</span>
                            : <span className="text-[var(--muted)]">{Number(r[`${k}_eligible`]) > 0 ? inr0(r[`${k}_eligible`]) : "—"}</span>}
                        </td>
                      ))}
                      <td className="p-2 num text-right text-red-700">
                        {Number(r.recovery_amount) > 0 ? inr0(r.recovery_amount) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
