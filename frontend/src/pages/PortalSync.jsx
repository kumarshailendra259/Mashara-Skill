import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { RefreshCw, Plus, AlertTriangle, ShieldCheck } from "lucide-react";
import { PortalCard } from "./portalsync/PortalCard";
import { AccountDialog } from "./portalsync/AccountDialog";
import { ColumnMapDialog } from "./portalsync/ColumnMapDialog";
import { IndiaConnection } from "./portalsync/IndiaConnection";
import { ReviewTab } from "./portalsync/ReviewTab";
import { MappingTab } from "./portalsync/MappingTab";
import { HistoryTab, AuditTab } from "./portalsync/HistoryTab";
import { CapturesTab } from "./portalsync/CapturesTab";
import { ImportTab } from "./portalsync/ImportTab";
import { TemplatesTab } from "./portalsync/TemplatesTab";
import { RulesTab } from "./portalsync/RulesTab";
import { ImportHistoryTab } from "./portalsync/ImportHistoryTab";
import { PendingImportPanel } from "./portalsync/PendingImportPanel";
import { JobDialog } from "./portalsync/JobDialog";

export default function PortalSync() {
  const { user } = useAuth();
  const VIEW = ["admin", "super_admin", "company_admin", "manager", "senior_manager", "accountant",
    "center_manager", "center_staff", "hr"];
  if (!VIEW.includes(user?.role)) {
    return <div className="swiss-card p-8 text-sm" data-testid="ps-no-access">You do not have access to portal synchronization or portal imports.</div>;
  }
  return <PortalSyncInner isPortalAdmin={["admin", "super_admin", "company_admin"].includes(user?.role)} />;
}

