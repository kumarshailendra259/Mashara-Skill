import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { CalendarRange, Pencil, Play, Plus, Square } from "lucide-react";
import { toast } from "sonner";
import { StatusPill } from "@/components/hrms/common";

const EMPTY = { name: "", review_type: "annual", period_from: "", period_to: "", self_appraisal_due: "",
  manager_review_due: "", rating_scale: 5, description: "", department_ids: [] };
const TYPES = [["monthly", "Monthly"], ["quarterly", "Quarterly"], ["half_yearly", "Half-yearly"], ["annual", "Annual"]];

export const CyclesTab = ({ companyId, ready, canManage, departments = [], onChanged }) => {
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
      const r = await api.get("/hrms/appraisal-cycles", { params: { company_id: companyId || undefined } });
      setRows(r.data || []);
    } catch (e) { toast.error(formatError(e)); setRows([]); }
    finally { setLoading(false); }
  }, [companyId, ready]);
  useEffect(() => { load(); }, [load]);

  const save = async () => {
    if (!form.name || !form.period_from || !form.period_to) { toast.error("Name and review period are required"); return; }
    setBusy(true);
    try {
      const body = { ...form, company_id: companyId, rating_scale: Number(form.rating_scale) || 5,
        self_appraisal_due: form.self_appraisal_due || null, manager_review_due: form.manager_review_due || null };
      if (editing) await api.put(`/hrms/appraisal-cycles/${editing.id}`, body);
      else await api.post("/hrms/appraisal-cycles", body);
      toast.success(editing ? "Cycle updated" : "Cycle created");
      setOpen(false); setEditing(null); setForm(EMPTY); load(); onChanged?.();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const launch = async (row) => {
    try {
      const r = await api.post(`/hrms/appraisal-cycles/${row.id}/launch`);
      toast.success(`${r.data.created} appraisal(s) opened for self-appraisal`);
      load(); onChanged?.();
    } catch (e) { toast.error(formatError(e)); }
  };

  const close = async (row) => {
    try {
      const r = await api.post(`/hrms/appraisal-cycles/${row.id}/close`);
      toast.success(r.data.open_appraisals ? `Closed · ${r.data.open_appraisals} appraisal(s) were still open` : "Cycle closed");
      load(); onChanged?.();
    } catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-4" data-testid="cycles-tab">
      {canManage && (
        <div className="flex justify-end">
          <Button className="brand-btn h-9" style={{ background: "var(--mod)" }}
            onClick={() => { setEditing(null); setForm(EMPTY); setOpen(true); }} data-testid="cycle-add-btn">
            <Plus size={15} /> New Appraisal Cycle
          </Button>
        </div>
      )}
      <div className="swiss-card overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Code</TableHead>
              <TableHead>Cycle</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Period</TableHead>
              <TableHead>Self-appraisal due</TableHead>
              <TableHead className="text-right">Appraisals</TableHead>
              <TableHead>Status</TableHead>
              {canManage && <TableHead className="text-right">Actions</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && <TableRow><TableCell colSpan={8} className="text-center py-8 text-sm text-[var(--muted)]">Loading…</TableCell></TableRow>}
            {!loading && rows.length === 0 && (
              <TableRow><TableCell colSpan={8} className="text-center py-10" data-testid="cycle-empty">
                <CalendarRange size={22} className="mx-auto mb-2 opacity-40" />
                <div className="text-sm font-medium">No appraisal cycle yet</div>
                <div className="text-xs text-[var(--muted)]">Create a cycle, then launch it to open self-appraisal for every employee.</div>
              </TableCell></TableRow>
            )}
            {!loading && rows.map((r) => (
              <TableRow key={r.id} data-testid={`cycle-row-${r.id}`}>
                <TableCell className="font-mono text-xs">{r.code}</TableCell>
                <TableCell className="font-medium">{r.name}</TableCell>
                <TableCell className="capitalize text-sm">{String(r.review_type || "").replace(/_/g, " ")}</TableCell>
                <TableCell className="text-sm">{r.period_from} → {r.period_to}</TableCell>
                <TableCell className="text-sm">{r.self_appraisal_due || "—"}</TableCell>
                <TableCell className="text-right">{r.appraisals || 0}</TableCell>
                <TableCell><StatusPill status={r.status} label={r.status} /></TableCell>
                {canManage && (
                  <TableCell className="text-right whitespace-nowrap">
                    {r.status !== "closed" && (
                      <Button size="sm" variant="ghost" onClick={() => {
                        setEditing(r);
                        setForm({ name: r.name, review_type: r.review_type, period_from: r.period_from,
                          period_to: r.period_to, self_appraisal_due: r.self_appraisal_due || "",
                          manager_review_due: r.manager_review_due || "", rating_scale: r.rating_scale || 5,
                          description: r.description || "", department_ids: r.department_ids || [] });
                        setOpen(true);
                      }} data-testid={`cycle-edit-${r.id}`}><Pencil size={14} /></Button>
                    )}
                    {r.status !== "closed" && (
                      <Button size="sm" variant="ghost" onClick={() => launch(r)} data-testid={`cycle-launch-${r.id}`}>
                        <Play size={14} /> {r.status === "draft" ? "Launch" : "Re-launch"}
                      </Button>
                    )}
                    {r.status === "active" && (
                      <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => close(r)}
                        data-testid={`cycle-close-${r.id}`}><Square size={14} /> Close</Button>
                    )}
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-xl" data-testid="cycle-dialog">
          <DialogHeader><DialogTitle>{editing ? "Edit Cycle" : "New Appraisal Cycle"}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <div><Label>Cycle name *</Label>
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. FY 2026-27 Annual Review" data-testid="cycle-name-input" /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Review type</Label>
                <Select value={form.review_type} onValueChange={(v) => setForm({ ...form, review_type: v })}>
                  <SelectTrigger className="h-9" data-testid="cycle-type-select"><SelectValue /></SelectTrigger>
                  <SelectContent>{TYPES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent>
                </Select></div>
              <div><Label>Rating scale</Label>
                <Input type="number" min="3" max="10" value={form.rating_scale}
                  onChange={(e) => setForm({ ...form, rating_scale: e.target.value })} data-testid="cycle-scale-input" /></div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Period from *</Label>
                <Input type="date" value={form.period_from} onChange={(e) => setForm({ ...form, period_from: e.target.value })}
                  data-testid="cycle-from-input" /></div>
              <div><Label>Period to *</Label>
                <Input type="date" value={form.period_to} onChange={(e) => setForm({ ...form, period_to: e.target.value })}
                  data-testid="cycle-to-input" /></div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Self-appraisal due</Label>
                <Input type="date" value={form.self_appraisal_due}
                  onChange={(e) => setForm({ ...form, self_appraisal_due: e.target.value })} data-testid="cycle-self-due-input" /></div>
              <div><Label>Manager review due</Label>
                <Input type="date" value={form.manager_review_due}
                  onChange={(e) => setForm({ ...form, manager_review_due: e.target.value })} data-testid="cycle-mgr-due-input" /></div>
            </div>
            <div><Label>Departments (optional)</Label>
              <Select value={form.department_ids[0] || "all"}
                onValueChange={(v) => setForm({ ...form, department_ids: v === "all" ? [] : [v] })}>
                <SelectTrigger className="h-9" data-testid="cycle-dept-select"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All departments</SelectItem>
                  {departments.map((x) => <SelectItem key={x.id} value={x.id}>{x.name}</SelectItem>)}
                </SelectContent>
              </Select></div>
            <div><Label>Description</Label>
              <Textarea rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })}
                data-testid="cycle-desc-input" /></div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button className="brand-btn" style={{ background: "var(--mod)" }} disabled={busy} onClick={save}
              data-testid="cycle-save-btn">{busy ? "Saving…" : "Save"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default CyclesTab;
