export const PORTAL_THEME = {
  sidh: { label: "SIDH", accent: "#1d4ed8", soft: "bg-blue-50", text: "text-blue-800", border: "border-blue-300", bar: "bg-blue-600" },
  sankalp: { label: "Sankalp", accent: "#047857", soft: "bg-emerald-50", text: "text-emerald-800", border: "border-emerald-300", bar: "bg-emerald-600" },
  jsdms: { label: "JSDMS", accent: "#c2410c", soft: "bg-orange-50", text: "text-orange-800", border: "border-orange-300", bar: "bg-orange-600" },
};

export const JOB_STATUS = {
  parsing: { label: "Reading files", cls: "bg-blue-50 text-blue-800 border-blue-300" },
  needs_mapping: { label: "Columns to confirm", cls: "bg-amber-50 text-amber-900 border-amber-300" },
  ready: { label: "Ready to check", cls: "bg-slate-100 text-slate-700 border-slate-300" },
  validating: { label: "Checking rows", cls: "bg-blue-50 text-blue-800 border-blue-300" },
  preview: { label: "Waiting for approval", cls: "bg-amber-50 text-amber-900 border-amber-300" },
  committing: { label: "Saving", cls: "bg-blue-50 text-blue-800 border-blue-300" },
  committed: { label: "Imported", cls: "bg-emerald-50 text-emerald-800 border-emerald-300" },
  partial: { label: "Partly imported", cls: "bg-amber-50 text-amber-900 border-amber-300" },
  failed: { label: "Failed", cls: "bg-red-50 text-red-700 border-red-300" },
  cancelled: { label: "Cancelled", cls: "bg-slate-100 text-slate-600 border-slate-300" },
  rolled_back: { label: "Rolled back", cls: "bg-slate-100 text-slate-600 border-slate-300" },
};

export const ROW_STATUS = {
  new: { label: "New record", cls: "bg-emerald-50 text-emerald-800 border-emerald-300", action: "Create" },
  update: { label: "Updated record", cls: "bg-blue-50 text-blue-800 border-blue-300", action: "Update" },
  unchanged: { label: "Unchanged", cls: "bg-slate-100 text-slate-600 border-slate-300", action: "Nothing to do" },
  duplicate: { label: "Duplicate", cls: "bg-slate-100 text-slate-600 border-slate-300", action: "Skip" },
  conflict: { label: "Conflicting", cls: "bg-purple-50 text-purple-800 border-purple-300", action: "Needs a decision" },
  invalid: { label: "Validation error", cls: "bg-red-50 text-red-700 border-red-300", action: "Fix and upload again" },
  pending_mapping: { label: "Pending mapping", cls: "bg-amber-50 text-amber-900 border-amber-300", action: "Link the missing record" },
};

export const MAP_STATUS = {
  auto: { label: "Matched", cls: "text-emerald-700" },
  saved: { label: "Saved rule", cls: "text-emerald-700" },
  manual: { label: "Chosen by you", cls: "text-blue-700" },
  suggested: { label: "Suggestion — confirm", cls: "text-amber-800" },
  unmapped: { label: "Not matched", cls: "text-slate-500" },
  skipped: { label: "Left empty", cls: "text-slate-500" },
};

export const fmtWhen = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "2-digit", hour: "2-digit", minute: "2-digit" });
};

export const money = (n) => `₹${Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
export const pill = "inline-flex items-center gap-1.5 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide border rounded-sm whitespace-nowrap";

export function download(url, name) {
  const base = process.env.REACT_APP_BACKEND_URL;
  const a = document.createElement("a");
  a.href = `${base}/api${url}`;
  a.download = name || "";
  document.body.appendChild(a);
  a.click();
  a.remove();
}
