import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowDown, ArrowUp, ArrowUpDown, Award, BadgeCheck, CalendarCheck, Check, ChevronLeft, ChevronRight, ClipboardCheck,
  Flag, Inbox, Layers, Minus, Target, UserPlus, X,
} from "lucide-react";
import { api } from "@/lib/api";
import { inr } from "@/lib/i18n";

// The Center Management workflow, in order. Each step is its own page.
export const STEPS = [
  { key: "work-orders", path: "/center/work-orders", label: "Work Orders & Targets", icon: Target },
  { key: "batches", path: "/center/batches", label: "Batch Creation", icon: Layers },
  { key: "enrollment", path: "/center/enrollment", label: "Enrollment", icon: UserPlus },
  { key: "attendance", path: "/center/attendance", label: "Attendance", icon: CalendarCheck },
  { key: "assessment", path: "/center/assessment", label: "Assessment", icon: ClipboardCheck },
  { key: "certification", path: "/center/certification", label: "Certification", icon: Award },
  { key: "placement", path: "/center/placement", label: "Placement", icon: BadgeCheck },
  { key: "closure", path: "/center/closure", label: "Closure", icon: Flag },
];

export const fmtDate = (d) => {
  if (!d) return "—";
  const [y, m, day] = String(d).slice(0, 10).split("-");
  return y && m && day ? `${day}-${m}-${y}` : d;
};
export const num = (n) => (n == null || n === "" ? "—" : Number(n).toLocaleString("en-IN"));

const TONE = {
  green: "bg-emerald-50 text-emerald-700 border-emerald-200",
  blue: "bg-blue-50 text-blue-700 border-blue-200",
  amber: "bg-amber-50 text-amber-800 border-amber-200",
  red: "bg-red-50 text-red-700 border-red-200",
  slate: "bg-slate-100 text-slate-600 border-slate-200",
};
export const toneOf = (s) => {
  const v = String(s || "").toLowerCase();
  if (/(expired|cancel|not marked|no candidates|override|failed|rejected|absent)/.test(v)) return "red";
  if (/(pending|partly|to schedule|in progress|legacy|checked only|not started)/.test(v)) return "amber";
  if (/(upcoming|scheduled|in training|^full$|result)/.test(v)) return "blue";
  if (/(active|completed|fully|linked|marked|ready|approved|enrolled|seats open|passed|verified|placed)/.test(v)) return "green";
  return "slate";
};

export function StatusBadge({ value, tone, testid }) {
  if (!value) return <span className="text-slate-400">—</span>;
  return (
    <span data-testid={testid} className={`inline-flex items-center px-2 py-0.5 rounded-full border text-[11px] font-semibold whitespace-nowrap ${TONE[tone || toneOf(value)]}`}>
      {value}
    </span>
  );
}

export function Progress({ value }) {
  if (value == null) return <span className="text-slate-400">—</span>;
  const v = Math.max(0, Math.min(100, Number(value)));
  return (
    <div className="flex items-center gap-2 min-w-[110px]">
      <div className="flex-1 h-1.5 rounded-full bg-slate-100 overflow-hidden"><div className="h-full rounded-full bg-[var(--mod)]" style={{ width: `${v}%` }} /></div>
      <span className="num text-xs font-semibold text-slate-700 w-11 text-right">{Number(value)}%</span>
    </div>
  );
}

export function CheckMark({ check }) {
  const ok = check?.ok;
  const cls = ok == null ? "bg-slate-100 text-slate-400" : ok ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-600";
  const Icon = ok == null ? Minus : ok ? Check : X;
  return <span title={check?.note || ""} className={`inline-flex w-6 h-6 rounded-full items-center justify-center ${cls}`}><Icon size={13} strokeWidth={3} /></span>;
}

const sortValue = (row, col) => {
  const v = row[col.key];
  if (col.type === "check") return v?.ok == null ? -1 : v.ok ? 1 : 0;
  if (["num", "inr", "progress"].includes(col.type)) return v == null ? -Infinity : Number(v);
  return String(v ?? "").toLowerCase();
};

function Cell({ row, col }) {
  if (col.render) return col.render(row);
  const v = row[col.key];
  if (col.type === "status") return <StatusBadge value={v} />;
  if (col.type === "progress") return <Progress value={v} />;
  if (col.type === "check") return <CheckMark check={v} />;
  if (col.type === "date") return <span className="whitespace-nowrap">{fmtDate(v)}</span>;
  if (col.type === "inr") return <span className="num whitespace-nowrap">{v ? inr(v) : "—"}</span>;
  if (col.type === "num") return <span className="num">{num(v)}</span>;
  return <span>{v === "" || v == null ? "—" : v}</span>;
}

const alignOf = (c) => (["num", "inr"].includes(c.type) ? "text-right" : c.type === "check" ? "text-center" : "text-left");

