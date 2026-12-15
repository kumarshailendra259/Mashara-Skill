import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Building } from "lucide-react";
import { toast } from "sonner";
import { CompanyFilter, PageHead, StatCard, useHrmsCompanies } from "@/components/hrms/common";
import DepartmentsTab from "@/components/hrms/DepartmentsTab";
import DesignationsTab from "@/components/hrms/DesignationsTab";
import OrgChartTab from "@/components/hrms/OrgChartTab";

export default function Organisation() {
  const { user } = useAuth();
  const { companies, companyId, setCompanyId, isSuper, ready } = useHrmsCompanies();
  const canManage = ["admin", "super_admin", "company_admin", "hr"].includes(user?.role);
  const [summary, setSummary] = useState(null);
  const [departments, setDepartments] = useState([]);
  const [staff, setStaff] = useState([]);
  const [tab, setTab] = useState("departments");

  const loadShared = useCallback(async () => {
    if (!ready) return;
    try {
      const [s, dpt, st] = await Promise.all([
        api.get("/hrms/org-summary", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/departments", { params: { company_id: companyId || undefined } }),
        api.get("/hrms/reporting/options", { params: { company_id: companyId || undefined } }),
      ]);
      setSummary(s.data); setDepartments(dpt.data || []); setStaff(st.data || []);
    } catch (e) { toast.error(formatError(e)); }
  }, [companyId, ready]);
  useEffect(() => { loadShared(); }, [loadShared]);

  const company = companies.find((c) => c.id === companyId);

  return (
    <div className="p-4 md:p-6 space-y-5" data-testid="hrms-organisation-page">
      <PageHead icon={Building} title="Department & Designation"
        subtitle="Company → department → designation → employee. One structure, used by every HR workflow."
        testId="organisation-head">
        {isSuper
          ? <CompanyFilter companies={companies} companyId={companyId} setCompanyId={setCompanyId} />
          : <span className="text-xs px-2 py-1 rounded-md" style={{ background: "var(--mod-soft)", color: "var(--mod)" }}
              data-testid="organisation-company-lock">{company?.name || "Your company"}</span>}
      </PageHead>

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <StatCard label="Departments" value={summary?.departments} hint={`${summary?.departments_active ?? 0} active`}
          onClick={() => setTab("departments")} testId="org-stat-departments" />
        <StatCard label="Designations" value={summary?.designations} hint={`${summary?.designations_active ?? 0} active`}
          onClick={() => setTab("designations")} testId="org-stat-designations" />
        <StatCard label="Employees" value={summary?.employees} hint="active staff in scope" testId="org-stat-employees" />
        <StatCard label="No department" value={summary?.unmapped_department} hint="employees to map"
          onClick={() => setTab("chart")} testId="org-stat-unmapped-dept" />
        <StatCard label="No designation" value={summary?.unmapped_designation} hint="employees to map"
          onClick={() => setTab("chart")} testId="org-stat-unmapped-desig" />
      </div>

      <Tabs value={tab} onValueChange={setTab} className="w-full">
        <TabsList data-testid="organisation-tabs">
          <TabsTrigger value="departments" data-testid="tab-departments">Departments</TabsTrigger>
          <TabsTrigger value="designations" data-testid="tab-designations">Designations</TabsTrigger>
          <TabsTrigger value="chart" data-testid="tab-org-chart">Organisation Chart</TabsTrigger>
        </TabsList>
        <TabsContent value="departments" className="mt-4">
          <DepartmentsTab companyId={companyId} ready={ready} staff={staff} canManage={canManage} onChanged={loadShared} />
        </TabsContent>
        <TabsContent value="designations" className="mt-4">
          <DesignationsTab companyId={companyId} ready={ready} departments={departments} canManage={canManage} onChanged={loadShared} />
        </TabsContent>
        <TabsContent value="chart" className="mt-4">
          <OrgChartTab companyId={companyId} ready={ready} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
