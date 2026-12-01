import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Inbox, Loader2 } from "lucide-react";

export const inr = (n) => new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", minimumFractionDigits: 2, maximumFractionDigits: 2,
}).format(Number(n || 0));

export const inr0 = (n) => new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", maximumFractionDigits: 0,
}).format(Number(n || 0));

export const qty = (n) => Number(n || 0).toLocaleString("en-IN");

export const ALL = "__all";
export const pick = (v) => (v && v !== ALL ? v : undefined);

export const BUCKETS = {
  not_due: "Not Due", "0_30": "0–30 days", "31_60": "31–60 days",
  "61_90": "61–90 days", "91_180": "91–180 days", "180_plus": "180+ days",
};

export const PAY_STATUS = {
  unpaid: { label: "Unpaid", cls: "bg-red-50 text-red-700 border-red-200" },
  partially_paid: { label: "Partly Paid", cls: "bg-amber-50 text-amber-800 border-amber-200" },
  fully_paid: { label: "Fully Paid", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  excess: { label: "Excess", cls: "bg-blue-50 text-blue-700 border-blue-200" },
};

export const DRAFT_STATUS = {
  draft: "bg-gray-100 text-gray-700 border-gray-300",
  submitted: "bg-blue-50 text-blue-700 border-blue-200",
  approved: "bg-indigo-50 text-indigo-700 border-indigo-200",
  finalized: "bg-emerald-50 text-emerald-700 border-emerald-200",
  sent_back: "bg-amber-50 text-amber-800 border-amber-200",
  rejected: "bg-red-50 text-red-700 border-red-200",
  cancelled: "bg-gray-100 text-gray-500 border-gray-300",
};

export const Chip = ({ children, cls = "bg-gray-100 text-gray-700 border-gray-300", testId }) => (
  <span data-testid={testId}
    className={`inline-block border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${cls}`}>
    {children}
  </span>
);

export const Kpi = ({ label, value, tone = "brand", sub, testId, onClick }) => {
  const toneCls = {
    brand: "text-[var(--brand)]", green: "text-emerald-700", red: "text-red-700",
    amber: "text-amber-700", slate: "text-slate-700",
  }[tone] || "text-[var(--brand)]";
  const Comp = onClick ? "button" : "div";
  return (
    <Comp onClick={onClick} data-testid={testId}
      className={`swiss-card p-3 border-l-4 border-[var(--brand)]/40 text-left w-full ${onClick ? "hover:border-[var(--brand)] hover:shadow-md transition-all cursor-pointer" : ""}`}>
      <div className="overline text-[10px] leading-tight">{label}</div>
      <div className={`num font-heading font-black text-xl mt-1 ${toneCls}`}>{value}</div>
      {sub && <div className="text-[10px] text-[var(--muted)] mt-0.5">{sub}</div>}
    </Comp>
  );
};

export const Empty = ({ label = "Nothing here yet", cols = 8, icon: Icon = Inbox }) => (
  <tr><td colSpan={cols} className="text-center p-10 text-[var(--muted)]">
    <Icon size={26} className="mx-auto mb-2 opacity-40" />
    <div className="text-sm">{label}</div>
  </td></tr>
);

export const Loading = ({ cols = 8 }) => (
  <tr><td colSpan={cols} className="text-center p-10 overline">
    <Loader2 size={18} className="mx-auto mb-2 animate-spin" /> Loading…
  </td></tr>
);

export const Field = ({ label, children, required, hint, className = "" }) => (
  <div className={className}>
    <Label className="overline">{label}{required && <span className="text-red-600"> *</span>}</Label>
    {children}
    {hint && <div className="text-[10px] text-[var(--muted)] mt-0.5">{hint}</div>}
  </div>
);

export const Row = ({ label, value, strong, tone }) => (
  <div className="flex items-center justify-between gap-4 py-1 border-b border-dashed border-[var(--border)] last:border-0">
    <span className={`text-xs ${strong ? "font-bold" : "text-[var(--muted)]"}`}>{label}</span>
    <span className={`num text-sm ${strong ? "font-black" : ""} ${tone || ""}`}>{value}</span>
  </div>
);

/** Shared master data for every Income screen (centers, work orders, projects, banks). */
export function useIncomeFilters() {
  const [data, setData] = useState({
    centers: [], work_orders: [], projects: [], companies: [], bank_accounts: [],
    fy_options: [], current_fy: "",
  });
  useEffect(() => {
    api.get("/income/filters").then((r) => setData(r.data)).catch(() => {});
  }, []);
  return data;
}

export const SelectBox = ({ value, onChange, options, placeholder, testId, allLabel = "All", width = "" }) => (
  <Select value={value || ALL} onValueChange={onChange}>
    <SelectTrigger className={`rounded-none ${width}`} data-testid={testId}>
      <SelectValue placeholder={placeholder} />
    </SelectTrigger>
    <SelectContent>
      <SelectItem value={ALL}>{allLabel}</SelectItem>
      {options.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}
    </SelectContent>
  </Select>
);

export const MonthInput = ({ value, onChange, testId }) => (
  <Input type="month" value={value} onChange={(e) => onChange(e.target.value)}
    className="rounded-none" data-testid={testId} />
);

export function csvUrl(key, params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v && v !== ALL) qs.append(k, v); });
  return `${process.env.REACT_APP_BACKEND_URL}/api/income/reports/${key}.csv?${qs.toString()}`;
}

export function apiUrl(path, params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v && v !== ALL) qs.append(k, v); });
  return `${process.env.REACT_APP_BACKEND_URL}/api/${path}?${qs.toString()}`;
}

export function downloadCsv(key, params) {
  const a = document.createElement("a");
  a.href = csvUrl(key, params);
  a.click();
}

export const thisMonth = () => new Date().toISOString().slice(0, 7);
export const today = () => new Date().toISOString().slice(0, 10);