// Register table: sticky header, click-to-sort, 25 rows a page.
export function DataTable({ columns, rows, loading, onRowClick, rowActions, extraHead, extraCells, testid = "register", empty = "No records match the selected filters", pageSize = 25 }) {
  const [sort, setSort] = useState(null);
  const [page, setPage] = useState(0);
  useEffect(() => { setPage(0); }, [rows, sort]);
  const sorted = useMemo(() => {
    if (!sort) return rows;
    const col = columns.find((c) => c.key === sort.key);
    if (!col) return rows;
    const dir = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = sortValue(a, col), y = sortValue(b, col);
      return x < y ? -dir : x > y ? dir : 0;
    });
  }, [rows, sort, columns]);
  const pages = Math.max(1, Math.ceil(sorted.length / pageSize));
  const slice = sorted.slice(page * pageSize, (page + 1) * pageSize);
  const span = columns.length + (rowActions ? 1 : 0) + (extraHead ? 4 : 0);
  const toggle = (key) => setSort((s) => (s?.key !== key ? { key, dir: "asc" } : s.dir === "asc" ? { key, dir: "desc" } : null));

  return (
    <div className="erp-card overflow-hidden" data-testid={`${testid}-table`}>
      <div className="overflow-auto max-h-[68vh]">
        <table className="w-full text-[13px] min-w-max">
          <thead className="sticky top-0 z-10 bg-slate-50 shadow-[0_1px_0_#E2E8F0]">
            <tr className="[&>th]:px-3 [&>th]:py-2.5 [&>th]:text-[11px] [&>th]:font-bold [&>th]:uppercase [&>th]:tracking-wider [&>th]:text-slate-500 [&>th]:whitespace-nowrap">
              {columns.map((c) => (
                <th key={c.key} className={`px-3 py-2.5 text-[11px] font-bold uppercase tracking-wider text-slate-500 whitespace-nowrap ${alignOf(c)}`}>
                  {c.sort === false ? c.label : (
                    <button type="button" onClick={() => toggle(c.key)} data-testid={`${testid}-sort-${c.key}`}
                      className="inline-flex items-center gap-1 uppercase hover:text-slate-900 transition-colors">
                      {c.label}
                      {sort?.key === c.key ? (sort.dir === "asc" ? <ArrowUp size={11} /> : <ArrowDown size={11} />) : <ArrowUpDown size={11} className="opacity-30" />}
                    </button>
                  )}
                </th>
              ))}
              {extraHead}
              {rowActions && <th className="px-3 py-2.5 text-[11px] font-bold uppercase tracking-wider text-slate-500 text-right">Actions</th>}
            </tr>
          </thead>
          <tbody>
            {loading && [0, 1, 2, 3, 4].map((i) => (
              <tr key={i} className="border-t border-slate-100"><td colSpan={span} className="px-3 py-3"><div className="h-4 rounded bg-slate-100 animate-pulse" /></td></tr>
            ))}
            {!loading && slice.length === 0 && (
              <tr><td colSpan={span} className="px-3 py-12 text-center text-slate-400" data-testid={`${testid}-empty`}>
                <Inbox size={24} strokeWidth={1.5} className="mx-auto mb-2" />{empty}
              </td></tr>
            )}
            {!loading && slice.map((r) => (
              <tr key={r.id} data-testid={`${testid}-row-${r.id}`} onClick={onRowClick ? () => onRowClick(r) : undefined}
                className={`border-t border-slate-100 transition-colors hover:bg-[var(--mod-soft)] [&>td]:px-3 [&>td]:py-2 ${onRowClick ? "cursor-pointer" : ""}`}>
                {columns.map((c, i) => (
                  <td key={c.key} className={`px-3 py-2.5 ${alignOf(c)} ${i === 0 ? "font-semibold text-slate-900" : "text-slate-700"}`}><Cell row={r} col={c} /></td>
                ))}
                {extraCells && extraCells(r)}
                {rowActions && <td className="px-3 py-1.5 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>{rowActions(r)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between gap-3 px-4 py-2.5 border-t border-slate-200 text-xs text-slate-500">
        <span data-testid={`${testid}-count`}>
          {sorted.length === 0 ? "0 records" : `${page * pageSize + 1}–${Math.min(sorted.length, (page + 1) * pageSize)} of ${sorted.length.toLocaleString("en-IN")}`}
        </span>
        <div className="flex items-center gap-1.5">
          <button type="button" disabled={page === 0} onClick={() => setPage(page - 1)} data-testid={`${testid}-prev`}
            className="h-7 w-7 inline-flex items-center justify-center rounded-md border border-slate-200 bg-white disabled:opacity-40 hover:bg-slate-50"><ChevronLeft size={14} /></button>
          <span className="num font-semibold text-slate-700">{page + 1} / {pages}</span>
          <button type="button" disabled={page >= pages - 1} onClick={() => setPage(page + 1)} data-testid={`${testid}-next`}
            className="h-7 w-7 inline-flex items-center justify-center rounded-md border border-slate-200 bg-white disabled:opacity-40 hover:bg-slate-50"><ChevronRight size={14} /></button>
        </div>
      </div>
    </div>
  );
}

// Small button used for row and toolbar actions.
export function Btn({ children, icon: Icon, tone = "plain", className = "", ...rest }) {
  const tones = {
    plain: "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50",
    primary: "erp-accent-bg border border-transparent",
    danger: "border border-red-200 bg-white text-red-700 hover:bg-red-50",
    ghost: "text-slate-600 hover:bg-slate-100",
  };
  return (
    <button type="button" {...rest}
      className={`inline-flex items-center justify-center gap-1.5 h-8 px-2.5 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${tones[tone]} ${className}`}>
      {Icon && <Icon size={13} />}{children}
    </button>
  );
}

// Authenticated file download (CSV exports, certificates, letters).
export async function download(url, params, fallbackName) {
  const res = await api.get(url, { params, responseType: "blob" });
  const cd = res.headers["content-disposition"] || "";
  const name = (cd.match(/filename="?([^";]+)"?/) || [])[1] || fallbackName || "download";
  const href = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = href; a.download = name; a.click();
  URL.revokeObjectURL(href);
}

// Errors of a blob request arrive as a blob too.
export async function blobError(e) {
  try { return JSON.parse(await e.response.data.text()).detail || "Download failed"; } catch { return e?.message || "Download failed"; }
}

export function upload(url, file, fields = {}) {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => fd.append(k, v));
  fd.append("file", file);
  return api.post(url, fd, { headers: { "Content-Type": "multipart/form-data" } });
}
