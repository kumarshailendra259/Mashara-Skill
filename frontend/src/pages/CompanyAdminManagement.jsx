import React, { useState } from "react";
import { ShieldCheck, Building2, Network } from "lucide-react";
import Seo from "@/components/Seo";
import AdminsTab from "@/pages/compadmin/AdminsTab";
import MappingTab from "@/pages/compadmin/MappingTab";
import IsolationTab from "@/pages/compadmin/IsolationTab";

const TABS = [
  { key: "admins", label: "Company Admins", icon: ShieldCheck, Comp: AdminsTab },
  { key: "mapping", label: "Company Mapping", icon: Building2, Comp: MappingTab },
  { key: "isolation", label: "Isolation Report", icon: Network, Comp: IsolationTab },
];

export default function CompanyAdminManagement() {
  const [tab, setTab] = useState("admins");
  const Active = (TABS.find((t) => t.key === tab) || TABS[0]).Comp;

  return (
    <div className="space-y-5" data-testid="company-admin-management">
      <Seo title="Company Admin Management · Mashara Finance ERP" description="Super Admin console for company administrators, company mapping and tenant isolation." path="/company-admin-management" noindex />
      <div>
        <div className="overline text-[var(--brand)]">Administration · Company Management</div>
        <h1 className="font-heading text-2xl font-black tracking-tight text-slate-900 md:text-3xl">Company Admin Management</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-600">
          Create and govern the administrator of each company, map existing records to their owning company, and watch
          cross-company access. Only the Super Admin can open this screen.
        </p>
      </div>

      <div className="flex flex-wrap gap-1 border-b border-[var(--border)]">
        {TABS.map(({ key, label, icon: Icon }) => (
          <button key={key} type="button" onClick={() => setTab(key)}
            className={`-mb-px inline-flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm font-semibold transition-colors ${
              tab === key ? "border-[var(--brand)] text-[var(--brand)]" : "border-transparent text-slate-500 hover:text-slate-800"}`}
            data-testid={`cam-tab-${key}`}>
            <Icon size={15} /> {label}
          </button>
        ))}
      </div>

      <Active />
    </div>
  );
}
