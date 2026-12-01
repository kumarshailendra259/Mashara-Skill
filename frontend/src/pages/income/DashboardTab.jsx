import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  PieChart, Pie, Cell, LineChart, Line,
} from "recharts";
import { ALL, Field, Kpi, SelectBox, inr, inr0, pick, useIncomeFilters, qty } from "./common";

const COLORS = ["#059669", "#2563EB", "#F59E0B", "#DC2626", "#7C3AED", "#0891B2", "#65A30D", "#DB2777"];

const ChartCard = ({ title, children, testId }) => (
  <div className="swiss-card p-4" data-testid={testId}>
    <div className="overline mb-3">{title}</div>
    {children}
  </div>
);

const Ranked = ({ data }) => {
  const max = Math.max(...data.map((d) => d.value), 1);
  if (!data.length) return <div className="text-xs text-[var(--muted)] py-6 text-center">No data yet</div>;
  return (
    <div className="space-y-2">
      {data.map((d) => (
        <div key={d.name}>
          <div className="flex justify-between text-xs mb-0.5">
            <span className="truncate pr-2">{d.name || "—"}</span>
            <span className="num font-bold">{inr0(d.value)}</span>
          </div>
          <div className="h-1.5 bg-gray-100">
            <div className="h-1.5 bg-[var(--brand)]" style={{ width: `${(d.value / max) * 100}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
};

export default function DashboardTab() {
  const { fy } = useFY();
  const f = useIncomeFilters();
  const [center, setCenter] = useState(ALL);
  const [wo, setWo] = useState(ALL);
  const [project, setProject] = useState(ALL);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    api.get("/income/dashboard", { params: { fy, center_id: pick(center), work_order_id: pick(wo), project_id: pick(project) } })
      .then((r) => setData(r.data))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, center, wo, project]); // eslint-disable-line react-hooks/exhaustive-deps

  const woOptions = useMemo(() => f.work_orders
    .filter((w) => (center === ALL || w.center_id === center))
    .map((w) => ({ value: w.id, label: `${w.wo_number} · ${w.fy || ""}` })), [f.work_orders, center]);

  const kpis = data?.kpis || [];
  const chart = (k) => (data?.charts || []).find((c) => c.key === k);

  return (
    <div className="space-y-4" data-testid="income-dashboard">
      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-4 gap-3 no-print">
        <Field label="Center">
          <SelectBox value={center} onChange={(v) => { setCenter(v); setWo(ALL); }} testId="dash-center"
            allLabel="All centers" options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Work Order">
          <SelectBox value={wo} onChange={setWo} testId="dash-wo" allLabel="All work orders" options={woOptions} />
        </Field>
        <Field label="Project">
          <SelectBox value={project} onChange={setProject} testId="dash-project" allLabel="All projects"
            options={f.projects.map((p) => ({ value: p.id, label: p.name }))} />
        </Field>
        <div className="flex items-end">
          <Button onClick={load} variant="outline" className="rounded-none gap-1 w-full" data-testid="dash-refresh">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} /> Refresh
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-2">
        {kpis.map((k) => (
          <Kpi key={k.key} label={k.label} testId={`income-kpi-${k.key}`}
            value={k.format === "inr" ? inr0(k.value) : qty(k.value)}
            tone={["outstanding", "recovery"].includes(k.key) ? "red"
              : ["received", "profit", "cashflow"].includes(k.key) ? "green" : "brand"} />
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        <ChartCard title="Monthly Billing vs Payment Received" testId="chart-billing-received">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={chart("billing_vs_received")?.data || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eee" />
              <XAxis dataKey="m" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 10 }} tickFormatter={(v) => `${(v / 100000).toFixed(0)}L`} />
              <Tooltip formatter={(v) => inr(v)} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="billed" name="Billed" fill="#2563EB" />
              <Bar dataKey="received" name="Received" fill="#059669" />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Outstanding Aging" testId="chart-aging">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={chart("aging")?.data || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eee" />
              <XAxis dataKey="m" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 10 }} tickFormatter={(v) => `${(v / 100000).toFixed(0)}L`} />
              <Tooltip formatter={(v) => inr(v)} />
              <Bar dataKey="amount" name="Outstanding" fill="#DC2626" />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Milestone-wise Billing" testId="chart-milestone-mix">
          <ResponsiveContainer width="100%" height={240}>
            <PieChart>
              <Pie data={chart("milestone_mix")?.data || []} dataKey="value" nameKey="name"
                innerRadius={50} outerRadius={85} paddingAngle={2}>
                {(chart("milestone_mix")?.data || []).map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
              </Pie>
              <Tooltip formatter={(v) => inr(v)} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Income Component Mix" testId="chart-component-mix">
          <ResponsiveContainer width="100%" height={240}>
            <PieChart>
              <Pie data={chart("component_mix")?.data || []} dataKey="value" nameKey="name"
                innerRadius={50} outerRadius={85} paddingAngle={2}>
                {(chart("component_mix")?.data || []).map((_, i) => <Cell key={i} fill={COLORS[(i + 2) % COLORS.length]} />)}
              </Pie>
              <Tooltip formatter={(v) => inr(v)} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Work Order-wise Income" testId="chart-wo-income">
          <Ranked data={chart("wo_income")?.data || []} />
        </ChartCard>

        <ChartCard title="Center-wise Income" testId="chart-center-income">
          <Ranked data={chart("center_income")?.data || []} />
        </ChartCard>

        <ChartCard title="Monthly Mandays Billed" testId="chart-mandays">
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={chart("mandays_trend")?.data || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eee" />
              <XAxis dataKey="m" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 10 }} />
              <Tooltip />
              <Line type="monotone" dataKey="mandays" stroke="#F59E0B" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="TDS Reconciliation" testId="chart-tds-recon">
          <ResponsiveContainer width="100%" height={220}>
            <PieChart>
              <Pie data={chart("tds_recon")?.data || []} dataKey="value" nameKey="name" outerRadius={80}>
                {(chart("tds_recon")?.data || []).map((_, i) => <Cell key={i} fill={["#F59E0B", "#059669", "#DC2626"][i]} />)}
              </Pie>
              <Tooltip formatter={(v) => inr(v)} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {data?.generated_at && (
        <div className="text-[10px] text-[var(--muted)] text-right">
          Generated {data.generated_at} · {data.scope?.invoices || 0} invoices · {data.scope?.work_orders || 0} work orders
        </div>
      )}
    </div>
  );
}
