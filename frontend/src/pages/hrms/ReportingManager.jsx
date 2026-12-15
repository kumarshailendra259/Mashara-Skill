import React, { useCallback, useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  ChevronDown, ChevronRight, FileSpreadsheet, FileText, History, Network, Pencil, Search, UserCog, Users,
} from "lucide-react";
import { toast } from "sonner";
import { CompanyFilter, PageHead, StatCard, useDownload, useHrmsCompanies } from "@/components/hrms/common";
import {
  BulkReportingDialog, DelegationDialog, ReportingEditDialog, ReportingHistoryDialog,
} from "@/components/hrms/ReportingDialogs";

// Reporting tree flattened into rows (no recursive component).
const flattenTeam = (roots, expanded) => {
  const out = [];
  const stack = [...roots].reverse().map((n) => ({ node: n, depth: 0 }));
  while (stack.length) {
    const { node, depth } = stack.pop();
    const open = expanded.has(node.id);
    out.push({ node, depth, open });
    if (open) [...(node.children || [])].reverse().forEach((k) => stack.push({ node: k, depth: depth + 1 }));
  }
  return out;
};

const TreeRow = ({ node, depth, open, onToggle }) => {
  const kids = node.children || [];
  return (
    <div className="flex items-center gap-2 py-1" style={{ paddingLeft: depth * 22 }}
      data-testid={`rep-node-${node.id}`}>
      <button type="button" onClick={() => onToggle(node.id)}
        className={`h-5 w-5 flex items-center justify-center rounded ${kids.length ? "hover:bg-[var(--mod-soft)]" : "opacity-0"}`}
        disabled={!kids.length} data-testid={`rep-toggle-${node.id}`}>
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
      </button>
      <span className="h-2 w-2 rounded-full" style={{ background: "var(--mod)" }} />
      <span className="text-sm font-medium">{node.name}</span>
      <span className="text-[11px] text-[var(--muted)]">
        {[node.employee_code, node.designation, node.department].filter(Boolean).join(" · ")}
      </span>
      {kids.length > 0 && (
        <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ background: "var(--mod-soft)", color: "var(--mod)" }}>
          {kids.length} direct
        </span>
      )}
    </div>
  );
};

