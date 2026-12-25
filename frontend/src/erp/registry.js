// ERP module registry — the single source of truth for the modular navigation.
// Every real item REUSES an existing route with the same role gate, RBAC menu
// and subscription module as before. `planned` items have no screen yet.
import {
  Tags,
  LayoutDashboard, Building2, Users, MapPin, Briefcase, ArrowLeftRight, FileBarChart2, ShieldCheck,
  Package, ClipboardCheck, Layers, GitMerge, Settings2, Receipt, Inbox, History, Box, UserCog,
  FileSignature, Users2, UserPlus, Landmark, MessageSquare, Fingerprint, Wallet, PieChart, BarChart3,
  Target, Star, FileText, CreditCard, Building, Handshake, GraduationCap, Percent, Network,
  UtensilsCrossed, IndianRupee, ShoppingCart, BadgeCheck, Award, Flag, Truck, Undo2, Scale,
  PackageCheck, PackageMinus, BookOpen, CalendarCheck, CalendarDays, Clock, TrendingUp, DoorOpen,
  HeartPulse, Database, CalendarRange, FolderOpen, Calculator, TrendingDown, ClipboardList, Megaphone,
  PlusSquare, Banknote, FileSpreadsheet, ArrowRightLeft,
} from "lucide-react";

const FINANCE = ["admin", "partner", "senior_manager", "hr", "accountant"];
const R = {
  anyAdmin: ["admin", "company_admin"],
  superAdmin: ["admin"],
  adminManager: ["admin", "company_admin", "manager"],
  settlement: ["admin", "company_admin", "partner", "manager", "senior_manager", "accountant", "hr"],
  hrOrAdmin: ["admin", "company_admin", "hr"],
  hrAdminAcct: ["admin", "company_admin", "hr", "accountant"],
  hrLine: ["admin", "company_admin", "hr", "senior_manager", "manager", "center_manager"],
  candidate: ["admin", "company_admin", "hr", "manager", "center_manager", "partner"],
  bg: ["admin", "company_admin", "hr", "manager", "senior_manager", "accountant", "center_manager", "partner"],
  mis: ["admin", "company_admin", "hr", "manager", "senior_manager", "accountant", "center_manager", "partner", "staff", "center_staff"],
  finance: FINANCE,
  adminAccountant: ["admin", "company_admin", "accountant"],
  programs: [...FINANCE, "center_manager"],
  invoice: ["admin", "company_admin", "accountant", "hr", "senior_manager", "manager", "partner", "center_manager", "reporting_authority"],
  batchMgmt: ["admin", "company_admin", "manager", "senior_manager", "accountant", "hr", "center_manager", "partner"],
  batchStage: ["admin", "manager", "senior_manager", "accountant", "hr", "center_manager"],
  batchList: ["admin", "manager", "senior_manager", "accountant", "hr", "center_manager", "partner"],
  mess: ["admin", "senior_manager", "manager", "center_manager", "accountant", "mess_staff", "partner", "viewer"],
};

const theme = (primary, hover, soft, border, bar, sb, sbHover, sbDivider, sbText2, chart) =>
  ({ primary, hover, soft, border, bar, sb, sbHover, sbDivider, sbText2, chart });

// Center Management workflow: one page per function (same role lists as the server).
const co = (id, label, page, icon, sm, roles = R.batchStage) =>
  ({ id, label, to: `/center/${page}`, icon, roles, gm: "batch", sm });
const planned = (id, label, icon, note) => ({ id, label, icon, planned: true, note });
const approvals = (id, label) =>
  ({ id, label, to: "/pending-approvals", icon: Inbox, gm: "approvals", sm: "approvals.pending", badge: "pending_approvals" });

export const HOME_THEME = { bar: "#0B2F73", primary: "#2563EB" };

