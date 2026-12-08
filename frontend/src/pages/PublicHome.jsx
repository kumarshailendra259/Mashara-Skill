import React from "react";
import { Link } from "react-router-dom";
import Seo from "@/components/Seo";
import { Wallet, Users, Fingerprint, Building2, TrendingUp, FileSpreadsheet, ShieldCheck, ArrowRight } from "lucide-react";

const MODULES = [
  { icon: Wallet, h: "Payments & approvals", p: "Payment requests, vendor bills, advances and reimbursements move through a multi-level approval chain with mandatory remarks, bill previews and a full audit trail." },
  { icon: Users, h: "HRMS & payroll", p: "Employee records, salary structures, monthly payroll runs, disbursement tracking and payslips for every centre and project in one place." },
  { icon: Fingerprint, h: "Geo-fenced check-in", p: "Centre staff and trainers mark attendance from the staff app with a live photo and a location fence around the training centre." },
  { icon: Building2, h: "Centre operations", p: "Work orders, batches, enrolment, assessment, certification, placement and batch closure, each mapped to the centre that owns it." },
  { icon: FileSpreadsheet, h: "Statutory registers", p: "GST and TDS registers, bank books, partner settlements and the document studio that prints employer paperwork in bulk." },
  { icon: TrendingUp, h: "Live profit & loss", p: "Project-wise and centre-wise dashboards show committed spend, released payments, pending approvals and the monthly profit and loss position." },
];

export default function PublicHome() {
  return (
    <div className="min-h-screen bg-[var(--bg)]" data-testid="public-home">
      <Seo
        title="Mashara Finance ERP — Skill Centre Finance and Payroll"
        description="Mashara Finance ERP runs skill training centres end to end: payment approvals, payroll, attendance, GST and TDS registers and live project profit and loss."
        path="/"
        jsonLd={{
          "@context": "https://schema.org",
          "@type": "SoftwareApplication",
          name: "Mashara Finance ERP",
          applicationCategory: "BusinessApplication",
          operatingSystem: "Web",
          url: "https://finance.masharaskills.com/",
          publisher: { "@type": "Organization", name: "Mashara Enterprises", url: "https://finance.masharaskills.com/" },
        }}
      />

      <header className="relative overflow-hidden bg-[#0b1f4d] px-5 py-14 text-white sm:px-8 lg:px-16 lg:py-20">
        <div className="pointer-events-none absolute -right-32 -top-32 h-[520px] w-[520px] rounded-full bg-blue-400/20 blur-3xl" aria-hidden />
        <div className="relative mx-auto max-w-4xl">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center bg-white font-heading text-2xl font-black text-[#0b1f4d]">M</div>
            <div className="leading-tight">
              <div className="font-heading text-base font-black tracking-tight">Mashara Skills</div>
              <div className="text-[10px] uppercase tracking-[0.22em] text-white/60">Finance &amp; Ops Suite</div>
            </div>
          </div>
          <h1 className="mt-7 font-heading text-4xl font-black leading-[1.05] tracking-tight sm:text-5xl" data-testid="public-home-h1">
            Finance, payroll and approvals for skill training centres
          </h1>
          <p className="mt-4 max-w-2xl text-base leading-relaxed text-white/75">
            Mashara Finance ERP is the internal system that Mashara Enterprises and Mashara Skills use to run
            government-funded skill development projects — from the first work order to the last settled bill.
            Every centre, batch, employee, vendor payment and statutory register lives in one place, with
            role-based access so each team sees exactly the records it owns.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/login" className="inline-flex items-center gap-2 bg-white px-5 py-2.5 text-sm font-bold text-[#0b1f4d] transition-colors hover:bg-white/90" data-testid="public-home-login">
              Sign in to your workspace <ArrowRight size={15} />
            </Link>
            <Link to="/register" className="inline-flex items-center gap-2 border border-white/35 px-5 py-2.5 text-sm font-bold text-white transition-colors hover:bg-white/10" data-testid="public-home-register">
              Create a staff account
            </Link>
          </div>
          <div className="mt-5 flex items-center gap-1.5 text-[11px] text-white/55">
            <ShieldCheck size={13} /> Encrypted sessions · role-based access · complete audit trail
          </div>
        </div>
      </header>

      <main className="px-5 py-12 sm:px-8 lg:px-16">
        <div className="mx-auto max-w-5xl">
          <h2 className="font-heading text-xl font-black tracking-tight text-slate-900 md:text-2xl">What the system covers</h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-600">
            Skill training projects are funded against targets, audited against documents and paid against approvals.
            Mashara Finance ERP keeps those three threads tied together, so a payment can always be traced back to the
            work order, the batch and the person who approved it.
          </p>
          <div className="mt-7 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {MODULES.map(({ icon: Icon, h, p }) => (
              <div key={h} className="border border-[var(--border)] bg-white p-4" data-testid={`module-card-${h.split(" ")[0].toLowerCase()}`}>
                <Icon size={18} className="text-[var(--brand)]" />
                <h3 className="mt-2.5 font-heading text-sm font-bold text-slate-900">{h}</h3>
                <p className="mt-1.5 text-[13px] leading-relaxed text-slate-600">{p}</p>
              </div>
            ))}
          </div>

          <h2 className="mt-12 font-heading text-xl font-black tracking-tight text-slate-900 md:text-2xl">How a request travels</h2>
          <ol className="mt-4 grid gap-4 md:grid-cols-4">
            {[
              ["1 · Raise", "A centre manager raises a payment, advance or reimbursement request against a work order and attaches the bill, quotation and payee proof."],
              ["2 · Approve", "Each level of the approval chain reviews the same documents on screen, records mandatory remarks, and can approve, reject or send the request back for edits."],
              ["3 · Release", "At the final step the finance team records who released the money, from which bank account or partner, and the entry lands in the bank book."],
              ["4 · Report", "The payment is reflected in project and centre dashboards, the GST and TDS registers, partner settlements and the monthly profit and loss."],
            ].map(([h, p]) => (
              <li key={h} className="border-l-2 border-[var(--brand)] bg-white py-2 pl-3 pr-2">
                <div className="overline text-[10px] font-bold text-[var(--brand)]">{h}</div>
                <p className="mt-1 text-[13px] leading-relaxed text-slate-600">{p}</p>
              </li>
            ))}
          </ol>

          <h2 className="mt-12 font-heading text-xl font-black tracking-tight text-slate-900 md:text-2xl">Who uses it</h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-600">
            Access is granted by the finance team and is never open to the public. Centre managers and centre staff work
            on enrolment, attendance and batch closure for the centres mapped to them. Accountants and the finance team
            handle bills, bank entries and statutory registers. HR runs payroll and salary disbursement. Partners see the
            projects they are mapped to along with their own settlement statements, and auditors get read-only access to
            every record with its full approval history.
          </p>

          <div className="mt-10 flex flex-wrap gap-x-5 gap-y-2 border-t border-[var(--border)] pt-5 text-[13px]">
            <Link to="/login" className="font-semibold text-[var(--brand)] hover:underline">Sign in</Link>
            <Link to="/register" className="font-semibold text-[var(--brand)] hover:underline">Create a staff account</Link>
            <Link to="/forgot-password" className="font-semibold text-[var(--brand)] hover:underline">Reset your password</Link>
          </div>
          <div className="mt-4 text-[11px] text-[var(--muted)]">
            © {new Date().getFullYear()} Mashara Enterprises · Mashara Skills — Finance &amp; Operations Suite
          </div>
        </div>
      </main>
    </div>
  );
}
