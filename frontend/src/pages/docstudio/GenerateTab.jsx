import React, { useEffect, useRef, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Progress } from "@/components/ui/progress";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Play, Upload } from "lucide-react";
import { DS, dsDownload, pill } from "./shared";

export function GenerateTab({ meta, employers, onFinished, onOpenRun }) {
  const [categoryKey, setCategoryKey] = useState("");
  const [mode, setMode] = useState("manual");
  const [employerId, setEmployerId] = useState("");
  const [templates, setTemplates] = useState([]);
  const [templateId, setTemplateId] = useState("");
  const [file, setFile] = useState(null);
  const [sheet, setSheet] = useState(null);
  const [busy, setBusy] = useState(false);
  const [run, setRun] = useState(null);
  const [auth, setAuth] = useState({ confirmed: false, authorised_by: "" });
  const timer = useRef(null);
  const reqRef = useRef(0);

  const categories = meta?.categories || [];
  const category = categories.find((c) => c.key === categoryKey);
  const activeEmployers = employers.filter((e) => e.status === "active");

  useEffect(() => { if (!categoryKey && categories.length) setCategoryKey(categories[0].key); }, [categories, categoryKey]);
  useEffect(() => { if (!employerId && activeEmployers.length) setEmployerId(activeEmployers[0].id); }, [activeEmployers, employerId]);

  useEffect(() => {
    if (mode !== "manual" || !employerId || !categoryKey) { setTemplates([]); return; }
    const token = ++reqRef.current;
    api.get(`${DS}/templates`, { params: { employer_id: employerId, category_key: categoryKey, status: "published" } })
      .then((r) => { if (token !== reqRef.current) return; setTemplates(r.data || []); setTemplateId(""); })
      .catch(() => { if (token === reqRef.current) setTemplates([]); });
  }, [mode, employerId, categoryKey]);

  useEffect(() => () => clearInterval(timer.current), []);

  const pushContext = async (next) => {
    if (!sheet) return;
    try {
      const r = await api.put(`${DS}/sheets/${sheet.id}/context`, null, {
        params: { category_key: next.categoryKey ?? categoryKey, mode: next.mode ?? mode, employer_id: next.employerId ?? employerId },
      });
      setSheet(r.data);
    } catch (e) { toast.error(formatError(e)); }
  };

  const upload = async () => {
    if (!file) return toast.error("Choose the filled-in spreadsheet first.");
    setBusy(true); setRun(null);
    try {
      const fd = new FormData();
      fd.append("file", file); fd.append("category_key", categoryKey); fd.append("mode", mode);
      fd.append("employer_id", mode === "manual" ? employerId : "");
      const r = await api.post(`${DS}/sheets`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      setSheet(r.data);
      setAuth({ confirmed: false, authorised_by: "" });
      const v = r.data.validation;
      if (v.blocked) toast.message(`${v.ready} row(s) are ready, ${v.blocked} need fixing.`);
      else toast.success(`${v.ready} row(s) read and checked.`);
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const remap = async (index, field) => {
    const mapping = sheet.mapping.map((m) => (m.index === index ? { ...m, field, custom: false } : m));
    try { setSheet((await api.put(`${DS}/sheets/${sheet.id}/mapping`, { mapping })).data); }
    catch (e) { toast.error(formatError(e)); }
  };

  const saveAuth = async (next) => {
    setAuth(next);
    if (next.confirmed && !next.authorised_by.trim()) return;
    try {
      const r = await api.post(`${DS}/sheets/${sheet.id}/authorise`, next);
      setSheet((s) => ({ ...s, authorisation: r.data.authorisation }));
    } catch (e) { toast.error(formatError(e)); }
  };

  const generate = async () => {
    setBusy(true);
    try {
      const r = await api.post(`${DS}/runs`, {
        sheet_id: sheet.id, category_key: categoryKey, mode,
        employer_id: mode === "manual" ? employerId : "", template_id: templateId,
      });
      setRun(r.data);
      clearInterval(timer.current);
      timer.current = setInterval(async () => {
        try {
          const cur = (await api.get(`${DS}/runs/${r.data.id}`)).data;
          setRun(cur);
          if (["done", "partial", "failed"].includes(cur.status)) {
            clearInterval(timer.current);
            onFinished && onFinished();
            if (cur.status === "failed") toast.error(cur.error || "The run could not finish.");
            else toast.success(`${cur.counters.generated} document(s) ready.`);
          }
        } catch { clearInterval(timer.current); }
      }, 1200);
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const v = sheet?.validation;
  const pct = run ? Math.round(((run.progress?.done || 0) / Math.max(1, run.progress?.total || 1)) * 100) : 0;

  return (
    <div className="space-y-4" data-testid="ds-generate-tab">
      {/* step 1 */}
      <div className="swiss-card p-3 space-y-3" data-testid="ds-gen-step1">
        <div className="font-heading text-sm font-bold">1 · What are you printing?</div>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4 text-xs">
          <label className="space-y-1">
            <span className="text-[var(--muted)]">Document type</span>
            <select value={categoryKey} onChange={(e) => { setCategoryKey(e.target.value); pushContext({ categoryKey: e.target.value }); }}
              className="h-8 w-full border border-[var(--border)] px-2" data-testid="ds-gen-category">
              {categories.filter((c) => c.status === "active").map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-[var(--muted)]">Employer selection</span>
            <select value={mode} onChange={(e) => { setMode(e.target.value); pushContext({ mode: e.target.value }); }}
              className="h-8 w-full border border-[var(--border)] px-2" data-testid="ds-gen-mode">
              <option value="manual">One employer for the whole sheet</option>
              <option value="auto">Automatic — each row's own Employer ID</option>
            </select>
          </label>
          {mode === "manual" && (
            <>
              <label className="space-y-1">
                <span className="text-[var(--muted)]">Employer</span>
                <select value={employerId} onChange={(e) => { setEmployerId(e.target.value); pushContext({ employerId: e.target.value }); }}
                  className="h-8 w-full border border-[var(--border)] px-2" data-testid="ds-gen-employer">
                  {activeEmployers.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
                </select>
              </label>
              <label className="space-y-1">
                <span className="text-[var(--muted)]">Template</span>
                <select value={templateId} onChange={(e) => setTemplateId(e.target.value)}
                  className="h-8 w-full border border-[var(--border)] px-2" data-testid="ds-gen-template">
                  <option value="">Use the employer's default</option>
                  {templates.map((t) => <option key={t.id} value={t.id}>{t.name} (v{t.version})</option>)}
                </select>
              </label>
            </>
          )}
        </div>
        {mode === "manual" && !templates.length && (
          <div className="border-l-4 border-amber-500 bg-amber-50 p-2 text-[11px]" data-testid="ds-gen-no-template">
            This employer has no published {category?.label} template. Create and publish one in the Templates tab — Mashara
            never prints a document on another employer's paper.
          </div>
        )}
        {mode === "auto" && (
          <div className="border-l-4 border-blue-500 bg-blue-50 p-2 text-[11px]" data-testid="ds-gen-auto-note">
            In automatic mode each row is printed on the letterhead of the employer named in its own <b>Employer ID</b> column.
            A row whose employer or template is missing is reported and skipped — nothing is substituted.
          </div>
        )}
      </div>

      {/* step 2 */}
      <div className="swiss-card p-3 space-y-2" data-testid="ds-gen-step2">
        <div className="font-heading text-sm font-bold">2 · Fill in the data sheet</div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" className="rounded-none gap-1"
            onClick={() => dsDownload(`/excel-template.xlsx?category_key=${categoryKey}`, "")} data-testid="ds-gen-tpl-category">
            <Download size={13} /> {category?.label} columns
          </Button>
          {mode === "manual" && employerId && (
            <Button size="sm" variant="outline" className="rounded-none gap-1"
              onClick={() => dsDownload(`/excel-template.xlsx?employer_id=${employerId}&category_key=${categoryKey}`, "")} data-testid="ds-gen-tpl-employer">
              <Download size={13} /> Only what this employer's template needs
            </Button>
          )}
          <Button size="sm" variant="outline" className="rounded-none gap-1"
            onClick={() => dsDownload("/excel-template.xlsx", "")} data-testid="ds-gen-tpl-master">
            <Download size={13} /> Master sheet (every field)
          </Button>
        </div>
        <div className="flex flex-wrap items-end gap-2 pt-1">
          <label className="space-y-1 text-xs">
            <span className="text-[var(--muted)]">Filled-in sheet (.xlsx, .xls or .csv — 50 to 1,000+ rows)</span>
            <Input type="file" accept=".xlsx,.xls,.csv" onChange={(e) => { setFile(e.target.files?.[0] || null); setSheet(null); setRun(null); }}
              className="h-8 rounded-none text-xs w-80" data-testid="ds-gen-file" />
          </label>
          <Button size="sm" className="brand-btn rounded-none gap-1" disabled={busy || !file} onClick={upload} data-testid="ds-gen-upload">
            <Upload size={13} /> {busy ? "Reading…" : "Read and check the sheet"}
          </Button>
        </div>
      </div>

      {/* step 3 */}
      {sheet && (
        <div className="swiss-card p-3 space-y-3" data-testid="ds-gen-step3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-heading text-sm font-bold flex items-center gap-1.5">
              <FileSpreadsheet size={14} /> 3 · {sheet.filename}
            </div>
            <div className="flex flex-wrap gap-1.5">
              <span className={`${pill} bg-slate-100 text-slate-700 border-slate-300`}>{v.rows} rows read</span>
              <span className={`${pill} bg-emerald-50 text-emerald-800 border-emerald-300`}>{v.ready} ready</span>
              {!!v.blocked && <span className={`${pill} bg-red-50 text-red-700 border-red-300`}>{v.blocked} need fixing</span>}
            </div>
          </div>

          <div className="grid gap-3 lg:grid-cols-2">
            <div className="space-y-1">
              <div className="text-[11px] font-bold uppercase tracking-wide text-[var(--muted)]">Column mapping</div>
              <div className="max-h-56 overflow-auto border border-[var(--border)]">
                <table className="w-full text-[11px]">
                  <tbody>
                    {sheet.mapping.map((m) => (
                      <tr key={m.index} className="border-b border-[var(--border)]" data-testid={`ds-map-${m.index}`}>
                        <td className="px-2 py-1 font-semibold">{m.column}</td>
                        <td className="px-2 py-1">
                          <select value={m.field} onChange={(e) => remap(m.index, e.target.value)}
                            className="h-6 w-full border border-[var(--border)] text-[11px] px-1" data-testid={`ds-map-select-${m.index}`}>
                            <option value="">ignore this column</option>
                            {(meta?.placeholders || []).map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
                            {m.custom && <option value={m.field}>{m.column} (kept as a custom field)</option>}
                          </select>
                        </td>
                        <td className="px-2 py-1 w-20 text-right">
                          {m.auto ? <span className="text-emerald-700">matched</span> : <span className="text-slate-500">custom</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="space-y-1">
              <div className="flex items-center justify-between">
                <div className="text-[11px] font-bold uppercase tracking-wide text-[var(--muted)]">Rows that need fixing</div>
                {!!v.blocked && (
                  <Button size="sm" variant="outline" className="rounded-none h-6 text-[10px] gap-1"
                    onClick={() => dsDownload(`/sheets/${sheet.id}/validation.csv`, "")} data-testid="ds-gen-validation-csv">
                    <Download size={11} /> Download the list
                  </Button>
                )}
              </div>
              <div className="max-h-56 overflow-auto border border-[var(--border)]">
                {!v.blocked && (
                  <div className="p-3 text-[11px] text-emerald-800 flex items-center gap-1.5" data-testid="ds-gen-all-clean">
                    <CheckCircle2 size={13} /> Every row passed. Nothing was corrected automatically.
                  </div>
                )}
                {v.issues.map((i) => (
                  <div key={i.row_no} className="px-2 py-1 border-b border-[var(--border)] text-[11px]" data-testid={`ds-issue-${i.row_no}`}>
                    <b>Row {i.row_no}</b> {i.candidate_name || i.candidate_id || ""} — {i.errors.join("; ")}
                  </div>
                ))}
              </div>
            </div>
          </div>

          {category?.financial && (
            <div className="border-l-4 border-amber-500 bg-amber-50 p-3 space-y-2 text-[11px]" data-testid="ds-gen-authorise">
              <div className="flex items-start gap-2">
                <AlertTriangle size={14} className="mt-0.5 shrink-0 text-amber-700" />
                <span>
                  {category.label}s carry real figures. Until the employer's own contact confirms them, every page is printed
                  with a <b>DRAFT – NOT FOR ISSUE</b> watermark and cannot be approved.
                </span>
              </div>
              <label className="flex items-center gap-2">
                <Checkbox checked={auth.confirmed} onCheckedChange={(c) => saveAuth({ ...auth, confirmed: !!c })} data-testid="ds-gen-auth-tick" />
                These figures were given and approved by the employer.
              </label>
              <Input value={auth.authorised_by} onChange={(e) => setAuth({ ...auth, authorised_by: e.target.value })}
                onBlur={() => auth.confirmed && auth.authorised_by && saveAuth(auth)}
                placeholder="Name of the employer contact who approved them"
                className="h-7 rounded-none text-[11px] max-w-sm" data-testid="ds-gen-auth-name" />
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <Button className="brand-btn rounded-none gap-1" disabled={busy || !v.ready || (mode === "manual" && !templates.length)}
              onClick={generate} data-testid="ds-gen-start">
              <Play size={14} /> Generate {v.ready} document{v.ready === 1 ? "" : "s"}
            </Button>
            {sheet.over_limit && <span className="text-[11px] text-amber-800">This sheet is larger than the per-run limit in Settings.</span>}
          </div>
        </div>
      )}

      {/* step 4 */}
      {run && (
        <div className="swiss-card p-3 space-y-2" data-testid="ds-gen-progress">
          <div className="flex items-center justify-between gap-2">
            <div className="font-heading text-sm font-bold">4 · {run.progress?.message || "Working"}</div>
            <span className="text-[11px] text-[var(--muted)]">{run.progress?.done || 0} of {run.progress?.total || 0}</span>
          </div>
          <Progress value={pct} className="h-2 rounded-none" data-testid="ds-gen-progress-bar" />
          {["done", "partial", "failed"].includes(run.status) && (
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className={`${pill} ${run.status === "failed" ? "bg-red-50 text-red-700 border-red-300" : "bg-emerald-50 text-emerald-800 border-emerald-300"}`}>
                {run.counters.generated} generated{run.counters.failed ? ` · ${run.counters.failed} failed` : ""}
              </span>
              {run.draft && <span className={`${pill} bg-amber-50 text-amber-900 border-amber-300`}>DRAFT watermark</span>}
              <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={() => onOpenRun(run.id)} data-testid="ds-gen-open-run">
                Open the result list
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
