import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ShieldCheck } from "lucide-react";

const NONE = "none";
const blank = {
  portal: "sidh", label: "", login_id: "", password: "", portal_url: "", account_type: "", company_id: "",
  partner_id: "", project_id: "", state: "", district: "", center_id: "", work_order_id: "", authorised: false,
};

function Pick({ label, value, onChange, options, testid, placeholder = "Not set", required = false }) {
  return (
    <div>
      <Label className="overline">{label}{required && " *"}</Label>
      <Select value={value || NONE} onValueChange={(v) => onChange(v === NONE ? "" : v)}>
        <SelectTrigger className="rounded-none" data-testid={testid}><SelectValue placeholder={placeholder} /></SelectTrigger>
        <SelectContent>
          {!required && <SelectItem value={NONE}>{placeholder}</SelectItem>}
          {options.map((o) => <SelectItem key={o.id} value={o.id}>{o.name}</SelectItem>)}
        </SelectContent>
      </Select>
    </div>
  );
}

export function AccountDialog({ open, onClose, onSaved, account, portals, defaultPortal }) {
  const editing = !!account;
  const [form, setForm] = useState(blank);
  const [ents, setEnts] = useState({ company: [], partner: [], project: [], center: [] });
  const [wos, setWos] = useState([]);
  const [busy, setBusy] = useState(false);
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  useEffect(() => {
    if (!open) return;
    setForm(editing
      ? { ...blank, ...Object.fromEntries(Object.entries(account).map(([k, v]) => [k, v ?? ""])), login_id: "", password: "", authorised: true }
      : { ...blank, portal: defaultPortal || "sidh" });
    Promise.all(["company", "partner", "project", "center"].map((t) =>
      api.get(`/entities/${t}`).then((r) => (r.data || []).filter((x) => x.name)).catch(() => [])))
      .then(([company, partner, project, center]) => setEnts({ company, partner, project, center }));
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!open || !form.center_id) { setWos([]); return; }
    api.get("/work-orders", { params: { center_id: form.center_id, include_inactive: true } })
      .then((r) => setWos((r.data || []).map((w) => ({ id: w.id, name: w.wo_number || "Work Order" }))))
      .catch(() => setWos([]));
  }, [open, form.center_id]);

  const centers = useMemo(
    () => ents.center.filter((c) => !form.company_id || !c.company_id || c.company_id === form.company_id),
    [ents.center, form.company_id]);
  const portalInfo = portals.find((p) => p.key === form.portal);

  const save = async () => {
    setBusy(true);
    try {
      const body = { ...form };
      ["partner_id", "project_id", "center_id", "work_order_id"].forEach((k) => { if (!body[k]) body[k] = null; });
      if (editing) await api.put(`/portal-sync/accounts/${account.id}`, body);
      else await api.post("/portal-sync/accounts", body);
      toast.success(editing ? "Portal account updated" : "Portal account added. Choose Connect to log in.");
      onSaved();
      onClose();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto" data-testid="ps-account-dialog">
        <DialogHeader>
          <DialogTitle>{editing ? "Edit Portal Account" : "Add Portal Account"}</DialogTitle>
          <DialogDescription>
            The login ID and password are stored encrypted. They are only used to open the portal login for you.
          </DialogDescription>
        </DialogHeader>
        <div className="grid sm:grid-cols-2 gap-3">
          <div>
            <Label className="overline">Portal *</Label>
            <Select value={form.portal} onValueChange={(v) => set("portal", v)} disabled={editing}>
              <SelectTrigger className="rounded-none" data-testid="ps-acc-portal"><SelectValue /></SelectTrigger>
              <SelectContent>
                {portals.map((p) => <SelectItem key={p.key} value={p.key}>{p.label} — {p.name}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <div>
            <Label className="overline">Account name *</Label>
            <Input className="rounded-none" value={form.label} onChange={(e) => set("label", e.target.value)}
              placeholder="e.g. Ranchi Centre – Training Partner login" data-testid="ps-acc-label" />
          </div>
          <div>
            <Label className="overline">Portal login ID {editing ? "" : "*"}</Label>
            <Input className="rounded-none" value={form.login_id} onChange={(e) => set("login_id", e.target.value)} autoComplete="off"
              placeholder={editing ? `Unchanged (${account.login_id_hint || "saved"})` : "User ID / mobile / email"} data-testid="ps-acc-login" />
          </div>
          <div>
            <Label className="overline">Portal password {editing ? "" : "*"}</Label>
            <Input className="rounded-none" type="password" value={form.password} onChange={(e) => set("password", e.target.value)}
              autoComplete="new-password" placeholder={editing ? "Unchanged" : ""} data-testid="ps-acc-password" />
          </div>
          <div>
            <Label className="overline">Login type on the portal</Label>
            <Input className="rounded-none" value={form.account_type} onChange={(e) => set("account_type", e.target.value)}
              placeholder="e.g. Training Partner / Training Centre" data-testid="ps-acc-type" />
          </div>
          <div>
            <Label className="overline">Portal address for this account</Label>
            <Input className="rounded-none" value={form.portal_url} onChange={(e) => set("portal_url", e.target.value)}
              placeholder={portalInfo?.base_url || "https://"} data-testid="ps-acc-url" />
            {form.portal === "sankalp" && (
              <p className="text-[11px] text-[var(--muted)] mt-1">Centres on Sankalp can have their own address. Leave blank to use the main one.</p>
            )}
          </div>
        </div>

        <div className="border-t border-[var(--border)] pt-3">
          <div className="overline mb-2">Mapping — who can see data fetched through this account</div>
          <div className="grid sm:grid-cols-2 gap-3">
            <Pick label="Company" required value={form.company_id} onChange={(v) => { set("company_id", v); set("center_id", ""); }}
              options={ents.company} testid="ps-acc-company" placeholder="Choose company" />
            <Pick label="Training Partner" value={form.partner_id} onChange={(v) => set("partner_id", v)} options={ents.partner} testid="ps-acc-partner" />
            <Pick label="Project" value={form.project_id} onChange={(v) => set("project_id", v)} options={ents.project} testid="ps-acc-project" />
            <Pick label="Training Center" value={form.center_id} onChange={(v) => { set("center_id", v); set("work_order_id", ""); }}
              options={centers} testid="ps-acc-center" placeholder="All centers of the company" />
            <div>
              <Label className="overline">State</Label>
              <Input className="rounded-none" value={form.state} onChange={(e) => set("state", e.target.value)} data-testid="ps-acc-state" />
            </div>
            <div>
              <Label className="overline">District</Label>
              <Input className="rounded-none" value={form.district} onChange={(e) => set("district", e.target.value)} data-testid="ps-acc-district" />
            </div>
            <Pick label="Work Order" value={form.work_order_id} onChange={(v) => set("work_order_id", v)} options={wos} testid="ps-acc-wo"
              placeholder={form.center_id ? "Not set" : "Choose a center first"} />
          </div>
          <p className="text-[11px] text-[var(--muted)] mt-2">
            Portal batches are matched only against Mashara batches of the selected center (or of every center of the company when no center is chosen).
          </p>
        </div>

        {!editing && (
          <label className="flex items-start gap-2 border border-amber-300 bg-amber-50 p-3 text-xs cursor-pointer" data-testid="ps-acc-authorised-row">
            <Checkbox checked={form.authorised} onCheckedChange={(v) => set("authorised", !!v)} className="mt-0.5" data-testid="ps-acc-authorised" />
            <span className="flex items-start gap-1.5">
              <ShieldCheck size={14} className="text-amber-700 shrink-0 mt-0.5" />
              I confirm that our organisation is authorised to access this portal account and to let Mashara Finance
              read its data in this way. Mashara only reads from the portal and never submits, edits or deletes anything there.
            </span>
          </label>
        )}

        <DialogFooter>
          <Button variant="outline" className="rounded-none" onClick={onClose} data-testid="ps-acc-cancel">Cancel</Button>
          <Button className="brand-btn rounded-none" onClick={save} disabled={busy || (!editing && !form.authorised)} data-testid="ps-acc-save">
            {busy ? "Saving…" : editing ? "Save changes" : "Add account"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
