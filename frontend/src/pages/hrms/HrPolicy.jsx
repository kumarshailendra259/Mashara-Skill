import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { FileSignature, Settings2, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";
import { CompanyFilter, PageHead, useHrmsCompanies } from "@/components/hrms/common";

const NUMBERS = [
  ["basic_pct_of_gross", "Basic as % of gross", "Used for PF, ESI and gratuity wages"],
  ["pf_employee_pct", "PF — employee %", ""],
  ["pf_employer_pct", "PF — employer %", ""],
  ["pf_wage_ceiling", "PF wage ceiling (₹)", "Statutory ceiling is ₹15,000"],
  ["esi_employee_pct", "ESI — employee %", ""],
  ["esi_employer_pct", "ESI — employer %", ""],
  ["esi_wage_limit", "ESI wage limit (₹)", "ESI applies up to ₹21,000 gross"],
  ["gratuity_days", "Gratuity days per year", "15 days under the Payment of Gratuity Act"],
  ["gratuity_divisor", "Gratuity divisor", "26 working days"],
  ["gratuity_min_years", "Gratuity minimum service (years)", "5 years"],
  ["gratuity_cap", "Gratuity cap (₹)", "₹20,00,000"],
  ["notice_period_days", "Notice period (days)", "Default for every new separation"],
  ["leave_encashment_max_days", "Leave encashment cap (days)", "0 = no cap"],
  ["monthly_days_divisor", "Days per month for per-day salary", ""],
  ["tds_pct", "TDS on settlement %", ""],
  ["probation_months", "Probation (months)", ""],
  ["settlement_due_days", "Settlement due within (days of LWD)", ""],
];
const TOGGLES = [["pf_enabled", "Provident Fund applicable"], ["esi_enabled", "ESI applicable"],
  ["gratuity_enabled", "Gratuity applicable"], ["leave_encashment_enabled", "Leave encashment allowed"]];

export default function HrPolicy() {
  const { user } = useAuth();
  const { companies, companyId, setCompanyId, isSuper, ready } = useHrmsCompanies();
  const canManage = ["admin", "super_admin", "company_admin", "hr", "accountant"].includes(user?.role);
  const [policy, setPolicy] = useState(null);
  const [templates, setTemplates] = useState({ kinds: [], templates: [] });
  const [kind, setKind] = useState("appointment");
  const [saving, setSaving] = useState(false);
  const fileRef = useRef(null);

  const load = useCallback(async () => {
    if (!ready) return;
    try {
      const [p, t] = await Promise.all([
        api.get("/hrms/hr-policy-settings", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/letter-templates", { params: { company_id: companyId || undefined } }),
      ]);
      setPolicy(p.data); setTemplates(t.data);
    } catch (e) { toast.error(formatError(e)); }
  }, [companyId, ready]);
  useEffect(() => { load(); }, [load]);

  const save = async () => {
    setSaving(true);
    try {
      await api.put("/hrms/hr-policy-settings", { ...policy, company_id: companyId });
      toast.success("HR policy saved for this company");
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setSaving(false); }
  };

  const upload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file); fd.append("kind", kind);
    if (companyId) fd.append("company_id", companyId);
    try {
      await api.post("/hrms/letter-templates", fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Template uploaded — it is now used for this letter");
      load();
    } catch (err) { toast.error(formatError(err)); }
    finally { if (fileRef.current) fileRef.current.value = ""; }
  };

  const remove = async (t) => {
    try { await api.delete(`/hrms/letter-templates/${t.id}`); toast.success("Template removed"); load(); }
    catch (e) { toast.error(formatError(e)); }
  };

  const company = companies.find((c) => c.id === companyId);
  const active = (templates.templates || []).filter((t) => t.is_active !== false);

  return (
    <div className="p-4 md:p-6 space-y-5" data-testid="hrms-policy-page">
      <PageHead icon={Settings2} title="HR Policy & Letter Templates"
        subtitle="Statutory rates used by the Full & Final calculation, and the company templates every HR letter is rendered from."
        testId="policy-head">
        {isSuper
          ? <CompanyFilter companies={companies} companyId={companyId} setCompanyId={setCompanyId} testId="policy-company-filter" />
          : <span className="text-xs px-2 py-1 rounded-md" style={{ background: "var(--mod-soft)", color: "var(--mod)" }}
              data-testid="policy-company-lock">{company?.name || "Your company"}</span>}
      </PageHead>

      <Tabs defaultValue="statutory" className="w-full">
        <TabsList data-testid="policy-tabs">
          <TabsTrigger value="statutory" data-testid="tab-policy-statutory">Statutory &amp; Policy</TabsTrigger>
          <TabsTrigger value="letters" data-testid="tab-policy-letters">Letter Templates</TabsTrigger>
        </TabsList>

        <TabsContent value="statutory" className="mt-4 space-y-4">
          {!policy ? <div className="py-10 text-center text-sm text-[var(--muted)]">Loading…</div> : (
            <>
              <div className="swiss-card p-4 grid md:grid-cols-4 gap-3">
                {TOGGLES.map(([key, label]) => (
                  <div key={key} className="flex items-center gap-2">
                    <Switch checked={!!policy[key]} disabled={!canManage}
                      onCheckedChange={(v) => setPolicy({ ...policy, [key]: v })} data-testid={`policy-${key}`} />
                    <span className="text-sm">{label}</span>
                  </div>
                ))}
              </div>
              <div className="swiss-card p-4 grid md:grid-cols-3 gap-4">
                {NUMBERS.map(([key, label, hint]) => (
                  <div key={key}>
                    <Label>{label}</Label>
                    <Input type="number" step="0.01" min="0" value={policy[key] ?? ""} disabled={!canManage}
                      onChange={(e) => setPolicy({ ...policy, [key]: e.target.value === "" ? 0 : Number(e.target.value) })}
                      data-testid={`policy-${key}`} />
                    {hint && <p className="text-[11px] text-[var(--muted)] mt-1">{hint}</p>}
                  </div>
                ))}
                <div>
                  <Label>Notice recovery basis</Label>
                  <Select value={policy.notice_recovery_basis} disabled={!canManage}
                    onValueChange={(v) => setPolicy({ ...policy, notice_recovery_basis: v })}>
                    <SelectTrigger className="h-9" data-testid="policy-notice-basis"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="gross">Gross salary</SelectItem>
                      <SelectItem value="basic">Basic salary</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div>
                  <Label>Leave encashment basis</Label>
                  <Select value={policy.leave_encashment_basis} disabled={!canManage}
                    onValueChange={(v) => setPolicy({ ...policy, leave_encashment_basis: v })}>
                    <SelectTrigger className="h-9" data-testid="policy-encash-basis"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="gross">Gross salary</SelectItem>
                      <SelectItem value="basic">Basic salary</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>
              {canManage && (
                <div className="flex justify-end">
                  <Button className="brand-btn h-9" style={{ background: "var(--mod)" }} disabled={saving}
                    onClick={save} data-testid="policy-save-btn">{saving ? "Saving…" : "Save policy"}</Button>
                </div>
              )}
            </>
          )}
        </TabsContent>

        <TabsContent value="letters" className="mt-4 space-y-4">
          <div className="swiss-card p-3 flex flex-wrap items-end gap-3">
            <div className="min-w-[240px]">
              <Label>Letter type</Label>
              <Select value={kind} onValueChange={setKind}>
                <SelectTrigger className="h-9" data-testid="letter-kind-select"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {(templates.kinds || []).map((k) => <SelectItem key={k.key} value={k.key}>{k.label}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            {canManage && (
              <>
                <input type="file" ref={fileRef} accept=".docx" className="hidden" onChange={upload} data-testid="letter-file-input" />
                <Button variant="outline" className="h-9" onClick={() => fileRef.current?.click()} data-testid="letter-upload-btn">
                  <Upload size={15} /> Upload .docx template
                </Button>
              </>
            )}
            <p className="text-[11px] text-[var(--muted)] flex-1 min-w-[260px]">
              Use placeholders like <code>{"{{staff_name}}"}</code>, <code>{"{{designation}}"}</code>,
              <code>{"{{monthly_salary}}"}</code>, <code>{"{{last_working_day}}"}</code>,
              <code>{"{{net_settlement}}"}</code> — the same way your offer letter template works.
            </p>
          </div>

          <div className="swiss-card overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Letter</TableHead>
                  <TableHead>File</TableHead>
                  <TableHead>Uploaded</TableHead>
                  {canManage && <TableHead className="text-right">Actions</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {active.length === 0 && (
                  <TableRow><TableCell colSpan={4} className="text-center py-10" data-testid="letter-empty">
                    <FileSignature size={22} className="mx-auto mb-2 opacity-40" />
                    <div className="text-sm font-medium">No template uploaded</div>
                    <div className="text-xs text-[var(--muted)]">Appointment, increment, promotion, relieving, experience and F&amp;F letters are rendered from these templates.</div>
                  </TableCell></TableRow>
                )}
                {active.map((t) => (
                  <TableRow key={t.id} data-testid={`letter-template-${t.id}`}>
                    <TableCell className="font-medium">{t.label}</TableCell>
                    <TableCell className="text-sm">{t.filename}</TableCell>
                    <TableCell className="text-sm">{t.uploaded_at ? new Date(t.uploaded_at).toLocaleDateString("en-IN") : "—"}</TableCell>
                    {canManage && (
                      <TableCell className="text-right">
                        <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => remove(t)}
                          data-testid={`letter-delete-${t.id}`}><Trash2 size={14} /></Button>
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
