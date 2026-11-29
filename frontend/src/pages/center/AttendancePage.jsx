import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, CalendarCheck, Download, ListChecks, Upload } from "lucide-react";
import { toast } from "sonner";
import { api, formatError } from "@/lib/api";
import { Input } from "@/components/ui/input";
import CenterShell, { BatchPicker, useCenterPage } from "@/pages/center/CenterShell";
import { Btn, fmtDate, upload } from "@/pages/center/kit";
import { Field, FileBtn, grab, LockNote, Panel, ResultDialog, run, Stats } from "@/pages/center/parts";

const TONE = { P: "bg-emerald-500 text-white", A: "bg-red-500 text-white", H: "bg-amber-400 text-white", "": "bg-slate-100 text-slate-400" };
const NEXT = { "": "P", P: "A", A: "H", H: "P" };
const LOW = 75;

function AttendanceWorkspace({ batch, can, refresh }) {
  const bid = batch.id;
  const editable = can.write && batch.status !== "Closed";
  const [from, setFrom] = useState(batch.start_date || "");
  const [to, setTo] = useState(batch.end_date || "");
  const [grid, setGrid] = useState(null);
  const [summary, setSummary] = useState(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  const load = useCallback(async () => {
    try {
      const params = Object.fromEntries(Object.entries({ from_date: from, to_date: to }).filter(([, v]) => v));
      const [g, s] = await Promise.all([api.get(`/batches/${bid}/attendance`, { params }), api.get(`/batches/${bid}/attendance/summary`)]);
      setGrid(g.data); setSummary(s.data);
    } catch (e) { toast.error(formatError(e)); }
  }, [bid, from, to]);
  useEffect(() => { load(); }, [load]);

  const mark = async (body, ok) => {
    setBusy(true);
    const r = await run(() => api.post(`/batches/${bid}/attendance/mark`, body), ok);
    setBusy(false);
    if (r) { load(); refresh(); } else load();
  };
  const cell = (cid, date, cur) => {
    const status = NEXT[cur];
    setGrid((g) => ({ ...g, matrix: { ...g.matrix, [cid]: { ...(g.matrix[cid] || {}), [date]: status } } }));
    mark({ dates: [date], status, candidate_ids: [cid], overwrite: true });
  };
  const column = (date, status) => {
    if (window.confirm(`Mark every candidate ${status === "P" ? "present" : status === "A" ? "absent" : "on holiday"} on ${fmtDate(date)}?`)) {
      mark({ dates: [date], status, candidate_ids: "all", overwrite: true }, `${fmtDate(date)} updated`);
    }
  };
  const allPresent = () => {
    if (window.confirm(`Mark all ${grid.candidates.length} candidates present on the ${grid.dates.length} day(s) shown? Days already marked are not changed.`)) {
      mark({ dates: grid.dates, status: "P", candidate_ids: "all", overwrite: false }, (r) => `${r.data.inserted} entries marked present`);
    }
  };
  const importFile = async (file) => {
    setBusy(true);
    const r = await run(() => upload(`/center-ops/batches/${bid}/attendance/import`, file));
    setBusy(false);
    if (!r) return;
    setResult({ title: "Attendance import", summary: `${r.data.saved} attendance entries saved from ${file.name}.`, errors: r.data.errors });
    load(); refresh();
  };

  const pcts = useMemo(() => Object.fromEntries((grid?.candidates || []).map((c) => {
    const p = summary?.per_candidate?.[c.id] || { P: 0, A: 0 };
    return [c.id, p.P + p.A ? Math.round((p.P / (p.P + p.A)) * 100) : null];
  })), [grid, summary]);
  const low = Object.values(pcts).filter((v) => v != null && v < LOW).length;
  const exportParams = Object.fromEntries(Object.entries({ from_date: from, to_date: to }).filter(([, v]) => v));

  return (
    <>
      {batch.status === "Closed" && <LockNote>This batch is closed, so its attendance is read-only.</LockNote>}
      <Stats items={[
        { key: "overall", label: "Attendance", value: batch.att_pct == null ? "—" : `${batch.att_pct}%`, tone: batch.att_pct != null && batch.att_pct < LOW ? "red" : "green" },
        { key: "present", label: "Present", value: summary?.presents ?? "—" }, { key: "absent", label: "Absent", value: summary?.absents ?? "—", tone: "red" },
        { key: "marked", label: "Days marked", value: batch.days_marked, sub: `of ${batch.days_elapsed} training day(s) so far` },
        { key: "pending", label: "Days pending", value: batch.days_pending, tone: batch.days_pending ? "amber" : undefined },
        { key: "low", label: `Below ${LOW}%`, value: low, sub: "candidate(s)", tone: low ? "red" : undefined },
      ]} />

      {low > 0 && (
        <div className="erp-card px-4 py-3 flex items-start gap-2.5 border-red-200 bg-red-50 text-red-800 text-[13px]" data-testid="low-attendance-alert">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" />
          <span><b>{low} candidate{low === 1 ? "" : "s"} below {LOW}% attendance.</b> They are highlighted in the sheet below.</span>
        </div>
      )}

      <Panel title="Attendance Sheet" flush testid="attendance-sheet"
        hint="Click a cell to change it: P present → A absent → H holiday. The coloured squares under a date mark the whole day."
        actions={(
          <>
            <Field label="From"><Input type="date" value={from} min={batch.start_date} max={batch.end_date} onChange={(e) => setFrom(e.target.value)} className="h-8 w-[150px] text-xs" data-testid="attendance-from" /></Field>
            <Field label="To"><Input type="date" value={to} min={batch.start_date} max={batch.end_date} onChange={(e) => setTo(e.target.value)} className="h-8 w-[150px] text-xs" data-testid="attendance-to" /></Field>
            <Btn icon={Download} onClick={() => grab(`/batches/${bid}/attendance/export.csv`, `attendance_${batch.name}.csv`, exportParams)} className="self-end" data-testid="attendance-export">Export</Btn>
            {editable && <FileBtn icon={Upload} onFile={importFile} disabled={busy} className="self-end" testid="attendance-import">Import</FileBtn>}
            {editable && <Btn tone="primary" icon={ListChecks} onClick={allPresent} disabled={busy || !grid?.dates?.length || !grid?.candidates?.length} className="self-end" data-testid="attendance-all-present">Mark all present</Btn>}
          </>
        )}>
        {!grid && <div className="p-8 text-center text-sm text-slate-400">Loading attendance…</div>}
        {grid && !batch.start_date && <div className="p-8 text-center text-sm text-slate-500" data-testid="attendance-no-dates">This batch has no start and end date yet. Set them in Batch Creation &amp; Tracking to mark attendance.</div>}
        {grid && batch.start_date && grid.candidates.length === 0 && <div className="p-8 text-center text-sm text-slate-500" data-testid="attendance-no-candidates">No candidate is enrolled in this batch yet.</div>}
        {grid && batch.start_date && grid.candidates.length > 0 && (
          <div className="overflow-auto max-h-[68vh]">
            <table className="text-xs min-w-max" data-testid="attendance-grid">
              <thead className="bg-slate-50 sticky top-0 z-10">
                <tr>
                  <th className="px-3 py-2 text-left text-[11px] font-bold uppercase tracking-wider text-slate-500 sticky left-0 bg-slate-50 z-20 min-w-[210px] border-b border-r border-slate-200">Candidate</th>
                  {grid.dates.map((d) => (
                    <th key={d} className="px-1 py-1.5 text-center border-b border-r border-slate-200 min-w-[46px]" title={fmtDate(d)}>
                      <div className="num text-[10px] font-bold text-slate-700">{d.slice(8)}-{d.slice(5, 7)}</div>
                      <div className="text-[9px] font-normal text-slate-400">{new Date(`${d}T00:00:00`).toLocaleDateString("en-IN", { weekday: "short" })}</div>
                      {editable && (
                        <div className="flex gap-0.5 justify-center mt-0.5">
                          {["P", "A", "H"].map((s) => (
                            <button key={s} type="button" disabled={busy} onClick={() => column(d, s)} title={`Mark the whole day ${s}`} aria-label={`Mark ${d} ${s}`}
                              className={`w-3 h-3 rounded-sm hover:opacity-70 ${TONE[s].split(" ")[0]}`} data-testid={`attendance-col-${d}-${s}`} />
                          ))}
                        </div>
                      )}
                    </th>
                  ))}
                  <th className="px-3 py-2 text-[11px] font-bold uppercase tracking-wider text-slate-500 border-b border-slate-200">Overall</th>
                </tr>
              </thead>
              <tbody>
                {grid.candidates.map((c) => {
                  const pct = pcts[c.id];
                  const isLow = pct != null && pct < LOW;
                  return (
                    <tr key={c.id} className={`border-b border-slate-100 ${isLow ? "bg-red-50/60" : ""}`} data-testid={`attendance-row-${c.id}`}>
                      <td className={`px-3 py-1.5 sticky left-0 z-10 border-r border-slate-200 ${isLow ? "bg-red-50" : "bg-white"}`}>
                        <div className="font-semibold text-slate-900">{c.name}</div>
                        <div className="num text-[10px] text-slate-500">{c.candidate_id || c.id.slice(0, 8)}</div>
                      </td>
                      {grid.dates.map((d) => {
                        const st = grid.matrix?.[c.id]?.[d] || "";
                        return (
                          <td key={d} className="p-1 border-r border-slate-100 text-center">
                            <button type="button" disabled={!editable || busy} onClick={() => cell(c.id, d, st)} data-testid={`attendance-cell-${c.id}-${d}`}
                              className={`w-8 h-8 rounded-md text-[11px] font-black transition-opacity ${TONE[st]} ${editable ? "hover:opacity-75" : "cursor-default"}`}>
                              {st || "·"}
                            </button>
                          </td>
                        );
                      })}
                      <td className="px-3 text-center whitespace-nowrap">
                        <span className={`num font-black ${pct == null ? "text-slate-400" : isLow ? "text-red-700" : "text-emerald-700"}`} data-testid={`attendance-pct-${c.id}`}>{pct == null ? "—" : `${pct}%`}</span>
                        {isLow && <span className="ml-1.5 px-1.5 py-0.5 rounded-full bg-red-100 text-red-700 text-[9px] font-bold uppercase">Low</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
      <p className="text-xs text-slate-500">To import, export this sheet, fill P / A / H under each date and upload the same file. Dates outside the batch period or in the future are skipped.</p>
      <ResultDialog result={result} onClose={() => setResult(null)} />
    </>
  );
}

export default function AttendancePage() {
  const ctl = useCenterPage("attendance");
  const [picker, setPicker] = useState(false);
  const running = (ctl.data?.rows || []).filter((r) => ["Active", "Completed"].includes(r.status));
  const open = (r) => ctl.openBatch(r.batch_id || r.id);
  return (
    <>
      <CenterShell ctl={ctl} title="Candidate Attendance" subtitle={`Daily attendance, training hours and candidates below ${LOW}%`} icon={CalendarCheck}
        views={[
          { key: "register", label: "Batch-wise", table: "main" },
          { key: "daily", label: "Daily", table: "daily", onRowClick: open },
          { key: "monthly", label: "Monthly", table: "monthly", onRowClick: open },
          { key: "low", label: `Below ${LOW}%`, table: "low", onRowClick: open },
        ]}
        onRowClick={open}
        rowActions={(r) => <Btn tone="ghost" icon={CalendarCheck} onClick={() => open(r)} data-testid={`attendance-open-${r.id}`}>{ctl.data?.can.write ? "Mark" : "View"}</Btn>}
        viewToolbar={({ view, data }) => (view.key === "daily" ? (
          <label className="flex items-center gap-2 text-xs font-semibold text-slate-600">
            Date
            <Input type="date" value={data.extra.daily.date} max={data.today} onChange={(e) => ctl.go({ date: e.target.value === data.today ? "" : e.target.value })}
              className="h-8 w-[150px] text-xs" data-testid="attendance-daily-date" />
          </label>
        ) : null)}
        headerActions={ctl.data?.can.write && <Btn tone="primary" icon={CalendarCheck} onClick={() => setPicker(true)} data-testid="attendance-start">Mark Attendance</Btn>}
        workspace={(w) => <AttendanceWorkspace {...w} />} />
      <BatchPicker open={picker} onClose={() => setPicker(false)} rows={running} onPick={ctl.openBatch}
        title="Mark attendance for which batch?" hint="Batches at your centers that are in training or have just finished." />
    </>
  );
}