function PortalSyncInner({ isPortalAdmin }) {
  const [data, setData] = useState(null);
  const [meta, setMeta] = useState(null);
  const [names, setNames] = useState({ company: {}, center: {}, project: {} });
  const [tab, setTab] = useState(isPortalAdmin ? "dashboard" : "import");
  const [accDialog, setAccDialog] = useState(null);
  const [importId, setImportId] = useState(null);
  const [syncingAll, setSyncingAll] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [imeta, setImeta] = useState(null);
  const [jobId, setJobId] = useState(null);
  const [mapSide, setMapSide] = useState("sync");
  const [historyPortal, setHistoryPortal] = useState("all");
  const busyRef = useRef(false);

  const load = useCallback(async () => {
    if (!isPortalAdmin) return;
    try { setData((await api.get("/portal-sync/overview")).data); }
    catch (e) { if (!busyRef.current) toast.error(formatError(e)); busyRef.current = true; }
  }, [isPortalAdmin]);

  useEffect(() => {
    load();
    if (isPortalAdmin) api.get("/portal-sync/meta").then((r) => setMeta(r.data)).catch(() => {});
    api.get("/portal-import/meta").then((r) => setImeta(r.data)).catch(() => {});
    Promise.all(["company", "center", "project"].map((t) => api.get(`/entities/${t}`).then((r) => r.data || []).catch(() => [])))
      .then(([company, center, project]) => {
        const idx = (list) => Object.fromEntries(list.map((x) => [x.id, x.name]));
        setNames({ company: idx(company), center: idx(center), project: idx(project) });
      });
  }, [load, isPortalAdmin]);

  const anyActive = useMemo(
    () => !!data?.portals.some((p) => p.accounts.some((a) => a.status === "syncing")),
    [data]);
  useEffect(() => {
    const id = setInterval(load, anyActive ? 3000 : 20000);
    const onFocus = () => { load(); setRefreshKey((k) => k + 1); };  // coming back from the portal window tab
    window.addEventListener("focus", onFocus);
    return () => { clearInterval(id); window.removeEventListener("focus", onFocus); };
  }, [load, anyActive]);

  const syncAll = async () => {
    setSyncingAll(true);
    try {
      const r = await api.post("/portal-sync/sync-all");
      if (r.data.started.length) toast.success(`Sync started for ${r.data.started.length} account(s).`);
      if (r.data.skipped_not_connected.length) toast.message(`${r.data.skipped_not_connected.length} account(s) skipped because they are not connected.`);
      if (!r.data.started.length && !r.data.skipped_not_connected.length) toast.message("No portal account has been added yet.");
      await load();
    } catch (e) { toast.error(formatError(e)); } finally { setSyncingAll(false); }
  };

  const changed = () => { load(); setRefreshKey((k) => k + 1); };
  const counts = data?.counts || {};

  return (
    <div className="space-y-5" data-testid="portal-sync-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[260px]">
          <div className="overline">Batch Management</div>
          <h1 className="font-heading text-3xl sm:text-4xl font-bold tracking-tight">External Portal Synchronization</h1>
          <p className="text-sm text-[var(--muted)] mt-1 max-w-3xl">
            Brings batch data from SIDH, Sankalp and JSDMS into Mashara — through your organisation's own portal logins, or by
            uploading the Excel and CSV reports you download from those portals. Nothing in Mashara changes until an admin approves it.
          </p>
        </div>
        {isPortalAdmin && <>
          <Button variant="outline" className="rounded-none gap-1" onClick={syncAll} disabled={syncingAll} data-testid="ps-sync-all"><RefreshCw size={14} className={syncingAll ? "animate-spin" : ""} /> Sync All Portals</Button>
          <Button className="brand-btn rounded-none gap-1" onClick={() => setAccDialog({ portal: "sidh" })} data-testid="ps-add-account"><Plus size={14} /> Add Portal Account</Button>
        </>}
      </div>

      {data?.worker?.browser_ok === false && (
        <div className="border-l-4 border-red-500 bg-red-50 p-3 text-xs flex gap-2" data-testid="ps-browser-warning">
          <AlertTriangle size={14} className="text-red-700 shrink-0 mt-0.5" />
          <span><b>The background browser could not be started on this server.</b> Connecting and automatic sync are unavailable until this is fixed. Report upload still works.</span>
        </div>
      )}

      {data && <IndiaConnection on={!!data.india_connection} />}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="rounded-none max-w-full overflow-x-auto flex-nowrap justify-start">
          {isPortalAdmin && <TabsTrigger value="dashboard" className="rounded-none" data-testid="ps-tab-dashboard">Portals</TabsTrigger>}
          <TabsTrigger value="import" className="rounded-none" data-testid="ps-tab-import">Excel / CSV Import</TabsTrigger>
          <TabsTrigger value="templates" className="rounded-none" data-testid="ps-tab-templates">Download Templates</TabsTrigger>
          <TabsTrigger value="rules" className="rounded-none" data-testid="ps-tab-rules">Saved Mapping Rules</TabsTrigger>
          {isPortalAdmin && <TabsTrigger value="review" className="rounded-none" data-testid="ps-tab-review">Review{counts.pending ? <span className="ml-1.5 bg-amber-500 text-white text-[10px] font-bold px-1.5 rounded-full" data-testid="ps-tab-review-count">{counts.pending}</span> : null}</TabsTrigger>}
          <TabsTrigger value="mapping" className="rounded-none" data-testid="ps-tab-mapping">Pending Mapping{counts.mapping ? <span className="ml-1.5 bg-amber-500 text-white text-[10px] font-bold px-1.5 rounded-full" data-testid="ps-tab-mapping-count">{counts.mapping}</span> : null}</TabsTrigger>
          {isPortalAdmin && <TabsTrigger value="captures" className="rounded-none" data-testid="ps-tab-captures">Other Pages{counts.captures ? <span className="ml-1.5 bg-slate-500 text-white text-[10px] font-bold px-1.5 rounded-full" data-testid="ps-tab-captures-count">{counts.captures}</span> : null}</TabsTrigger>}
          <TabsTrigger value="imports" className="rounded-none" data-testid="ps-tab-imports">Import History</TabsTrigger>
          {isPortalAdmin && <TabsTrigger value="history" className="rounded-none" data-testid="ps-tab-history">Sync History</TabsTrigger>}
          <TabsTrigger value="audit" className="rounded-none" data-testid="ps-tab-audit">Audit Log</TabsTrigger>
        </TabsList>

        <TabsContent value="dashboard" className="pt-4 space-y-4">
          {!data ? <div className="text-sm text-[var(--muted)]">Loading…</div> : (
            <div className="grid gap-4 xl:grid-cols-3" data-testid="ps-cards">
              {data.portals.map((p) => (
                <PortalCard key={p.key} portal={p} names={names} canEditUrl={data.can_edit_portal_urls} reload={load}
                  onAdd={(portal) => setAccDialog({ portal })} onEdit={(account) => setAccDialog({ account })}
                  onOpenLive={(a) => window.open(`/portal-sync/window?account=${a.id}&label=${encodeURIComponent(a.label)}`, "_blank")} onNeedColumns={setImportId} />
              ))}
            </div>
          )}
          <div className="text-[11px] text-[var(--muted)] flex items-start gap-1.5 max-w-4xl">
            <ShieldCheck size={13} className="shrink-0 mt-0.5" />
            Logins are always completed by a person (CAPTCHA and OTP are typed by you). Passwords and sessions are stored encrypted.
            Aadhaar numbers and biometric fields are removed from every report before anything is saved.
          </div>
        </TabsContent>
        <TabsContent value="import" className="pt-4">
          {tab === "import" && <ImportTab meta={imeta} refreshKey={refreshKey}
            onOpenJob={(id, portal) => { if (id) setJobId(id); else { setHistoryPortal(portal || "all"); setTab("imports"); } }}
            onChanged={changed} />}
        </TabsContent>
        <TabsContent value="templates" className="pt-4">{tab === "templates" && <TemplatesTab meta={imeta} />}</TabsContent>
        <TabsContent value="rules" className="pt-4">{tab === "rules" && <RulesTab meta={imeta} onChanged={() => api.get("/portal-import/meta").then((r) => setImeta(r.data)).catch(() => {})} />}</TabsContent>
        <TabsContent value="imports" className="pt-4">{tab === "imports" && <ImportHistoryTab portal={historyPortal} refreshKey={refreshKey} onOpenJob={setJobId} />}</TabsContent>
        <TabsContent value="review" className="pt-4">{tab === "review" && <ReviewTab onChanged={changed} />}</TabsContent>
        <TabsContent value="mapping" className="pt-4">
          {tab === "mapping" && (
            <div className="space-y-3">
              <div className="inline-flex border border-[var(--border)]">
                {(isPortalAdmin ? [["sync", "From portal sync"], ["import", "From Excel / CSV import"]] : [["import", "From Excel / CSV import"]]).map(([k, l]) => (
                  <button key={k} onClick={() => setMapSide(k)} data-testid={`ps-mapping-side-${k}`}
                    className={`px-3 py-1.5 text-xs font-semibold ${mapSide === k ? "bg-[var(--brand)] text-white" : "bg-white text-[var(--muted)]"}`}>{l}</button>
                ))}
              </div>
              {mapSide === "sync" && isPortalAdmin ? <MappingTab onChanged={changed} /> : <PendingImportPanel onChanged={changed} />}
            </div>
          )}
        </TabsContent>
        <TabsContent value="captures" className="pt-4">{tab === "captures" && <CapturesTab onChanged={changed} refreshKey={refreshKey} />}</TabsContent>
        <TabsContent value="history" className="pt-4">{tab === "history" && <HistoryTab onNeedColumns={setImportId} refreshKey={refreshKey} />}</TabsContent>
        <TabsContent value="audit" className="pt-4">{tab === "audit" && <AuditTab />}</TabsContent>
      </Tabs>

      <AccountDialog open={!!accDialog} account={accDialog?.account} defaultPortal={accDialog?.portal}
        portals={data?.portals || []} onClose={() => setAccDialog(null)} onSaved={load} />
      <ColumnMapDialog importId={importId} meta={meta} onClose={() => setImportId(null)} onDone={changed} />
      <JobDialog jobId={jobId} reports={imeta?.reports || []} canRollback={!!imeta?.can_rollback}
        onClose={() => setJobId(null)} onChanged={changed} />
    </div>
  );
}
