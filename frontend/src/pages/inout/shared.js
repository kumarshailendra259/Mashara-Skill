export const IO = "/inout";

export const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
  "September", "October", "November", "December"];

export const pill =
  "inline-flex items-center gap-1.5 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide border rounded-sm whitespace-nowrap";

export const STATUS_TONE = {
  P: "bg-emerald-50 text-emerald-800 border-emerald-300",
  A: "bg-red-50 text-red-700 border-red-300",
  WO: "bg-slate-100 text-slate-600 border-slate-300",
  H: "bg-slate-100 text-slate-600 border-slate-300",
  L: "bg-amber-50 text-amber-900 border-amber-300",
  MP: "bg-amber-50 text-amber-900 border-amber-300",
  NR: "bg-slate-100 text-slate-500 border-slate-300",
};

export const ioUrl = (path) => `${process.env.REACT_APP_BACKEND_URL}/api/inout${path}`;

export function ioDownload(path, name) {
  const a = document.createElement("a");
  a.href = ioUrl(path);
  a.download = name || "";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export const fmtWhen = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString("en-IN",
    { day: "2-digit", month: "short", year: "2-digit", hour: "2-digit", minute: "2-digit" });
};

/** Split an Excel copy-paste into {code, name} rows. */
export function parsePaste(text) {
  const out = [];
  String(text || "").split(/\r?\n/).forEach((line) => {
    if (!line.trim()) return;
    const parts = line.includes("\t") ? line.split("\t") : line.split(/\s{2,}|,|;/);
    const cells = parts.map((p) => p.trim()).filter((p, i) => p !== "" || i < 3);
    if (!cells.length) return;
    let [a, b, c] = cells;
    if (/^\d+$/.test(a || "") && cells.length >= 3) { a = b; b = c; }   // leading Sr. No.
    if (!a && !b) return;
    if (/beneficiary|candidate|name of/i.test(`${a} ${b}`)) return;      // header line
    out.push({ code: (a || "").trim(), name: (b || "").trim() });
  });
  return out;
}
