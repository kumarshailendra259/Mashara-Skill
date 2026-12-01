import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { BookOpen, Download, Search } from "lucide-react";
import {
  ALL, Empty, Field, Kpi, Loading, SelectBox, downloadCsv, inr0, pick, qty, useIncomeFilters,
} from "./common";

const STAGES = ["Enrolled", "Training In Progress", "Assessment Eligible", "Result Awaited",
  "Passed", "Failed", "Placed", "Dropped Out"];

export default function LedgerTab() {
  const { fy } = useFY();
  const f = useIncomeFilters();
  const [center, setCenter] = useState(ALL);
  const [wo, setWo] = useState(ALL);
  const [stage, setStage] = useState(ALL);
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ rows: [], total: 0 });
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    api.get("/income/ledger", {
      params: { fy, center_id: pick(center), work_order_id: pick(wo), stage: pick(stage), q: q || undefined, page, page_size: 100 },
    })
      .then((r) => setData(r.data))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, center, wo, stage, page]); // eslint-disable-line react-hooks/exhaustive-deps

  const woOptions = useMemo(() => f.work_orders
    .filter((w) => center === ALL || w.center_id === center)
    .map((w) => ({ value: w.id, label: `${w.wo_number} · ${w.fy || ""}` })), [f.work_orders, center]);

  const pages = Math.max(1, Math.ceil((data.total || 0) / 100));
  const sum = (k) => data.rows.reduce((s, r) => s + Number(r[k] || 0), 0);

  return (
    <div className="space-y-4" data-testid="income-ledger">
      <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
        <Kpi label="Candidates (page)" value={qty(data.rows.length)} sub={`${qty(data.total)} in filter`} testId="lg-kpi-count" />
        <Kpi label="M1 Billed" value={inr0(sum("m1_billed"))} testId="lg-kpi-m1" />
        <Kpi label="M2 Billed" value={inr0(sum("m2_billed"))} testId="lg-kpi-m2" />
        <Kpi label="M3 Billed" value={inr0(sum("m3_billed"))} testId="lg-kpi-m3" />
        <Kpi label="Recovery" value={inr0(sum("recovery_amount"))} tone="red" testId="lg-kpi-recovery" />
      </div>

      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-5 gap-3 no-print">
        <Field label="Center">
          <SelectBox value={center} onChange={(v) => { setCenter(v); setWo(ALL); setPage(1); }} testId="lg-center"
            allLabel="All centers" options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Work Order">
          <SelectBox value={wo} onChange={(v) => { setWo(v); setPage(1); }} testId="lg-wo" allLabel="All work orders" options={woOptions} />
        </Field>
        <Field label="Stage">
          <SelectBox value={stage} onChange={(v) => { setStage(v); setPage(1); }} testId="lg-stage" allLabel="All stages"
            options={STAGES.map((s) => ({ value: s, label: s }))} />
        </Field>
        <Field label="Search" className="md:col-span-2">
          <div className="flex gap-2">
            <Input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Candidate name, ID or batch" className="rounded-none" data-testid="lg-search" />
            <Button variant="outline" className="rounded-none" onClick={load} data-testid="lg-search-btn"><Search size={14} /></Button>
            <Button variant="outline" className="rounded-none" data-testid="lg-export"
              onClick={() => downloadCsv("candidate_ledger", { fy, center_id: pick(center), work_order_id: pick(wo) })}>
              <Download size={14} />
            </Button>
          </div>
        </Field>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="lg-table">
        <table className="w-full text-xs">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-2">Candidate</th>
            <th className="text-left p-2">Batch</th>
            <th className="text-left p-2">Stage</th>
            <th className="text-right p-2">Att %</th>
            <th className="text-left p-2">Result</th>
            <th className="text-left p-2">Placement</th>
            <th className="text-right p-2">Training value</th>
            <th className="text-right p-2">M1</th>
            <th className="text-right p-2">M2</th>
            <th className="text-right p-2">M3</th>
            <th className="text-right p-2">Uniform</th>
            <th className="text-right p-2">Assessment</th>
            <th className="text-right p-2">Recovery</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={13} />}
            {!loading && !data.rows.length && <Empty cols={13} icon={BookOpen} label="Ledger builds automatically when a batch is opened for billing" />}
            {!loading && data.rows.map((r) => (
              <tr key={r.candidate_id} className="border-b border-[var(--border)] hover:bg-gray-50" data-testid={`lg-row-${r.candidate_id}`}>
                <td className="p-2">
                  <div className="font-semibold">{r.candidate_name}</div>
                  <div className="text-[10px] text-[var(--muted)]">{r.candidate_code || "—"}</div>
                </td>
                <td className="p-2">{r.batch_name}</td>
                <td className="p-2">{r.stage}</td>
                <td className="p-2 num text-right">{r.attendance_pct}%</td>
                <td className="p-2">{r.assessment_result || "—"}</td>
                <td className="p-2">{r.placement_status || "—"}{r.placement_verified ? " ✓" : ""}</td>
                <td className="p-2 num text-right">{inr0(r.per_candidate_training_value)}</td>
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

      {pages > 1 && (
        <div className="flex items-center justify-between text-xs">
          <span className="text-[var(--muted)]">Page {page} of {pages}</span>
          <div className="flex gap-2">
            <Button size="sm" variant="outline" className="rounded-none" disabled={page <= 1}
              onClick={() => setPage(page - 1)} data-testid="lg-prev">Previous</Button>
            <Button size="sm" variant="outline" className="rounded-none" disabled={page >= pages}
              onClick={() => setPage(page + 1)} data-testid="lg-next">Next</Button>
          </div>
        </div>
      )}
    </div>
  );
}
