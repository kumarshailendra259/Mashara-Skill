import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Building2, FileStack, FileText, Image, LayoutTemplate, Lock, Play, Settings2, ShieldCheck } from "lucide-react";
import { EmployersTab } from "./docstudio/EmployersTab";
import { TemplatesTab } from "./docstudio/TemplatesTab";
import { Designer } from "./docstudio/Designer";
import { GenerateTab } from "./docstudio/GenerateTab";
import { RunsTab } from "./docstudio/RunsTab";
import { DocumentsTab } from "./docstudio/DocumentsTab";
import { PhotosTab } from "./docstudio/PhotosTab";
import { VaultTab } from "./docstudio/VaultTab";
import { SettingsTab } from "./docstudio/SettingsTab";
import { DS, fmtWhen, pill, RUN_STATUS } from "./docstudio/shared";

const ALLOWED = ["admin", "super_admin", "company_admin"];

export default function DocumentsStudio() {
  const { user } = useAuth();
  if (!ALLOWED.includes(user?.role)) {
    return (
      <div className="swiss-card p-8 text-sm" data-testid="ds-no-access">
        Documents Studio is open to Super Admins and authorised Company Admins only.
      </div>
    );
  }
  return <Studio user={user} />;
}

function Studio({ user }) {
  const [meta, setMeta] = useState(null);
  const [employers, setEmployers] = useState([]);
  const [stats, setStats] = useState(null);
  const [tab, setTab] = useState("overview");
  const [designId, setDesignId] = useState("");
  const [openRunId, setOpenRunId] = useState("");

  const reload = useCallback(async () => {
    try {
      const [m, e, d] = await Promise.all([
        api.get(`${DS}/meta`), api.get(`${DS}/employers`), api.get(`${DS}/dashboard`),
      ]);
      setMeta(m.data); setEmployers(e.data || []); setStats(d.data);
    } catch (err) { toast.error(formatError(err)); }
  }, []);
  useEffect(() => { reload(); }, [reload]);

  const goDesign = (id) => { setDesignId(id); setTab("templates"); };

  if (designId) {
    return (
      <div className="space-y-4">
        <Header user={user} />
        <Designer templateId={designId} meta={meta} onBack={() => { setDesignId(""); reload(); }} onSaved={reload} />
      </div>
    );
  }

  return (
    <div className="space-y-4" data-testid="documents-studio">
      <Header user={user} />
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="rounded-none flex-wrap h-auto" data-testid="ds-tabs">
          {[["overview", "Overview", ShieldCheck], ["employers", "Employers", Building2],
            ["templates", "Templates", LayoutTemplate], ["generate", "Generate", Play],
            ["runs", "Runs & approvals", FileStack], ["documents", "Documents", FileText],
            ["photos", "Photos", Image], ["vault", "Original documents", Lock],
            ["settings", "Settings & audit", Settings2]].map(([k, label, Icon]) => (
              <TabsTrigger key={k} value={k} className="rounded-none gap-1.5 text-xs" data-testid={`ds-tab-${k}`}>
                <Icon size={13} /> {label}
              </TabsTrigger>
            ))}
        </TabsList>

        <TabsContent value="overview" className="mt-4">
          <Overview stats={stats} meta={meta} onJump={setTab} />
        </TabsContent>
        <TabsContent value="employers" className="mt-4">
          <EmployersTab onChanged={reload} />
        </TabsContent>
        <TabsContent value="templates" className="mt-4">
          <TemplatesTab meta={meta} employers={employers} onDesign={goDesign} onChanged={reload} />
        </TabsContent>
        <TabsContent value="generate" className="mt-4">
          <GenerateTab meta={meta} employers={employers} onFinished={reload}
            onOpenRun={(id) => { setOpenRunId(id); setTab("runs"); }} />
        </TabsContent>
        <TabsContent value="runs" className="mt-4">
          <RunsTab employers={employers} openRunId={openRunId} onOpened={() => setOpenRunId("")} onChanged={reload} />
        </TabsContent>
        <TabsContent value="documents" className="mt-4">
          <DocumentsTab meta={meta} employers={employers} />
        </TabsContent>
        <TabsContent value="photos" className="mt-4"><PhotosTab /></TabsContent>
        <TabsContent value="vault" className="mt-4"><VaultTab /></TabsContent>
        <TabsContent value="settings" className="mt-4"><SettingsTab meta={meta} onChanged={reload} /></TabsContent>
      </Tabs>
    </div>
  );
}

