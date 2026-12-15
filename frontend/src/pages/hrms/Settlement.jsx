import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FileSpreadsheet, FileText, Handshake, Plus, Search } from "lucide-react";
import { toast } from "sonner";
import { CompanyFilter, PageHead, StatCard, StatusPill, inr, useDownload, useHrmsCompanies } from "@/components/hrms/common";
import StaffPicker from "@/components/hrms/StaffPicker";
import SettlementDetail from "@/components/hrms/settlement/SettlementDetail";

const PRIV = ["admin", "super_admin", "company_admin", "hr", "senior_manager", "manager",
  "center_manager", "partner", "accountant"];
const CAN_INITIATE = ["admin", "super_admin", "company_admin", "hr", "accountant"];
const STATUSES = [["calculated", "Calculated"], ["hr_verified", "HR verified"], ["finance_verified", "Finance verified"],
  ["approved", "Management approved"], ["payment_processing", "Payment processing"], ["paid", "Paid"], ["closed", "Closed"]];

export default function Settlement() {
  const { user } = useAuth();
  const [sp, setSp] = useSearchParams();
  const { companies, companyId, setCompanyId, isSuper, ready } = useHrmsCompanies();
  const privileged = PRIV.includes(user?.role);
  const canInitiate = CAN_INITIATE.includes(user?.role);
  const [rows, setRows] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("all");
  const [openId, setOpenId] = useState(sp.get("open") || null);
  const [newOpen, setNewOpen] = useState(false);
  const [exits, setExits] = useState([]);
  const [staff, setStaff] = useState([]);
  const [form, setForm] = useState({ resignation_id: "", staff_id: null, remarks: "" });
  const [busy, setBusy] = useState(false);
  const download = useDownload();

  const params = {
    company_id: privileged ? companyId || undefined : undefined,
    mine: privileged ? undefined : "true",
    status: status === "all" ? undefined : status,
    q: q.trim() || undefined,
  };

  const load = useCallback(async () => {
    if (!ready) return;
    setLoading(true);
    try {
      const r = await api.get("/hrms/settlements", { params });
      setRows(r.data || []);
    } catch (e) { toast.error(formatError(e)); setRows([]); }
    finally { setLoading(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId, ready, privileged, status, q]);
  useEffect(() => { const t = setTimeout(load, q ? 350 : 0); return () => clearTimeout(t); }, [load, q]);

  const loadShared = useCallback(async () => {
    if (!ready || !privileged) return;
    try {
      const [s, ex, st] = await Promise.all([
        api.get("/hrms/settlements/summary", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/resignations", { params: { company_id: companyId || undefined, limit: 300 } }),
        api.get("/hrms/reporting/options", { params: { company_id: companyId || undefined } }),
      ]);
      setSummary(s.data);
      setExits((ex.data || []).filter((r) => r.approved_lwd && !r.settlement_id
        && !["withdrawn", "rejected"].includes(r.status)));
      setStaff(st.data || []);
    } catch (e) { toast.error(formatError(e)); }
  }, [companyId, ready, privileged]);
  useEffect(() => { loadShared(); }, [loadShared]);

  const create = async () => {
    setBusy(true);
    try {
      const r = await api.post("/hrms/settlements", {
        resignation_id: form.resignation_id || null, staff_id: form.staff_id || null, remarks: form.remarks,
      });
      toast.success(`Settlement ${r.data.code} calculated`);
      setNewOpen(false); setForm({ resignation_id: "", staff_id: null, remarks: "" });
      setOpenId(r.data.id); load(); loadShared();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const closeDetail = () => {
    setOpenId(null);
    if (sp.get("open")) { sp.delete("open"); setSp(sp, { replace: true }); }
  };

  const company = companies.find((c) => c.id === companyId);

  return (
    <div className="p-4 md:p-6 space-y-5" data-testid="hrms-settlement-page">
      <PageHead icon={Handshake} title="Full & Final Settlement"
        subtitle="Dues and recovery computed from payroll, attendance, leave, advances, reimbursements and assets — verified, approved and paid once."
        testId="settlement-head">
        {privileged && (isSuper
          ? <CompanyFilter companies={companies} companyId={companyId} setCompanyId={setCompanyId} testId="settlement-company-filter" />
          : <span className="text-xs px-2 py-1 rounded-md" style={{ background: "var(--mod-soft)", color: "var(--mod)" }}
              data-testid="settlement-company-lock">{company?.name || "Your company"}</span>)}
        {canInitiate && (
          <Button className="brand-btn h-9" style={{ background: "var(--mod)" }} onClick={() => setNewOpen(true)}
            data-testid="settlement-new-btn"><Plus size={15} /> Initiate Settlement</Button>
        )}
      </PageHead>

      {privileged && (
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          <StatCard label="Settlements" value={summary?.total} hint="in scope" testId="fnf-stat-total" />
          <StatCard label="In progress" value={summary?.pending} hint="not yet paid"
            onClick={() => setStatus("calculated")} testId="fnf-stat-pending" />
          <StatCard label="Awaiting approval" value={summary?.pending_approval} hint="verification done"
            onClick={() => setStatus("finance_verified")} testId="fnf-stat-approval" />
          <StatCard label="Outstanding" value={inr(summary?.outstanding_amount)} hint="payable to employees" testId="fnf-stat-outstanding" />
          <StatCard label="Paid this month" value={inr(summary?.paid_this_month)} hint="against bank references" testId="fnf-stat-paid" />
        </div>
      )}

      <div className="swiss-card p-3 flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={14} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search employee / code…"
            className="pl-8 h-9" data-testid="settlement-search" />
        </div>
        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger className="w-[200px] h-9" data-testid="settlement-status-filter"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All stages</SelectItem>
            {STATUSES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
          </SelectContent>
        </Select>
        {privileged && (
          <>
            <Button variant="outline" className="h-9" data-testid="settlement-export-xlsx"
              onClick={() => download("/hrms/settlements/export.xlsx", "settlements.xlsx", params)}>
              <FileSpreadsheet size={15} /> Excel
            </Button>
            <Button variant="outline" className="h-9" data-testid="settlement-export-pdf"
              onClick={() => download("/hrms/settlements/export.pdf", "settlements.pdf", params)}>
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
              <TableHead>LWD</TableHead>
              <TableHead className="text-right">Gross</TableHead>
              <TableHead className="text-right">Deductions</TableHead>
              <TableHead className="text-right">Net payable</TableHead>
              <TableHead className="text-right">Outstanding</TableHead>
              <TableHead>Stage</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && <TableRow><TableCell colSpan={8} className="text-center py-8 text-sm text-[var(--muted)]">Loading…</TableCell></TableRow>}
            {!loading && rows.length === 0 && (
              <TableRow><TableCell colSpan={8} className="text-center py-10" data-testid="settlement-empty">
                <Handshake size={22} className="mx-auto mb-2 opacity-40" />
                <div className="text-sm font-medium">No settlement yet</div>
                <div className="text-xs text-[var(--muted)]">Approve a separation first, then initiate the Full &amp; Final from here or from the exit record.</div>
              </TableCell></TableRow>
            )}
            {!loading && rows.map((r) => (
              <TableRow key={r.id} className="cursor-pointer hover:bg-[var(--mod-soft)]"
                onClick={() => setOpenId(r.id)} data-testid={`settlement-row-${r.id}`}>
                <TableCell className="font-mono text-xs">{r.code}</TableCell>
                <TableCell className="font-medium">{r.staff_name}
                  <div className="text-[11px] text-[var(--muted)]">{r.employee_code || ""}</div></TableCell>
                <TableCell className="text-sm">{(r.computed || {}).basis?.last_working_day || "—"}</TableCell>
                <TableCell className="text-right">{inr(r.effective?.gross)}</TableCell>
                <TableCell className="text-right">{inr(r.effective?.total_deductions)}</TableCell>
                <TableCell className="text-right font-medium" style={{ color: "var(--mod)" }}>{inr(r.net_payable)}</TableCell>
                <TableCell className="text-right">{inr(r.outstanding)}</TableCell>
                <TableCell><StatusPill status={r.status} label={r.status_label} /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      {openId && <SettlementDetail id={openId} onClose={closeDetail} onChanged={() => { load(); loadShared(); }} />}

      <Dialog open={newOpen} onOpenChange={setNewOpen}>
        <DialogContent className="max-w-lg" data-testid="settlement-new-dialog">
          <DialogHeader><DialogTitle>Initiate Full &amp; Final Settlement</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <div>
              <Label>Approved separation</Label>
              <Select value={form.resignation_id || "none"}
                onValueChange={(v) => setForm({ ...form, resignation_id: v === "none" ? "" : v, staff_id: null })}>
                <SelectTrigger className="h-9" data-testid="settlement-exit-select"><SelectValue placeholder="Select" /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">Not from a separation record</SelectItem>
                  {exits.map((e) => (
                    <SelectItem key={e.id} value={e.id}>{e.code} · {e.staff_name} · LWD {e.approved_lwd}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {exits.length === 0 && (
                <p className="text-[11px] text-[var(--muted)] mt-1">
                  No approved separation is pending settlement — approve the last working day on the exit record first.
                </p>
              )}
            </div>
            {!form.resignation_id && (
              <div>
                <Label>or employee with an exit date</Label>
                <StaffPicker staff={staff} value={form.staff_id} onChange={(v) => setForm({ ...form, staff_id: v })}
                  testId="settlement-staff-picker" />
              </div>
            )}
            <div><Label>Remarks</Label>
              <Input value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })}
                data-testid="settlement-remarks-input" /></div>
            <p className="text-[11px] text-[var(--muted)]">
              Dues are computed live from unpaid payroll, attendance, leave balance, approved reimbursements, advances,
              gratuity and the company policy — already-paid amounts are never included twice.
            </p>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setNewOpen(false)}>Cancel</Button>
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy} onClick={create}
              data-testid="settlement-create-btn">{busy ? "Calculating…" : "Calculate settlement"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