export default function ReportingManager() {
  const { user } = useAuth();
  const { companies, companyId, setCompanyId, isSuper, ready } = useHrmsCompanies();
  const canManage = ["admin", "super_admin", "company_admin", "hr"].includes(user?.role);
  const download = useDownload();

  const [rows, setRows] = useState([]);
  const [staff, setStaff] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [summary, setSummary] = useState(null);
  const [chart, setChart] = useState({ roots: [] });
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [dept, setDept] = useState("all");
  const [onlyUnmapped, setOnlyUnmapped] = useState(false);
  const [selected, setSelected] = useState([]);
  const [editing, setEditing] = useState(null);
  const [history, setHistory] = useState(null);
  const [delegating, setDelegating] = useState(null);
  const [bulkOpen, setBulkOpen] = useState(false);
  const [expanded, setExpanded] = useState(new Set());
  const toggleNode = (id) => setExpanded((prev) => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });

  const load = useCallback(async () => {
    if (!ready) return;
    setLoading(true);
    try {
      const [r, s, sm, dp, ch] = await Promise.all([
        api.get("/hrms/reporting", { params: { company_id: companyId || undefined, unmapped: onlyUnmapped ? "true" : undefined } }),
        api.get("/hrms/reporting/options", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/reporting/summary", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/departments", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/reporting/chart", { params: { company_id: companyId || undefined } }),
      ]);
      setRows(r.data || []); setStaff(s.data || []); setSummary(sm.data);
      setDepartments(dp.data || []); setChart(ch.data || { roots: [] });
      setExpanded(new Set((ch.data?.roots || []).map((n) => n.id)));
      setSelected([]);
    } catch (e) { toast.error(formatError(e)); }
    finally { setLoading(false); }
  }, [companyId, onlyUnmapped, ready]);
  useEffect(() => { load(); }, [load]);

  const filtered = useMemo(() => rows.filter((r) => {
    if (dept !== "all" && (r.department_id || "none") !== dept) return false;
    if (q.trim()) {
      const hay = `${r.name} ${r.employee_code || ""} ${r.designation || ""} ${r.reports_to_id_name || ""}`.toLowerCase();
      if (!hay.includes(q.trim().toLowerCase())) return false;
    }
    return true;
  }), [rows, q, dept]);

  const allChecked = filtered.length > 0 && selected.length === filtered.length;
  const company = companies.find((c) => c.id === companyId);

  return (
    <div className="p-4 md:p-6 space-y-5" data-testid="hrms-reporting-page">
      <PageHead icon={UserCog} title="Reporting Manager"
        subtitle="Primary, secondary, functional and escalation reporting — used by every approval workflow."
        testId="reporting-head">
        {isSuper
          ? <CompanyFilter companies={companies} companyId={companyId} setCompanyId={setCompanyId} />
          : <span className="text-xs px-2 py-1 rounded-md" style={{ background: "var(--mod-soft)", color: "var(--mod)" }}
              data-testid="reporting-company-lock">{company?.name || "Your company"}</span>}
      </PageHead>

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <StatCard label="Employees" value={summary?.employees} testId="rep-stat-employees" />
        <StatCard label="Mapped" value={summary?.mapped} hint="have a primary manager" testId="rep-stat-mapped" />
        <StatCard label="Not mapped" value={summary?.unmapped} hint="click to filter"
          onClick={() => setOnlyUnmapped(true)} testId="rep-stat-unmapped" />
        <StatCard label="Managers" value={summary?.managers} testId="rep-stat-managers" />
        <StatCard label="Active delegations" value={summary?.delegations_active} testId="rep-stat-delegations" />
      </div>

      <Tabs defaultValue="list" className="w-full">
        <TabsList data-testid="reporting-tabs">
          <TabsTrigger value="list" data-testid="tab-reporting-list">Employee Mapping</TabsTrigger>
          <TabsTrigger value="chart" data-testid="tab-reporting-chart">Reporting Chart</TabsTrigger>
        </TabsList>

        <TabsContent value="list" className="space-y-4 mt-4">
          <div className="swiss-card p-3 flex flex-wrap items-center gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Search size={14} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search employee / code / manager…"
                className="pl-8 h-9" data-testid="reporting-search" />
            </div>
            <Select value={dept} onValueChange={setDept}>
              <SelectTrigger className="w-[190px] h-9" data-testid="reporting-dept-filter"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All departments</SelectItem>
                <SelectItem value="none">No department</SelectItem>
                {departments.map((dp) => <SelectItem key={dp.id} value={dp.id}>{dp.name}</SelectItem>)}
              </SelectContent>
            </Select>
            <Select value={onlyUnmapped ? "unmapped" : "all"} onValueChange={(v) => setOnlyUnmapped(v === "unmapped")}>
              <SelectTrigger className="w-[170px] h-9" data-testid="reporting-mapped-filter"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All employees</SelectItem>
                <SelectItem value="unmapped">Not mapped only</SelectItem>
              </SelectContent>
            </Select>
            <Button variant="outline" className="h-9"
              onClick={() => download("/hrms/reporting/export.xlsx", "reporting-hierarchy.xlsx", { company_id: companyId })}
              data-testid="reporting-export-xlsx"><FileSpreadsheet size={15} /> Excel</Button>
            <Button variant="outline" className="h-9"
              onClick={() => download("/hrms/reporting/export.pdf", "reporting-hierarchy.pdf", { company_id: companyId })}
              data-testid="reporting-export-pdf"><FileText size={15} /> PDF</Button>
            {canManage && (
              <Button className="brand-btn h-9" style={{ background: "var(--mod)" }} disabled={!selected.length}
                onClick={() => setBulkOpen(true)} data-testid="reporting-bulk-btn">
                <Users size={15} /> Bulk map{selected.length ? ` (${selected.length})` : ""}
              </Button>
            )}
          </div>

          <div className="swiss-card overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  {canManage && (
                    <TableHead className="w-8">
                      <Checkbox checked={allChecked} data-testid="reporting-select-all"
                        onCheckedChange={(v) => setSelected(v ? filtered.map((r) => r.id) : [])} />
                    </TableHead>
                  )}
                  <TableHead>Employee</TableHead>
                  <TableHead>Designation</TableHead>
                  <TableHead>Department</TableHead>
                  <TableHead>Primary Manager</TableHead>
                  <TableHead>Secondary</TableHead>
                  <TableHead>Escalation</TableHead>
                  <TableHead>Delegation</TableHead>
                  {canManage && <TableHead className="text-right">Actions</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {loading && <TableRow><TableCell colSpan={9} className="text-center py-8 text-sm text-[var(--muted)]">Loading…</TableCell></TableRow>}
                {!loading && filtered.length === 0 && (
                  <TableRow><TableCell colSpan={9} className="text-center py-10" data-testid="reporting-empty">
                    <UserCog size={22} className="mx-auto mb-2 opacity-40" />
                    <div className="text-sm font-medium">No employees match this filter</div>
                  </TableCell></TableRow>
                )}
                {!loading && filtered.map((r) => (
                  <TableRow key={r.id} data-testid={`reporting-row-${r.id}`}>
                    {canManage && (
                      <TableCell>
                        <Checkbox checked={selected.includes(r.id)} data-testid={`reporting-select-${r.id}`}
                          onCheckedChange={(v) => setSelected((s) => v ? [...s, r.id] : s.filter((x) => x !== r.id))} />
                      </TableCell>
                    )}
                    <TableCell>
                      <div className="font-medium text-sm">{r.name}</div>
                      <div className="text-[11px] text-[var(--muted)] font-mono">{r.employee_code || "—"}</div>
                    </TableCell>
                    <TableCell className="text-sm">{r.designation || "—"}</TableCell>
                    <TableCell className="text-sm">{r.department_name || "—"}</TableCell>
                    <TableCell className="text-sm">
                      {r.reports_to_id_name || <span className="text-amber-600">Not mapped</span>}
                    </TableCell>
                    <TableCell className="text-sm">{r.secondary_reports_to_id_name || "—"}</TableCell>
                    <TableCell className="text-sm">{r.escalation_staff_id_name || "—"}</TableCell>
                    <TableCell className="text-sm">
                      {r.delegation_active
                        ? <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200">
                            → {r.delegate_to_name}
                          </span>
                        : "—"}
                    </TableCell>
                    {canManage && (
                      <TableCell className="text-right whitespace-nowrap">
                        <Button size="sm" variant="ghost" onClick={() => setEditing(r)} data-testid={`reporting-edit-${r.id}`}><Pencil size={14} /></Button>
                        <Button size="sm" variant="ghost" onClick={() => setHistory(r)} data-testid={`reporting-history-${r.id}`}><History size={14} /></Button>
                        <Button size="sm" variant="ghost" onClick={() => setDelegating(r)} data-testid={`reporting-delegate-${r.id}`}><Network size={14} /></Button>
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>

        <TabsContent value="chart" className="mt-4">
          <div className="swiss-card p-4" data-testid="reporting-chart">
            {chart.roots?.length === 0
              ? <div className="py-10 text-center text-sm text-[var(--muted)]">No hierarchy mapped yet</div>
              : flattenTeam(chart.roots, expanded).map(({ node, depth, open }) => (
                <TreeRow key={node.id} node={node} depth={depth} open={open} onToggle={toggleNode} />
              ))}
          </div>
        </TabsContent>
      </Tabs>

      <ReportingEditDialog row={editing} staff={staff} open={!!editing}
        onClose={() => setEditing(null)} onSaved={load} />
      <ReportingHistoryDialog staffId={history?.id} name={history?.name} open={!!history}
        onClose={() => setHistory(null)} />
      <DelegationDialog row={delegating} staff={staff} open={!!delegating}
        onClose={() => setDelegating(null)} onSaved={load} />
      <BulkReportingDialog ids={selected} staff={staff} open={bulkOpen}
        onClose={() => setBulkOpen(false)} onSaved={load} />
    </div>
  );
}
