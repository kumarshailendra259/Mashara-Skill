import React, { useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import { AlertTriangle, Database, Download, RefreshCw, ShieldCheck } from "lucide-react";
import {
  ALL, Chip, Empty, Field, Kpi, Loading, SelectBox, apiUrl, inr, inr0, pick, qty, useIncomeFilters,
} from "./common";

const STATUS = {
  ready: { label: "Ready to lock", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  verification_required: { label: "Verification required", cls: "bg-amber-50 text-amber-800 border-amber-200" },
  blocked: { label: "Blocked", cls: "bg-red-50 text-red-700 border-red-200" },
  migrated: { label: "Migrated", cls: "bg-blue-50 text-blue-700 border-blue-200" },
};

export default function MigrationTab() {
  const { fy } = useFY();
  const f = useIncomeFilters();
  const [center, setCenter] = useState(ALL);
  const [status, setStatus] = useState(ALL);
  const [data, setData] = useState({ rows: [], totals: {} });
  const [loading, setLoading] = useState(true);
  const [sel, setSel] = useState({});
  const [confirm, setConfirm] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  const load = () => {
    setLoading(true);
    api.get("/income/migration/preview", { params: { fy, center_id: pick(center) } })
      .then((r) => { setData(r.data); setSel({}); })
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, center]); // eslint-disable-line react-hooks/exhaustive-deps

  const rows = (data.rows || []).filter((r) => status === ALL || r.status === status);
  const picked = Object.keys(sel).filter((k) => sel[k]);
  const lockable = rows.filter((r) => ["ready", "verification_required"].includes(r.status));

  const run = async () => {
    setBusy(true);
    try {
      const { data: res } = await api.post("/income/migration/run", { keys: picked, reason });
      toast.success(`${res.totals.migrated} milestone(s) locked · ${res.totals.skipped} skipped`);
      setConfirm(false); setReason("");
      load();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const t = data.totals || {};
  return (
    <div className="space-y-4" data-testid="income-migration">
      <div className="border border-blue-200 bg-blue-50/60 p-3 text-xs flex gap-2" data-testid="mg-note">
        <ShieldCheck size={16} className="text-blue-700 shrink-0" />
        <div>
          <b>Nothing historical is edited, re-billed or deleted.</b> Migration only locks the milestones that were
          already billed on the old Programs screen, so the new engine can never bill them again. Rows it cannot
          reconcile against the Work Order billing setup are marked <b>Verification Required</b> — they are still
          locked, and listed in the exception report for a manual check.
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-6 gap-2">
        <Kpi label="Legacy milestones" value={qty(data.total)} testId="mg-kpi-total" />
        <Kpi label="Legacy billed value" value={inr0(t.legacy_amount)} testId="mg-kpi-legacy" />
        <Kpi label="Legacy received" value={inr0(t.received_amount)} tone="green" testId="mg-kpi-received" />
        <Kpi label="Ready to lock" value={qty(t.ready)} testId="mg-kpi-ready" />
        <Kpi label="Verification required" value={qty(t.verification_required)} tone="amber" testId="mg-kpi-verify" />
        <Kpi label="Already migrated" value={qty(t.migrated)} tone="brand" testId="mg-kpi-migrated" />
      </div>

      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-4 gap-3 no-print">
        <Field label="Center">
          <SelectBox value={center} onChange={setCenter} testId="mg-center" allLabel="All centers"
            options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Status">
          <SelectBox value={status} onChange={setStatus} testId="mg-status" allLabel="All"
            options={Object.entries(STATUS).map(([value, v]) => ({ value, label: v.label }))} />
        </Field>
        <div className="flex items-end gap-2">
          <Button variant="outline" className="rounded-none gap-1" onClick={load} data-testid="mg-refresh">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
          </Button>
          <a href={apiUrl("income/migration/exceptions.csv", { fy, center_id: pick(center) })}
            data-testid="mg-export">
            <Button variant="outline" className="rounded-none gap-1"><Download size={13} /> Exceptions</Button>
          </a>
        </div>
        <div className="flex items-end">
          <Button className="brand-btn rounded-none gap-1 w-full" data-testid="mg-run"
            disabled={!picked.length} onClick={() => setConfirm(true)}>
            <Database size={13} /> Lock {picked.length || ""} selected
          </Button>
        </div>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="mg-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="p-3 w-8">
              <Checkbox data-testid="mg-select-all"
                checked={lockable.length > 0 && picked.length === lockable.length}
                onCheckedChange={(v) => setSel(Object.fromEntries(lockable.map((r) => [r.key, !!v])))} />
            </th>
            <th className="text-left p-3">Batch</th>
            <th className="text-left p-3">Center / Work Order</th>
            <th className="text-left p-3">Milestone</th>
            <th className="text-right p-3">Legacy amount</th>
            <th className="text-right p-3">Received</th>
            <th className="text-right p-3">Configured</th>
            <th className="text-right p-3">Variance</th>
            <th className="text-right p-3">Candidates</th>
            <th className="text-left p-3">Status</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={10} />}
            {!loading && !rows.length && <Empty cols={10} icon={Database} label="No legacy milestone billing found in this scope" />}
            {!loading && rows.map((r) => (
              <tr key={r.key} className="border-b border-[var(--border)] hover:bg-gray-50" data-testid={`mg-row-${r.key}`}>
                <td className="p-3">
                  <Checkbox checked={!!sel[r.key]} disabled={!["ready", "verification_required"].includes(r.status)}
                    onCheckedChange={(v) => setSel((p) => ({ ...p, [r.key]: !!v }))}
                    data-testid={`mg-pick-${r.key}`} />
                </td>
                <td className="p-3 text-xs font-semibold">{r.batch_name}
                  <div className="text-[10px] text-[var(--muted)]">{r.legacy_rows} legacy record(s)</div>
                </td>
                <td className="p-3 text-xs">{r.center_name || "—"}
                  <div className="text-[10px] text-[var(--muted)]">{r.work_order_no || "No work order"}</div>
                </td>
                <td className="p-3 text-xs">{r.milestone}</td>
                <td className="p-3 num text-right font-semibold">{inr0(r.legacy_amount)}</td>
                <td className="p-3 num text-right text-emerald-700">{inr0(r.received_amount)}</td>
                <td className="p-3 num text-right">{r.expected_amount ? inr0(r.expected_amount) : "—"}</td>
                <td className={`p-3 num text-right ${Math.abs(Number(r.variance || 0)) > 1 ? "text-amber-700 font-semibold" : ""}`}>
                  {r.expected_amount ? inr0(r.variance) : "—"}
                </td>
                <td className="p-3 num text-right">{qty(r.candidates)}</td>
                <td className="p-3">
                  <Chip cls={STATUS[r.status]?.cls} testId={`mg-status-${r.key}`}>{STATUS[r.status]?.label || r.status}</Chip>
                  {!!r.reasons?.length && (
                    <div className="text-[10px] text-amber-700 mt-1 max-w-xs flex gap-1">
                      <AlertTriangle size={11} className="shrink-0 mt-0.5" /> {r.reasons[0]}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent className="max-w-lg rounded-none" data-testid="mg-dialog">
          <DialogHeader><DialogTitle className="font-heading">Lock {picked.length} legacy milestone(s)</DialogTitle></DialogHeader>
          <div className="text-xs space-y-2">
            <div>
              Candidate claims will be created for these milestones so they can never be billed again.
              Legacy invoices, payments and transactions stay exactly as they are.
            </div>
            <div className="num font-bold">
              Total legacy value: {inr(rows.filter((r) => sel[r.key]).reduce((s, r) => s + Number(r.legacy_amount || 0), 0))}
            </div>
          </div>
          <Field label="Migration remark" required>
            <Textarea rows={3} value={reason} className="rounded-none" data-testid="mg-reason"
              placeholder="e.g. Locking FY 2025-26 JSDMS milestones already billed on the Programs screen"
              onChange={(e) => setReason(e.target.value)} />
          </Field>
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => setConfirm(false)}>Cancel</Button>
            <Button className="brand-btn rounded-none" disabled={busy || !reason.trim()} onClick={run}
              data-testid="mg-confirm">{busy ? "Working…" : "Lock milestones"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
