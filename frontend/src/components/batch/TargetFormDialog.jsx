import React, { useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2 } from "lucide-react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const EMPTY = {
  state: "", territory: "", company_id: "", center_id: "", project_id: "", target_year: "2026-27", fy: "", training_type: "STT",
  job_role_targets: [{ job_role: "", count: 0 }], total_target: 0, remarks: "",
};
const sum = (rows) => rows.reduce((s, j) => s + (Number(j.count) || 0), 0);

// Sanctioned target for a project + year. Batches consume seats from it.
export default function TargetFormDialog({ open, initial, onClose, onSaved, projects, centers, companies }) {
  const [t, setT] = useState(EMPTY);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (!open) return;
    setT(initial ? { ...EMPTY, ...initial, job_role_targets: initial.job_role_targets?.length ? initial.job_role_targets : EMPTY.job_role_targets } : EMPTY);
  }, [open, initial]);

  const set = (patch) => setT((cur) => ({ ...cur, ...patch }));
  const setRoles = (rows) => set({ job_role_targets: rows.length ? rows : EMPTY.job_role_targets, total_target: sum(rows) });
  const editRole = (i, patch) => setRoles(t.job_role_targets.map((j, idx) => (idx === i ? { ...j, ...patch } : j)));

  const save = async () => {
    const roles = t.job_role_targets.filter((j) => j.job_role && Number(j.count) > 0);
    if (!t.project_id) return toast.error("Project is required");
    if (!t.target_year) return toast.error("Target year is required");
    if (!roles.length) return toast.error("Add at least one job role with a count above 0");
    setSaving(true);
    try {
      const payload = { ...t, job_role_targets: roles, total_target: sum(roles) };
      if (t.id) await api.patch(`/batch-targets/${t.id}`, payload);
      else await api.post("/batch-targets", payload);
      toast.success(t.id ? "Target updated" : "Target allocated");
      onSaved();
      onClose();
    } catch (e) { toast.error(formatError(e)); } finally { setSaving(false); }
  };

  const pick = (key, label, list, placeholder, testid) => (
    <div>
      <Label className="overline text-[10px]">{label}</Label>
      <Select value={t[key] || undefined} onValueChange={(v) => set({ [key]: v })}>
        <SelectTrigger data-testid={testid}><SelectValue placeholder={placeholder} /></SelectTrigger>
        <SelectContent className="max-h-72">{list.map((o) => <SelectItem key={o.id} value={o.id}>{o.name}</SelectItem>)}</SelectContent>
      </Select>
    </div>
  );
  const text = (key, label, placeholder, testid) => (
    <div>
      <Label className="overline text-[10px]">{label}</Label>
      <Input value={t[key] || ""} onChange={(e) => set({ [key]: e.target.value })} placeholder={placeholder} data-testid={testid} />
    </div>
  );

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-4xl max-h-[92vh] overflow-y-auto" data-testid="target-dialog">
        <DialogHeader>
          <DialogTitle>{t.id ? "Edit Target Allocation" : "Allocate New Target"}</DialogTitle>
          <DialogDescription>Sanctioned training target for a project and year. Batches consume seats from what remains.</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {pick("project_id", "Project *", projects, "Select project", "target-project")}
            {pick("center_id", "Center (empty = pooled across centers)", centers, "All centers", "target-center")}
            {pick("company_id", "Company (optional)", companies, "Any", "target-company")}
            {text("target_year", "Target Year *", "2026-27", "target-year")}
            {text("fy", "Financial Year", "2026-27", "target-fy")}
            <div>
              <Label className="overline text-[10px]">Training Type</Label>
              <Select value={t.training_type || undefined} onValueChange={(v) => set({ training_type: v })}>
                <SelectTrigger data-testid="target-training"><SelectValue placeholder="STT / RPL" /></SelectTrigger>
                <SelectContent><SelectItem value="STT">STT</SelectItem><SelectItem value="RPL">RPL</SelectItem></SelectContent>
              </Select>
            </div>
            {text("state", "State", "", "target-state")}
            {text("territory", "Territory / District", "", "target-territory")}
          </div>
          <div>
            <div className="flex items-center justify-between border-b border-slate-200 pb-1 mb-2">
              <span className="overline">Job role wise target</span>
              <Button size="sm" variant="outline" onClick={() => setRoles([...t.job_role_targets, { job_role: "", count: 0 }])} className="h-7 text-xs gap-1" data-testid="target-add-role"><Plus size={12} /> Add role</Button>
            </div>
            <div className="space-y-2">
              {t.job_role_targets.map((j, i) => (
                <div key={i} className="grid grid-cols-12 gap-2 items-end">
                  <div className="col-span-7"><Input value={j.job_role || ""} onChange={(e) => editRole(i, { job_role: e.target.value })} placeholder="Job role" data-testid={`target-role-${i}`} /></div>
                  <div className="col-span-3"><Input type="number" min={0} value={j.count ?? ""} onChange={(e) => editRole(i, { count: Number(e.target.value) || 0 })} placeholder="Count" data-testid={`target-count-${i}`} /></div>
                  <div className="col-span-2"><Button size="icon" variant="ghost" onClick={() => setRoles(t.job_role_targets.filter((_, idx) => idx !== i))} className="hover:text-red-700" data-testid={`target-role-remove-${i}`}><Trash2 size={13} /></Button></div>
                </div>
              ))}
            </div>
            <div className="mt-2 text-right"><span className="overline text-[10px] mr-2">Total</span><span className="num font-black text-2xl erp-accent" data-testid="target-total">{t.total_target.toLocaleString("en-IN")}</span></div>
          </div>
          {text("remarks", "Remarks", "", "target-remarks")}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={save} disabled={saving} className="erp-accent-bg" data-testid="target-save">{saving ? "Saving…" : t.id ? "Update Target" : "Allocate Target"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
