import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Download, FileUp, History, Layers, Loader2, Upload } from "lucide-react";
import { JOB_STATUS, PORTAL_THEME, download, fmtWhen, pill } from "./importshared";

function Stat({ label, value, tone = "" }) {
  return (
    <div className="border border-[var(--border)] p-2">
      <div className="overline text-[9px]">{label}</div>
      <div className={`text-lg font-bold ${tone}`}>{value}</div>
    </div>
  );
}

export function ImportTab({ meta, onOpenJob, onChanged, refreshKey }) {
  const [ov, setOv] = useState(null);
  const [dash, setDash] = useState(null);
  const [recent, setRecent] = useState([]);
  const [busy, setBusy] = useState("");
  const inputs = useRef({});

  const load = useCallback(async () => {
    try {
      const [o, d, j] = await Promise.all([
        api.get("/portal-import/overview"), api.get("/portal-import/dashboard"),
        api.get("/portal-import/jobs", { params: { limit: 6 } }),
      ]);
      setOv(o.data); setDash(d.data); setRecent(j.data.rows);
    } catch (e) { toast.error(formatError(e)); }
  }, []);
  useEffect(() => { load(); }, [load, refreshKey]);

  const send = async (fileList, portal, key) => {
    if (!fileList?.length) return;
    setBusy(key);
    const fd = new FormData();
    Array.from(fileList).forEach((f) => fd.append("files", f));
    if (portal) fd.append("portal", portal);
    try {
      const r = await api.post("/portal-import/jobs", fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success(`${r.data.counters.files} sheet(s) read from ${fileList.length} file(s).`);
      onOpenJob(r.data.id);
      await load(); onChanged?.();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(""); }
  };

  const pick = (key, portal, multiple) => {
    const el = inputs.current[key];
    if (el) { el.multiple = !!multiple; el.dataset.portal = portal || ""; el.click(); }
  };

  const autoMode = (meta?.settings?.import_mode || "auto") === "auto";

  return (
    <div className="space-y-4" data-testid="pi-import-tab">
      <div className={`text-xs border-l-4 p-2 ${autoMode ? "border-emerald-500 bg-emerald-50" : "border-slate-400 bg-slate-50"}`} data-testid="pi-mode-banner">
        {autoMode
          ? "Automatic import is on — valid rows are saved into Work Orders, Targets, Batches, Candidates and the rest the moment a file passes validation. Milestone, Payment and Bank Guarantee reports still wait for your approval, and anything unmatched or conflicting waits under Pending Mapping."
          : "Review before saving is on — uploaded files stop at the Import Preview until somebody approves them."}
        {meta?.can_configure && <span className="text-[var(--muted)]"> Change this under Saved Mapping Rules → Import settings.</span>}
      </div>
      {dash && (
        <div className="grid gap-2 grid-cols-2 md:grid-cols-4 xl:grid-cols-7" data-testid="pi-dashboard">
          <Stat label="Files imported" value={dash.files} />
          <Stat label="Rows read" value={dash.rows} />
          <Stat label="Successful" value={dash.successful_imports} tone="text-emerald-700" />
          <Stat label="Failed / partial" value={dash.failed_imports} tone={dash.failed_imports ? "text-red-700" : ""} />
          <Stat label="Records created" value={dash.records_created} />
          <Stat label="Records updated" value={dash.records_updated} />
          <Stat label="Duplicates prevented" value={dash.duplicates_prevented} />
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-3" data-testid="pi-portal-cards">
        {(ov?.portals || []).map((p) => {
          const th = PORTAL_THEME[p.key];
          const reports = (meta?.reports || []).filter((r) => r.portal === p.key);
          return (
            <div key={p.key} className="swiss-card overflow-hidden" data-testid={`pi-card-${p.key}`}>
              <div className={`${th.bar} h-1`} />
              <div className="p-4 space-y-3">
                <div>
                  <h3 className={`font-heading text-xl font-bold ${th.text}`}>{th.label}</h3>
                  <p className="text-[11px] text-[var(--muted)]">{p.name} · {p.reports} report types</p>
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="border border-[var(--border)] p-2"><div className="overline text-[9px]">Last import</div><div className="font-semibold">{fmtWhen(p.last_import_at)}</div></div>
                  <div className="border border-[var(--border)] p-2"><div className="overline text-[9px]">Imported records</div><div className="font-semibold">{p.imported_records}</div></div>
                  <div className="border border-[var(--border)] p-2"><div className="overline text-[9px]">Pending mapping</div><div className={`font-semibold ${p.pending_mapping ? "text-amber-800" : ""}`}>{p.pending_mapping}</div></div>
                  <div className="border border-[var(--border)] p-2"><div className="overline text-[9px]">Rows to fix</div><div className={`font-semibold ${p.failed ? "text-red-700" : ""}`}>{p.failed}</div></div>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <Button size="sm" className="brand-btn rounded-none gap-1 text-[11px]" disabled={busy === p.key} onClick={() => pick(p.key, p.key, false)} data-testid={`pi-upload-one-${p.key}`}>
                    {busy === p.key ? <Loader2 size={12} className="animate-spin" /> : <Upload size={12} />} Upload one report
                  </Button>
                  <Button size="sm" variant="outline" className="rounded-none gap-1 text-[11px]" disabled={busy === `${p.key}m`} onClick={() => pick(`${p.key}m`, p.key, true)} data-testid={`pi-upload-many-${p.key}`}>
                    <FileUp size={12} /> Upload many
                  </Button>
                  <Button size="sm" variant="outline" className="rounded-none gap-1 text-[11px]" onClick={() => download(`/portal-import/templates.zip?portal=${p.key}&with_data=true`, `${th.label}-templates.zip`)} data-testid={`pi-templates-${p.key}`}>
                    <Download size={12} /> All templates
                  </Button>
                  <Button size="sm" variant="outline" className="rounded-none gap-1 text-[11px]" onClick={() => onOpenJob(null, p.key)} data-testid={`pi-history-${p.key}`}>
                    <History size={12} /> Import history
                  </Button>
                </div>
                <div className="text-[10px] text-[var(--muted)] leading-relaxed">
                  {reports.map((rp) => rp.label).join(" · ")}
                </div>
                <input ref={(el) => { inputs.current[p.key] = el; }} type="file" hidden accept=".xlsx,.xls,.csv,.zip" onChange={(e) => { send(e.target.files, p.key, p.key); e.target.value = ""; }} />
                <input ref={(el) => { inputs.current[`${p.key}m`] = el; }} type="file" hidden multiple accept=".xlsx,.xls,.csv,.zip" onChange={(e) => { send(e.target.files, p.key, `${p.key}m`); e.target.value = ""; }} />
              </div>
            </div>
          );
        })}
      </div>

      <div className="swiss-card p-4 space-y-2" data-testid="pi-bulk-upload">
        <div className="flex items-center gap-2"><Layers size={16} className="text-[var(--brand)]" />
          <h3 className="font-heading text-lg font-bold">Bulk upload — all three portals together</h3></div>
        <p className="text-xs text-[var(--muted)] max-w-4xl">
          Drop every report you downloaded today, from any portal, in one go — Excel, CSV or a ZIP of them.
          Each sheet is recognised on its own and they are processed in the right order: work orders, targets, batches,
          candidates, attendance, assessment, certification, placement, then milestones and payments. A row whose parent
          record is missing waits in Pending Mapping and is re-checked the moment that parent arrives.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button className="brand-btn rounded-none gap-1" disabled={busy === "bulk"} onClick={() => pick("bulk", "", true)} data-testid="pi-bulk-pick">
            {busy === "bulk" ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />} Choose files
          </Button>
          <Button variant="outline" className="rounded-none gap-1" onClick={() => download("/portal-import/templates.zip?with_data=true", "Mashara-import-templates.zip")} data-testid="pi-bulk-templates">
            <Download size={14} /> Download all 15 templates
          </Button>
          <input ref={(el) => { inputs.current.bulk = el; }} type="file" hidden multiple accept=".xlsx,.xls,.csv,.zip" onChange={(e) => { send(e.target.files, "", "bulk"); e.target.value = ""; }} />
        </div>
        <p className="text-[10px] text-[var(--muted)]">
          Accepted: {(meta?.accepted || []).join(", ")} · up to {meta?.max_file_mb || 25} MB per spreadsheet.
          Aadhaar numbers and biometric columns are removed before anything is stored.
        </p>
      </div>

      {recent.length > 0 && (
        <div className="swiss-card overflow-x-auto" data-testid="pi-recent">
          <table className="text-xs w-full min-w-max">
            <thead className="bg-gray-50 border-b border-[var(--border)]">
              <tr className="[&>th]:p-2 [&>th]:text-left [&>th]:overline [&>th]:text-[10px]"><th>Uploaded</th><th>Files</th><th>Rows</th><th>Status</th><th>By</th><th /></tr>
            </thead>
            <tbody>
              {recent.map((j) => (
                <tr key={j.id} className="border-t border-[var(--border)] [&>td]:p-2" data-testid={`pi-recent-${j.id}`}>
                  <td>{fmtWhen(j.created_at)}</td>
                  <td>{(j.files || []).map((f) => f.filename).join(", ") || "—"}</td>
                  <td>{j.counters?.rows || 0}</td>
                  <td><span className={`${pill} ${JOB_STATUS[j.status]?.cls || ""}`}>{JOB_STATUS[j.status]?.label || j.status}</span></td>
                  <td>{j.created_by_name}</td>
                  <td className="text-right"><Button size="sm" variant="outline" className="rounded-none h-7 text-[11px]" onClick={() => onOpenJob(j.id)} data-testid={`pi-open-${j.id}`}>Open</Button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