export const MODULES = [
  {
    key: "center", label: "Center Management", hi: "सेंटर प्रबंधन", menu: "erp.center", icon: Building2,
    tagline: "Training, batches, candidates, assessment, certification and placement",
    theme: theme("#2563EB", "#1D4ED8", "#EFF6FF", "#BFDBFE", "#0B2F73", "#0A2760", "#143A82", "#1E4594", "#C7D7F7",
      ["#2563EB", "#38BDF8", "#60A5FA", "#1D4ED8", "#93C5FD"]),
    filters: ["company", "project", "center", "work_order"],
    quick: [
      { item: "c-batches", label: "Create Batch", icon: PlusSquare },
      { item: "c-enroll", label: "Enroll Candidate", icon: UserPlus },
      { item: "c-attendance", label: "Mark Attendance", icon: CalendarCheck },
      { item: "c-assessment", label: "Upload Result", icon: ClipboardCheck },
      { item: "c-candidates", label: "Candidates", icon: GraduationCap },
    ],
    categories: [
      { key: "c-infra", label: "Center & Infrastructure", icon: Building2, items: [
        { id: "c-ops", label: "Center Operations Overview", to: "/dashboard", icon: LayoutDashboard, roles: ["center_manager"], sm: "dashboard" },
        { id: "c-centers", label: "Center Profile", to: "/centers", icon: MapPin, gm: "org", sm: "org.centers" },
        { id: "c-assets", label: "Infrastructure & Assets", to: "/assets?tab=assets", icon: Box, gm: "procurement" },
        planned("c-accreditation", "Accreditation & Inspection", ShieldCheck),
      ] },
      { key: "c-projects", label: "Project & Work Order", icon: Briefcase, items: [
        { id: "c-projects", label: "Projects", to: "/projects", icon: Briefcase, gm: "org", sm: "org.projects" },
        co("c-targets", "Work Orders & Target Allocation", "work-orders", Target, "batch.targets"),
      ] },
      { key: "c-batch", label: "Batch Management", icon: Layers, items: [
        co("c-batches", "Batch Creation & Tracking", "batches", Layers, "batch.creation", R.batchList),
        co("c-enroll", "Enrollment & Bulk Import", "enrollment", UserPlus, "batch.enrollment"),
        co("c-attendance", "Candidate Attendance", "attendance", CalendarCheck, "batch.attendance"),
        co("c-assessment", "Assessment & Results", "assessment", ClipboardCheck, "batch.assessment"),
        co("c-certification", "Certification", "certification", Award, "batch.certification"),
        co("c-placement", "Placement & Retention", "placement", BadgeCheck, "batch.placement"),
        co("c-closure", "Batch Closure", "closure", Flag, "batch.closure"),
      ] },
      { key: "c-candidates", flat: true, items: [
        { id: "c-candidates", label: "Candidate Management", to: "/candidates", icon: GraduationCap, roles: R.candidate, gm: "candidates", sm: "candidates.list" },
        { id: "c-milestones", label: "Milestone Readiness", to: "/income?tab=readiness", icon: Target, roles: R.programs, gm: "finance", sm: "finance.income_billing", sub: "finance" },
        { id: "c-portal", label: "SIDH / Sankalp / JSDMS Sync", to: "/portal-sync", icon: Network, roles: R.anyAdmin, gm: "batch" },
      ] },
      { key: "c-reports", label: "Reports & MIS", icon: BarChart3, items: [
        { id: "c-mis", label: "Center & Training MIS", to: "/mis", icon: BarChart3, roles: R.mis, gm: "finance", sub: "mis", def: true },
        { id: "c-mis-reports", label: "MIS Reports", to: "/mis?tab=reports", icon: FileBarChart2, roles: R.mis, gm: "finance", sub: "mis" },
      ] },
    ],
  },
  {
    key: "finance", label: "Finance Management", hi: "वित्त प्रबंधन", menu: "erp.finance", icon: IndianRupee,
    tagline: "Billing, payments, expenses, approvals, reconciliation and MIS",
    theme: theme("#059669", "#047857", "#ECFDF5", "#A7F3D0", "#064E3B", "#06402F", "#0B5A43", "#116B50", "#BFE8D8",
      ["#059669", "#2563EB", "#34D399", "#F59E0B", "#047857"]),
    filters: ["company", "project", "center", "work_order"],
    quick: [
      { item: "f-payment-requests", label: "Raise Payment", icon: FileSignature },
      { item: "f-expense", label: "Book Expense", icon: Receipt },
      { item: "f-income-milestone", label: "Raise Income Bill", icon: IndianRupee },
      { item: "f-income-receipts", label: "Payment Received", icon: Banknote },
      { item: "f-reports", label: "View Reports", icon: FileBarChart2 },
    ],
    categories: [
      { key: "f-income", label: "Income & Billing", icon: IndianRupee, items: [
        { id: "f-income-billing", label: "Income & Billing Management", to: "/income", icon: IndianRupee, roles: R.programs, gm: "finance", sm: "finance.income_billing", sub: "finance" },
        { id: "f-income-milestone", label: "Milestone & Component Billing", to: "/income?tab=readiness", icon: Target, roles: R.programs, gm: "finance", sm: "finance.income_billing", sub: "finance" },
        { id: "f-income-fooding", label: "Fooding & Mandays Billing", to: "/income?tab=mandays", icon: UtensilsCrossed, roles: R.programs, gm: "finance", sm: "finance.income_billing", sub: "finance" },
        { id: "f-income-receipts", label: "Payment Received & Outstanding", to: "/income?tab=receipts", icon: Banknote, roles: R.finance, gm: "finance", sm: "finance.income_billing", sub: "finance" },
        { id: "f-income-setup", label: "Work Order Billing Setup", to: "/income?tab=config", icon: Settings2, roles: R.adminAccountant, gm: "finance", sm: "finance.income_billing", sub: "finance" },
        { id: "f-milestones", label: "Income & Milestone Billing (legacy)", to: "/programs", icon: Layers, roles: R.programs, gm: "finance", sub: "finance" },
        { id: "f-invoices", label: "Invoices", to: "/invoices", icon: FileText, roles: R.invoice, gm: "finance", sub: "finance" },
        { id: "f-tracking", label: "Income & Payment Tracking", to: "/payment-dashboard", icon: PieChart, roles: R.finance, gm: "finance", sm: "finance.payment_tracker" },
      ] },
      { key: "f-spend", label: "Expenses & Payments", icon: CreditCard, items: [
        { id: "f-expense", label: "Expense Management", to: "/transactions?type=expense", icon: TrendingDown, roles: R.finance, gm: "finance", sm: "finance.expense", sub: "finance" },
        { id: "f-payment-requests", label: "Payment Requests & Processing", to: "/quotations", icon: FileSignature, deny: ["partner"], gm: "finance", sub: "finance" },
        { id: "f-transactions", label: "Transactions & Ledgers", to: "/transactions", icon: ArrowLeftRight, roles: R.finance, gm: "finance", sub: "finance", badge: "transactions", def: true },
        { id: "f-advances", label: "Advance Management & Settlement", to: "/advances", icon: Wallet, gm: "finance", sm: "finance.advances", sub: "finance" },
      ] },
      { key: "f-approvals", label: "Approvals", icon: ClipboardCheck, items: [
        approvals("f-pending", "Pending Approvals"),
        { id: "f-workflows", label: "Approval Workflow", to: "/approval-workflows", icon: GitMerge, roles: R.hrOrAdmin, gm: "approvals", sm: "approvals.workflow" },
        { id: "f-history", label: "Approval History", to: "/approvals", icon: History, roles: R.anyAdmin, gm: "approvals", sm: "approvals.history" },
      ] },
      { key: "f-mess", flat: true, items: [
        { id: "f-mess", label: "Mess Management", to: "/mess", icon: UtensilsCrossed, roles: R.mess, gm: "mess" },
      ] },
      { key: "f-bank", label: "Banking", icon: Landmark, items: [
        { id: "f-bank-recon", label: "Bank Reconciliation", to: "/bank-reconciliation", icon: Scale, roles: R.adminAccountant, gm: "finance", sm: "finance.accounts", sub: "finance" },
        { id: "f-bg", label: "Bank Guarantees", to: "/bank-guarantees", icon: Landmark, roles: R.bg, gm: "finance", sub: "bank_guarantee" },
      ] },
      { key: "f-tax", label: "TDS & GST Registers", icon: Receipt, items: [
        { id: "f-tds", label: "TDS Register", to: "/tds-register", icon: Receipt, roles: R.finance, gm: "finance", sub: "finance" },
        planned("f-gst", "GST Register", Calculator),
      ] },
      { key: "f-partner", flat: true, items: [
        { id: "f-settlement", label: "Partner Settlement", to: "/partner-settlement", icon: Handshake, roles: R.settlement, gm: "partnerships", sm: "partnerships.settlement" },
      ] },
      { key: "f-reports", label: "MIS & Financial Reports", icon: FileBarChart2, items: [
        { id: "f-analytics", label: "Financial Analytics", to: "/dashboard", icon: LayoutDashboard, roles: R.finance, sm: "dashboard" },
        { id: "f-reports", label: "Financial Reports", to: "/reports", icon: FileBarChart2, roles: R.finance, gm: "finance", sub: "finance", def: true },
        { id: "f-center-pnl", label: "Center-wise Profitability", to: "/reports?tab=center", icon: MapPin, roles: R.finance, gm: "finance", sub: "finance" },
        { id: "f-wo-pnl", label: "Work Order-wise Profitability", to: "/reports?tab=wo_pnl", icon: FileSpreadsheet, roles: R.finance, gm: "finance", sub: "finance" },
        { id: "f-mis", label: "MIS Dashboard", to: "/mis", icon: BarChart3, roles: R.mis, gm: "finance", sub: "mis" },
      ] },
    ],
  },
  {
    key: "vendor", label: "Vendor Management", hi: "वेंडर प्रबंधन", menu: "erp.vendor", icon: ShoppingCart,
    tagline: "Procurement, inventory, purchase, sales and vendor payments",
    theme: theme("#EA580C", "#C2410C", "#FFF7ED", "#FED7AA", "#7C2D12", "#6A2710", "#8A3616", "#9A4420", "#FCD9BD",
      ["#EA580C", "#2563EB", "#FB923C", "#16A34A", "#C2410C"]),
    filters: ["company", "center", "work_order"],
    quick: [
      { item: "v-vendors", label: "Add Vendor", icon: UserPlus },
      { item: "v-quotations", label: "Raise Payment Request", icon: FileSignature },
      { item: "v-requisition", label: "Purchase Requisition", icon: ClipboardList },
      { item: "v-transfers", label: "Transfer Asset", icon: ArrowRightLeft },
      { item: "v-stock", label: "View Stock", icon: Package },
    ],
    categories: [
      { key: "v-master", label: "Vendors & Items", icon: Users2, items: [
        { id: "v-vendors", label: "Vendor Master & Registration", to: "/vendors", icon: Users2, deny: ["partner"], gm: "procurement", sm: "procurement.vendors" },
        { id: "v-expense-heads", label: "Expense Head Master", to: "/expense-heads", icon: Tags, roles: R.anyAdmin, gm: "procurement", sm: "procurement.vendors" },
        planned("v-items", "Product & Item Master", Package, "Mess items are managed in Finance → Mess Management today"),
      ] },
      { key: "v-purchase", label: "Purchase", icon: ShoppingCart, items: [
        { id: "v-requisition", label: "Purchase Requisition", to: "/assets?tab=requests", icon: ClipboardList, gm: "procurement", sm: "procurement.purchase_requests", def: true },
        { id: "v-quotations", label: "Vendor Quotations & Payment Requests", to: "/quotations", icon: FileSignature, deny: ["partner"], gm: "finance", sub: "finance" },
        planned("v-compare", "Quotation Comparison", Scale),
        planned("v-po", "Purchase Order", FileText),
        planned("v-grn", "Goods In & Goods Receipt Note", PackageCheck, "Mess goods receipts are recorded in Mess Management today"),
      ] },
      { key: "v-sales", label: "Sales", icon: Truck, items: [
        planned("v-so", "Sales Order", FileText),
        planned("v-si", "Sales Invoice", Receipt),
        planned("v-returns", "Purchase & Sales Returns", Undo2),
        planned("v-challan", "Delivery Challan", Truck),
      ] },
      { key: "v-inventory", label: "Inventory", icon: Package, items: [
        { id: "v-stock", label: "Inventory & Stock Register", to: "/stock", icon: Package, gm: "procurement" },
        { id: "v-assets", label: "Asset Register", to: "/assets?tab=assets", icon: Box, gm: "procurement" },
        { id: "v-transfers", label: "Center-to-Center Transfer", to: "/assets?tab=transfers", icon: ArrowRightLeft, gm: "procurement" },
        planned("v-issue", "Goods Out & Material Issue", PackageMinus, "Mess consumption is recorded in Mess Management today"),
      ] },
      { key: "v-payments", label: "Vendor Payments", icon: CreditCard, items: [
        approvals("v-approvals", "Pending Approvals"),
        planned("v-invoices", "Vendor Invoices", FileText),
        planned("v-ledger", "Vendor Ledger", BookOpen),
        planned("v-reports", "Procurement & Inventory Reports", FileBarChart2),
      ] },
    ],
  },
  {
    key: "hrms", label: "HRMS", hi: "एचआरएमएस", menu: "erp.hrms", icon: Users,
    tagline: "Employees, attendance, leave, payroll, benefits and exit",
    theme: theme("#7C3AED", "#6D28D9", "#F5F3FF", "#DDD6FE", "#4C1D95", "#3E1880", "#52249F", "#6331B5", "#DDD0FB",
      ["#7C3AED", "#A78BFA", "#2563EB", "#F59E0B", "#6D28D9"]),
    filters: ["company", "center"],
    quick: [
      { item: "h-staff", label: "Add Employee", icon: UserPlus },
      { item: "h-attendance", label: "Mark Attendance", icon: CalendarCheck },
      { item: "h-payroll", label: "Process Payroll", icon: Banknote },
      { item: "h-leaves", label: "Leave Requests", icon: CalendarDays },
      { item: "h-checkin", label: "My Check-in", icon: Fingerprint },
    ],
    categories: [
      { key: "h-employees", label: "Employees", icon: Users, items: [
        { id: "h-staff", label: "Staff Profile", to: "/hrms?tab=staff", icon: Users, gm: "hr", sm: "hr.employees", sub: "hr" },
        planned("h-onboarding", "Employee Onboarding", UserPlus, "Offer letters are issued from Staff Profile today"),
        { id: "h-dept", label: "Department & Designation", to: "/hrms/organisation", icon: Building, roles: R.hrLine, gm: "hr", sm: "hr.org", sub: "hr" },
        { id: "h-reporting", label: "Reporting Manager", to: "/hrms/reporting", icon: Network, roles: R.hrLine, gm: "hr", sm: "hr.reporting", sub: "hr" },
        { id: "h-transfers", label: "Employee Transfers", to: "/employee-transfers", icon: UserCog, roles: R.hrLine, gm: "hr", sub: "hr" },
        planned("h-docs", "Employee Documents", FolderOpen, "Available inside each Staff Profile today"),
      ] },
      { key: "h-attendance", label: "Attendance & Leave", icon: CalendarCheck, items: [
        { id: "h-attendance", label: "Staff Attendance & Regularization", to: "/hrms?tab=attendance", icon: CalendarCheck, gm: "hr", sm: "hr.attendance", sub: "hr" },
        { id: "h-checkin", label: "My Check-in", to: "/check-in", icon: Fingerprint },
        { id: "h-shifts", label: "Shift Management", to: "/hr-settings?tab=shifts", icon: Clock, roles: R.hrOrAdmin, gm: "hr", sm: "hr.shifts", sub: "hr" },
        { id: "h-leaves", label: "Leave Management", to: "/hrms?tab=leaves", icon: CalendarDays, gm: "hr", sm: "hr.leave", sub: "hr" },
        { id: "h-leave-alloc", label: "Leave Allocation", to: "/hr-settings?tab=leave_allocation", icon: Wallet, roles: R.hrOrAdmin, gm: "hr", sm: "hr.leave", sub: "hr" },
        { id: "h-holidays", label: "Holiday Calendar", to: "/hr-settings?tab=holidays", icon: CalendarRange, roles: R.hrOrAdmin, gm: "hr", sm: "hr.holidays", sub: "hr", def: true },
      ] },
      { key: "h-payroll", label: "Payroll", icon: Wallet, items: [
        planned("h-structure", "Salary Structure", Calculator, "Salary is set on each staff profile today"),
        { id: "h-payroll", label: "Payroll Processing & HR Review", to: "/hrms?tab=payroll", icon: Banknote, gm: "hr", sm: "hr.payroll", sub: "hr", badge: "HRMS" },
        approvals("h-salary-approval", "Salary Approval"),
        { id: "h-payslips", label: "Payslips", to: "/hr-settings?tab=salary_slips", icon: Receipt, roles: R.hrOrAdmin, gm: "hr", sm: "hr.settings", sub: "hr" },
        { id: "h-reimb", label: "Reimbursements", to: "/hrms?tab=reimb", icon: Receipt, gm: "hr", sub: "hr", def: true },
        { id: "h-history", label: "Staff Financial History", to: "/hrms/financial-history", icon: Wallet, roles: R.hrAdminAcct, gm: "hr", sub: "payroll" },
        planned("h-pf", "PF, ESIC & Employee Benefits", HeartPulse),
      ] },
      { key: "h-growth", label: "Performance & Exit", icon: TrendingUp, items: [
        { id: "h-appraisal", label: "Performance & Appraisal", to: "/hrms/appraisal", icon: TrendingUp, sub: "hr" },
        { id: "h-exit", label: "Resignation & Exit Management", to: "/hrms/exit", icon: DoorOpen, sub: "hr" },
        { id: "h-fnf", label: "Full & Final Settlement", to: "/hrms/settlement", icon: Handshake, sub: "hr" },
      ] },
      { key: "h-settings", label: "Reports & Settings", icon: Settings2, items: [
        planned("h-reports", "HR & Payroll Reports", FileBarChart2),
        { id: "h-settings", label: "HR Settings", to: "/hr-settings?tab=announcements", icon: Megaphone, roles: R.hrOrAdmin, gm: "hr", sm: "hr.settings", sub: "hr" },
        { id: "h-geofences", label: "Geofences", to: "/hr-settings?tab=geofences", icon: MapPin, roles: R.hrOrAdmin, gm: "hr", sm: "hr.geofences", sub: "hr" },
        { id: "h-offers", label: "Offer Letter Templates", to: "/hr-settings?tab=offer_letters", icon: FileText, roles: R.hrOrAdmin, gm: "hr", sm: "hr.settings", sub: "hr" },
        { id: "h-policy", label: "HR Policy & Letter Templates", to: "/hrms/hr-policy", icon: FileSignature, roles: R.hrAdminAcct, gm: "hr", sm: "hr.settings", sub: "hr" },
        { id: "h-profile", label: "My Profile", to: "/me/profile", icon: UserCog },
      ] },
    ],
  },
  {
    key: "admin", label: "Administration", hi: "प्रशासन", menu: "erp.admin", icon: Settings2, secondary: true,
    tagline: "Masters, users, roles, workflows, integrations and system settings",
    theme: theme("#3B82F6", "#2563EB", "#F1F5F9", "#CBD5E1", "#0F172A", "#111C33", "#1E293B", "#334155", "#CBD5E1",
      ["#475569", "#3B82F6", "#94A3B8", "#0EA5E9", "#334155"]),
    filters: [],
    quick: [
      { item: "a-users", label: "Manage Users", icon: ShieldCheck },
      { item: "a-roles", label: "Roles & Permissions", icon: ShieldCheck },
      { item: "a-docstudio", label: "Documents Studio", icon: FileSignature },
      { item: "a-centers", label: "Center Master", icon: MapPin },
      { item: "a-workflows", label: "Approval Workflows", icon: GitMerge },
      { item: "a-notifications", label: "WhatsApp Settings", icon: MessageSquare },
    ],
    categories: [
      { key: "a-masters", label: "Masters", icon: Building2, items: [
        { id: "a-companies", label: "Company Master", to: "/companies", icon: Building2, superOnly: true, gm: "org", sm: "org.companies" },
        { id: "a-partners", label: "Partner Master", to: "/partners", icon: Users, gm: "org", sm: "org.partners" },
        { id: "a-centers", label: "Center Master", to: "/centers", icon: MapPin, gm: "org", sm: "org.centers" },
        { id: "a-center-access", label: "Center Codes & Access", to: "/center-management", icon: MapPin, roles: R.anyAdmin, gm: "org", sm: "org.centers" },
        { id: "a-projects", label: "Project Master", to: "/projects", icon: Briefcase, gm: "org", sm: "org.projects" },
        { id: "a-courses", label: "Course & Job Role Master", to: "/course-master", icon: GraduationCap, roles: R.batchMgmt, gm: "org" },
        { id: "a-rates", label: "Rate Configuration", to: "/rate-config", icon: Percent, roles: R.anyAdmin, gm: "batch" },
        { id: "a-mappings", label: "Entity Mapping", to: "/entity-mappings", icon: Network, roles: R.anyAdmin, gm: "org" },
        { id: "a-ratings", label: "Partner Ratings & Associations", to: "/partner-associations", icon: Star, roles: R.adminManager, gm: "partnerships", sm: "partnerships.mapping" },
      ] },
      { key: "a-access", label: "Users & Access", icon: ShieldCheck, items: [
        { id: "a-company-admins", label: "Company Admin Management", to: "/company-admin-management", icon: Building, superOnly: true, gm: "org", sm: "org.users" },
        { id: "a-users", label: "User Management & Center Mapping", to: "/users", icon: ShieldCheck, roles: R.anyAdmin, gm: "hr", sm: "org.users" },
        { id: "a-roles", label: "Roles & Permissions", to: "/menu-access-control", icon: ShieldCheck, roles: R.anyAdmin, gm: "org", sm: "org.roles" },
        { id: "a-workflows", label: "Approval Workflow Configuration", to: "/approval-workflows", icon: GitMerge, roles: R.hrOrAdmin, gm: "approvals", sm: "approvals.workflow" },
        { id: "a-login-history", label: "Audit Logs & Login History", to: "/login-history", icon: History, roles: R.anyAdmin, gm: "hr" },
        { id: "a-approval-log", label: "Approval Audit Log", to: "/approvals", icon: ClipboardCheck, roles: R.anyAdmin, gm: "approvals", sm: "approvals.history" },
      ] },
      { key: "a-integrations", label: "Integrations", icon: Network, items: [
        { id: "a-notifications", label: "SMS & WhatsApp Settings", to: "/notifications", icon: MessageSquare, roles: R.anyAdmin, gm: "approvals", sub: "notifications" },
        { id: "a-portal", label: "External Portal Integrations", to: "/portal-sync", icon: Network, roles: R.anyAdmin, gm: "batch" },
      ] },
      { key: "a-docstudio", label: "Documents Studio", icon: FolderOpen, items: [
        { id: "a-docstudio", label: "Documents Studio", to: "/documents-studio", icon: FileSignature, roles: R.anyAdmin, gm: "org" },
        { id: "a-inout", label: "Monthly IN-OUT Report", to: "/inout-report", icon: CalendarDays, roles: ["admin", "super_admin", "company_admin", "manager", "center_manager", "hr"], gm: "batch" },
      ] },
      { key: "a-system", label: "System", icon: Settings2, items: [
        planned("a-fy", "Financial Year Settings", CalendarRange, "Use the Financial Year selector in the top bar today"),
        { id: "a-subscription", label: "Subscription & Billing", to: "/subscription", icon: CreditCard, roles: R.anyAdmin, gm: "subscription" },
        { id: "a-tenants", label: "Tenant Companies", to: "/companies-admin", icon: Building, superOnly: true, gm: "subscription" },
        planned("a-backup", "Backup & System Settings", Database),
      ] },
    ],
  },
];

