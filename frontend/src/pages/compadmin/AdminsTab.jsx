import React, { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Plus, RefreshCw, Search, ShieldCheck, History, Activity, KeyRound, Mail, Ban, Check, Pencil } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectTrigger, SelectContent, SelectItem, SelectValue } from "@/components/ui/select";
import { ApprovalDialog, ApprovalBody } from "@/components/ApprovalDialog";
import { api, formatError } from "@/lib/api";

const dt = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—");

const STATUS_STYLE = {
  active: "border-emerald-300 bg-emerald-50 text-emerald-800",
  inactive: "border-slate-300 bg-slate-50 text-slate-600",
  suspended: "border-red-300 bg-red-50 text-red-700",
};

const blank = {
  company_id: "", name: "", email: "", mobile: "", designation: "Company Admin",
  module_access: [], status: "active", send_invite: true,
};

export default function AdminsTab() {
  const [rows, setRows] = useState([]);
  const [companies, setCompanies] = useState([]);
  const [modules, setModules] = useState([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [form, setForm] = useState(null);
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState(false);
  const [drawer, setDrawer] = useState(null); // {type:'login'|'activity', admin, rows}

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [a, c, m] = await Promise.all([
        api.get("/company-admins"),
        api.get("/entities/company"),
        api.get("/company-admins/modules"),
      ]);
      setRows(a.data || []);
      setCompanies(c.data || []);
      setModules((m.data || []).filter((x) => !x.parent));
    } catch (e) { toast.error(formatError(e)); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const filtered = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (!s) return rows;
    return rows.filter((r) => [r.name, r.email, r.admin_code, r.company_name].some((v) => (v || "").toLowerCase().includes(s)));
  }, [rows, q]);

  const save = async () => {
    setBusy(true);
    try {
      if (editing) {
        await api.patch(`/company-admins/${editing.id}`, {
          name: form.name, mobile: form.mobile, designation: form.designation,
          company_id: form.company_id, status: form.status, module_access: form.module_access,
        });
        toast.success("Company Admin updated");
      } else {
        const r = await api.post("/company-admins", form);
        toast.success(`Created ${r.data.admin_code}${r.data.email_sent ? " — invitation emailed" : " — email not sent"}`);
        if (!r.data.email_sent && r.data.invite_link) {
          toast.message("Share this invitation link manually", { description: r.data.invite_link, duration: 20000 });
        }
      }
      setForm(null); setEditing(null); load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const act = async (admin, what) => {
    try {
      if (what === "reset") {
        const r = await api.post(`/company-admins/${admin.id}/reset-password`);
        toast.success(r.data.email_sent ? "Reset link emailed" : "Reset link created");
        if (!r.data.email_sent) toast.message(r.data.invite_link, { duration: 20000 });
      } else if (what === "invite") {
        const r = await api.post(`/company-admins/${admin.id}/resend-invite`);
        toast.success(r.data.email_sent ? "Invitation re-sent" : "Invitation link created");
        if (!r.data.email_sent) toast.message(r.data.invite_link, { duration: 20000 });
      } else {
        await api.post(`/company-admins/${admin.id}/status`, { status: what });
        toast.success(`Account ${what}`);
      }
      load();
    } catch (e) { toast.error(formatError(e)); }
  };

  const openDrawer = async (admin, type) => {
    try {
      const r = await api.get(`/company-admins/${admin.id}/${type === "login" ? "login-history" : "activity"}`);
      setDrawer({ type, admin, rows: r.data || [] });
    } catch (e) { toast.error(formatError(e)); }
  };

  const toggleModule = (id) => setForm((f) => ({
    ...f,
    module_access: f.module_access.includes(id) ? f.module_access.filter((x) => x !== id) : [...f.module_access, id],
  }));

  return (
    <div className="space-y-4" data-testid="company-admins-tab">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[220px] flex-1">
          <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name, email, admin ID, company…"
            className="rounded-none pl-8" data-testid="ca-search" />
        </div>
        <Button variant="outline" onClick={load} className="rounded-none gap-1" data-testid="ca-refresh"><RefreshCw size={14} /> Refresh</Button>
        <Button onClick={() => { setEditing(null); setForm({ ...blank }); }} className="brand-btn rounded-none gap-1" data-testid="ca-create">
          <Plus size={14} /> Create Company Admin
        </Button>
      </div>

      <div className="border border-[var(--border)] bg-white overflow-x-auto">
        <table className="w-full text-xs" data-testid="ca-table">
          <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
            <tr>
              {["Admin ID", "Name & Email", "Company", "Designation", "Status", "Modules", "Last login", "Actions"].map((h) => (
                <th key={h} className="px-3 py-2 text-left font-bold">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading && <tr><td colSpan={8} className="px-3 py-10 text-center text-slate-400">Loading…</td></tr>}
            {!loading && filtered.length === 0 && (
              <tr><td colSpan={8} className="px-3 py-10 text-center text-slate-400" data-testid="ca-empty">No Company Admins yet — create the first one.</td></tr>
            )}
            {filtered.map((r) => (
              <tr key={r.id} className="border-t border-[var(--border)] hover:bg-slate-50/60" data-testid={`ca-row-${r.id}`}>
                <td className="px-3 py-2 font-mono text-[11px]">{r.admin_code || "—"}</td>
                <td className="px-3 py-2">
                  <div className="font-semibold text-slate-900">{r.name}</div>
                  <div className="text-[11px] text-slate-500">{r.email}{r.mobile ? ` · ${r.mobile}` : ""}</div>
                </td>
                <td className="px-3 py-2">{r.company_name || <span className="text-amber-700">not assigned</span>}</td>
                <td className="px-3 py-2">{r.designation}</td>
                <td className="px-3 py-2">
                  <span className={`border px-1.5 py-0.5 text-[10px] font-bold uppercase ${STATUS_STYLE[r.status] || STATUS_STYLE.inactive}`}>{r.status}</span>
                  {!r.password_set && <span className="ml-1 border border-amber-300 bg-amber-50 px-1.5 py-0.5 text-[10px] font-bold uppercase text-amber-800">invite pending</span>}
                </td>
                <td className="px-3 py-2 text-[11px]">{(r.module_access || []).length ? r.module_access.join(", ") : "all modules"}</td>
                <td className="px-3 py-2 text-[11px]">{dt(r.last_login_at)}</td>
                <td className="px-3 py-2">
                  <div className="flex flex-wrap gap-1">
                    <button className="border border-slate-300 px-1.5 py-0.5 hover:bg-slate-100" title="Edit"
                      onClick={() => { setEditing(r); setForm({ ...blank, ...r, send_invite: false }); }} data-testid={`ca-edit-${r.id}`}><Pencil size={12} /></button>
                    <button className="border border-slate-300 px-1.5 py-0.5 hover:bg-slate-100" title="Reset password"
                      onClick={() => act(r, "reset")} data-testid={`ca-reset-${r.id}`}><KeyRound size={12} /></button>
                    <button className="border border-slate-300 px-1.5 py-0.5 hover:bg-slate-100" title="Resend invitation"
                      onClick={() => act(r, "invite")} data-testid={`ca-invite-${r.id}`}><Mail size={12} /></button>
                    {r.status === "active" ? (
                      <>
                        <button className="border border-amber-300 px-1.5 py-0.5 text-amber-800 hover:bg-amber-50" title="Deactivate"
                          onClick={() => act(r, "inactive")} data-testid={`ca-deactivate-${r.id}`}>Deactivate</button>
                        <button className="border border-red-300 px-1.5 py-0.5 text-red-700 hover:bg-red-50" title="Suspend"
                          onClick={() => act(r, "suspended")} data-testid={`ca-suspend-${r.id}`}><Ban size={12} /></button>
                      </>
                    ) : (
                      <button className="border border-emerald-300 px-1.5 py-0.5 text-emerald-700 hover:bg-emerald-50" title="Activate"
                        onClick={() => act(r, "active")} data-testid={`ca-activate-${r.id}`}><Check size={12} /> Activate</button>
                    )}
                    <button className="border border-slate-300 px-1.5 py-0.5 hover:bg-slate-100" title="Login history"
                      onClick={() => openDrawer(r, "login")} data-testid={`ca-logins-${r.id}`}><History size={12} /></button>
                    <button className="border border-slate-300 px-1.5 py-0.5 hover:bg-slate-100" title="Activity log"
                      onClick={() => openDrawer(r, "activity")} data-testid={`ca-activity-${r.id}`}><Activity size={12} /></button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Create / edit */}
      <ApprovalDialog
        open={!!form} onOpenChange={(v) => { if (!v) { setForm(null); setEditing(null); } }}
        size="compact" testId="ca-form-dialog"
        title={editing ? `Edit Company Admin — ${editing.admin_code || editing.name}` : "Create Company Admin"}
        meta={<span className="border border-blue-200 bg-blue-50 px-1.5 py-0.5 text-blue-800">Super Admin only · Admin ID is generated automatically</span>}
        footer={(
          <div className="flex items-center justify-end gap-2">
            <Button variant="outline" onClick={() => { setForm(null); setEditing(null); }} className="rounded-none">Cancel</Button>
            <Button onClick={save} disabled={busy || !form?.name || !form?.email || !form?.company_id}
              className="brand-btn rounded-none gap-1" data-testid="ca-save">
              <ShieldCheck size={14} /> {busy ? "Saving…" : (editing ? "Save changes" : "Create & send invitation")}
            </Button>
          </div>
        )}
      >
        <ApprovalBody>
          {form && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <Label className="overline">Company <span className="text-[var(--danger)]">*</span></Label>
                <Select value={form.company_id} onValueChange={(v) => setForm({ ...form, company_id: v })}>
                  <SelectTrigger className="rounded-none" data-testid="ca-company"><SelectValue placeholder="Select from Company Master" /></SelectTrigger>
                  <SelectContent>
                    {companies.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}{c.company_code ? ` (${c.company_code})` : ""}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="overline">Full name <span className="text-[var(--danger)]">*</span></Label>
                <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="rounded-none" data-testid="ca-name" />
              </div>
              <div>
                <Label className="overline">Email <span className="text-[var(--danger)]">*</span></Label>
                <Input type="email" value={form.email} disabled={!!editing}
                  onChange={(e) => setForm({ ...form, email: e.target.value })} className="rounded-none" data-testid="ca-email" />
              </div>
              <div>
                <Label className="overline">Mobile</Label>
                <Input value={form.mobile || ""} onChange={(e) => setForm({ ...form, mobile: e.target.value })} className="rounded-none" data-testid="ca-mobile" />
              </div>
              <div>
                <Label className="overline">Designation</Label>
                <Input value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} className="rounded-none" data-testid="ca-designation" />
              </div>
              <div>
                <Label className="overline">Account status</Label>
                <Select value={form.status} onValueChange={(v) => setForm({ ...form, status: v })}>
                  <SelectTrigger className="rounded-none" data-testid="ca-status"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="active">Active</SelectItem>
                    <SelectItem value="inactive">Inactive</SelectItem>
                    <SelectItem value="suspended">Suspended</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="sm:col-span-2">
                <Label className="overline">Module access <span className="normal-case text-slate-400">(none selected = every module of their company)</span></Label>
                <div className="mt-1 flex flex-wrap gap-1">
                  {modules.map((m) => (
                    <button key={m.id} type="button" onClick={() => toggleModule(m.id)}
                      className={`border px-2 py-1 text-[11px] font-semibold ${form.module_access.includes(m.id) ? "border-[var(--brand)] bg-blue-50 text-[var(--brand)]" : "border-slate-300 bg-white text-slate-600 hover:bg-slate-100"}`}
                      data-testid={`ca-module-${m.id}`}>{m.label}</button>
                  ))}
                </div>
              </div>
            </div>
          )}
        </ApprovalBody>
      </ApprovalDialog>

      {/* Login history / activity */}
      <ApprovalDialog
        open={!!drawer} onOpenChange={(v) => !v && setDrawer(null)} size="compact" testId="ca-drawer"
        title={drawer ? `${drawer.type === "login" ? "Login history" : "Activity log"} — ${drawer.admin.name}` : ""}
        footer={<div className="flex justify-end"><Button variant="outline" onClick={() => setDrawer(null)} className="rounded-none">Close</Button></div>}
      >
        <ApprovalBody>
          <div className="space-y-1.5 text-xs" data-testid="ca-drawer-rows">
            {(drawer?.rows || []).length === 0 && <div className="py-8 text-center text-slate-400">Nothing recorded yet.</div>}
            {(drawer?.rows || []).map((r, i) => (
              <div key={r.id || i} className="border border-[var(--border)] bg-white px-2.5 py-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-slate-800">
                    {drawer.type === "login" ? (r.success ? "Successful login" : `Failed login${r.reason ? ` · ${r.reason}` : ""}`) : (r.action || "action")}
                  </span>
                  <span className="text-[11px] text-slate-500">{dt(r.at)}</span>
                </div>
                <div className="text-[11px] text-slate-500">
                  {drawer.type === "login" ? `${r.ip || "unknown IP"} · ${(r.user_agent || "").slice(0, 70)}` : `${r.actor_email || ""} ${r.details ? JSON.stringify(r.details) : ""}`}
                </div>
              </div>
            ))}
          </div>
        </ApprovalBody>
      </ApprovalDialog>
    </div>
  );
}
