import React from "react";
import { Link } from "react-router-dom";
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend, PieChart, Pie, Cell, LineChart, Line,
} from "recharts";
import { ArrowUpRight, ChevronRight, Inbox } from "lucide-react";
import { inr } from "@/lib/i18n";

export const compactInr = (n) => {
  const v = Number(n || 0);
  const a = Math.abs(v);
  if (a >= 1e7) return `₹${(v / 1e7).toFixed(2)} Cr`;
  if (a >= 1e5) return `₹${(v / 1e5).toFixed(2)} L`;
  return inr(v);
};

export const fmtValue = (v, format) => {
  if (format === "inr") return compactInr(v);
  if (format === "pct") return `${Number(v || 0)}%`;
  if (format === "text") return v ?? "—";
  return Number(v || 0).toLocaleString("en-IN");
};

export function timeAgo(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const diff = (Date.now() - d.getTime()) / 1000;
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  if (diff < 604800) return `${Math.floor(diff / 86400)}d ago`;
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "2-digit" });
}

const Empty = ({ text = "No data for the selected filters" }) => (
  <div className="flex flex-col items-center justify-center py-8 text-slate-400 text-xs gap-2"><Inbox size={22} strokeWidth={1.5} />{text}</div>
);

export function Card({ title, link, children, testid, className = "" }) {
  return (
    <section className={`erp-card p-5 ${className}`} data-testid={testid}>
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-[15px] font-bold tracking-tight text-slate-900">{title}</h2>
        {link && (
          <Link to={link} className="text-xs font-semibold erp-accent inline-flex items-center gap-0.5 hover:underline" data-testid={`${testid}-open`}>
            Open <ChevronRight size={13} />
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}

export function KpiTile({ kpi, icon: Icon, delay = 0 }) {
  const body = (
    <>
      <div className="erp-icon-tile w-11 h-11 rounded-xl flex items-center justify-center shrink-0"><Icon size={20} strokeWidth={1.9} /></div>
      <div className="min-w-0">
        <div className="num font-black text-2xl tracking-tight text-slate-900 leading-tight truncate" title={kpi.format === "inr" ? inr(kpi.value) : undefined}
          data-testid={`kpi-value-${kpi.key}`}>{fmtValue(kpi.value, kpi.format)}</div>
        <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 mt-0.5 truncate">{kpi.label}</div>
        {kpi.sub && <div className="text-[11px] text-slate-500 mt-0.5 truncate">{kpi.sub}</div>}
      </div>
    </>
  );
  const cls = "erp-card erp-card-hover erp-rise p-4 flex items-center gap-3.5";
  const style = { animationDelay: `${delay}ms` };
  return kpi.link
    ? <Link to={kpi.link} className={cls} style={style} data-testid={`kpi-${kpi.key}`}>{body}</Link>
    : <div className={cls} style={style} data-testid={`kpi-${kpi.key}`}>{body}</div>;
}

function Funnel({ data, colors }) {
  if (!data.some((d) => d.value > 0)) return <Empty />;
  return (
    <div className="space-y-2.5">
      {data.map((d, i) => (
        <div key={d.label} className="flex items-center gap-3" data-testid={`funnel-step-${i}`}>
          <div className="w-24 shrink-0 text-xs font-semibold text-slate-600 truncate">{d.label}</div>
          <div className="flex-1 h-7 bg-slate-100 rounded-md overflow-hidden">
            <div className="erp-funnel-bar h-full rounded-md" style={{ width: `${Math.max(d.pct || 0, d.value > 0 ? 3 : 0)}%`, background: colors[i % colors.length] }} />
          </div>
          <div className="w-28 shrink-0 text-right">
            <span className="num text-sm font-bold text-slate-900">{d.value.toLocaleString("en-IN")}</span>
            {d.pct != null && <span className="text-[11px] text-slate-500 ml-1.5">({d.pct}%)</span>}
          </div>
        </div>
      ))}
    </div>
  );
}

function Donut({ chart, colors }) {
  const total = chart.data.reduce((s, d) => s + d.value, 0);
  if (!total) return <Empty />;
  return (
    <div className="flex items-center gap-4">
      <div className="relative w-36 h-36 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={chart.data} dataKey="value" nameKey="name" innerRadius={46} outerRadius={68} paddingAngle={2} stroke="none">
              {chart.data.map((d, i) => <Cell key={d.name} fill={colors[i % colors.length]} />)}
            </Pie>
            <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid #E2E8F0", fontSize: 12 }} />
          </PieChart>
        </ResponsiveContainer>
        <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
          <span className="num text-xl font-black text-slate-900">{total.toLocaleString("en-IN")}</span>
          <span className="text-[10px] uppercase tracking-wider text-slate-500">{chart.center_label}</span>
        </div>
      </div>
      <ul className="flex-1 min-w-0 space-y-1.5">
        {chart.data.map((d, i) => (
          <li key={d.name} className="flex items-center gap-2 text-xs">
            <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ background: colors[i % colors.length] }} />
            <span className="flex-1 truncate text-slate-600">{d.name}</span>
            <span className="num font-bold text-slate-900">{d.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Series({ chart, colors }) {
  const tick = (v) => (chart.format === "inr" ? compactInr(v).replace("₹", "") : chart.format === "pct" ? `${v}%` : v);
  const tip = (v) => fmtValue(v, chart.format);
  const common = { data: chart.data, margin: { top: 6, right: 8, left: 0, bottom: 0 } };
  const axes = (
    <>
      <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" vertical={false} />
      <XAxis dataKey="m" tick={{ fontSize: 11, fill: "#64748B" }} axisLine={false} tickLine={false} />
      <YAxis tick={{ fontSize: 11, fill: "#64748B" }} axisLine={false} tickLine={false} tickFormatter={tick} width={58} domain={chart.format === "pct" ? [0, 100] : undefined} />
      <Tooltip formatter={tip} contentStyle={{ borderRadius: 8, border: "1px solid #E2E8F0", fontSize: 12 }} />
      {chart.series.length > 1 && <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />}
    </>
  );
  return (
    <div className="h-56">
      <ResponsiveContainer width="100%" height="100%">
        {chart.type === "line" ? (
          <LineChart {...common}>
            {axes}
            {chart.series.map((s, i) => <Line key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={colors[i % colors.length]} strokeWidth={2.5} dot={{ r: 3 }} />)}
          </LineChart>
        ) : (
          <BarChart {...common} barGap={4}>
            {axes}
            {chart.series.map((s, i) => <Bar key={s.key} dataKey={s.key} name={s.label} fill={colors[i % colors.length]} radius={[4, 4, 0, 0]} maxBarSize={26} />)}
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}

export function ChartCard({ chart, colors }) {
  return (
    <Card title={chart.title} testid={`chart-${chart.key}`}>
      {chart.type === "funnel" && <Funnel data={chart.data} colors={colors} />}
      {chart.type === "donut" && <Donut chart={chart} colors={colors} />}
      {(chart.type === "bars" || chart.type === "line") && <Series chart={chart} colors={colors} />}
    </Card>
  );
}

export function PanelCard({ panel }) {
  return (
    <Card title={panel.title} link={panel.link} testid={`panel-${panel.key}`}>
      {panel.rows.length === 0 && <Empty text="Nothing to show yet" />}
      {panel.type === "milestones" ? (
        <div className="grid grid-cols-3 gap-2.5">
          {panel.rows.map((r, i) => (
            <div key={r.label} className="rounded-lg border border-slate-200 p-3 text-center" data-testid={`milestone-tile-${i}`}>
              <div className="text-[11px] font-semibold text-slate-600">{r.label}</div>
              <div className="num text-xl font-black erp-accent mt-1">{r.pending}</div>
              <div className="text-[10px] uppercase tracking-wider text-slate-500">awaiting receipt</div>
              <div className="text-[11px] text-emerald-700 font-semibold mt-1">{r.received} received</div>
            </div>
          ))}
        </div>
      ) : (
        <ul className="divide-y divide-slate-100">
          {panel.rows.map((r) => {
            const inner = (
              <>
                <span className="flex-1 min-w-0 truncate text-[13px] text-slate-600">{r.label}</span>
                <span className="num text-sm font-bold text-slate-900">{fmtValue(r.value, r.format)}</span>
              </>
            );
            return (
              <li key={r.label}>
                {r.link
                  ? <Link to={r.link} className="flex items-center gap-3 py-2 px-1 -mx-1 rounded-md hover:bg-slate-50 transition-colors">{inner}</Link>
                  : <div className="flex items-center gap-3 py-2">{inner}</div>}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

export function ActivityCard({ items }) {
  return (
    <Card title="Recent Activities" testid="recent-activities">
      {items.length === 0 ? <Empty text="No recent activity in your centers" /> : (
        <ul className="space-y-1">
          {items.map((a, i) => (
            <li key={`${a.text}-${i}`}>
              <Link to={a.link || "#"} className="flex items-start gap-3 py-2 px-1 -mx-1 rounded-md hover:bg-slate-50 transition-colors" data-testid={`activity-${i}`}>
                <span className="mt-1.5 w-2 h-2 rounded-full shrink-0" style={{ background: "var(--mod)" }} />
                <span className="flex-1 min-w-0">
                  <span className="block text-[13px] font-medium text-slate-800 truncate">{a.text}</span>
                  <span className="block text-[11px] text-slate-500 truncate">{a.sub}{a.amount != null ? ` · ${compactInr(a.amount)}` : ""}</span>
                </span>
                <span className="text-[11px] text-slate-400 shrink-0">{timeAgo(a.at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function QuickActions({ actions, onGo }) {
  if (!actions.length) return null;
  return (
    <Card title="Quick Actions" testid="quick-actions">
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
        {actions.map((a) => {
          const Icon = a.icon;
          return (
            <button key={a.item.id} type="button" onClick={() => onGo(a.item)} data-testid={`quick-action-${a.item.id}`}
              className="erp-card-hover group flex flex-col items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-2 py-3.5 text-center">
              <span className="erp-icon-tile w-10 h-10 rounded-lg flex items-center justify-center"><Icon size={18} /></span>
              <span className="text-[12px] font-semibold text-slate-700 leading-tight">{a.label}</span>
              <ArrowUpRight size={12} className="text-slate-300 group-hover:text-[var(--mod)] transition-colors" />
            </button>
          );
        })}
      </div>
    </Card>
  );
}
