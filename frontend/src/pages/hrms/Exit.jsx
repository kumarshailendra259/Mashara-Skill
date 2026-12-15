import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DoorOpen, FileSpreadsheet, FileText, Plus, Search } from "lucide-react";
import { toast } from "sonner";
import { CompanyFilter, PageHead, StatCard, StatusPill, useDownload, useHrmsCompanies } from "@/components/hrms/common";
import StaffPicker from "@/components/hrms/StaffPicker";
import ExitDetail from "@/components/hrms/exit/ExitDetail";

const HR_READ = ["admin", "super_admin", "company_admin", "hr", "senior_manager", "manager",
  "center_manager", "partner", "accountant"];
const HR_WRITE = ["admin", "super_admin", "company_admin", "hr"];
const TYPES = [["resignation", "Resignation"], ["termination", "Termination"], ["retirement", "Retirement"],
  ["contract_completion", "Contract completion"], ["other", "Other"]];
const STATUSES = [["submitted", "Submitted"], ["manager_review", "Manager review"], ["hr_review", "HR review"],
  ["management_approval", "Management approval"], ["notice_period", "Notice period"], ["handover", "Handover"],
  ["clearance", "Clearance"], ["exit_interview", "Exit interview"],
  ["settlement_initiated", "Settlement initiated"], ["completed", "Completed"]];

