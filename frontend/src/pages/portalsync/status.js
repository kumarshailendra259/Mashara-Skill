export const ACCOUNT_STATUS = {
  connected: { label: "Connected", cls: "bg-emerald-50 text-emerald-800 border-emerald-300", dot: "bg-emerald-500" },
  session_expired: { label: "Session Expired", cls: "bg-amber-50 text-amber-900 border-amber-300", dot: "bg-amber-500" },
  syncing: { label: "Syncing", cls: "bg-blue-50 text-blue-800 border-blue-300", dot: "bg-blue-500 animate-pulse" },
  paused: { label: "Paused", cls: "bg-orange-50 text-orange-800 border-orange-300", dot: "bg-orange-500" },
  failed: { label: "Failed", cls: "bg-red-50 text-red-700 border-red-300", dot: "bg-red-500" },
  awaiting_login: { label: "Awaiting First Login", cls: "bg-slate-100 text-slate-700 border-slate-300", dot: "bg-slate-400" },
};

export const RUN_STATUS = {
  queued: { label: "Queued", cls: "bg-slate-100 text-slate-700 border-slate-300" },
  running: { label: "Running", cls: "bg-blue-50 text-blue-800 border-blue-300" },
  success: { label: "Completed", cls: "bg-emerald-50 text-emerald-800 border-emerald-300" },
  partial: { label: "Partly completed", cls: "bg-amber-50 text-amber-900 border-amber-300" },
  failed: { label: "Failed", cls: "bg-red-50 text-red-700 border-red-300" },
  paused: { label: "Paused", cls: "bg-orange-50 text-orange-800 border-orange-300" },
  needs_setup: { label: "Report screen not set up", cls: "bg-slate-100 text-slate-700 border-slate-300" },
  needs_columns: { label: "Columns to match", cls: "bg-amber-50 text-amber-900 border-amber-300" },
};

export const SOURCE_LABEL = {
  auto: "Automatic", manual: "Sync Now", upload: "Report upload", live: "Portal window", sync: "Sync",
};

export const COUNTER_LABELS = [
  ["fetched", "Fetched"], ["new", "New"], ["updated", "Updated"],
  ["duplicate", "Duplicate"], ["failed", "Failed"], ["pending_mapping", "Pending mapping"],
];

export const PORTAL_LABEL = { sidh: "SIDH", sankalp: "Sankalp", jsdms: "JSDMS" };

export const fmtWhen = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
};

export const pill = "inline-flex items-center gap-1.5 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide border rounded-sm";
