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
import { FileSpreadsheet, FileText, Pencil, Plus, Search, Trash2, Upload, Users } from "lucide-react";
import { toast } from "sonner";
import { StaffPicker } from "@/components/hrms/StaffPicker";
import { StatusBadge, useDownload } from "@/components/hrms/common";

const EMPTY = { name: "", parent_department_id: null, head_staff_id: null, description: "", active: true };

export const DepartmentsTab = ({ companyId, ready, staff, canManage, onChanged }) => {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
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
      const r = await api.get("/hrms/departments", { params: { company_id: companyId || undefined } });
      setRows(r.data || []);
    } catch (e) { toast.error(formatError(e)); setRows([]); }
    finally { setLoading(false); }
  }, [companyId, ready]);
  useEffect(() => { load(); }, [load]);

  const filtered = useMemo(() => rows.filter((r) => {
    if (status === "active" && !r.active) return false;
    if (status === "inactive" && r.active) return false;
    if (q.trim()) {
      const hay = `${r.name} ${r.code || ""} ${r.head_name || ""}`.toLowerCase();
      if (!hay.includes(q.trim().toLowerCase())) return false;
    }
    return true;
  }), [rows, q, status]);

  const save = async () => {
    if (!form.name || form.name.trim().length < 2) { toast.error("Department name is required"); return; }
    setSaving(true);
    try {
      if (editing) await api.put(`/hrms/departments/${editing.id}`, { ...form, company_id: companyId });
      else await api.post("/hrms/departments", { ...form, company_id: companyId });
      toast.success(editing ? "Department updated" : "Department created");
      setOpen(false); setEditing(null); setForm(EMPTY);
      load(); onChanged?.();
    } catch (e) { toast.error(formatError(e)); }
    finally { setSaving(false); }
  };

  const remove = async (row) => {
    try {
      await api.delete(`/hrms/departments/${row.id}`);
      toast.success("Department deleted");
      load(); onChanged?.();
    } catch (e) {
      const msg = formatError(e);
      toast.error(msg);
      if (String(msg).includes("In use")) { setReassign(row); setReassignTo("none"); }
    }
  };

  const doReassign = async () => {
    try {
      const r = await api.post(`/hrms/departments/${reassign.id}/reassign`,
        { to_id: reassignTo === "none" ? null : reassignTo, deactivate: true });
      toast.success(`${r.data.moved} employee(s) moved · department deactivated`);
      setReassign(null); load(); onChanged?.();
    } catch (e) { toast.error(formatError(e)); }
  };

  const importFile = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const r = await api.post("/hrms/departments/import", fd,
        { params: { company_id: companyId }, headers: { "Content-Type": "multipart/form-data" } });
      toast.success(`${r.data.created} created · ${r.data.skipped_existing} already existed`);
      (r.data.errors || []).slice(0, 3).forEach((m) => toast.error(m));
      load(); onChanged?.();
    } catch (err) { toast.error(formatError(err)); }
    finally { if (fileRef.current) fileRef.current.value = ""; }
  };

  return (
    <div className="space-y-4" data-testid="departments-tab">
      <div className="swiss-card p-3 flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={14} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search department / code / head…"
            className="pl-8 h-9" data-testid="dept-search" />
        </div>
        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger className="w-[140px] h-9" data-testid="dept-status-filter"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All status</SelectItem>
            <SelectItem value="active">Active</SelectItem>
            <SelectItem value="inactive">Inactive</SelectItem>
          </SelectContent>
        </Select>
        <Button variant="outline" className="h-9" onClick={() => download("/hrms/departments/export.xlsx", "departments.xlsx", { company_id: companyId })} data-testid="dept-export-xlsx">
          <FileSpreadsheet size={15} /> Excel
        </Button>
        <Button variant="outline" className="h-9" onClick={() => download("/hrms/departments/export.pdf", "departments.pdf", { company_id: companyId })} data-testid="dept-export-pdf">
          <FileText size={15} /> PDF
        </Button>
        {canManage && (
          <>
            <input type="file" ref={fileRef} accept=".csv,.xlsx" className="hidden" onChange={importFile} data-testid="dept-import-input" />
            <Button variant="outline" className="h-9" onClick={() => fileRef.current?.click()} data-testid="dept-import-btn">
              <Upload size={15} /> Import
            </Button>
            <Button className="brand-btn h-9" style={{ background: "var(--mod)" }}
              onClick={() => { setEditing(null); setForm(EMPTY); setOpen(true); }} data-testid="dept-add-btn">
              <Plus size={15} /> Add Department
            </Button>
          </>
        )}
      </div>

      <div className="swiss-card overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Code</TableHead>
              <TableHead>Department</TableHead>
              <TableHead>Parent</TableHead>
              <TableHead>Department Head</TableHead>
              <TableHead className="text-right">Designations</TableHead>
              <TableHead className="text-right">Employees</TableHead>
              <TableHead>Status</TableHead>
              {canManage && <TableHead className="text-right">Actions</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && <TableRow><TableCell colSpan={8} className="text-center py-8 text-sm text-[var(--muted)]">Loading…</TableCell></TableRow>}
            {!loading && filtered.length === 0 && (
              <TableRow><TableCell colSpan={8} className="text-center py-10" data-testid="dept-empty">
                <Users size={22} className="mx-auto mb-2 opacity-40" />
                <div className="text-sm font-medium">No departments yet</div>
                <div className="text-xs text-[var(--muted)]">Add one, or import your existing list from Excel.</div>
              </TableCell></TableRow>
            )}
            {!loading && filtered.map((r) => (
              <TableRow key={r.id} data-testid={`dept-row-${r.id}`}>
                <TableCell className="font-mono text-xs">{r.code}</TableCell>
                <TableCell className="font-medium">{r.name}</TableCell>
                <TableCell className="text-sm">{r.parent_name || "—"}</TableCell>
                <TableCell className="text-sm">{r.head_name || "—"}</TableCell>
                <TableCell className="text-right">{r.designation_count}</TableCell>
                <TableCell className="text-right font-medium">{r.employee_count}</TableCell>
                <TableCell><StatusBadge active={r.active !== false} /></TableCell>
                {canManage && (
                  <TableCell className="text-right whitespace-nowrap">
                    <Button size="sm" variant="ghost" onClick={() => {
                      setEditing(r);
                      setForm({ name: r.name, parent_department_id: r.parent_department_id || null,
                        head_staff_id: r.head_staff_id || null, description: r.description || "", active: r.active !== false });
                      setOpen(true);
                    }} data-testid={`dept-edit-${r.id}`}><Pencil size={14} /></Button>
                    <Button size="sm" variant="ghost" className="text-rose-600"
                      onClick={() => remove(r)} data-testid={`dept-delete-${r.id}`}><Trash2 size={14} /></Button>
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-lg" data-testid="dept-dialog">
          <DialogHeader><DialogTitle>{editing ? "Edit Department" : "New Department"}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <div>
              <Label>Department Name *</Label>
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. Operations" data-testid="dept-name-input" />
            </div>
            <div>
              <Label>Parent Department</Label>
              <Select value={form.parent_department_id || "none"}
                onValueChange={(v) => setForm({ ...form, parent_department_id: v === "none" ? null : v })}>
                <SelectTrigger className="h-9" data-testid="dept-parent-select"><SelectValue placeholder="None" /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">None (top level)</SelectItem>
                  {rows.filter((r) => r.id !== editing?.id).map((r) => <SelectItem key={r.id} value={r.id}>{r.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>Department Head</Label>
              <StaffPicker staff={staff} value={form.head_staff_id}
                onChange={(v) => setForm({ ...form, head_staff_id: v })} testId="dept-head-picker" />
            </div>
            <div>
              <Label>Description</Label>
              <Textarea rows={2} value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })} data-testid="dept-desc-input" />
            </div>
            <div className="flex items-center gap-2">
              <Switch checked={form.active} onCheckedChange={(v) => setForm({ ...form, active: v })} data-testid="dept-active-switch" />
              <span className="text-sm">Active</span>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={saving}
              onClick={save} data-testid="dept-save-btn">{saving ? "Saving…" : "Save"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!reassign} onOpenChange={(v) => !v && setReassign(null)}>
        <DialogContent className="max-w-md" data-testid="dept-reassign-dialog">
          <DialogHeader><DialogTitle>Reassign “{reassign?.name}”</DialogTitle></DialogHeader>
          <p className="text-sm text-[var(--muted)]">
            {reassign?.employee_count} employee(s) and {reassign?.designation_count} designation(s) are linked.
            Move them to another department; this one will then be deactivated (never deleted with live records).
          </p>
          <Select value={reassignTo} onValueChange={setReassignTo}>
            <SelectTrigger className="h-9" data-testid="dept-reassign-target"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="none">Clear department mapping</SelectItem>
              {rows.filter((r) => r.id !== reassign?.id && r.active !== false)
                .map((r) => <SelectItem key={r.id} value={r.id}>{r.name}</SelectItem>)}
            </SelectContent>
          </Select>
          <DialogFooter>
            <Button variant="outline" onClick={() => setReassign(null)}>Cancel</Button>
            <Button className="brand-btn" style={{ background: "var(--mod)" }} onClick={doReassign}
              data-testid="dept-reassign-confirm">Reassign & Deactivate</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default DepartmentsTab;
