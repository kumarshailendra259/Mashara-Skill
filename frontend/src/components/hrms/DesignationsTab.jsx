import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Award, FileSpreadsheet, FileText, Pencil, Plus, Search, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";
import { StatusBadge, useDownload } from "@/components/hrms/common";

const EMPTY = { name: "", department_id: null, grade: "", level: 1, reports_to_designation_id: null, responsibilities: "", active: true };

export const DesignationsTab = ({ companyId, ready, departments, canManage, onChanged }) => {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [dept, setDept] = useState("all");
  const [status, setStatus] = useState("all");
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [reassign, setReassign] = useState(null);
  const [reassignTo, setReassignTo] = useState("none");
  const [saving, setSaving] = useState(false);
  const fileRef = useRef(null);
  const download = useDownload();

  const load = useCallback(async () => {
    if (!ready) return;
    setLoading(true);
    try {
      const r = await api.get("/hrms/designations", { params: { company_id: companyId || undefined } });
      setRows(r.data || []);
    } catch (e) { toast.error(formatError(e)); setRows([]); }
    finally { setLoading(false); }
  }, [companyId, ready]);
  useEffect(() => { load(); }, [load]);

  const filtered = useMemo(() => rows.filter((r) => {
    if (dept !== "all" && (r.department_id || "none") !== dept) return false;
    if (status === "active" && !r.active) return false;
    if (status === "inactive" && r.active) return false;
    if (q.trim()) {
      const hay = `${r.name} ${r.code || ""} ${r.grade || ""} ${r.department_name || ""}`.toLowerCase();
      if (!hay.includes(q.trim().toLowerCase())) return false;
    }
    return true;
  }), [rows, q, dept, status]);

  const save = async () => {
    if (!form.name || form.name.trim().length < 2) { toast.error("Designation name is required"); return; }
    setSaving(true);
    try {
      const payload = { ...form, company_id: companyId, level: Number(form.level) || 1 };
      if (editing) await api.put(`/hrms/designations/${editing.id}`, payload);
      else await api.post("/hrms/designations", payload);
      toast.success(editing ? "Designation updated" : "Designation created");
      setOpen(false); setEditing(null); setForm(EMPTY); load(); onChanged?.();
    } catch (e) { toast.error(formatError(e)); }
    finally { setSaving(false); }
  };

  const remove = async (row) => {
    try {
      await api.delete(`/hrms/designations/${row.id}`);
      toast.success("Designation deleted");
      load(); onChanged?.();
    } catch (e) {
      const msg = formatError(e);
      toast.error(msg);
      if (String(msg).includes("In use")) { setReassign(row); setReassignTo("none"); }
    }
  };

  const doReassign = async () => {
    try {
      const r = await api.post(`/hrms/designations/${reassign.id}/reassign`,
        { to_id: reassignTo === "none" ? null : reassignTo, deactivate: true });
      toast.success(`${r.data.moved} employee(s) moved · designation deactivated`);
      setReassign(null); load(); onChanged?.();
    } catch (e) { toast.error(formatError(e)); }
  };

  const importFile = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const r = await api.post("/hrms/designations/import", fd,
        { params: { company_id: companyId }, headers: { "Content-Type": "multipart/form-data" } });
      toast.success(`${r.data.created} created · ${r.data.skipped_existing} already existed`);
      (r.data.errors || []).slice(0, 3).forEach((m) => toast.error(m));
      load(); onChanged?.();
    } catch (err) { toast.error(formatError(err)); }
    finally { if (fileRef.current) fileRef.current.value = ""; }
  };

  return (
    <div className="space-y-4" data-testid="designations-tab">
      <div className="swiss-card p-3 flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={14} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search designation / grade…"
            className="pl-8 h-9" data-testid="desig-search" />
        </div>
        <Select value={dept} onValueChange={setDept}>
          <SelectTrigger className="w-[190px] h-9" data-testid="desig-dept-filter"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All departments</SelectItem>
            <SelectItem value="none">No department</SelectItem>
            {departments.map((dp) => <SelectItem key={dp.id} value={dp.id}>{dp.name}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger className="w-[140px] h-9" data-testid="desig-status-filter"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All status</SelectItem>
            <SelectItem value="active">Active</SelectItem>
            <SelectItem value="inactive">Inactive</SelectItem>
          </SelectContent>
        </Select>
        <Button variant="outline" className="h-9" onClick={() => download("/hrms/designations/export.xlsx", "designations.xlsx", { company_id: companyId })} data-testid="desig-export-xlsx">
          <FileSpreadsheet size={15} /> Excel
        </Button>
        <Button variant="outline" className="h-9" onClick={() => download("/hrms/designations/export.pdf", "designations.pdf", { company_id: companyId })} data-testid="desig-export-pdf">
          <FileText size={15} /> PDF
        </Button>
        {canManage && (
          <>
            <input type="file" ref={fileRef} accept=".csv,.xlsx" className="hidden" onChange={importFile} data-testid="desig-import-input" />
            <Button variant="outline" className="h-9" onClick={() => fileRef.current?.click()} data-testid="desig-import-btn">
              <Upload size={15} /> Import
            </Button>
            <Button className="brand-btn h-9" style={{ background: "var(--mod)" }}
              onClick={() => { setEditing(null); setForm(EMPTY); setOpen(true); }} data-testid="desig-add-btn">
              <Plus size={15} /> Add Designation
            </Button>
          </>
        )}
      </div>

      <div className="swiss-card overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Code</TableHead>
              <TableHead>Designation</TableHead>
              <TableHead>Department</TableHead>
              <TableHead>Grade</TableHead>
              <TableHead className="text-right">Level</TableHead>
              <TableHead>Reports To</TableHead>
              <TableHead className="text-right">Employees</TableHead>
              <TableHead>Status</TableHead>
              {canManage && <TableHead className="text-right">Actions</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && <TableRow><TableCell colSpan={9} className="text-center py-8 text-sm text-[var(--muted)]">Loading…</TableCell></TableRow>}
            {!loading && filtered.length === 0 && (
              <TableRow><TableCell colSpan={9} className="text-center py-10" data-testid="desig-empty">
                <Award size={22} className="mx-auto mb-2 opacity-40" />
                <div className="text-sm font-medium">No designations yet</div>
                <div className="text-xs text-[var(--muted)]">Create a department first, then add its designations.</div>
              </TableCell></TableRow>
            )}
            {!loading && filtered.map((r) => (
              <TableRow key={r.id} data-testid={`desig-row-${r.id}`}>
                <TableCell className="font-mono text-xs">{r.code}</TableCell>
                <TableCell className="font-medium">{r.name}</TableCell>
                <TableCell className="text-sm">{r.department_name || "—"}</TableCell>
                <TableCell className="text-sm">{r.grade || "—"}</TableCell>
                <TableCell className="text-right">{r.level}</TableCell>
                <TableCell className="text-sm">{r.reports_to_name || "—"}</TableCell>
                <TableCell className="text-right font-medium">{r.employee_count}</TableCell>
                <TableCell><StatusBadge active={r.active !== false} /></TableCell>
                {canManage && (
                  <TableCell className="text-right whitespace-nowrap">
                    <Button size="sm" variant="ghost" onClick={() => {
                      setEditing(r);
                      setForm({ name: r.name, department_id: r.department_id || null, grade: r.grade || "",
                        level: r.level || 1, reports_to_designation_id: r.reports_to_designation_id || null,
                        responsibilities: r.responsibilities || "", active: r.active !== false });
                      setOpen(true);
                    }} data-testid={`desig-edit-${r.id}`}><Pencil size={14} /></Button>
                    <Button size="sm" variant="ghost" className="text-rose-600"
                      onClick={() => remove(r)} data-testid={`desig-delete-${r.id}`}><Trash2 size={14} /></Button>
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-lg" data-testid="desig-dialog">
          <DialogHeader><DialogTitle>{editing ? "Edit Designation" : "New Designation"}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <div>
              <Label>Designation Name *</Label>
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. Center Manager" data-testid="desig-name-input" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Department</Label>
                <Select value={form.department_id || "none"}
                  onValueChange={(v) => setForm({ ...form, department_id: v === "none" ? null : v })}>
                  <SelectTrigger className="h-9" data-testid="desig-dept-select"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">No department</SelectItem>
                    {departments.map((dp) => <SelectItem key={dp.id} value={dp.id}>{dp.name}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>Grade</Label>
                <Input value={form.grade} onChange={(e) => setForm({ ...form, grade: e.target.value })}
                  placeholder="e.g. M2" data-testid="desig-grade-input" />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Hierarchy Level (1 = top)</Label>
                <Input type="number" min={1} max={20} value={form.level}
                  onChange={(e) => setForm({ ...form, level: e.target.value })} data-testid="desig-level-input" />
              </div>
              <div>
                <Label>Reports To (designation)</Label>
                <Select value={form.reports_to_designation_id || "none"}
                  onValueChange={(v) => setForm({ ...form, reports_to_designation_id: v === "none" ? null : v })}>
                  <SelectTrigger className="h-9" data-testid="desig-reports-select"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">None</SelectItem>
                    {rows.filter((r) => r.id !== editing?.id).map((r) => <SelectItem key={r.id} value={r.id}>{r.name}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div>
              <Label>Job Responsibilities</Label>
              <Textarea rows={3} value={form.responsibilities}
                onChange={(e) => setForm({ ...form, responsibilities: e.target.value })} data-testid="desig-resp-input" />
            </div>
            <div className="flex items-center gap-2">
              <Switch checked={form.active} onCheckedChange={(v) => setForm({ ...form, active: v })} data-testid="desig-active-switch" />
              <span className="text-sm">Active</span>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={saving}
              onClick={save} data-testid="desig-save-btn">{saving ? "Saving…" : "Save"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!reassign} onOpenChange={(v) => !v && setReassign(null)}>
        <DialogContent className="max-w-md" data-testid="desig-reassign-dialog">
          <DialogHeader><DialogTitle>Reassign “{reassign?.name}”</DialogTitle></DialogHeader>
          <p className="text-sm text-[var(--muted)]">
            {reassign?.employee_count} employee(s) hold this designation. Move them to another one; this
            designation will then be deactivated.
          </p>
          <Select value={reassignTo} onValueChange={setReassignTo}>
            <SelectTrigger className="h-9" data-testid="desig-reassign-target"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="none">Clear designation mapping</SelectItem>
              {rows.filter((r) => r.id !== reassign?.id && r.active !== false)
                .map((r) => <SelectItem key={r.id} value={r.id}>{r.name}</SelectItem>)}
            </SelectContent>
          </Select>
          <DialogFooter>
            <Button variant="outline" onClick={() => setReassign(null)}>Cancel</Button>
            <Button className="brand-btn" style={{ background: "var(--mod)" }} onClick={doReassign}
              data-testid="desig-reassign-confirm">Reassign & Deactivate</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default DesignationsTab;
