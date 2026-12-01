import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { useFY } from "@/context/FYContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import { Download, RefreshCw, Undo2 } from "lucide-react";
import {
  ALL, Chip, Empty, Field, Kpi, Loading, SelectBox, downloadCsv, inr, inr0, pick, qty, useIncomeFilters,
} from "./common";

const CFG_ROLES = ["admin", "super_admin", "company_admin", "accountant"];
const STATUS_CLS = {
  recovered: "bg-emerald-50 text-emerald-700 border-emerald-200",
  carried_forward: "bg-amber-50 text-amber-800 border-amber-200",
  credit_note: "bg-blue-50 text-blue-700 border-blue-200",
  reversed: "bg-gray-100 text-gray-500 border-gray-300",
};

export default function RecoveryTab() {
  const { user } = useAuth();
  const { fy } = useFY();
  const f = useIncomeFilters();
  const canReverse = CFG_ROLES.includes(user?.role);
  const [center, setCenter] = useState(ALL);
  const [wo, setWo] = useState(ALL);
  const [status, setStatus] = useState(ALL);
  const [data, setData] = useState({ rows: [], totals: {} });
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  const load = () => {
    setLoading(true);
    api.get("/income/recovery", {
      params: { fy, center_id: pick(center), work_order_id: pick(wo), status: pick(status) },
    })
      .then((r) => setData(r.data))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [fy, center, wo, status]); // eslint-disable-line react-hooks/exhaustive-deps

  const woOptions = useMemo(() => f.work_orders
    .filter((w) => center === ALL || w.center_id === center)
    .map((w) => ({ value: w.id, label: `${w.wo_number} · ${w.fy || ""}` })), [f.work_orders, center]);

  const doReverse = async () => {
    setBusy(true);
    try {
      await api.post(`/income/recovery/${open.id}/reverse`, { reason });
      toast.success("Recovery reversed — candidate is billable again");
      setOpen(null); setReason("");
      load();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const t = data.totals || {};
  return (
    <div className="space-y-4" data-testid="income-recovery">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
        <Kpi label="Recovery Entries" value={qty(data.total)} testId="rv-kpi-count" />
        <Kpi label="Recovery Raised" value={inr0(t.amount)} tone="red" testId="rv-kpi-amount" />
        <Kpi label="Adjusted in Bills" value={inr0(t.recovered)} tone="brand" testId="rv-kpi-recovered" />
        <Kpi label="Carried Forward" value={inr0(t.carry_forward)} tone="amber" testId="rv-kpi-carry" />
      </div>

      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-4 gap-3 no-print">
        <Field label="Center">
          <SelectBox value={center} onChange={(v) => { setCenter(v); setWo(ALL); }} testId="rv-center"
            allLabel="All centers" options={f.centers.map((c) => ({ value: c.id, label: c.name }))} />
        </Field>
        <Field label="Work Order">
          <SelectBox value={wo} onChange={setWo} testId="rv-wo" allLabel="All work orders" options={woOptions} />
        </Field>
        <Field label="Status">
          <SelectBox value={status} onChange={setStatus} testId="rv-status" allLabel="All"
            options={Object.keys(STATUS_CLS).map((value) => ({ value, label: value.replace("_", " ") }))} />
        </Field>
        <div className="flex items-end gap-2">
          <Button variant="outline" className="rounded-none gap-1" onClick={load} data-testid="rv-refresh">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
          </Button>
          <Button variant="outline" className="rounded-none gap-1" data-testid="rv-export"
            onClick={() => downloadCsv("recovery", { fy, center_id: pick(center), work_order_id: pick(wo) })}>
            <Download size={13} /> CSV
          </Button>
        </div>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="rv-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">Candidate</th>
            <th className="text-left p-3">Center / Work Order</th>
            <th className="text-left p-3">Result</th>
            <th className="text-right p-3">1st Milestone Billed</th>
            <th className="text-right p-3">Recovery %</th>
            <th className="text-right p-3">Recovery</th>
            <th className="text-right p-3">Adjusted</th>
            <th className="text-left p-3">Adjusted in</th>
            <th className="text-left p-3">Status</th>
            <th className="text-right p-3">Action</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={10} />}
            {!loading && !data.rows.length && <Empty cols={10} icon={Undo2} label="No recovery raised — no failed candidate was billed earlier" />}
            {!loading && data.rows.map((r) => (
              <tr key={r.id} className={`border-b border-[var(--border)] ${r.status === "reversed" ? "opacity-50" : ""}`}
                data-testid={`rv-row-${r.id}`}>
                <td className="p-3">
                  <div className="font-semibold text-xs">{r.candidate_name}</div>
                  <div className="text-[10px] text-[var(--muted)]">{r.candidate_code || "—"}</div>
                </td>
                <td className="p-3 text-xs">{r.center_name || "—"}
                  <div className="text-[10px] text-[var(--muted)]">{r.work_order_id ? r.invoice_no : "—"}</div>
                </td>
                <td className="p-3 text-xs">{r.result || "—"}</td>
                <td className="p-3 num text-right">{inr(r.m1_billed)}</td>
                <td className="p-3 num text-right">{r.recovery_percent}%</td>
                <td className="p-3 num text-right font-semibold text-red-700">{inr(r.amount)}</td>
                <td className="p-3 num text-right">{inr(r.recovered_amount)}</td>
                <td className="p-3 text-xs">{r.invoice_no || "—"}
                  <div className="text-[10px] text-[var(--muted)]">{r.mode === "invoice_adjustment" ? "bill adjustment" : "cash recovery"}</div>
                </td>
                <td className="p-3"><Chip cls={STATUS_CLS[r.status]}>{(r.status || "").replace("_", " ")}</Chip></td>
                <td className="p-3 text-right">
                  {canReverse && r.status !== "reversed" && (
                    <Button size="sm" variant="ghost" className="rounded-none text-red-700" data-testid={`rv-reverse-${r.id}`}
                      onClick={() => { setOpen(r); setReason(""); }}><Undo2 size={13} /></Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={!!open} onOpenChange={(v) => !v && setOpen(null)}>
        <DialogContent className="max-w-lg rounded-none" data-testid="rv-dialog">
          <DialogHeader><DialogTitle className="font-heading">Reverse recovery — {open?.candidate_name}</DialogTitle></DialogHeader>
          <div className="text-xs text-[var(--muted)]">
            Use this only after an approved reassessment pass or a departmental clarification.
            The candidate becomes billable again and the recovery is removed from the ledger.
          </div>
          <Field label="Authorisation reason" required>
            <Textarea rows={3} value={reason} className="rounded-none" data-testid="rv-reason"
              placeholder="e.g. Reassessment passed on 12-Jan, SSC result sheet attached to the batch"
              onChange={(e) => setReason(e.target.value)} />
          </Field>
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => setOpen(null)}>Cancel</Button>
            <Button className="rounded-none bg-red-700 hover:bg-red-800 text-white" disabled={busy || !reason.trim()}
              onClick={doReverse} data-testid="rv-confirm">Reverse recovery</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