export const HOME_QUICK = [
  { module: "center", item: "c-batches", label: "Create Batch", icon: PlusSquare },
  { module: "finance", item: "f-payment-requests", label: "Raise Payment", icon: FileSignature },
  { module: "hrms", item: "h-payroll", label: "Run Payroll", icon: Banknote },
  { module: "finance", item: "f-pending", label: "Pending Approvals", icon: Inbox, badge: true },
];

export const dashboardPath = (key) => `/m/${key}`;

// Same role / RBAC gates the old sidebar applied, now per item.
// `superOnly` items are the global administrative surfaces (companies, company
// admins, platform settings) — every other item is shared by both admins.
export function canSeeItem(it, role, can, isSuperAdmin = false) {
  if (it.planned) return false;
  if (it.superOnly && !isSuperAdmin) return false;
  if (it.roles && !it.roles.includes(role)) return false;
  if (it.deny && it.deny.includes(role)) return false;
  if (it.gm && !can(it.gm, "view")) return false;
  if (it.sm && !can(it.sm, "view")) return false;
  return true;
}

// Modules the user may open: the module switch is on AND at least one real screen is visible.
export function visibleModules(role, can, isSuperAdmin = false) {
  return MODULES.map((m) => {
    const categories = m.categories
      .map((c) => ({ ...c, items: c.items.filter((it) => it.planned || canSeeItem(it, role, can, isSuperAdmin)) }))
      .filter((c) => c.items.length > 0);
    const items = categories.flatMap((c) => c.items.filter((it) => !it.planned).map((it) => ({ ...it, category: c })));
    return { ...m, categories, items };
  }).filter((m) => m.items.length > 0 && can(m.menu, "view"));
}

