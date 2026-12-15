import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Pencil, Plus, Target, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { StatusBadge } from "@/components/hrms/common";

const EMPTY = { name: "", kind: "kpi", unit: "", default_target: "", default_weightage: 10,
  department_id: null, designation_id: null, description: "", active: true };

export const KpiTab = ({ companyId, ready, canManage, departments = [], designations = [] }) => {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!ready) return;
    setLoading(true);
    try {
      const r = await api.get("/hrms/kpis", { params: { company_id: companyId || undefined } });
      setRows(r.data || []);
    } catch (e) { toast.error(formatError(e)); setRows([]); }
    finally { setLoading(false); }
  }, [companyId, ready]);
  useEffect(() => { load(); }, [load]);

  const save = async () => {
    if (!form.name || form.name.trim().length < 2) { toast.error("Name is required"); return; }
    setBusy(true);
    try {
      const body = { ...form, company_id: companyId, default_weightage: Number(form.default_weightage) || 0 };
      if (editing) await api.put(`/hrms/kpis/${editing.id}`, body);
      else await api.post("/hrms/kpis", body);
      toast.success(editing ? "Updated" : "Added to the master");
      setOpen(false); setEditing(null); setForm(EMPTY); load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const remove = async (row) => {
    try {
      const r = await api.delete(`/hrms/kpis/${row.id}`);
      toast.success(r.data.reason || "Deleted");
      load();
    } catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-4" data-testid="kpi-tab">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <p className="text-xs text-[var(--muted)]">
          KPIs and KRAs are copied into every appraisal when a cycle is launched. Leave department / designation empty to apply company-wide.
        </p>
        {canManage && (
          <Button className="brand-btn h-9" style={{ background: "var(--mod)" }}
            onClick={() => { setEditing(null); setForm(EMPTY); setOpen(true); }} data-testid="kpi-add-btn">
            <Plus size={15} /> Add KPI / KRA
          </Button>
        )}
      </div>

      <div className="swiss-card overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Code</TableHead>
              <TableHead>Name</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Department</TableHead>
              <TableHead>Designation</TableHead>
              <TableHead>Target</TableHead>
              <TableHead className="text-right">Weight</TableHead>
              <TableHead>Status</TableHead>
              {canManage && <TableHead className="text-right">Actions</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && <TableRow><TableCell colSpan={9} className="text-center py-8 text-sm text-[var(--muted)]">Loading…</TableCell></TableRow>}
            {!loading && rows.length === 0 && (
              <TableRow><TableCell colSpan={9} className="text-center py-10" data-testid="kpi-empty">
                <Target size={22} className="mx-auto mb-2 opacity-40" />
                <div className="text-sm font-medium">No KPI or KRA defined</div>
                <div className="text-xs text-[var(--muted)]">Define what each employee is measured on before launching a cycle.</div>
              </TableCell></TableRow>
            )}
            {!loading && rows.map((r) => (
              <TableRow key={r.id} data-testid={`kpi-row-${r.id}`}>
                <TableCell className="font-mono text-xs">{r.code}</TableCell>
                <TableCell className="font-medium">{r.name}{r.unit ? <span className="text-[11px] text-[var(--muted)]"> · {r.unit}</span> : null}</TableCell>
                <TableCell className="uppercase text-xs">{r.kind}</TableCell>
                <TableCell className="text-sm">{r.department_name || "All"}</TableCell>
                <TableCell className="text-sm">{r.designation_name || "All"}</TableCell>
                <TableCell className="text-sm">{r.default_target || "—"}</TableCell>
                <TableCell className="text-right">{r.default_weightage}</TableCell>
                <TableCell><StatusBadge active={r.active !== false} /></TableCell>
                {canManage && (
                  <TableCell className="text-right whitespace-nowrap">
                    <Button size="sm" variant="ghost" onClick={() => {
                      setEditing(r);
                      setForm({ name: r.name, kind: r.kind || "kpi", unit: r.unit || "",
                        default_target: r.default_target || "", default_weightage: r.default_weightage ?? 10,
                        department_id: r.department_id || null, designation_id: r.designation_id || null,
                        description: r.description || "", active: r.active !== false });
                      setOpen(true);
                    }} data-testid={`kpi-edit-${r.id}`}><Pencil size={14} /></Button>
                    <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => remove(r)}
                      data-testid={`kpi-delete-${r.id}`}><Trash2 size={14} /></Button>
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-lg" data-testid="kpi-dialog">
          <DialogHeader><DialogTitle>{editing ? "Edit KPI / KRA" : "New KPI / KRA"}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <div><Label>Name *</Label>
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. Batch completion rate" data-testid="kpi-name-input" /></div>
            <div className="grid grid-cols-3 gap-3">
              <div><Label>Type</Label>
                <Select value={form.kind} onValueChange={(v) => setForm({ ...form, kind: v })}>
                  <SelectTrigger className="h-9" data-testid="kpi-kind-select"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="kpi">KPI</SelectItem>
                    <SelectItem value="kra">KRA</SelectItem>
                  </SelectContent>
                </Select></div>
              <div><Label>Unit</Label>
                <Input value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })}
                  placeholder="%, nos, ₹" data-testid="kpi-unit-input" /></div>
              <div><Label>Weightage</Label>
                <Input type="number" min="0" max="100" value={form.default_weightage}
                  onChange={(e) => setForm({ ...form, default_weightage: e.target.value })} data-testid="kpi-weight-input" /></div>
            </div>
            <div><Label>Target</Label>
              <Input value={form.default_target} onChange={(e) => setForm({ ...form, default_target: e.target.value })}
                placeholder="e.g. 95" data-testid="kpi-target-input" /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Department</Label>
                <Select value={form.department_id || "all"}
                  onValueChange={(v) => setForm({ ...form, department_id: v === "all" ? null : v })}>
                  <SelectTrigger className="h-9" data-testid="kpi-dept-select"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All departments</SelectItem>
                    {departments.map((x) => <SelectItem key={x.id} value={x.id}>{x.name}</SelectItem>)}
                  </SelectContent>
                </Select></div>
              <div><Label>Designation</Label>
                <Select value={form.designation_id || "all"}
                  onValueChange={(v) => setForm({ ...form, designation_id: v === "all" ? null : v })}>
                  <SelectTrigger className="h-9" data-testid="kpi-desig-select"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All designations</SelectItem>
                    {designations.map((x) => <SelectItem key={x.id} value={x.id}>{x.name}</SelectItem>)}
                  </SelectContent>
                </Select></div>
            </div>
            <div><Label>Description</Label>
              <Textarea rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })}
                data-testid="kpi-desc-input" /></div>
            <div className="flex items-center gap-2">
              <Switch checked={form.active} onCheckedChange={(v) => setForm({ ...form, active: v })} data-testid="kpi-active-switch" />
              <span className="text-sm">Active</span>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy} onClick={save}
              data-testid="kpi-save-btn">{busy ? "Saving…" : "Save"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default KpiTab;
