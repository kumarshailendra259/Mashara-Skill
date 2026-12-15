import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { RefreshCw, Wallet } from "lucide-react";
import { toast } from "sonner";
import { StatusPill, inr } from "@/components/hrms/common";

export const RevisionsTab = ({ companyId, ready, canManage }) => {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!ready) return;
    setLoading(true);
    try {
      const r = await api.get("/hrms/salary-revisions", { params: { company_id: companyId || undefined } });
      setRows(r.data || []);
    } catch (e) { toast.error(formatError(e)); setRows([]); }
    finally { setLoading(false); }
  }, [companyId, ready]);
  useEffect(() => { load(); }, [load]);

  const applyDue = async () => {
    setBusy(true);
    try {
      const r = await api.post("/hrms/salary-revisions/apply-due", {}, { params: { company_id: companyId || undefined } });
      toast.success(`${r.data.applied} of ${r.data.due} due revision(s) applied`);
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  return (
    <div className="space-y-4" data-testid="revisions-tab">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <p className="text-xs text-[var(--muted)]">
          Approved increments and promotions update the employee master on their effective date — the next payroll run picks up the new salary.
        </p>
        {canManage && (
          <Button variant="outline" className="h-9" disabled={busy} onClick={applyDue} data-testid="revision-apply-due">
            <RefreshCw size={15} /> Apply due revisions
          </Button>
        )}
      </div>
      <div className="swiss-card overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Employee</TableHead>
              <TableHead>Type</TableHead>
              <TableHead className="text-right">Previous</TableHead>
              <TableHead className="text-right">Revised</TableHead>
              <TableHead>Effective from</TableHead>
              <TableHead>Approved by</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && <TableRow><TableCell colSpan={7} className="text-center py-8 text-sm text-[var(--muted)]">Loading…</TableCell></TableRow>}
            {!loading && rows.length === 0 && (
              <TableRow><TableCell colSpan={7} className="text-center py-10" data-testid="revisions-empty">
                <Wallet size={22} className="mx-auto mb-2 opacity-40" />
                <div className="text-sm font-medium">No salary revision yet</div>
                <div className="text-xs text-[var(--muted)]">Approved appraisal increments appear here.</div>
              </TableCell></TableRow>
            )}
            {!loading && rows.map((r) => (
              <TableRow key={r.id} data-testid={`revision-row-${r.id}`}>
                <TableCell className="font-medium">{r.staff_name}</TableCell>
                <TableCell className="capitalize text-sm">{String(r.type || "").replace(/_/g, " ")}</TableCell>
                <TableCell className="text-right">{inr(r.previous_monthly_salary)}</TableCell>
                <TableCell className="text-right font-medium" style={{ color: "var(--mod)" }}>{inr(r.new_monthly_salary)}</TableCell>
                <TableCell className="text-sm">{r.effective_from}</TableCell>
                <TableCell className="text-sm">{r.approved_by_name || "—"}</TableCell>
                <TableCell><StatusPill status={r.status} label={r.status} /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
};

export default RevisionsTab;
