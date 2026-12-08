import React from "react";
import { Link } from "react-router-dom";

// Unique long-form copy for each public page. Keeps /login, /register and
// /forgot-password distinct from one another and from the home page.
const COPY = {
  login: {
    h2: "Signing in to Mashara Finance ERP",
    lead:
      "Mashara Finance ERP is the internal finance and operations system used by Mashara Enterprises and Mashara Skills to run government-funded skill training centres. Access is limited to employees, centre staff, partners and auditors who have been issued an account by the finance team.",
    sections: [
      {
        h: "What your account opens",
        p: "Once you sign in, the modules you can open depend on the role assigned to you. Centre managers see enrolment, attendance, assessment and batch closure for the centres mapped to them. Accountants and the finance team work on payment requests, vendor bills, advances, reimbursements, bank entries, GST and TDS registers, and the monthly profit and loss view. Partners see only the projects and centres they are mapped to, with their own settlement statements. HR users handle employee records, payroll runs and salary disbursement, while auditors and viewers get read-only access to the same records.",
      },
      {
        h: "Approvals, attendance and documents",
        p: "Every rupee that moves through a centre travels along an approval chain. Raisers submit a request with a bill, work order and payee proof; each approver reviews the same documents on screen and records mandatory remarks before approving, rejecting or sending the request back for edits. WhatsApp alerts keep approvers informed, and every action is written to an immutable audit log with a timestamp and the approver's name. Field and centre staff use the same login for geo-fenced check-in, photo attendance and the staff app on their phone.",
      },
      {
        h: "Trouble signing in?",
        p: "Use the same work email address that your administrator registered. If the password is not accepted, open the password reset page and request a one-time code on that email. Accounts are locked automatically after repeated failed attempts, so wait a few minutes before trying again. If your centre or company mapping looks wrong after signing in, contact the finance team rather than creating a second account, because duplicate accounts break approval routing and payroll mapping.",
      },
    ],
    links: [
      { to: "/register", label: "Create a staff account" },
      { to: "/forgot-password", label: "Reset your password" },
      { to: "/", label: "About Mashara Finance ERP" },
    ],
  },
  register: {
    h2: "Creating your Mashara Finance ERP account",
    lead:
      "This registration page is for staff of Mashara Enterprises and Mashara Skills who need access to the finance and operations system — centre managers, centre staff, accountants, HR, partners and viewers working on government-funded skill training projects.",
    sections: [
      {
        h: "Before you register",
        p: "Use your official work email address, because approval notifications, password resets and payroll documents are sent to that address only. Pick the role that matches the work you actually do: a centre manager raises and tracks batch-level expenses, centre staff record attendance and enrolment, accountants handle bills and bank entries, HR runs payroll, a partner sees only their own projects, and a viewer gets read-only reports. Administrator and super administrator roles are never created from this page; they are granted by the finance team from inside the application.",
      },
      {
        h: "What happens after you sign up",
        p: "Your account is created immediately, but it starts without any company or centre mapping. Until an administrator maps you to a company, a project and one or more centres, you will see an empty workspace. Ask the finance team to complete the mapping and to add you to the approval chain for your centre if you are expected to approve requests. Once mapped, your dashboard shows only the data for your own centres, and every report, payment request and payroll record you open is filtered by that mapping.",
      },
      {
        h: "Account security",
        p: "Choose a password of at least six characters that you do not use anywhere else, and never share it with colleagues — each approval is recorded against the person who signed in. Sessions are protected with encrypted cookies and cross-site request protection, and every login attempt is recorded in the login history that administrators can review. If you believe someone else knows your password, reset it straight away from the password reset page.",
      },
    ],
    links: [
      { to: "/login", label: "Already have an account? Sign in" },
      { to: "/forgot-password", label: "Reset your password" },
      { to: "/", label: "About Mashara Finance ERP" },
    ],
  },
  forgot: {
    h2: "Resetting your Mashara Finance ERP password",
    lead:
      "If you cannot sign in to the Mashara Finance ERP workspace, you can set a new password yourself in three steps without waiting for an administrator. The reset works for every role — centre staff, centre managers, accountants, HR, partners and viewers.",
    sections: [
      {
        h: "How the reset works",
        p: "First, enter the work email address your account was created with. If an account exists for that address, a one-time code is emailed to it; for security the same confirmation message is shown whether or not the address is registered, so nobody can use this page to discover which emails exist. Second, type the code you received to verify that you control the mailbox. Third, choose a new password and confirm it. You are then taken straight back to the sign-in page, or to the staff check-in app if that is where you started.",
      },
      {
        h: "If the code does not arrive",
        p: "Check the spam and promotions folders first, and confirm you used the exact work address your administrator registered — personal addresses will not receive the code. Codes expire after a short window, so request a fresh one rather than reusing an old email. If your mailbox is managed by your organisation, delivery may be delayed by a minute or two. When nothing arrives at all, the address is probably not the one on your account, and the finance team can confirm which email is registered for you.",
      },
      {
        h: "Keeping the account safe afterwards",
        p: "Pick a password you have not used on any other service and do not reuse an old one. Never pass the one-time code to anyone, including people claiming to be from the finance team — the code alone is enough to change your password. Every reset and every sign-in is recorded in the login history, so administrators can see when an account was last recovered and from where.",
      },
    ],
    links: [
      { to: "/login", label: "Back to sign in" },
      { to: "/register", label: "Create a staff account" },
      { to: "/", label: "About Mashara Finance ERP" },
    ],
  },
};

export default function SeoContent({ variant = "login" }) {
  const copy = COPY[variant] || COPY.login;
  return (
    <section className="border-t border-[var(--border)] bg-white px-5 py-10 sm:px-8 lg:px-16" data-testid={`seo-content-${variant}`}>
      <div className="mx-auto max-w-4xl">
        <h2 className="font-heading text-xl font-black tracking-tight text-slate-900 md:text-2xl">{copy.h2}</h2>
        <p className="mt-3 text-sm leading-relaxed text-slate-600">{copy.lead}</p>
        <div className="mt-6 grid gap-6 md:grid-cols-3">
          {copy.sections.map((s) => (
            <div key={s.h}>
              <h3 className="font-heading text-sm font-bold text-slate-900">{s.h}</h3>
              <p className="mt-1.5 text-[13px] leading-relaxed text-slate-600">{s.p}</p>
            </div>
          ))}
        </div>
        <nav className="mt-7 flex flex-wrap gap-x-5 gap-y-2 border-t border-[var(--border)] pt-4 text-[13px]">
          {copy.links.map((l) => (
            <Link key={l.to} to={l.to} className="font-semibold text-[var(--brand)] hover:underline">{l.label}</Link>
          ))}
        </nav>
      </div>
    </section>
  );
}
