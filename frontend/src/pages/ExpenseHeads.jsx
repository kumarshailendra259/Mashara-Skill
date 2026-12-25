import React, { useCallback, useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { toast } from "sonner";
import { Plus, Pencil, Tags } from "lucide-react";

export default function ExpenseHeads() {
  const { user } = useAuth();
  const isSuper = ["admin", "super_admin"].includes(user?.role);
  const [companies, setCompanies] = useState([]);
  const [companyId, setCompanyId] = useState(isSuper ? "" : (user?.company_id || ""));
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [openForm, setOpenForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!isSuper) return;
    api.get("/entities/company")
      .then((r) => {
        const list = r.data || [];
        setCompanies(list);
        setCompanyId((c) => c || list[0]?.id || "");
      })
      .catch((e) => toast.error(formatError(e)));
  }, [isSuper]);

  const load = useCallback(async () => {
    if (isSuper && !companyId) { setRows([]); setLoading(false); return; }
    setLoading(true);
    try {
      const r = await api.get("/expense-heads", {
        params: { company_id: companyId || undefined, include_inactive: true },
      });
      setRows(r.data || []);
    } catch (e) { toast.error(formatError(e)); setRows([]); }
    finally { setLoading(false); }
  }, [companyId, isSuper]);
  useEffect(() => { load(); }, [load]);

  const save = async () => {
    const name = label.trim();
    if (name.length < 2) { toast.error("Expense head ka naam likhiye"); return; }
    setBusy(true);
    try {
      if (editing) {
        await api.put(`/expense-heads/${editing.id}`, { label: name });
        toast.success("Expense head renamed");
      } else {
        await api.post("/expense-heads", { label: name, company_id: companyId || undefined });
        toast.success("Expense head added");
      }
      setOpenForm(false); setEditing(null); setLabel("");
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const toggle = async (row) => {
    try {
      await api.put(`/expense-heads/${row.id}`, { active: row.active === false });
      toast.success(row.active === false ? `${row.label} enabled` : `${row.label} disabled`);
      load();
    } catch (e) { toast.error(formatError(e)); }
  };

  const activeCount = useMemo(() => rows.filter((r) => r.active !== false).length, [rows]);
  const company = companies.find((c) => c.id === companyId);

  return (
    <div className="p-4 md:p-6 space-y-4" data-testid="expense-heads-page">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-heading font-bold flex items-center gap-2">
            <Tags size={20} /> Expense Head Master
          </h1>
          <p className="text-sm text-[var(--muted)]">
            Heads offered on every expense quotation. Disabling keeps a head on older records —
            nothing is ever deleted. {activeCount} active of {rows.length}.
          </p>
        </div>
        <div className="flex items-end gap-2">
          {isSuper ? (
            <Select value={companyId} onValueChange={setCompanyId}>
              <SelectTrigger className="w-[230px] rounded-none" data-testid="eh-company">
                <SelectValue placeholder="Select company" />
              </SelectTrigger>
              <SelectContent>
                {companies.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
              </SelectContent>
            </Select>
          ) : (
            <span className="text-xs px-2 py-1 border border-[var(--border)] bg-gray-50" data-testid="eh-company-lock">
              {company?.name || "Your company"}
            </span>
          )}
          <Button
            className="rounded-none" disabled={isSuper && !companyId}
            onClick={() => { setEditing(null); setLabel(""); setOpenForm(true); }}
            data-testid="eh-add-btn"
          >
            <Plus size={14} /> Add Expense Head
          </Button>
        </div>
      </div>

      <div className="swiss-card p-0 overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-[var(--muted)]">Loading…</div>
        ) : rows.length === 0 ? (
          <div className="p-8 text-center text-sm text-[var(--muted)]" data-testid="eh-empty">
            {isSuper && !companyId ? "Select a company to see its expense heads." : "No expense head yet."}
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] overline bg-gray-50">
                <th className="text-left p-3 w-12">#</th>
                <th className="text-left p-3">Expense Head</th>
                <th className="text-left p-3">Behaviour</th>
                <th className="text-left p-3">Source</th>
                <th className="text-left p-3">Status</th>
                <th className="text-right p-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={r.id} className="border-b border-[var(--border)] last:border-0" data-testid={`eh-row-${r.id}`}>
                  <td className="p-3 text-[var(--muted)]">{i + 1}</td>
                  <td className="p-3 font-medium">{r.label}</td>
                  <td className="p-3 text-[11px] text-[var(--muted)]">
                    {r.special === "salary"
                      ? "Support Staff vendors only · Salary Month mandatory · one request per vendor per month"
                      : r.special === "other" ? "Asks the raiser to specify the head" : "—"}
                  </td>
                  <td className="p-3 text-[11px]">
                    {r.system
                      ? <span className="px-1.5 py-0.5 border border-slate-200 bg-slate-50 text-slate-600">Standard</span>
                      : <span className="px-1.5 py-0.5 border border-cyan-200 bg-cyan-50 text-cyan-800">Custom</span>}
                  </td>
                  <td className="p-3">
                    <span className={`text-xs px-2 py-0.5 border ${r.active !== false
                      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                      : "bg-gray-100 text-gray-500 border-gray-200"}`}>
                      {r.active !== false ? "Active" : "Disabled"}
                    </span>
                  </td>
                  <td className="p-3 text-right">
                    <div className="flex justify-end gap-1">
                      <Button
                        size="sm" variant="outline" className="rounded-none h-8 px-2"
                        onClick={() => { setEditing(r); setLabel(r.label); setOpenForm(true); }}
                        data-testid={`eh-edit-${r.id}`}
                      >
                        <Pencil size={12} />
                      </Button>
                      <Button
                        size="sm" variant="outline" className="rounded-none h-8 px-2 text-xs"
                        onClick={() => toggle(r)} data-testid={`eh-toggle-${r.id}`}
                      >
                        {r.active === false ? "Enable" : "Disable"}
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <Dialog open={openForm} onOpenChange={setOpenForm}>
        <DialogContent className="rounded-none max-w-md" data-testid="eh-form">
          <DialogHeader>
            <DialogTitle>{editing ? "Rename Expense Head" : "Add Expense Head"}</DialogTitle>
            <DialogDescription>
              {editing
                ? "The new name appears on new and existing records that use this head."
                : "This head becomes selectable on expense quotations of this company."}
            </DialogDescription>
          </DialogHeader>
          <div>
            <Label className="overline">Name *</Label>
            <Input
              value={label} onChange={(e) => setLabel(e.target.value)}
              placeholder="e.g. Security Service Charge" className="rounded-none" data-testid="eh-label"
            />
          </div>
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => setOpenForm(false)}>Cancel</Button>
            <Button className="rounded-none" disabled={busy} onClick={save} data-testid="eh-save">
              {busy ? "Saving…" : "Save"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
