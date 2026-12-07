// Shared bits for Documents Studio.
export const DS = "/docstudio";

export const pill =
  "inline-flex items-center gap-1.5 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide border rounded-sm whitespace-nowrap";

export const RUN_STATUS = {
  queued: { label: "Queued", cls: "bg-slate-100 text-slate-700 border-slate-300" },
  running: { label: "Generating", cls: "bg-blue-50 text-blue-800 border-blue-300" },
  done: { label: "Generated", cls: "bg-emerald-50 text-emerald-800 border-emerald-300" },
  partial: { label: "Some rows failed", cls: "bg-amber-50 text-amber-900 border-amber-300" },
  failed: { label: "Failed", cls: "bg-red-50 text-red-700 border-red-300" },
};

export const APPROVAL = {
  pending: { label: "Awaiting approval", cls: "bg-amber-50 text-amber-900 border-amber-300" },
  approved: { label: "Approved", cls: "bg-emerald-50 text-emerald-800 border-emerald-300" },
  rejected: { label: "Rejected", cls: "bg-red-50 text-red-700 border-red-300" },
  not_required: { label: "Approval off", cls: "bg-slate-100 text-slate-600 border-slate-300" },
};

export const FONTS = ["Helvetica", "Times", "Courier"];
export const ALIGNS = ["left", "center", "right"];
export const DATE_FORMATS = ["dd-mm-yyyy", "dd/mm/yyyy", "yyyy-mm-dd", "dd Mon yyyy",
  "dd Month yyyy", "Mon yyyy", "Month yyyy"];
export const KINDS = [
  { key: "text", label: "Text" },
  { key: "date", label: "Date" },
  { key: "money", label: "Amount" },
  { key: "number", label: "Number" },
  { key: "image", label: "Photo" },
  { key: "table", label: "Earnings / deductions table" },
];

export const fmtWhen = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString("en-IN",
    { day: "2-digit", month: "short", year: "2-digit", hour: "2-digit", minute: "2-digit" });
};

export const kb = (n) => (!n ? "—" : n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.round(n / 1024)} KB`);

export const dsUrl = (path) => `${process.env.REACT_APP_BACKEND_URL}/api/docstudio${path}`;

export function dsOpen(path) {
  window.open(dsUrl(path), "_blank", "noopener");
}

export function dsDownload(path, name) {
  const a = document.createElement("a");
  a.href = dsUrl(path);
  a.download = name || "";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export const newPlaceholder = (over = {}) => ({
  id: `ph_${Math.random().toString(36).slice(2, 9)}`,
  field: "", label: "Text", kind: "text", page: 1,
  x: 60, y: 200, w: 220, h: 24, size: 11, font: "Helvetica",
  bold: false, italic: false, underline: false, align: "left", color: "#111111",
  ...over,
});
