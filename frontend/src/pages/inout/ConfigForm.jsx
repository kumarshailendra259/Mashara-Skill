import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Switch } from "@/components/ui/switch";
import { CalendarDays, Plus, Trash2, Wand2 } from "lucide-react";
import { IO, MONTHS } from "./shared";

const Field = ({ label, children, hint }) => (
  <label className="space-y-1 block text-xs">
    <span className="text-[var(--muted)]">{label}</span>
    {children}
    {hint && <span className="block text-[10px] text-[var(--muted)]">{hint}</span>}
  </label>
);

export function ConfigForm({ meta, cfg, setCfg, onBatchPicked, disabled }) {
  const [centres, setCentres] = useState([]);
  const [batches, setBatches] = useState([]);
  const [holiday, setHoliday] = useState("");
  const set = (patch) => setCfg({ ...cfg, ...patch });

  const loadCentres = useCallback(async () => {
    try {
      setCentres((await api.get(`${IO}/masters/centers`,
        { params: { company_id: cfg.company_id || "" } })).data || []);
    } catch (e) { toast.error(formatError(e)); }
  }, [cfg.company_id]);
  useEffect(() => { loadCentres(); }, [loadCentres]);

  useEffect(() => {
    if (!cfg.center_id) return setBatches([]);
    api.get(`${IO}/masters/batches`, { params: { center_id: cfg.center_id } })
      .then((r) => setBatches(r.data || [])).catch(() => setBatches([]));
  }, [cfg.center_id]);

  const pickCentre = (id) => {
    const c = centres.find((x) => x.id === id);
    set({
      center_id: id, center_name: c?.name || c?.center_code || "",
      center_address: [c?.address, c?.city, c?.pincode].filter(Boolean).join(", "),
      district: c?.city || cfg.district, state: c?.state || cfg.state,
      company_id: c?.company_id || cfg.company_id, batch_id: "", batch_label: "",
    });
  };

  const pickBatch = async (id) => {
    if (!id) return set({ batch_id: "", batch_label: "" });
    try {
      const r = await api.get(`${IO}/masters/batch/${id}`);
      const p = r.data.prefill;
      set({ ...cfg, ...p, batch_id: id });
      onBatchPicked && onBatchPicked(id, r.data.batch);
    } catch (e) { toast.error(formatError(e)); }
  };

  const toggleOff = (day) => {
    const offs = new Set(cfg.weekly_offs || []);
    offs.has(day) ? offs.delete(day) : offs.add(day);
    set({ weekly_offs: [...offs] });
  };

  const years = [];
  for (let y = new Date().getFullYear() + 1; y >= 2020; y -= 1) years.push(y);

  return (
    <div className="swiss-card p-3 space-y-3" data-testid="ior-config">
      <div className="flex items-center justify-between">
        <div className="font-heading text-sm font-bold flex items-center gap-1.5">
          <CalendarDays size={14} /> 1 · Report configuration
        </div>
        {disabled && <span className="text-[11px] text-[var(--muted)]">Locked — press Edit Configuration to change it</span>}
      </div>

      <fieldset disabled={disabled} className="space-y-3 disabled:opacity-70">
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
          {meta?.is_super && (
            <Field label="Company">
              <select value={cfg.company_id || ""} onChange={(e) => set({ company_id: e.target.value, company_name: (meta.companies.find((c) => c.id === e.target.value) || {}).name || "", center_id: "" })}
                className="h-8 w-full border border-[var(--border)] px-2" data-testid="ior-company">
                <option value="">Choose…</option>
                {(meta.companies || []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </Field>
          )}
          <Field label="Centre">
            <select value={cfg.center_id || ""} onChange={(e) => pickCentre(e.target.value)}
              className="h-8 w-full border border-[var(--border)] px-2" data-testid="ior-centre">
              <option value="">Choose…</option>
              {centres.map((c) => <option key={c.id} value={c.id}>{c.name || c.center_code}</option>)}
            </select>
          </Field>
          <Field label="Batch (fills the details below)">
            <select value={cfg.batch_id || ""} onChange={(e) => pickBatch(e.target.value)}
              className="h-8 w-full border border-[var(--border)] px-2" data-testid="ior-batch">
              <option value="">Not linked to an ERP batch</option>
              {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </Field>
          <Field label="Batch ID printed on the report">
            <Input value={cfg.batch_label || ""} onChange={(e) => set({ batch_label: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-batch-label" />
          </Field>
          <Field label="Department / Project name">
            <Input value={cfg.department || ""} onChange={(e) => set({ department: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-department" />
          </Field>
          <Field label="Course name (SSC)">
            <Input value={cfg.course_name || ""} onChange={(e) => set({ course_name: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-course" />
          </Field>
          <Field label="QP Code">
            <Input value={cfg.qp_code || ""} onChange={(e) => set({ qp_code: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-qp" />
          </Field>
          <Field label="Centre address">
            <Input value={cfg.center_address || ""} onChange={(e) => set({ center_address: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-address" />
          </Field>
          <Field label="District">
            <Input value={cfg.district || ""} onChange={(e) => set({ district: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-district" />
          </Field>
          <Field label="State">
            <Input value={cfg.state || ""} onChange={(e) => set({ state: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-state" />
          </Field>
          <Field label="Month">
            <select value={cfg.month || ""} onChange={(e) => set({ month: Number(e.target.value), start_date: "", end_date: "" })}
              className="h-8 w-full border border-[var(--border)] px-2" data-testid="ior-month">
              {MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
            </select>
          </Field>
          <Field label="Year">
            <select value={cfg.year || ""} onChange={(e) => set({ year: Number(e.target.value), start_date: "", end_date: "" })}
              className="h-8 w-full border border-[var(--border)] px-2" data-testid="ior-year">
              {years.map((y) => <option key={y} value={y}>{y}</option>)}
            </select>
          </Field>
          <Field label="Custom start date" hint="Leave empty for the whole month">
            <Input type="date" value={cfg.start_date || ""} onChange={(e) => set({ start_date: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-start-date" />
          </Field>
          <Field label="Custom end date">
            <Input type="date" value={cfg.end_date || ""} onChange={(e) => set({ end_date: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-end-date" />
          </Field>
          <Field label="Batch start time">
            <Input type="time" value={cfg.batch_start || "09:00"} onChange={(e) => set({ batch_start: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-batch-start" />
          </Field>
          <Field label="Batch end time">
            <Input type="time" value={cfg.batch_end || "13:00"} onChange={(e) => set({ batch_end: e.target.value })}
              className="h-8 rounded-none text-xs" data-testid="ior-batch-end" />
          </Field>
          <Field label="Minimum session (hours)">
            <Input type="number" step="0.5" value={cfg.min_hours ?? 4} onChange={(e) => set({ min_hours: Number(e.target.value) })}
              className="h-8 rounded-none text-xs" data-testid="ior-min-hours" />
          </Field>
          <Field label="Maximum session (hours)">
            <Input type="number" step="0.5" value={cfg.max_hours ?? 5} onChange={(e) => set({ max_hours: Number(e.target.value) })}
              className="h-8 rounded-none text-xs" data-testid="ior-max-hours" />
          </Field>
          <Field label="IN punch window (minutes after start)">
            <Input type="number" value={cfg.in_window_minutes ?? 60} onChange={(e) => set({ in_window_minutes: Number(e.target.value) })}
              className="h-8 rounded-none text-xs" data-testid="ior-in-window" />
          </Field>
          <Field label="Absent days per trainee" hint="Spread at random over the working days">
            <Input type="number" min="0" value={cfg.absent_days ?? 2} onChange={(e) => set({ absent_days: Number(e.target.value) })}
              className="h-8 rounded-none text-xs" data-testid="ior-absent-days" />
          </Field>
          <Field label="Same IN+OUT pair allowed on a date (%)" hint="Keeps the timings varied">
            <Input type="number" min="1" max="100" value={cfg.max_duplicate_pct ?? 25} onChange={(e) => set({ max_duplicate_pct: Number(e.target.value) })}
              className="h-8 rounded-none text-xs" data-testid="ior-dup-pct" />
          </Field>
          <Field label="Paper size">
            <select value={cfg.paper || "A4"} onChange={(e) => set({ paper: e.target.value })}
              className="h-8 w-full border border-[var(--border)] px-2" data-testid="ior-paper">
              {(meta?.papers || ["A4", "A3", "LEGAL"]).map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </Field>
          <Field label="Orientation">
            <select value={cfg.orientation || "landscape"} onChange={(e) => set({ orientation: e.target.value })}
              className="h-8 w-full border border-[var(--border)] px-2" data-testid="ior-orientation">
              <option value="landscape">Landscape</option>
              <option value="portrait">Portrait</option>
            </select>
          </Field>
        </div>

        <div className="grid gap-3 lg:grid-cols-2">
          <div className="space-y-1">
            <div className="text-[11px] text-[var(--muted)]">Weekly off</div>
            <div className="flex flex-wrap gap-2">
              {(meta?.weekdays || []).map(([key, label]) => (
                <label key={key} className="flex items-center gap-1 text-[11px] border border-[var(--border)] px-2 py-1">
                  <Checkbox checked={(cfg.weekly_offs || []).includes(key)} onCheckedChange={() => toggleOff(key)}
                    data-testid={`ior-wo-${key}`} />
                  {label}
                </label>
              ))}
            </div>
          </div>
          <div className="space-y-1">
            <div className="text-[11px] text-[var(--muted)]">Holidays</div>
            <div className="flex flex-wrap items-center gap-2">
              <Input type="date" value={holiday} onChange={(e) => setHoliday(e.target.value)}
                className="h-8 rounded-none text-xs w-40" data-testid="ior-holiday-date" />
              <Button type="button" size="sm" variant="outline" className="rounded-none h-8 gap-1"
                onClick={() => { if (holiday && !(cfg.holidays || []).includes(holiday)) set({ holidays: [...(cfg.holidays || []), holiday].sort() }); setHoliday(""); }}
                data-testid="ior-holiday-add"><Plus size={12} /> Add</Button>
              {(cfg.holidays || []).map((h) => (
                <span key={h} className="text-[11px] border border-[var(--border)] px-2 py-1 flex items-center gap-1" data-testid={`ior-holiday-${h}`}>
                  {h}
                  <button type="button" onClick={() => set({ holidays: (cfg.holidays || []).filter((x) => x !== h) })}
                    className="text-red-700" data-testid={`ior-holiday-del-${h}`}><Trash2 size={11} /></button>
                </span>
              ))}
            </div>
          </div>
        </div>

        <label className="flex items-center justify-between gap-3 text-xs border-l-4 border-amber-500 bg-amber-50 px-3 py-2">
          <span className="flex items-center gap-1.5">
            <Wand2 size={13} className="text-amber-700" />
            Demo mode — every page is stamped <b>DEMO - NOT AN ATTENDANCE RECORD</b> for layout testing
          </span>
          <Switch checked={!!cfg.demo} onCheckedChange={(v) => set({ demo: v })} data-testid="ior-demo" />
        </label>
      </fieldset>
    </div>
  );
}