// How well a registry item matches the current URL (0 = not at all).
export function matchScore(it, pathname, search) {
  if (!it.to) return 0;
  const [path, qs] = it.to.split("?");
  if (pathname !== path && !pathname.startsWith(path + "/")) return 0;
  let score = (pathname === path ? 2 : 1) + path.length / 1000;
  if (qs) {
    const want = new URLSearchParams(qs);
    const have = new URLSearchParams(search);
    const ok = [...want].every(([k, v]) => have.get(k) === v || (have.get(k) === null && it.def));
    score += ok ? 1 : -0.5;
  } else if (it.def) {
    score += 0.25;
  }
  return score;
}

export function bestMatch(module, pathname, search) {
  let best = null;
  for (const it of module.items) {
    const score = matchScore(it, pathname, search);
    if (score > 0 && (!best || score > best.score)) best = { item: it, score };
  }
  return best;
}

export const themeVars = (th) => ({
  "--sb-bg": th.sb, "--sb-bg2": th.sbHover, "--sb-hover": th.sbHover, "--sb-divider": th.sbDivider,
  "--sb-text2": th.sbText2, "--sb-active": th.primary, "--sb-active2": th.hover,
  "--mod": th.primary, "--mod-hover": th.hover, "--mod-soft": th.soft, "--mod-border": th.border, "--mod-bar": th.bar,
});