const Header = ({ user }) => (
  <div className="flex flex-wrap items-start justify-between gap-3">
    <div>
      <h1 className="font-heading text-3xl sm:text-4xl font-black tracking-tight">Documents Studio</h1>
      <p className="text-sm text-[var(--muted)] max-w-3xl mt-1">
        Print offer letters, salary slips and certificates in bulk on each employer's own letterhead. Nothing here reads or
        changes your candidates, HRMS or payroll records.
      </p>
    </div>
    <span className={`${pill} bg-blue-50 text-blue-800 border-blue-300`} data-testid="ds-role-badge">
      {user?.role === "company_admin" ? "Company Admin — your company only" : "Super Admin"}
    </span>
  </div>
);

function Overview({ stats, meta, onJump }) {
  if (!stats) return <div className="swiss-card p-6 text-sm" data-testid="ds-overview-loading">Loading…</div>;
  const cards = [
    ["Employers", stats.employers, `${stats.active_employers} active`, "employers"],
    ["Published templates", stats.templates, `${(meta?.categories || []).length} document types`, "templates"],
    ["Documents generated", stats.generated, `${stats.documents} rows in total`, "documents"],
    ["Awaiting approval", stats.pending_approval, `${stats.failed} failed row(s)`, "runs"],
  ];
  return (
    <div className="space-y-4" data-testid="ds-overview">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(([label, value, note, jump]) => (
          <button key={label} onClick={() => onJump(jump)} className="swiss-card p-3 text-left hover:border-blue-400 transition-colors"
            data-testid={`ds-stat-${jump}`}>
            <div className="text-[11px] uppercase tracking-wide text-[var(--muted)] font-bold">{label}</div>
            <div className="font-heading text-3xl font-black">{value}</div>
            <div className="text-[11px] text-[var(--muted)]">{note}</div>
          </button>
        ))}
      </div>

      <div className="grid gap-3 lg:grid-cols-3">
        <div className="swiss-card p-3 space-y-2" data-testid="ds-by-employer">
          <div className="font-heading text-sm font-bold">Documents by employer</div>
          {stats.by_employer.map((r) => (
            <div key={r.employer} className="flex items-center justify-between text-xs border-b border-[var(--border)] py-1">
              <span className="truncate">{r.employer}</span><b>{r.documents}</b>
            </div>
          ))}
          {!stats.by_employer.length && <div className="text-xs text-[var(--muted)]">Nothing printed yet.</div>}
        </div>
        <div className="swiss-card p-3 space-y-2" data-testid="ds-by-category">
          <div className="font-heading text-sm font-bold">Documents by type</div>
          {stats.by_category.map((r) => (
            <div key={r.category} className="flex items-center justify-between text-xs border-b border-[var(--border)] py-1">
              <span className="truncate">{r.category}</span><b>{r.documents}</b>
            </div>
          ))}
          {!stats.by_category.length && <div className="text-xs text-[var(--muted)]">Nothing printed yet.</div>}
        </div>
        <div className="swiss-card p-3 space-y-2" data-testid="ds-recent-runs">
          <div className="font-heading text-sm font-bold">Latest runs</div>
          {stats.recent_runs.map((r) => (
            <div key={r.id} className="text-xs border-b border-[var(--border)] py-1">
              <div className="flex items-center justify-between gap-2">
                <span className="truncate">{r.category_label}</span>
                <span className={`${pill} ${RUN_STATUS[r.status]?.cls}`}>{RUN_STATUS[r.status]?.label}</span>
              </div>
              <div className="text-[10px] text-[var(--muted)]">{fmtWhen(r.created_at)} · {r.counters?.generated || 0} made</div>
            </div>
          ))}
          {!stats.recent_runs.length && <div className="text-xs text-[var(--muted)]">No run yet.</div>}
        </div>
      </div>

      <div className="swiss-card p-3 text-xs space-y-1" data-testid="ds-how-it-works">
        <div className="font-heading text-sm font-bold">How a bulk print works</div>
        <ol className="list-decimal pl-5 space-y-0.5 text-[var(--muted)]">
          <li>Add the employer and upload its blank letterhead PDF (with its written authorisation).</li>
          <li>Create a template on that letterhead and drag each field into place, then publish it.</li>
          <li>Download the data sheet the template needs, fill it in, and upload it back.</li>
          <li>Fix anything the check reports — no value is ever guessed or corrected for you.</li>
          <li>Generate, review the result list, approve, and download the documents as a ZIP.</li>
        </ol>
      </div>
    </div>
  );
}