export default function Exit() {
  const { user } = useAuth();
  const { companies, companyId, setCompanyId, isSuper, ready } = useHrmsCompanies();
  const isHr = HR_READ.includes(user?.role);
  const canManage = HR_WRITE.includes(user?.role);
  const [tab, setTab] = useState(isHr ? "register" : "mine");
  const [rows, setRows] = useState([]);
  const [summary, setSummary] = useState(null);
  const [staff, setStaff] = useState([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("all");
  const [openId, setOpenId] = useState(null);
  const [newOpen, setNewOpen] = useState(false);
  const [form, setForm] = useState({ staff_id: null, separation_type: "resignation", reason: "",
    reason_category: "", proposed_lwd: "", remarks: "" });
  const [busy, setBusy] = useState(false);
  const download = useDownload();

  const params = {
    company_id: tab === "register" ? companyId || undefined : undefined,
    mine: tab === "register" ? undefined : tab === "mine" ? "true" : "team",
    status: status === "all" ? undefined : status,
    q: q.trim() || undefined,
  };

  const load = useCallback(async () => {
    if (!ready) return;
    setLoading(true);
    try {
      const r = await api.get("/hrms/resignations", { params });
      setRows(r.data || []);
    } catch (e) { toast.error(formatError(e)); setRows([]); }
    finally { setLoading(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId, ready, tab, status, q]);
  useEffect(() => { const t = setTimeout(load, q ? 350 : 0); return () => clearTimeout(t); }, [load, q]);

  const loadShared = useCallback(async () => {
    if (!ready || !isHr) return;
    try {
      const [s, st] = await Promise.all([
        api.get("/hrms/resignations/summary", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/reporting/options", { params: { company_id: companyId || undefined } }),
      ]);
      setSummary(s.data); setStaff(st.data || []);
    } catch (e) { toast.error(formatError(e)); }
  }, [companyId, ready, isHr]);
  useEffect(() => { loadShared(); }, [loadShared]);

  const submit = async () => {
    if (!form.reason || form.reason.trim().length < 3 || !form.proposed_lwd) {
      toast.error("Reason and proposed last working day are required"); return;
    }
    setBusy(true);
    try {
      await api.post("/hrms/resignations", { ...form, staff_id: form.staff_id || null });
      toast.success("Separation request submitted");
      setNewOpen(false);
      setForm({ staff_id: null, separation_type: "resignation", reason: "", reason_category: "", proposed_lwd: "", remarks: "" });
      load(); loadShared();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const company = companies.find((c) => c.id === companyId);

  return (
    <div className="p-4 md:p-6 space-y-5" data-testid="hrms-exit-page">
      <PageHead icon={DoorOpen} title="Resignation & Exit Management"
        subtitle="Separation request, approvals, notice period, handover, clearance and exit interview — right up to the Full & Final."
        testId="exit-head">
        {isHr && (isSuper
          ? <CompanyFilter companies={companies} companyId={companyId} setCompanyId={setCompanyId} testId="exit-company-filter" />
          : <span className="text-xs px-2 py-1 rounded-md" style={{ background: "var(--mod-soft)", color: "var(--mod)" }}
              data-testid="exit-company-lock">{company?.name || "Your company"}</span>)}
        <Button className="brand-btn h-9" style={{ background: "var(--mod)" }}
          onClick={() => setNewOpen(true)} data-testid="exit-new-btn">
          <Plus size={15} /> New Separation
        </Button>
      </PageHead>

      {isHr && (
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          <StatCard label="Separations" value={summary?.total} hint="in scope" testId="exit-stat-total" />
          <StatCard label="Awaiting approval" value={summary?.pending_approval} hint="HR / management"
            onClick={() => setStatus("management_approval")} testId="exit-stat-approval" />
          <StatCard label="Serving notice" value={summary?.serving_notice} hint="notice to clearance"
            onClick={() => setStatus("notice_period")} testId="exit-stat-notice" />
          <StatCard label="Pending clearance" value={summary?.pending_clearance} hint="departments to sign off"
            onClick={() => setStatus("clearance")} testId="exit-stat-clearance" />
          <StatCard label="Exits this month" value={summary?.exits_this_month} hint="approved LWD" testId="exit-stat-month" />
        </div>
      )}

      <Tabs value={tab} onValueChange={setTab} className="w-full">
        <TabsList data-testid="exit-tabs">
          {isHr && <TabsTrigger value="register" data-testid="tab-exit-register">Exit Register</TabsTrigger>}
          <TabsTrigger value="mine" data-testid="tab-exit-mine">My Request</TabsTrigger>
          <TabsTrigger value="team" data-testid="tab-exit-team">My Team</TabsTrigger>
        </TabsList>

        <TabsContent value={tab} className="mt-4 space-y-4">
          <div className="swiss-card p-3 flex flex-wrap items-center gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Search size={14} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search employee / code…"
                className="pl-8 h-9" data-testid="exit-search" />
            </div>
            <Select value={status} onValueChange={setStatus}>
              <SelectTrigger className="w-[200px] h-9" data-testid="exit-status-filter"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All stages</SelectItem>
                {STATUSES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
              </SelectContent>
            </Select>
            {tab === "register" && (
              <>
                <Button variant="outline" className="h-9" data-testid="exit-export-xlsx"
                  onClick={() => download("/hrms/resignations/export.xlsx", "exits.xlsx", params)}>
                  <FileSpreadsheet size={15} /> Excel
                </Button>
                <Button variant="outline" className="h-9" data-testid="exit-export-pdf"
                  onClick={() => download("/hrms/resignations/export.pdf", "exits.pdf", params)}>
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
                  <TableHead>Type</TableHead>
                  <TableHead>Submitted</TableHead>
                  <TableHead>Approved LWD</TableHead>
                  <TableHead className="text-right">Shortfall</TableHead>
                  <TableHead>Clearance</TableHead>
                  <TableHead>Stage</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {loading && <TableRow><TableCell colSpan={8} className="text-center py-8 text-sm text-[var(--muted)]">Loading…</TableCell></TableRow>}
                {!loading && rows.length === 0 && (
                  <TableRow><TableCell colSpan={8} className="text-center py-10" data-testid="exit-empty">
                    <DoorOpen size={22} className="mx-auto mb-2 opacity-40" />
                    <div className="text-sm font-medium">No separation record here</div>
                    <div className="text-xs text-[var(--muted)]">Every resignation, termination and retirement is tracked from this screen.</div>
                  </TableCell></TableRow>
                )}
                {!loading && rows.map((r) => (
                  <TableRow key={r.id} className="cursor-pointer hover:bg-[var(--mod-soft)]"
                    onClick={() => setOpenId(r.id)} data-testid={`exit-row-${r.id}`}>
                    <TableCell className="font-mono text-xs">{r.code}</TableCell>
                    <TableCell className="font-medium">{r.staff_name}
                      <div className="text-[11px] text-[var(--muted)]">{r.employee_code || ""}</div></TableCell>
                    <TableCell className="capitalize text-sm">{String(r.separation_type || "").replace(/_/g, " ")}</TableCell>
                    <TableCell className="text-sm">{r.submitted_date || "—"}</TableCell>
                    <TableCell className="text-sm">{r.approved_lwd || r.proposed_lwd || "—"}</TableCell>
                    <TableCell className="text-right text-sm">{r.notice_shortfall_days || 0}</TableCell>
                    <TableCell className="text-sm">{r.clearance_done}/{r.clearance_total}</TableCell>
                    <TableCell><StatusPill status={r.status} label={r.status_label} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>
      </Tabs>

      {openId && (
        <ExitDetail id={openId} staff={staff} onClose={() => setOpenId(null)}
          onChanged={() => { load(); loadShared(); }} />
      )}

      <Dialog open={newOpen} onOpenChange={setNewOpen}>
        <DialogContent className="max-w-lg" data-testid="exit-new-dialog">
          <DialogHeader><DialogTitle>New Separation Request</DialogTitle></DialogHeader>
          <div className="space-y-3">
            {canManage && (
              <div>
                <Label>Employee (leave empty to file your own)</Label>
                <StaffPicker staff={staff} value={form.staff_id} onChange={(v) => setForm({ ...form, staff_id: v })}
                  testId="exit-staff-picker" />
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Separation type</Label>
                <Select value={form.separation_type} onValueChange={(v) => setForm({ ...form, separation_type: v })}>
                  <SelectTrigger className="h-9" data-testid="exit-type-select"><SelectValue /></SelectTrigger>
                  <SelectContent>{TYPES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent>
                </Select></div>
              <div><Label>Proposed last working day *</Label>
                <Input type="date" value={form.proposed_lwd}
                  onChange={(e) => setForm({ ...form, proposed_lwd: e.target.value })} data-testid="exit-lwd-input" /></div>
            </div>
            <div><Label>Reason category</Label>
              <Input value={form.reason_category} onChange={(e) => setForm({ ...form, reason_category: e.target.value })}
                placeholder="Higher studies, better opportunity, personal…" data-testid="exit-reason-category" /></div>
            <div><Label>Reason *</Label>
              <Textarea rows={3} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })}
                data-testid="exit-reason-input" /></div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setNewOpen(false)}>Cancel</Button>
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy} onClick={submit}
              data-testid="exit-submit-btn">{busy ? "Submitting…" : "Submit request"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
