import React from "react";
import { useTabParam } from "@/hooks/useTabParam";
import { useAuth } from "@/context/AuthContext";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  IndianRupee, LayoutDashboard, Target, UtensilsCrossed, FileSignature, FileText,
  Banknote, Clock, Receipt, Undo2, BookOpen, Settings2, BarChart3, ShieldCheck, Database,
} from "lucide-react";
import DashboardTab from "./DashboardTab";
import ReadinessTab from "./ReadinessTab";
import MandaysTab from "./MandaysTab";
import DraftsTab from "./DraftsTab";
import InvoicesTab from "./InvoicesTab";
import ReceiptsTab from "./ReceiptsTab";
import OutstandingTab from "./OutstandingTab";
import TdsTab from "./TdsTab";
import RecoveryTab from "./RecoveryTab";
import LedgerTab from "./LedgerTab";
import ConfigTab from "./ConfigTab";
import MisTab from "./MisTab";
import MigrationTab from "./MigrationTab";
import AuditTab from "./AuditTab";

const CONFIG_ROLES = ["admin", "super_admin", "company_admin", "accountant"];

const TABS = [
  { key: "dashboard", label: "Dashboard", icon: LayoutDashboard, C: DashboardTab },
  { key: "readiness", label: "Milestone Billing", icon: Target, C: ReadinessTab },
  { key: "mandays", label: "Fooding & Mandays", icon: UtensilsCrossed, C: MandaysTab },
  { key: "drafts", label: "Bills & Approvals", icon: FileSignature, C: DraftsTab },
  { key: "invoices", label: "Invoice Register", icon: FileText, C: InvoicesTab },
  { key: "receipts", label: "Payment Received", icon: Banknote, C: ReceiptsTab },
  { key: "outstanding", label: "Outstanding", icon: Clock, C: OutstandingTab },
  { key: "tds", label: "TDS Receivable", icon: Receipt, C: TdsTab },
  { key: "recovery", label: "Recovery", icon: Undo2, C: RecoveryTab },
  { key: "ledger", label: "Candidate Ledger", icon: BookOpen, C: LedgerTab },
  { key: "config", label: "Billing Setup", icon: Settings2, C: ConfigTab, admin: true },
  { key: "mis", label: "MIS & Reports", icon: BarChart3, C: MisTab },
  { key: "migration", label: "Data Migration", icon: Database, C: MigrationTab, admin: true },
  { key: "audit", label: "Audit Trail", icon: ShieldCheck, C: AuditTab, admin: true },
];

export default function IncomeBilling() {
  const { user } = useAuth();
  const [tab, setTab] = useTabParam("dashboard");
  const isCfg = CONFIG_ROLES.includes(user?.role);
  const tabs = TABS.filter((t) => !t.admin || isCfg);
  const active = tabs.find((t) => t.key === tab) ? tab : "dashboard";

  return (
    <div className="space-y-5" data-testid="income-billing-page">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-[var(--border)] pb-4">
        <div>
          <div className="overline text-[var(--brand)]">/ finance · income</div>
          <h1 className="font-heading text-3xl font-black tracking-tight mt-1 flex items-center gap-2">
            <IndianRupee size={26} /> Income &amp; Billing Management
          </h1>
          <p className="text-sm text-[var(--muted)] mt-1 max-w-3xl">
            Work Order driven milestone billing, uniform, assessment, fooding and residential income —
            candidate-level ledger, approvals, receipts, TDS and profitability for every project.
          </p>
        </div>
      </div>

      <Tabs value={active} onValueChange={setTab}>
        <div className="overflow-x-auto no-print">
          <TabsList className="rounded-none h-auto flex-nowrap justify-start p-1">
            {tabs.map((t) => (
              <TabsTrigger key={t.key} value={t.key} data-testid={`income-tab-${t.key}`}
                className="rounded-none whitespace-nowrap gap-1.5 text-xs data-[state=active]:bg-[var(--brand)] data-[state=active]:text-white">
                <t.icon size={13} /> {t.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </div>
        {tabs.map(({ key, C }) => (
          <TabsContent key={key} value={key} className="mt-4">
            {active === key && <C />}
          </TabsContent>
        ))}
      </Tabs>
    </div>
  );
}
