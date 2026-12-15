import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FileSpreadsheet, FileText, Search, TrendingUp } from "lucide-react";
import { toast } from "sonner";
import { StatusPill, useDownload } from "@/components/hrms/common";
import AppraisalDetail from "@/components/hrms/appraisal/AppraisalDetail";

const STATUSES = [["self_appraisal", "Self-appraisal pending"], ["manager_review", "Manager review"],
  ["hr_review", "HR review"], ["management_approval", "Management approval"],
  ["employee_ack", "Employee acknowledgement"], ["closed", "Closed"]];

export const AppraisalsTab = ({ companyId, ready, mode = "all", cycles = [], designations = [], onChanged }) => {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("all");
  const [cycle, setCycle] = useState("all");
  const [openId, setOpenId] = useState(null);
  const download = useDownload();

  const params = {
    company_id: mode === "all" ? companyId || undefined : undefined,
    mine: mode === "all" ? undefined : mode === "mine" ? "true" : "team",
    status: status === "all" ? undefined : status,
    cycle_id: cycle === "all" ? undefined : cycle,
    q: q.trim() || undefined,
  };

  const load = useCallback(async () => {
    if (!ready) return;
    setLoading(true);
    try {
      const r = await api.get("/hrms/appraisals", { params });
      setRows(r.data || []);
    } catch (e) { toast.error(formatError(e)); setRows([]); }
    finally { setLoading(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId, ready, mode, status, cycle, q]);
  useEffect(() => { const t = setTimeout(load, q ? 350 : 0); return () => clearTimeout(t); }, [load, q]);

  return (
    <div className="space-y-4" data-testid={`appraisals-tab-${mode}`}>
      <div className="swiss-card p-3 flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={14} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search employee / code…"
            className="pl-8 h-9" data-testid="appraisal-search" />
        </div>
        <Select value={cycle} onValueChange={setCycle}>
          <SelectTrigger className="w-[200px] h-9" data-testid="appraisal-cycle-filter"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All cycles</SelectItem>
            {cycles.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger className="w-[190px] h-9" data-testid="appraisal-status-filter"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All stages</SelectItem>
            {STATUSES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
          </SelectContent>
        </Select>
        {mode === "all" && (
          <>
            <Button variant="outline" className="h-9" data-testid="appraisal-export-xlsx"
              onClick={() => download("/hrms/appraisals/export.xlsx", "appraisals.xlsx", params)}>
              <FileSpreadsheet size={15} /> Excel
            </Button>
            <Button variant="outline" className="h-9" data-testid="appraisal-export-pdf"
              onClick={() => download("/hrms/appraisals/export.pdf", "appraisals.pdf", params)}>
              <FileText size={15} /> PDF
            </Button>
          </>
        )}
      </div>

      <div className="swiss-card overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Code</TableHead>
              <TableHead>Employee</TableHead>
              <TableHead>Cycle</TableHead>
              <TableHead>Department</TableHead>
              <TableHead>Manager</TableHead>
              <TableHead className="text-right">Self</TableHead>
              <TableHead className="text-right">Manager</TableHead>
              <TableHead className="text-right">Final</TableHead>
              <TableHead>Stage</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && <TableRow><TableCell colSpan={9} className="text-center py-8 text-sm text-[var(--muted)]">Loading…</TableCell></TableRow>}
            {!loading && rows.length === 0 && (
              <TableRow><TableCell colSpan={9} className="text-center py-10" data-testid="appraisal-empty">
                <TrendingUp size={22} className="mx-auto mb-2 opacity-40" />
                <div className="text-sm font-medium">No appraisal here yet</div>
                <div className="text-xs text-[var(--muted)]">
                  {mode === "all" ? "Create a cycle and launch it to open self-appraisal." : "You will see your review here once HR launches a cycle."}
                </div>
              </TableCell></TableRow>
            )}
            {!loading && rows.map((r) => (
              <TableRow key={r.id} className="cursor-pointer hover:bg-[var(--mod-soft)]"
                onClick={() => setOpenId(r.id)} data-testid={`appraisal-row-${r.id}`}>
                <TableCell className="font-mono text-xs">{r.code}</TableCell>
                <TableCell className="font-medium">{r.staff_name}
                  <div className="text-[11px] text-[var(--muted)]">{r.employee_code || ""}</div></TableCell>
                <TableCell className="text-sm">{r.cycle_name || "—"}</TableCell>
                <TableCell className="text-sm">{r.department_name || "—"}</TableCell>
                <TableCell className="text-sm">{r.manager_name || "—"}</TableCell>
                <TableCell className="text-right">{r.self_rating_overall ?? "—"}</TableCell>
                <TableCell className="text-right">{r.manager_rating_overall ?? "—"}</TableCell>
                <TableCell className="text-right font-medium">{r.final_rating ?? "—"}</TableCell>
                <TableCell><StatusPill status={r.status} label={r.status_label} /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      {openId && (
        <AppraisalDetail id={openId} designations={designations}
          onClose={() => setOpenId(null)} onChanged={() => { load(); onChanged?.(); }} />
      )}
    </div>
  );
};

export default AppraisalsTab;
