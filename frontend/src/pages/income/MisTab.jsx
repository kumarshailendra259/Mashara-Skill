import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Download, FileBarChart2, RefreshCw } from "lucide-react";
import {
  ALL, Empty, Field, Kpi, Loading, SelectBox, downloadCsv, inr0, pick, useIncomeFilters,
} from "./common";

const LEVELS = [
  { value: "work_order", label: "Work Order" }, { value: "center", label: "Center" },
  { value: "project", label: "Project" }, { value: "batch", label: "Batch" },
  { value: "company", label: "Company" },
];

export default function MisTab() {
  const { fy } = useFY();
  const f = useIncomeFilters();
  const [level, setLevel] = useState("work_order");
  const [center, setCenter] = useState(ALL);
  const [data, setData] = useState({ rows: [], totals: {} });
  const [loading, setLoading] = useState(true);
  const [catalog, setCatalog] = useState([]);

  const load = () => {
    setLoading(true);
    api.get("/income/profitability", { params: { fy, level, center_id: pick(center) } })
      .then((r) => setData(r.data))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, level, center]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    api.get("/income/reports").then((r) => setCatalog(r.data.rows || [])).catch(() => {});
  }, []);

  const groups = useMemo(() => {
    const g = {};
    catalog.forEach((r) => { (g[r.group] = g[r.group] || []).push(r); });
    return g;
  }, [catalog]);

  const t = data.totals || {};
  return (
    <div className="space-y-4" data-testid="income-mis">
      <div className="grid grid-cols-2 md:grid-cols-6 gap-2">
        <Kpi label="Approved Value" value={inr0(t.approved_value)} testId="mis-kpi-approved" />
        <Kpi label="Eligible Income" value={inr0(t.eligible_income)} testId="mis-kpi-eligible" />
        <Kpi label="Billed" value={inr0(t.billed_income)} tone="brand" testId="mis-kpi-billed" />
        <Kpi label="Received" value={inr0(t.received_income)} tone="green" testId="mis-kpi-received" />
        <Kpi label="Direct Expense" value={inr0(t.direct_expense)} tone="amber" testId="mis-kpi-expense" />
        <Kpi label="Profit / Loss" value={inr0(t.profit)} tone={Number(t.profit) >= 0 ? "green" : "red"} testId="mis-kpi-profit" />
      </div>

      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-4 gap-3 no-print">
        <Field label="Group by">
          <SelectBox value={level} onChange={setLevel} testId="mis-level" allLabel="Work Order" options={LEVELS} />
        </Field>
        <Field label="Center">
          <SelectBox value={center} onChange={setCenter} testId="mis-center" allLabel="All centers"
            options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <div className="flex items-end gap-2 md:col-span-2">
          <Button variant="outline" className="rounded-none gap-1" onClick={load} data-testid="mis-refresh">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} /> Refresh
          </Button>
          <Button variant="outline" className="rounded-none gap-1" data-testid="mis-export"
            onClick={() => downloadCsv(level === "batch" ? "batch_profitability" : "wo_profitability", { fy, center_id: pick(center) })}>
            <Download size={13} /> Profitability CSV
          </Button>
        </div>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="mis-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">{LEVELS.find((l) => l.value === level)?.label}</th>
            <th className="text-right p-3">Approved</th>
            <th className="text-right p-3">Eligible</th>
            <th className="text-right p-3">Billed</th>
            <th className="text-right p-3">Received</th>
            <th className="text-right p-3">Outstanding</th>
            <th className="text-right p-3">Expense</th>
            <th className="text-right p-3">Profit</th>
            <th className="text-right p-3">Margin</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={9} />}
            {!loading && !data.rows.length && <Empty cols={9} icon={FileBarChart2} label="No billing data for this scope" />}
            {!loading && data.rows.map((r) => (
              <tr key={r.key || r.label} className="border-b border-[var(--border)] hover:bg-gray-50"
                data-testid={`mis-row-${r.key || r.label}`}>
                <td className="p-3 font-semibold text-xs">{r.label || "—"}</td>
                <td className="p-3 num text-right">{inr0(r.approved_value)}</td>
                <td className="p-3 num text-right">{inr0(r.eligible_income)}</td>
                <td className="p-3 num text-right">{inr0(r.billed_income)}</td>
                <td className="p-3 num text-right text-emerald-700">{inr0(r.received_income)}</td>
                <td className="p-3 num text-right text-red-700">{inr0(r.outstanding)}</td>
                <td className="p-3 num text-right">{inr0(r.direct_expense)}</td>
                <td className={`p-3 num text-right font-bold ${Number(r.profit) >= 0 ? "text-emerald-700" : "text-red-700"}`}>
                  {inr0(r.profit)}
                </td>
                <td className="p-3 num text-right">{r.margin}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="swiss-card p-4" data-testid="mis-reports">
        <div className="overline mb-3">Download reports</div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {Object.entries(groups).map(([group, items]) => (
            <div key={group}>
              <div className="text-xs font-bold mb-2 text-[var(--brand)]">{group}</div>
              <div className="space-y-1">
                {items.map((r) => (
                  <button key={r.key} data-testid={`report-${r.key}`}
                    onClick={() => downloadCsv(r.key, { fy, center_id: pick(center) })}
                    className="w-full text-left text-xs flex items-center justify-between gap-2 p-1.5 border border-transparent hover:border-[var(--border)] hover:bg-gray-50">
                    <span>{r.label}</span>
                    <Download size={12} className="opacity-60" />
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
