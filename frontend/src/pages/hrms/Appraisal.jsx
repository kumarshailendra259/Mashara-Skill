import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { TrendingUp } from "lucide-react";
import { toast } from "sonner";
import { CompanyFilter, PageHead, StatCard, useHrmsCompanies } from "@/components/hrms/common";
import AppraisalsTab from "@/components/hrms/appraisal/AppraisalsTab";
import CyclesTab from "@/components/hrms/appraisal/CyclesTab";
import KpiTab from "@/components/hrms/appraisal/KpiTab";
import RevisionsTab from "@/components/hrms/appraisal/RevisionsTab";

const HR_READ = ["admin", "super_admin", "company_admin", "hr", "senior_manager", "manager",
  "center_manager", "partner", "accountant"];
const HR_WRITE = ["admin", "super_admin", "company_admin", "hr"];

export default function Appraisal() {
  const { user } = useAuth();
  const { companies, companyId, setCompanyId, isSuper, ready } = useHrmsCompanies();
  const isHr = HR_READ.includes(user?.role);
  const canManage = HR_WRITE.includes(user?.role);
  const [tab, setTab] = useState(isHr ? "register" : "mine");
  const [summary, setSummary] = useState(null);
  const [cycles, setCycles] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [designations, setDesignations] = useState([]);

  const loadShared = useCallback(async () => {
    if (!ready || !isHr) return;
    try {
      const [s, c, dep, des] = await Promise.all([
        api.get("/hrms/appraisals/summary", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/appraisal-cycles", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/departments", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/designations", { params: { company_id: companyId || undefined } }),
      ]);
      setSummary(s.data); setCycles(c.data || []); setDepartments(dep.data || []); setDesignations(des.data || []);
    } catch (e) { toast.error(formatError(e)); }
  }, [companyId, ready, isHr]);
  useEffect(() => { loadShared(); }, [loadShared]);

  const company = companies.find((c) => c.id === companyId);
  const st = summary?.by_status || {};

  return (
    <div className="p-4 md:p-6 space-y-5" data-testid="hrms-appraisal-page">
      <PageHead icon={TrendingUp} title="Performance & Appraisal"
        subtitle="Cycles, KPI / KRA, self-appraisal, manager and HR review, management approval and the increment it produces."
        testId="appraisal-head">
        {isHr && (isSuper
          ? <CompanyFilter companies={companies} companyId={companyId} setCompanyId={setCompanyId} testId="appraisal-company-filter" />
          : <span className="text-xs px-2 py-1 rounded-md" style={{ background: "var(--mod-soft)", color: "var(--mod)" }}
              data-testid="appraisal-company-lock">{company?.name || "Your company"}</span>)}
      </PageHead>

      {isHr && (
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          <StatCard label="Appraisals" value={summary?.total} hint="in scope" testId="appraisal-stat-total" />
          <StatCard label="Self-appraisal due" value={st.self_appraisal || 0} hint="with employees"
            onClick={() => setTab("register")} testId="appraisal-stat-self" />
          <StatCard label="With managers" value={st.manager_review || 0} hint="awaiting review"
            onClick={() => setTab("register")} testId="appraisal-stat-manager" />
          <StatCard label="Awaiting approval" value={summary?.pending_approval} hint="management sign-off"
            onClick={() => setTab("register")} testId="appraisal-stat-approval" />
          <StatCard label="Average rating" value={summary?.average_rating ?? "—"} hint="closed appraisals"
            testId="appraisal-stat-rating" />
        </div>
      )}

      <Tabs value={tab} onValueChange={setTab} className="w-full">
        <TabsList data-testid="appraisal-tabs">
          {isHr && <TabsTrigger value="register" data-testid="tab-appraisal-register">Appraisals</TabsTrigger>}
          <TabsTrigger value="mine" data-testid="tab-appraisal-mine">My Appraisal</TabsTrigger>
          <TabsTrigger value="team" data-testid="tab-appraisal-team">My Team</TabsTrigger>
          {isHr && <TabsTrigger value="cycles" data-testid="tab-appraisal-cycles">Cycles</TabsTrigger>}
          {isHr && <TabsTrigger value="kpis" data-testid="tab-appraisal-kpis">KPI &amp; KRA</TabsTrigger>}
          {isHr && <TabsTrigger value="revisions" data-testid="tab-appraisal-revisions">Salary Revisions</TabsTrigger>}
        </TabsList>

        {isHr && (
          <TabsContent value="register" className="mt-4">
            <AppraisalsTab companyId={companyId} ready={ready} mode="all" cycles={cycles}
              designations={designations} onChanged={loadShared} />
          </TabsContent>
        )}
        <TabsContent value="mine" className="mt-4">
          <AppraisalsTab companyId={companyId} ready={ready} mode="mine" cycles={cycles} designations={designations} />
        </TabsContent>
        <TabsContent value="team" className="mt-4">
          <AppraisalsTab companyId={companyId} ready={ready} mode="team" cycles={cycles} designations={designations} />
        </TabsContent>
        {isHr && (
          <TabsContent value="cycles" className="mt-4">
            <CyclesTab companyId={companyId} ready={ready} canManage={canManage}
              departments={departments} onChanged={loadShared} />
          </TabsContent>
        )}
        {isHr && (
          <TabsContent value="kpis" className="mt-4">
            <KpiTab companyId={companyId} ready={ready} canManage={canManage}
              departments={departments} designations={designations} />
          </TabsContent>
        )}
        {isHr && (
          <TabsContent value="revisions" className="mt-4">
            <RevisionsTab companyId={companyId} ready={ready} canManage={canManage} />
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}
