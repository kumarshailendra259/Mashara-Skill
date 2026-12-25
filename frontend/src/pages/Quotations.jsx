import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { useSearchParams, Link } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { useFY } from "@/context/FYContext";
import { fyForDate, fyOptions, FY_ALL } from "@/lib/fy";
import { inr } from "@/lib/i18n";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription,
} from "@/components/ui/dialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Command, CommandInput, CommandList, CommandEmpty, CommandGroup, CommandItem,
} from "@/components/ui/command";
import { toast } from "sonner";
import { Plus, FileText, IndianRupee, Trash2, Info, CheckCircle2, XCircle, Clock, Paperclip, Undo2, Pencil, Check, ChevronsUpDown } from "lucide-react";

const STATUS_LABEL = {
  pending: { text: "Awaiting Approval", cls: "bg-amber-50 text-amber-700 border-amber-200" },
  approved: { text: "Approved · Awaiting Payment", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  payment_pending: { text: "Payment In Progress", cls: "bg-blue-50 text-blue-700 border-blue-200" },
  paid: { text: "Paid · Txn Created", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  rejected: { text: "Rejected", cls: "bg-red-50 text-red-700 border-red-200" },
  sent_back: { text: "Sent Back · Edits Required", cls: "bg-amber-50 text-amber-800 border-amber-300" },
  payment_sent_back: { text: "Payment Sent Back", cls: "bg-amber-50 text-amber-800 border-amber-300" },
};

/**
 * Quotation → QRN → Payment two-stage procurement workflow.
 * All non-partner roles can raise a quotation for a center they are assigned to.
 * On final approval a per-center QRN is stamped (e.g. PALOJORI-QRN-0042); the
 * initiator can then raise a payment request against that QRN. Final payment
 * approval auto-creates an EXPENSE transaction in that center's ledger.
 */
const todayStr = () => new Date().toISOString().slice(0, 10);

export default function Quotations() {
  const { user } = useAuth();
  const { fy: headerFy } = useFY();
  const [quotations, setQuotations] = useState([]);
  const [payments, setPayments] = useState([]);
  const [centers, setCenters] = useState([]);
  const [vendors, setVendors] = useState([]);
  const [busy, setBusy] = useState(false);
  const [openQ, setOpenQ] = useState(false);
  const [openP, setOpenP] = useState(false);
  const [payQuotation, setPayQuotation] = useState(null);
  const [statusFilter, setStatusFilter] = useState("all");
  const [urlParams, setUrlParams] = useSearchParams();
  const urlQ = (urlParams.get("q") || "").trim().toLowerCase();
  // Resubmit state — used when the raiser is fixing a sent-back quotation OR
  // sent-back payment. `resubmitMode` differentiates the two so the same dialog
  // reuses the correct field set and endpoint.
  const [resubmitMode, setResubmitMode] = useState(null); // "quotation" | "payment"
  const [editNote, setEditNote] = useState("");
  const [showIncomplete, setShowIncomplete] = useState(false);
  // Admin / Accountant revised approval of the sanctioned amount
  const [reviseFor, setReviseFor] = useState(null);
  const [reviseForm, setReviseForm] = useState({ amount: "", reason: "" });

  const isPartner = user?.role === "partner";
  // Only an Admin / Accountant may book a request into a Financial Year other than
  // the one its own date falls in (same rule as Mess + Transactions).
  const canPickFY = ["admin", "super_admin", "accountant"].includes(user?.role);

  const emptyQ = {
    center_id: "", category: "expense", description: "", vendor_name: "", vendor_id: "",
    estimated_amount: "", expected_delivery_date: "", purpose: "", work_order_id: "",
    date: todayStr(), financial_year: "", remarks: "", attachments: [],
    expense_head: "", expense_head_other: "", salary_month: "",
  };
  const [qForm, setQForm] = useState(emptyQ);
  const [vendorPickerOpen, setVendorPickerOpen] = useState(false);
  // FY suggested by the request date; the header FY is used as the prefill when the
  // user is allowed to choose a different year.
  const dateFY = fyForDate(qForm.date || todayStr());
  const effectiveFY = canPickFY ? (qForm.financial_year || dateFY) : dateFY;
  // Work Orders for the selected center (reused from Batch Management; mandatory on every quotation)
  const [workOrders, setWorkOrders] = useState([]);
  const [woLoading, setWoLoading] = useState(false);
  const [woPickerOpen, setWoPickerOpen] = useState(false);
  // Only the Work Orders mapped to the chosen Financial Year (rows without an FY stay visible).
  const woOptions = useMemo(
    () => workOrders.filter((w) => !w.fy || !effectiveFY || w.fy === effectiveFY),
    [workOrders, effectiveFY],
  );
  // Expense Head master of the selected center's company (auto-seeded server-side).
  const [expenseHeads, setExpenseHeads] = useState([]);
  const [headFilter, setHeadFilter] = useState("all");
  const selectedHead = useMemo(
    () => expenseHeads.find((h) => h.id === qForm.expense_head) || null,
    [expenseHeads, qForm.expense_head],
  );
  const isSalaryHead = selectedHead?.special === "salary";
  const isOtherHead = selectedHead?.special === "other";
  const needsHead = qForm.category === "expense";
  // Vendor Master only — active vendors authorised for the selected center.
  // The non-HRMS salary head is paid only to vendors marked as Support Staff.
  const vendorOptions = useMemo(
    () => vendors.filter((v) => v.active !== false
      && (!isSalaryHead || v.support_staff === true)
      && (!(v.center_ids || []).length || !qForm.center_id || (v.center_ids || []).includes(qForm.center_id))),
    [vendors, qForm.center_id, isSalaryHead],
  );
  useEffect(() => {
    if (!openQ || !qForm.center_id) { setWorkOrders([]); return; }
    let cancelled = false;
    setWoLoading(true);
    api.get("/work-orders", { params: { center_id: qForm.center_id, include_inactive: true } })
      .then((r) => { if (!cancelled) setWorkOrders(r.data || []); })
      .catch(() => { if (!cancelled) setWorkOrders([]); })
      .finally(() => { if (!cancelled) setWoLoading(false); });
    return () => { cancelled = true; };
  }, [openQ, qForm.center_id]);
  const [pForm, setPForm] = useState({
    actual_amount: "", payment_mode: "bank", payment_date: new Date().toISOString().slice(0, 10),
    notes: "", txn_type_override: "", attachments: [], remarks: "",
    payee_account_holder: "", payee_account_no: "", payee_ifsc: "", payee_bank_name: "",
    payee_upi_id: "", payee_proof_attachments: [],
    advance_request_id: "",
  });
  // My open advances (released with balance > 0) — powers the "Adjust against Advance" picker
  const [adjustableAdvances, setAdjustableAdvances] = useState([]);

  // Email-voucher-to-vendor dialog state
  const [voucherEmailPayment, setVoucherEmailPayment] = useState(null);
  const [voucherEmailForm, setVoucherEmailForm] = useState({ to_email: "", cc: "", subject: "", body: "" });
  const [voucherEmailBusy, setVoucherEmailBusy] = useState(false);

  const openEmailVoucher = (payment) => {
    setVoucherEmailPayment(payment);
    setVoucherEmailForm({
      to_email: "",
      cc: "",
      subject: `Payment Voucher ${payment.voucher_no || ""} — ${payment.vendor_name || ""}`,
      body: "",
    });
  };

  const submitVoucherEmail = async () => {
    if (!voucherEmailForm.to_email.trim()) { toast.error("Vendor email required"); return; }
    setVoucherEmailBusy(true);
    try {
      const cc = voucherEmailForm.cc.split(",").map((s) => s.trim()).filter(Boolean);
      const res = await api.post(`/payments/${voucherEmailPayment.id}/voucher/email`, {
        to_email: voucherEmailForm.to_email.trim(),
        subject: voucherEmailForm.subject || undefined,
        body: voucherEmailForm.body || undefined,
        cc: cc.length > 0 ? cc : undefined,
      });
      if (res.data?.emailed) {
        toast.success(`Voucher emailed to ${voucherEmailForm.to_email}`);
      } else {
        toast.error("Voucher email queued but Resend returned an error. Check backend logs.");
      }
      setVoucherEmailPayment(null);
    } catch (e) { toast.error(formatError(e)); }
    finally { setVoucherEmailBusy(false); }
  };
  const [uploading, setUploading] = useState(false);

  // Single reusable upload helper — pushes into either qForm.attachments or pForm.attachments.
  // `targetField` lets us route uploads into secondary lists like pForm.payee_proof_attachments.
  const uploadAttachment = async (e, setter, targetField = "attachments") => {
    const f = e.target.files?.[0]; if (!f) return;
    setUploading(true);
    try {
      const fd = new FormData(); fd.append("file", f);
      const { data } = await api.post("/files/upload", fd, { headers: { "Content-Type": "multipart/form-data" } });
      setter((s) => ({ ...s, [targetField]: [...(s[targetField] || []), data] }));
      toast.success("File attached");
    } catch (err) { toast.error(formatError(err)); }
    finally { setUploading(false); e.target.value = ""; }
  };
  const removeAttachment = (id, setter, targetField = "attachments") =>
    setter((s) => ({ ...s, [targetField]: (s[targetField] || []).filter((a) => a.id !== id) }));

  const load = async () => {
    try {
      const [q, p, c, v] = await Promise.all([
        api.get("/quotations"),
        api.get("/payments"),
        api.get("/entities/center"),
        api.get("/vendors").catch(() => ({ data: [] })),
      ]);
      setQuotations(q.data || []);
      setPayments(p.data || []);
      setCenters(c.data || []);
      setVendors(v.data || []);
    } catch (e) {
      toast.error(formatError(e));
    }
  };

  useEffect(() => { load(); }, []);

  // Expense heads follow the center's company; cleared when no center is chosen.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!qForm.center_id) { setExpenseHeads([]); return; }
      try {
        const r = await api.get("/expense-heads", { params: { center_id: qForm.center_id } });
        if (!cancelled) setExpenseHeads(r.data || []);
      } catch { if (!cancelled) setExpenseHeads([]); }
    })();
    return () => { cancelled = true; };
  }, [qForm.center_id]);

  // A vendor that is no longer eligible (non-support-staff) is dropped when the
  // salary head is picked, so the raiser must choose a Support Staff vendor.
  useEffect(() => {
    if (!isSalaryHead || !qForm.vendor_id) return;
    const v = vendors.find((x) => x.id === qForm.vendor_id);
    if (v && v.support_staff !== true) setQForm((f) => ({ ...f, vendor_id: "", vendor_name: "" }));
  }, [isSalaryHead, qForm.vendor_id, vendors]);

  // Expense Head options for the list filter come from the rows on screen, so the
  // filter always matches what exists (old rows without a head stay reachable).
  const headFilterOptions = useMemo(() => {
    const m = new Map();
    quotations.forEach((q) => {
      if (q.expense_head_label) m.set(q.expense_head_label, (m.get(q.expense_head_label) || 0) + 1);
    });
    return [...m.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [quotations]);

  const filtered = useMemo(() => {
    return quotations.filter((q) => (statusFilter === "all" || q.status === statusFilter)
      && (!showIncomplete || q.mapping_complete === false)
      && (headFilter === "all"
        || (headFilter === "__none__" ? !q.expense_head_label : q.expense_head_label === headFilter))
      && (!urlQ || `${q.qrn || ""} ${q.vendor_name || ""} ${q.description || ""}`.toLowerCase().includes(urlQ)));
  }, [quotations, statusFilter, urlQ, showIncomplete, headFilter]);

  const submitRevise = async () => {
    if (!reviseFor) return;
    if (!Number(reviseForm.amount) || Number(reviseForm.amount) <= 0) { toast.error("Revised amount daaliye"); return; }
    if ((reviseForm.reason || "").trim().length < 5) { toast.error("Revision ka reason likhiye (min 5 akshar)"); return; }
    setBusy(true);
    try {
      await api.post(`/quotations/${reviseFor.id}/revise-amount`, {
        amount: parseFloat(reviseForm.amount), reason: reviseForm.reason.trim(),
      });
      toast.success("Approved amount revised");
      setReviseFor(null);
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const submitQuotation = async () => {
    if (!qForm.center_id) { toast.error("Center select kariye"); return; }
    if (!qForm.work_order_id) { toast.error("Work Order select karna zaroori hai"); return; }
    if (!qForm.vendor_id) { toast.error("Registered vendor select kariye — manual vendor entry band hai"); return; }
    if (!qForm.estimated_amount || Number(qForm.estimated_amount) <= 0) { toast.error("Estimated amount daaliye"); return; }
    if (!qForm.description.trim()) { toast.error("Description of item / service likhna zaroori hai"); return; }
    if ((qForm.attachments || []).length === 0) {
      toast.error("Kam se kam ek supporting document attach kariye (quotation / proforma invoice / estimate)"); return;
    }
    if ((qForm.remarks || "").trim().length < 3) { toast.error("Remarks / justification likhna zaroori hai (min 3 akshar)"); return; }
    if (needsHead && !qForm.expense_head) { toast.error("Expense Head select kariye"); return; }
    if (needsHead && isOtherHead && (qForm.expense_head_other || "").trim().length < 3) {
      toast.error("Expense head specify kariye (min 3 akshar)"); return;
    }
    if (needsHead && isSalaryHead && !qForm.salary_month) { toast.error("Salary Month select kariye"); return; }
    if (resubmitMode === "quotation" && (!editNote.trim() || editNote.trim().length < 3)) {
      toast.error("Edit note (kya change kiya as per remarks) required — min 3 chars");
      return;
    }
    setBusy(true);
    try {
      if (resubmitMode === "quotation" && qForm._resubmit_id) {
        await api.post(`/quotations/${qForm._resubmit_id}/resubmit`, {
          description: qForm.description,
          vendor_id: qForm.vendor_id,
          estimated_amount: parseFloat(qForm.estimated_amount),
          expected_delivery_date: qForm.expected_delivery_date || null,
          purpose: qForm.purpose || null,
          work_order_id: qForm.work_order_id,
          remarks: qForm.remarks.trim(),
          financial_year: canPickFY && qForm.financial_year ? qForm.financial_year : null,
          attachments: qForm.attachments || [],
          expense_head: needsHead ? qForm.expense_head : null,
          expense_head_other: needsHead && isOtherHead ? (qForm.expense_head_other || "").trim() : null,
          salary_month: needsHead && isSalaryHead ? qForm.salary_month : null,
          edit_note: editNote.trim(),
        });
        toast.success("Quotation resubmitted — re-entering approval chain");
      } else {
        await api.post("/quotations", {
          ...qForm,
          estimated_amount: parseFloat(qForm.estimated_amount),
          expected_delivery_date: qForm.expected_delivery_date || null,
          remarks: qForm.remarks.trim(),
          financial_year: canPickFY && qForm.financial_year ? qForm.financial_year : null,
          attachments: qForm.attachments || [],
          expense_head: needsHead ? qForm.expense_head : null,
          expense_head_other: needsHead && isOtherHead ? (qForm.expense_head_other || "").trim() : null,
          salary_month: needsHead && isSalaryHead ? qForm.salary_month : null,
        });
        toast.success("Quotation raised — routing for approval");
      }
      setOpenQ(false);
      setQForm(emptyQ);
      setResubmitMode(null);
      setEditNote("");
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const openPayment = async (q) => {
    setPayQuotation(q);
    // Fetch open advances (own) so the user can offset this payment against one.
    let advs = [];
    try {
      const { data } = await api.get("/advance-requests/adjustable");
      advs = data || [];
    } catch (_e) { advs = []; }
    setAdjustableAdvances(advs);
    // Verified bank details come from the Vendor Master record linked to the quotation.
    const v = q.vendor_id ? vendors.find((x) => x.id === q.vendor_id) : null;
    const bank = q.vendor_bank || {};
    setPForm({
      actual_amount: String(q.available_amount ?? q.approved_amount ?? q.estimated_amount ?? ""),
      payment_mode: "bank",
      payment_date: new Date().toISOString().slice(0, 10),
      notes: "",
      remarks: "",
      txn_type_override: "",
      attachments: [],
      payee_account_holder: bank.account_holder_name || v?.account_holder_name || v?.name || "",
      payee_account_no: bank.bank_account_no || v?.bank_account_no || "",
      payee_ifsc: bank.ifsc || v?.ifsc || "",
      payee_bank_name: bank.bank_name || v?.bank_name || "",
      payee_upi_id: "",
      payee_proof_attachments: [],
      advance_request_id: "",
    });
    setOpenP(true);
  };

  const submitPayment = async () => {
    if (!pForm.actual_amount) { toast.error("Enter actual amount"); return; }
    const approved = Number(payQuotation?.approved_amount ?? payQuotation?.estimated_amount ?? 0);
    if (approved > 0 && Number(pForm.actual_amount) > approved + 0.01) {
      toast.error(`Amount approved quotation amount (₹${approved.toLocaleString("en-IN")}) se zyada hai — Admin/Accountant revised approval zaroori hai`);
      return;
    }
    if ((pForm.remarks || "").trim().length < 3) {
      toast.error("Payment remarks likhna zaroori hai (min 3 akshar)"); return;
    }
    if ((pForm.attachments || []).length === 0) {
      toast.error("Payment proof / supporting document attach kariye (quotation ke attachments count nahi hote)"); return;
    }
    const mode = (pForm.payment_mode || "").toLowerCase();
    const isAdvAdjust = mode === "advance_adjustment";
    // Advance-funded payments skip payee-detail validation (no fresh outflow).
    if (isAdvAdjust) {
      if (!pForm.advance_request_id) {
        toast.error("Please pick an advance to adjust against"); return;
      }
      const adv = adjustableAdvances.find((a) => a.id === pForm.advance_request_id);
      if (adv && Number(pForm.actual_amount) > Number(adv.balance_amount || 0) + 0.01) {
        toast.error(`Amount exceeds advance balance (₹${Number(adv.balance_amount).toLocaleString('en-IN')})`);
        return;
      }
    } else if (mode === "bank" || mode === "cheque") {
      if (!pForm.payee_account_holder?.trim() || !pForm.payee_account_no?.trim() || !pForm.payee_ifsc?.trim() || !pForm.payee_bank_name?.trim()) {
        toast.error("Bank/Cheque payment ke liye Account Holder, Account No, IFSC aur Bank Name — sabhi mandatory hain");
        return;
      }
      if ((pForm.payee_proof_attachments || []).length === 0) {
        toast.error("Cancelled cheque ya bank passbook attach kariye (proof mandatory hai)");
        return;
      }
    } else if (mode === "upi") {
      if (!pForm.payee_upi_id?.trim()) {
        toast.error("UPI ID enter kariye"); return;
      }
      if ((pForm.payee_proof_attachments || []).length === 0) {
        toast.error("UPI QR screenshot attach kariye (proof mandatory hai)");
        return;
      }
    }
    setBusy(true);
    try {
      if (resubmitMode === "payment" && pForm._resubmit_id) {
        if (!editNote.trim() || editNote.trim().length < 3) {
          toast.error("Edit note required — min 3 chars");
          setBusy(false); return;
        }
        await api.post(`/payments/${pForm._resubmit_id}/resubmit`, {
          actual_amount: parseFloat(pForm.actual_amount),
          payment_mode: pForm.payment_mode || "bank",
          payment_date: pForm.payment_date || null,
          notes: pForm.notes || null,
          remarks: pForm.remarks.trim(),
          txn_type_override: pForm.txn_type_override || null,
          attachments: pForm.attachments || [],
          payee_account_holder: pForm.payee_account_holder || null,
          payee_account_no: pForm.payee_account_no || null,
          payee_ifsc: pForm.payee_ifsc || null,
          payee_bank_name: pForm.payee_bank_name || null,
          payee_upi_id: pForm.payee_upi_id || null,
          payee_proof_attachments: pForm.payee_proof_attachments || [],
          edit_note: editNote.trim(),
        });
        toast.success("Payment resubmitted — re-entering approval chain");
      } else {
        await api.post("/payments", {
          quotation_id: payQuotation.id,
          actual_amount: parseFloat(pForm.actual_amount),
          payment_mode: pForm.payment_mode || "bank",
          payment_date: pForm.payment_date || null,
          notes: pForm.notes || null,
          remarks: pForm.remarks.trim(),
          txn_type_override: pForm.txn_type_override || null,
          attachments: pForm.attachments || [],
          payee_account_holder: pForm.payee_account_holder || null,
          payee_account_no: pForm.payee_account_no || null,
          payee_ifsc: pForm.payee_ifsc || null,
          payee_bank_name: pForm.payee_bank_name || null,
          payee_upi_id: pForm.payee_upi_id || null,
          payee_proof_attachments: pForm.payee_proof_attachments || [],
          advance_request_id: pForm.advance_request_id || null,
        });
        toast.success("Payment request raised — routing for approval");
      }
      setOpenP(false);
      setPayQuotation(null);
      setResubmitMode(null);
      setEditNote("");
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const deleteQuotation = async (q) => {
    if (!window.confirm(`Delete quotation "${q.description.slice(0, 40)}"?`)) return;
    try {
      await api.delete(`/quotations/${q.id}`);
      toast.success("Deleted");
      load();
    } catch (e) { toast.error(formatError(e)); }
  };

  // ---- Resubmit handlers ----
  // Reuses the New Quotation dialog for editing a sent-back quotation and the
  // Raise Payment dialog for a sent-back payment. `resubmitMode` decides which
  // endpoint the Submit button hits.
  const openResubmitQuotation = (q) => {
    setQForm({
      center_id: q.center_id, category: q.category || "expense",
      description: q.description || "", vendor_name: q.vendor_name || "",
      vendor_id: q.vendor_id || "", estimated_amount: String(q.estimated_amount || ""),
      expected_delivery_date: q.expected_delivery_date || "",
      purpose: q.purpose || "", attachments: q.attachments || [],
      work_order_id: q.work_order_id || "",
      date: q.date || String(q.created_at || "").slice(0, 10) || todayStr(),
      financial_year: q.financial_year || "",
      remarks: q.remarks || "",
      expense_head: q.expense_head || "",
      expense_head_other: q.expense_head_other || "",
      salary_month: q.salary_month || "",
      _resubmit_id: q.id,
    });
    setResubmitMode("quotation");
    setEditNote("");
    setOpenQ(true);
  };
  const openResubmitPayment = (q, p) => {
    setPayQuotation(q);
    setPForm({
      actual_amount: String(p.actual_amount || q.estimated_amount || ""),
      payment_mode: p.payment_mode || "bank",
      payment_date: p.payment_date || new Date().toISOString().slice(0, 10),
      notes: p.notes || "",
      remarks: p.remarks || "",
      txn_type_override: p.txn_type_override || "",
      attachments: p.attachments || [],
      payee_account_holder: p.payee_account_holder || "",
      payee_account_no: p.payee_account_no || "",
      payee_ifsc: p.payee_ifsc || "",
      payee_bank_name: p.payee_bank_name || "",
      payee_upi_id: p.payee_upi_id || "",
      payee_proof_attachments: p.payee_proof_attachments || [],
      _resubmit_id: p.id,
    });
    setResubmitMode("payment");
    setEditNote("");
    setOpenP(true);
  };

  // The row reflects the live payment only — a rejected one is history, not the current state.
  const paymentFor = (qid) => payments.find((p) => p.quotation_id === qid && p.status !== "rejected");

  return (
    <div className="space-y-6" data-testid="quotations-page">
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="overline">HRMS · PROCUREMENT</div>
          <h1 className="font-heading font-bold text-3xl tracking-tight mt-1">Payment Requests</h1>
          <p className="text-sm text-[var(--muted)] mt-1 max-w-2xl">
            Raise a vendor quotation → get it approved (QRN stamped) → raise a payment request against the QRN
            → final approval auto-creates the expense transaction in the center.
          </p>
        </div>
        {!isPartner && (
          <div className="flex items-center gap-2">
            <a
              href={`${process.env.REACT_APP_BACKEND_URL}/api/quotations/export.csv`}
              className="inline-flex items-center gap-1 text-xs border border-[var(--border)] px-3 h-9 hover:bg-gray-50"
              data-testid="quotation-export-btn"
            >
              <FileText size={14} /> Export CSV
            </a>
            <Button
              onClick={() => {
                setQForm({ ...emptyQ, financial_year: canPickFY && headerFy !== FY_ALL ? headerFy : "" });
                setResubmitMode(null);
                setEditNote("");
                setOpenQ(true);
              }}
              className="rounded-none brand-btn" data-testid="quotation-add-btn"
            >
              <Plus size={16} className="mr-2" /> New Quotation
            </Button>
          </div>
        )}
      </div>

      {/* Filter */}
      <div className="flex flex-wrap gap-2 items-center">
{urlQ && (
          <button type="button" onClick={() => setUrlParams({}, { replace: true })} data-testid="quotation-search-chip"
            className="text-xs px-3 py-1 border border-[var(--brand)] text-[var(--brand)] bg-blue-50 hover:bg-blue-100 transition-colors">
            Search: “{urlParams.get("q")}” ✕
          </button>
        )}
        <span className="overline">Filter by status:</span>
        {["all", "pending", "sent_back", "approved", "payment_pending", "paid", "rejected"].map((s) => (
          <button
            key={s}
            onClick={() => setStatusFilter(s)}
            className={`text-xs px-3 py-1 border rounded-none transition ${statusFilter === s ? "bg-[var(--brand)] text-white border-[var(--brand)]" : "border-[var(--border)] hover:bg-gray-50"}`}
            data-testid={`quotation-filter-${s}`}
          >
            {s === "all" ? "All" : STATUS_LABEL[s]?.text || s}
          </button>
        ))}
        {headFilterOptions.length > 0 && (
          <Select value={headFilter} onValueChange={setHeadFilter}>
            <SelectTrigger className="h-[26px] w-[210px] text-xs rounded-none" data-testid="quotation-filter-head">
              <SelectValue placeholder="Expense Head" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All expense heads</SelectItem>
              {headFilterOptions.map(([label, count]) => (
                <SelectItem key={label} value={label}>{label} ({count})</SelectItem>
              ))}
              <SelectItem value="__none__">No expense head (old records)</SelectItem>
            </SelectContent>
          </Select>
        )}
        <button
          type="button"
          onClick={() => setShowIncomplete((v) => !v)}
          className={`text-xs px-3 py-1 border rounded-none transition ${showIncomplete ? "bg-amber-600 text-white border-amber-600" : "border-amber-300 text-amber-800 hover:bg-amber-50"}`}
          data-testid="quotation-filter-incomplete"
        >
          Needs Review (missing FY / WO / vendor / remarks)
        </button>
      </div>

      {/* Table */}
      <div className="swiss-card p-0 overflow-hidden">
        {filtered.length === 0 ? (
          <div className="p-8 text-center text-sm text-[var(--muted)]">
            No quotations {statusFilter !== "all" && `with status "${STATUS_LABEL[statusFilter]?.text || statusFilter}"`}.
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] overline bg-gray-50">
                <th className="text-left p-3">QRN</th>
                <th className="text-left p-3">FY</th>
                <th className="text-left p-3">Center</th>
                <th className="text-left p-3">Work Order</th>
                <th className="text-left p-3">Vendor · Description</th>
                <th className="text-left p-3">Category</th>
                <th className="text-left p-3">Expense Head</th>
                <th className="text-right p-3">Approved Amount</th>
                <th className="text-right p-3">Paid Amount</th>
                <th className="text-left p-3">Status</th>
                <th className="text-left p-3">Raised By</th>
                <th className="text-right p-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((q) => {
                const p = paymentFor(q.id);
                const st = STATUS_LABEL[q.status] || { text: q.status, cls: "bg-gray-100 text-gray-600 border-gray-200" };
                const canPay = q.status === "approved" && !q.payment_id && !isPartner;
                const canDelete = user?.role === "admin" || (q.created_by === user?.id && q.status === "pending");
                return (
                  <tr key={q.id} className="border-b border-[var(--border)] last:border-0" data-testid={`quotation-row-${q.id}`}>
                    <td className="p-3 num font-mono text-xs">
                      {q.qrn || <span className="text-[var(--muted)]">—</span>}
                      {q.mapping_complete === false && (
                        <div className="text-[9px] text-amber-800 bg-amber-50 border border-amber-300 px-1 mt-1 inline-block" data-testid={`q-needs-review-${q.id}`}>
                          NEEDS REVIEW
                        </div>
                      )}
                    </td>
                    <td className="p-3 text-xs whitespace-nowrap" data-testid={`quotation-fy-${q.id}`}>
                      {q.financial_year ? `FY ${q.financial_year}` : <span className="text-[var(--muted)]">—</span>}
                    </td>
                    <td className="p-3">{q.center_name || <span className="text-[var(--muted)]">—</span>}</td>
                    <td className="p-3 whitespace-nowrap" data-testid={`quotation-wo-${q.id}`}>
                      {q.work_order_no
                        ? <span className="font-mono text-xs px-1.5 py-0.5 bg-slate-100 border border-slate-200 whitespace-nowrap">{q.work_order_no}</span>
                        : <span className="text-[var(--muted)]">—</span>}
                    </td>
                    <td className="p-3">
                      <div className="font-medium">{q.vendor_name}</div>
                      <div className="text-xs text-[var(--muted)] max-w-md truncate">{q.description}</div>
                      {q.purpose && <div className="text-[10px] text-[var(--muted)] mt-1">Purpose: {q.purpose}</div>}
                      {q.remarks && <div className="text-[10px] text-slate-700 mt-1" data-testid={`q-remarks-${q.id}`}>Remarks: {q.remarks}</div>}
                      {p?.remarks && <div className="text-[10px] text-blue-800 mt-1" data-testid={`p-remarks-${p.id}`}>Payment remarks: {p.remarks}</div>}
                      {q.status === "sent_back" && q.sent_back_reason && (
                        <div className="text-[10px] text-amber-900 bg-amber-50 border border-amber-300 px-2 py-1 mt-1" data-testid={`q-sentback-${q.id}`}>
                          ↩ Sent back by {q.sent_back_by_name || "Approver"}: &ldquo;{q.sent_back_reason}&rdquo;
                        </div>
                      )}
                      {p && p.status === "sent_back" && p.sent_back_reason && (
                        <div className="text-[10px] text-amber-900 bg-amber-50 border border-amber-300 px-2 py-1 mt-1" data-testid={`p-sentback-${p.id}`}>
                          ↩ Payment sent back by {p.sent_back_by_name || "Approver"}: &ldquo;{p.sent_back_reason}&rdquo;
                        </div>
                      )}
                      {(q.attachments || []).length > 0 && (
                        <div className="flex items-center gap-2 mt-1 flex-wrap">
                          {q.attachments.map((a) => (
                            <a key={a.id} href={`${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(a.path)}`} target="_blank" rel="noreferrer" className="text-[10px] text-[var(--brand)] hover:underline inline-flex items-center gap-1 border border-[var(--border)] px-1.5 py-0.5" data-testid={`q-row-attach-${a.id}`}>
                              <Paperclip size={10} /> {a.filename}
                            </a>
                          ))}
                        </div>
                      )}
                      {p && (p.attachments || []).length > 0 && (
                        <div className="flex items-center gap-2 mt-1 flex-wrap">
                          {p.attachments.map((a) => (
                            <a key={a.id} href={`${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(a.path)}`} target="_blank" rel="noreferrer" className="text-[10px] text-emerald-700 hover:underline inline-flex items-center gap-1 border border-emerald-200 bg-emerald-50 px-1.5 py-0.5">
                              <Paperclip size={10} /> pay · {a.filename}
                            </a>
                          ))}
                        </div>
                      )}
                      {/* Payee details preview — auditable inline, no need to open a dialog */}
                      {p && (p.payee_account_no || p.payee_upi_id) && (
                        <div className="text-[10px] text-[var(--muted)] mt-1" data-testid={`q-payee-${q.id}`}>
                          💳 <span className="uppercase font-semibold text-[var(--foreground)]">{p.payment_mode}</span>
                          {p.payee_upi_id && <> · UPI <span className="font-mono">{p.payee_upi_id}</span></>}
                          {p.payee_account_no && <>
                            {" "}· {p.payee_bank_name || "Bank"} · A/c <span className="font-mono">****{String(p.payee_account_no).slice(-4)}</span> · IFSC <span className="font-mono">{p.payee_ifsc}</span>
                          </>}
                        </div>
                      )}
                      {p && p.paid_by_name && (
                        <div className="text-[10px] text-emerald-800 bg-emerald-50 border border-emerald-200 px-2 py-0.5 mt-1 inline-block" data-testid={`q-paidby-${q.id}`}>
                          ✓ Paid by <strong>{p.paid_by_name}</strong>{p.paid_at && <> · {String(p.paid_at).slice(0, 10)}</>}
                        </div>
                      )}
                      {p && (p.payee_proof_attachments || []).length > 0 && (
                        <div className="flex items-center gap-2 mt-1 flex-wrap">
                          {p.payee_proof_attachments.map((a) => (
                            <a key={a.id} href={`${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(a.path)}`} target="_blank" rel="noreferrer" className="text-[10px] text-amber-800 hover:underline inline-flex items-center gap-1 border border-amber-300 bg-amber-50 px-1.5 py-0.5">
                              <Paperclip size={10} /> proof · {a.filename}
                            </a>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="p-3 capitalize">{q.category}</td>
                    <td className="p-3" data-testid={`quotation-head-${q.id}`}>
                      {q.expense_head_label ? (
                        <>
                          <div className="text-xs">{q.expense_head_label}</div>
                          {q.expense_head_other ? (
                            <div className="text-[10px] text-[var(--muted)]">{q.expense_head_other}</div>
                          ) : null}
                          {q.salary_month ? (
                            <div className="text-[10px] text-indigo-700">Salary {q.salary_month}</div>
                          ) : null}
                        </>
                      ) : <span className="text-[var(--muted)]">—</span>}
                    </td>
                    <td className="p-3 num font-medium">
                      {inr(q.approved_amount ?? q.estimated_amount)}
                      {q.revised_amount ? (
                        <div className="text-[9px] text-indigo-700 font-normal" data-testid={`quotation-revised-${q.id}`}>
                          revised · est. {inr(q.estimated_amount)}
                        </div>
                      ) : null}
                    </td>
                    <td className="p-3 num">
                      {q.paid_amount_total > 0
                        ? inr(q.paid_amount_total)
                        : (q.pending_payment_amount > 0
                          ? <span className="text-[11px] text-amber-700">{inr(q.pending_payment_amount)} in approval</span>
                          : <span className="text-[var(--muted)]">—</span>)}
                    </td>
                    <td className="p-3">
                      <span className={`text-xs px-2 py-0.5 border ${st.cls}`}>{st.text}</span>
                      <div className="text-[10px] text-[var(--muted)] mt-1">Lv {q.current_level ?? "—"}/{(q.chain_snapshot || []).length}</div>
                      {(q.pending_with && q.pending_with.length > 0) && (
                        <div className="text-[10px] mt-1 text-amber-700" data-testid={`q-pending-with-${q.id}`}>
                          ⏳ {q.current_step_label && <strong>{q.current_step_label}</strong>}
                          {q.current_step_label && ": "}
                          {q.pending_with.slice(0, 2).map((u) => u.name).join(", ")}
                          {q.pending_with.length > 2 && ` +${q.pending_with.length - 2}`}
                        </div>
                      )}
                      {/* Approval history: shows who approved / rejected and their remarks so
                          the requester and downstream reviewers can trace the conditions
                          under which each level signed off. */}
                      {(q.chain_history || []).filter((h) => h.action !== "auto-skip").length > 0 && (
                        <div className="mt-2 space-y-1 border-l-2 border-emerald-200 pl-2" data-testid={`q-history-${q.id}`}>
                          {q.chain_history.filter((h) => h.action !== "auto-skip").map((h, i) => {
                            const sym = h.action === "reject" ? "✕" : (h.action === "send_back" ? "↩" : (h.action === "resubmit" ? "↻" : "✓"));
                            const cls = h.action === "reject" ? "text-red-700" : (h.action === "send_back" ? "text-amber-800" : (h.action === "resubmit" ? "text-blue-700" : "text-emerald-700"));
                            return (
                              <div key={i} className="text-[10px]">
                                <span className={cls}>
                                  {sym} {h.action === "resubmit" ? "Resubmit" : `L${h.level}`} · {h.by_user_name || "system"}
                                </span>
                                {h.remarks && <span className="text-[var(--muted)]"> — &ldquo;{h.remarks}&rdquo;</span>}
                                <span className="text-[var(--muted)]"> · {(h.at || "").slice(0, 10)}</span>
                              </div>
                            );
                          })}
                        </div>
                      )}
                      {/* Payment sub-status */}
                      {p && p.pending_with && p.pending_with.length > 0 && p.status !== "paid" && (
                        <div className="text-[10px] mt-1 text-blue-700">
                          💰 pay · {p.pending_with.slice(0, 2).map((u) => u.name).join(", ")}
                        </div>
                      )}
                      {p && (p.chain_history || []).filter((h) => h.action !== "auto-skip").length > 0 && (
                        <div className="mt-1 space-y-1 border-l-2 border-blue-200 pl-2">
                          {p.chain_history.filter((h) => h.action !== "auto-skip").map((h, i) => {
                            const sym = h.action === "reject" ? "✕" : (h.action === "send_back" ? "↩" : (h.action === "resubmit" ? "↻" : "✓"));
                            const cls = h.action === "reject" ? "text-red-700" : (h.action === "send_back" ? "text-amber-800" : (h.action === "resubmit" ? "text-blue-700" : "text-blue-700"));
                            return (
                              <div key={`p-${i}`} className="text-[10px]">
                                <span className={cls}>
                                  {sym} {h.action === "resubmit" ? "Resubmit" : `pay·L${h.level}`} · {h.by_user_name || "system"}
                                </span>
                                {h.remarks && <span className="text-[var(--muted)]"> — &ldquo;{h.remarks}&rdquo;</span>}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </td>
                    <td className="p-3 text-xs">{q.created_by_name}<div className="text-[10px] text-[var(--muted)]">{(q.created_at || "").slice(0, 10)}</div></td>
                    <td className="p-3 text-right">
                      <div className="flex justify-end gap-1">
                        {canPay && (
                          <Button size="sm" variant="outline" className="rounded-none text-xs" onClick={() => openPayment(q)} data-testid={`quotation-pay-${q.id}`}>
                            <IndianRupee size={12} className="mr-1" /> Raise Payment
                          </Button>
                        )}
                        {p && p.status === "paid" && (
                          <>
                            <a
                              href={`${process.env.REACT_APP_BACKEND_URL}/api/payments/${p.id}/voucher/download`}
                              target="_blank" rel="noreferrer"
                              className="inline-flex items-center gap-1 text-xs border border-emerald-300 bg-emerald-50 text-emerald-900 hover:bg-emerald-100 px-2 h-8"
                              data-testid={`voucher-download-${p.id}`}
                              title={`Payment Voucher ${p.voucher_no || ""}`}
                            >
                              <FileText size={12} /> Voucher
                            </a>
                            {(user?.role === "admin" || user?.role === "accountant" || user?.role === "hr" || user?.role === "senior_manager") && (
                              <Button
                                size="sm" variant="outline"
                                className="rounded-none text-xs border-indigo-300 text-indigo-800 hover:bg-indigo-50"
                                onClick={() => openEmailVoucher(p)}
                                data-testid={`voucher-email-${p.id}`}
                                title="Email voucher to vendor"
                              >
                                📧
                              </Button>
                            )}
                          </>
                        )}
                        {q.status === "sent_back" && (q.created_by === user?.id || user?.role === "admin") && (
                          <Button size="sm" variant="outline" className="rounded-none text-xs text-amber-800 border-amber-300 hover:bg-amber-50" onClick={() => openResubmitQuotation(q)} data-testid={`quotation-resubmit-${q.id}`}>
                            <Undo2 size={12} className="mr-1" /> Edit &amp; Resubmit
                          </Button>
                        )}
                        {p && p.status === "sent_back" && (p.created_by === user?.id || user?.role === "admin") && (
                          <Button size="sm" variant="outline" className="rounded-none text-xs text-amber-800 border-amber-300 hover:bg-amber-50" onClick={() => openResubmitPayment(q, p)} data-testid={`payment-resubmit-${p.id}`}>
                            <Pencil size={12} className="mr-1" /> Edit Payment &amp; Resubmit
                          </Button>
                        )}
                        {(user?.role === "admin" || user?.role === "accountant")
                          && ["approved", "payment_pending", "payment_sent_back"].includes(q.status) && (
                          <Button
                            size="sm" variant="outline"
                            className="rounded-none text-xs border-indigo-300 text-indigo-800 hover:bg-indigo-50"
                            onClick={() => { setReviseFor(q); setReviseForm({ amount: String(q.approved_amount ?? q.estimated_amount ?? ""), reason: "" }); }}
                            data-testid={`quotation-revise-${q.id}`}
                            title="Revise the approved amount"
                          >
                            Revise Amount
                          </Button>
                        )}
                        {canDelete && (
                          <Button size="sm" variant="outline" className="rounded-none h-8 px-2 text-[var(--danger)] hover:bg-red-50" onClick={() => deleteQuotation(q)} data-testid={`quotation-delete-${q.id}`}>
                            <Trash2 size={12} />
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Info banner */}
      <div className="bg-blue-50 border border-blue-200 p-4 flex items-start gap-3 text-sm">
        <Info size={18} className="text-blue-600 shrink-0 mt-0.5" />
        <div>
          <div className="font-semibold text-blue-900">How this works</div>
          <ul className="text-blue-900/80 text-xs mt-1 space-y-1">
            <li>1. Raise a quotation → routes through the <strong>Quotation approval chain</strong> (HR Settings → Approval Workflows).</li>
            <li>2. Final approval stamps a per-center <strong>QRN</strong> (e.g. <code>PALOJORI-QRN-0042</code>).</li>
            <li>3. You can then raise a Payment request against the QRN with the actual amount (editable).</li>
            <li>4. Payment routes through the <strong>Payment approval chain</strong>; final approval auto-creates an approved <strong>Expense</strong> transaction in the center.</li>
          </ul>
        </div>
      </div>

      {/* New quotation dialog */}
      <Dialog open={openQ} onOpenChange={(o) => { if (!o) { setOpenQ(false); setResubmitMode(null); setEditNote(""); } }}>
        <DialogContent className="rounded-none max-w-2xl" data-testid="quotation-form">
          <DialogHeader>
            <DialogTitle>{resubmitMode === "quotation" ? "Edit & Resubmit Quotation" : "New Quotation Request"}</DialogTitle>
            <DialogDescription>
              {resubmitMode === "quotation"
                ? "Approver ne request send-back ki hai. Fields update kariye aur edit note ke saath dobara submit kariye — chain Level 1 se restart hoga."
                : "Vendor quotation with estimated amount — approval workflow will route this for sign-off."}
            </DialogDescription>
          </DialogHeader>
          <div className="grid grid-cols-2 gap-3 max-h-[70vh] overflow-y-auto pr-1">
            <div className="col-span-2">
              <Label className="overline">Financial Year <span className="text-red-600">*</span></Label>
              <Select
                value={effectiveFY}
                onValueChange={(v) => setQForm({ ...qForm, financial_year: v, work_order_id: "" })}
                disabled={!canPickFY}
              >
                <SelectTrigger className="rounded-none disabled:opacity-100 disabled:bg-gray-50" data-testid="q-fy">
                  <SelectValue placeholder="Select financial year" />
                </SelectTrigger>
                <SelectContent>
                  {fyOptions().filter((o) => o.value !== FY_ALL).map((o) => (
                    <SelectItem key={o.value} value={o.value}>
                      {o.label}{o.value === dateFY ? " · request date" : ""}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <div className="text-[10px] text-[var(--muted)] mt-1">
                {canPickFY
                  ? "Header ka FY prefill hai — zaroorat par change kar sakte hain."
                  : "Request date ke FY par locked — sirf Admin / Accountant badal sakte hain."}
              </div>
            </div>
            <div className="col-span-2">
              <Label className="overline">Center <span className="text-red-600">*</span></Label>
              <Select value={qForm.center_id || ""} onValueChange={(v) => setQForm({ ...qForm, center_id: v, work_order_id: "", vendor_id: "", vendor_name: "" })}>
                <SelectTrigger className="rounded-none" data-testid="q-center"><SelectValue placeholder="Select center" /></SelectTrigger>
                <SelectContent>{centers.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <div className="col-span-2">
              <Label className="overline">
                Work Order <span className="text-red-600">*</span>
              </Label>
              {!qForm.center_id ? (
                <div className="text-xs text-[var(--muted)] border border-dashed p-2 rounded-none" data-testid="q-wo-no-center">
                  Select a center first to choose its Work Order.
                </div>
              ) : (
                <Popover open={woPickerOpen} onOpenChange={setWoPickerOpen}>
                  <PopoverTrigger asChild>
                    <Button
                      type="button" variant="outline" role="combobox"
                      className="w-full justify-between rounded-none font-normal"
                      data-testid="q-wo-trigger"
                    >
                      {(() => {
                        const w = woOptions.find((x) => x.id === qForm.work_order_id);
                        return w
                          ? `${w.wo_number}${w.scheme ? ` · ${w.scheme}` : ""}`
                          : (woLoading ? "Loading work orders…" : "Select work order");
                      })()}
                      <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
                    </Button>
                  </PopoverTrigger>
                  <PopoverContent className="p-0 rounded-none" align="start" style={{ width: "var(--radix-popover-trigger-width)" }}>
                    <Command>
                      <CommandInput placeholder="Search WO number / scheme…" data-testid="q-wo-search" />
                      <CommandList>
                        <CommandEmpty>No work orders for this center + financial year.</CommandEmpty>
                        <CommandGroup>
                          {woOptions.map((w) => (
                            <CommandItem
                              key={w.id}
                              value={`${w.wo_number} ${w.scheme || ""}`}
                              onSelect={() => { setQForm((f) => ({ ...f, work_order_id: w.id })); setWoPickerOpen(false); }}
                              data-testid={`q-wo-option-${w.id}`}
                            >
                              <Check className={`mr-2 h-4 w-4 ${qForm.work_order_id === w.id ? "opacity-100" : "opacity-0"}`} />
                              <span className="flex-1">
                                <span className="font-medium">{w.wo_number}</span>
                                {w.scheme ? <span className="text-[var(--muted)]"> · {w.scheme}</span> : null}
                                {w.status ? <span className="ml-2 text-[10px] uppercase text-[var(--muted)]">{w.status}</span> : null}
                              </span>
                            </CommandItem>
                          ))}
                        </CommandGroup>
                      </CommandList>
                    </Command>
                  </PopoverContent>
                </Popover>
              )}
              {qForm.center_id && !woLoading && woOptions.length === 0 && (
                <div className="text-[10px] text-amber-700 mt-1" data-testid="q-wo-empty-hint">
                  No Work Orders found for this center in {effectiveFY ? `FY ${effectiveFY}` : "this financial year"}. Create one in Batch Management first.
                </div>
              )}
            </div>
            <div>
              <Label className="overline">Category <span className="text-red-600">*</span></Label>
              <Select value={qForm.category} onValueChange={(v) => setQForm({ ...qForm, category: v })}>
                <SelectTrigger className="rounded-none" data-testid="q-category"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="expense">Expense</SelectItem>
                  <SelectItem value="investment">Investment</SelectItem>
                  <SelectItem value="asset">Asset</SelectItem>
                </SelectContent>
              </Select>
            </div>
            {qForm.category === "expense" && (
              <div className="col-span-2">
                <Label className="overline">Expense Head <span className="text-red-600">*</span></Label>
                {!qForm.center_id ? (
                  <div className="text-xs text-[var(--muted)] border border-dashed p-2 rounded-none" data-testid="q-head-no-center">
                    Select a center first — expense heads come from that center's company.
                  </div>
                ) : (
                  <Select
                    value={qForm.expense_head || ""}
                    onValueChange={(v) => setQForm({ ...qForm, expense_head: v, expense_head_other: "", salary_month: "" })}
                  >
                    <SelectTrigger className="rounded-none" data-testid="q-expense-head">
                      <SelectValue placeholder="Select expense head" />
                    </SelectTrigger>
                    <SelectContent>
                      {expenseHeads.map((h) => (
                        <SelectItem key={h.id} value={h.id}>{h.label}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
                {isOtherHead && (
                  <div className="mt-2">
                    <Label className="overline">Specify Expense Head <span className="text-red-600">*</span></Label>
                    <Input
                      value={qForm.expense_head_other}
                      onChange={(e) => setQForm({ ...qForm, expense_head_other: e.target.value })}
                      placeholder="e.g. Society maintenance charge"
                      className="rounded-none" data-testid="q-expense-head-other"
                    />
                  </div>
                )}
                {isSalaryHead && (
                  <div className="mt-2 grid grid-cols-2 gap-3">
                    <div>
                      <Label className="overline">Salary Month <span className="text-red-600">*</span></Label>
                      <Input
                        type="month" value={qForm.salary_month}
                        onChange={(e) => setQForm({ ...qForm, salary_month: e.target.value })}
                        className="rounded-none" data-testid="q-salary-month"
                      />
                    </div>
                    <p className="text-[10px] text-amber-800 bg-amber-50 border border-amber-200 p-2" data-testid="q-salary-hint">
                      Only for people NOT added in HRMS (housekeeping, cook, guard) who are paid as
                      registered vendors. Vendor list below shows Support Staff vendors only, and one
                      vendor can have just one salary request per month.
                    </p>
                  </div>
                )}
              </div>
            )}
            <div>
              <Label className="overline">Estimated Amount (₹) <span className="text-red-600">*</span></Label>
              <Input type="number" step="0.01" value={qForm.estimated_amount} onChange={(e) => setQForm({ ...qForm, estimated_amount: e.target.value })} className="rounded-none" data-testid="q-amount" />
            </div>
            <div className="col-span-2">
              <Label className="overline">Vendor <span className="text-red-600">*</span></Label>
              <Popover open={vendorPickerOpen} onOpenChange={setVendorPickerOpen}>
                <PopoverTrigger asChild>
                  <Button
                    type="button" variant="outline" role="combobox"
                    className="w-full justify-between rounded-none font-normal"
                    data-testid="q-vendor-trigger"
                  >
                    {(() => {
                      const ven = vendorOptions.find((x) => x.id === qForm.vendor_id);
                      if (!ven) return isSalaryHead ? "Select a Support Staff vendor" : "Select a registered vendor";
                      return `${ven.name}${ven.staff_role ? ` · ${ven.staff_role}` : ""}${ven.gst_number ? ` · GST ${ven.gst_number}` : ""}`;
                    })()}
                    <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
                  </Button>
                </PopoverTrigger>
                <PopoverContent className="p-0 rounded-none" align="start" style={{ width: "var(--radix-popover-trigger-width)" }}>
                  <Command>
                    <CommandInput placeholder="Search vendor name / GST…" data-testid="q-vendor-search" />
                    <CommandList>
                      <CommandEmpty>
                        {isSalaryHead
                          ? "No Support Staff vendor for this center — tick 'Support Staff' on the vendor in Vendor Management."
                          : "No registered vendor for this center."}
                      </CommandEmpty>
                      <CommandGroup>
                        {vendorOptions.map((v) => (
                          <CommandItem
                            key={v.id}
                            value={`${v.name} ${v.gst_number || ""} ${v.mobile || ""}`}
                            onSelect={() => { setQForm((f) => ({ ...f, vendor_id: v.id, vendor_name: v.name })); setVendorPickerOpen(false); }}
                            data-testid={`q-vendor-option-${v.id}`}
                          >
                            <Check className={`mr-2 h-4 w-4 ${qForm.vendor_id === v.id ? "opacity-100" : "opacity-0"}`} />
                            <span className="flex-1">
                              <span className="font-medium">{v.name}</span>
                              {v.support_staff && v.staff_role ? (
                                <span className="ml-2 text-[10px] uppercase px-1.5 py-0.5 border border-indigo-200 bg-indigo-50 text-indigo-700">
                                  {v.staff_role}
                                </span>
                              ) : null}
                              {v.gst_number ? <span className="text-[var(--muted)]"> · GST {v.gst_number}</span> : null}
                            </span>
                          </CommandItem>
                        ))}
                      </CommandGroup>
                    </CommandList>
                  </Command>
                </PopoverContent>
              </Popover>
              {qForm.vendor_id ? (() => {
                const ven = vendors.find((x) => x.id === qForm.vendor_id);
                return ven ? (
                  <div className="text-[10px] text-[var(--muted)] mt-1 space-y-0.5" data-testid="q-vendor-details">
                    <div>Vendor ID: <span className="font-mono">{ven.id.slice(0, 8)}</span>{ven.pan_number ? ` · PAN ${ven.pan_number}` : ""}</div>
                    {ven.contact_person && <div>Contact: {ven.contact_person} {ven.mobile && `· ${ven.mobile}`}</div>}
                    {ven.bank_name && <div>Bank: {ven.bank_name} · A/c {ven.bank_account_no || "—"} · {ven.ifsc || "—"}</div>}
                  </div>
                ) : null;
              })() : (
                <div className="text-[10px] text-amber-700 mt-1" data-testid="q-vendor-hint">
                  Manual vendor entry band hai. Vendor list me na ho to{" "}
                  <Link to="/vendors" className="underline text-[var(--brand)]">Vendor Management</Link> se registration karwayein.
                </div>
              )}
            </div>
            <div className="col-span-2">
              <Label className="overline">Description of Item / Service <span className="text-red-600">*</span></Label>
              <Textarea rows={3} value={qForm.description} onChange={(e) => setQForm({ ...qForm, description: e.target.value })} className="rounded-none" data-testid="q-description" />
            </div>
            <div>
              <Label className="overline">Expected Delivery Date</Label>
              <Input type="date" value={qForm.expected_delivery_date} onChange={(e) => setQForm({ ...qForm, expected_delivery_date: e.target.value })} className="rounded-none" data-testid="q-delivery" />
            </div>
            <div>
              <Label className="overline">Purpose / Justification</Label>
              <Input value={qForm.purpose} onChange={(e) => setQForm({ ...qForm, purpose: e.target.value })} className="rounded-none" placeholder="Why is this needed?" data-testid="q-purpose" />
            </div>
            <div className="col-span-2">
              <Label className="overline">Remarks / Justification <span className="text-red-600">*</span></Label>
              <Textarea
                rows={2} value={qForm.remarks}
                onChange={(e) => setQForm({ ...qForm, remarks: e.target.value })}
                className="rounded-none"
                placeholder="e.g. Centre ki sewing machine kharab hai, 3 vendors se rate liye — yeh sabse kam hai"
                data-testid="q-remarks"
              />
              <div className="text-[10px] text-[var(--muted)] mt-1">Har approver ko yeh remarks dikhega aur audit trail me save rahega.</div>
            </div>
            {/* Attachments — vendor quotation PDF/image */}
            <div className="col-span-2 space-y-2">
              <Label className="overline">
                Attachments (vendor quotation, proforma invoice, estimate, images) <span className="text-red-600">*</span>
              </Label>
              <input
                type="file" accept=".pdf,.jpg,.jpeg,.png,image/*,application/pdf" onChange={(e) => uploadAttachment(e, setQForm)}
                disabled={uploading}
                className={`block w-full text-sm border rounded-none p-2 bg-white disabled:opacity-60 ${(qForm.attachments || []).length ? "border-[var(--border)]" : "border-red-300 bg-red-50/40"}`}
                data-testid="q-attach-input"
              />
              {(qForm.attachments || []).length > 0 && (
                <div className="space-y-1">
                  {qForm.attachments.map((a) => (
                    <div key={a.id} className="flex items-center justify-between bg-gray-50 border border-[var(--border)] px-2 py-1 text-xs" data-testid={`q-attach-${a.id}`}>
                      <a href={`${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(a.path)}`} target="_blank" rel="noreferrer" className="text-[var(--brand)] hover:underline truncate flex items-center gap-2">
                        <Paperclip size={12} /> {a.filename}
                      </a>
                      <button type="button" onClick={() => removeAttachment(a.id, setQForm)} className="text-red-600 hover:underline text-[10px]">Remove</button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
          {resubmitMode === "quotation" && (
            <div className="border border-amber-300 bg-amber-50/60 p-3 mt-3">
              <Label className="overline text-amber-900">Edit note (mandatory) — kya change kiya as per remarks *</Label>
              <Textarea rows={2} value={editNote} onChange={(e) => setEditNote(e.target.value)} className="rounded-none mt-1" placeholder="e.g. Amount corrected to ₹1,145 as per invoice; attached updated bill" data-testid="q-edit-note" />
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => { setOpenQ(false); setResubmitMode(null); setEditNote(""); }}>Cancel</Button>
            <Button onClick={submitQuotation} disabled={busy} className="rounded-none brand-btn" data-testid="q-submit">
              {busy ? "Saving…" : (resubmitMode === "quotation" ? "Resubmit Quotation" : "Raise Quotation")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Payment dialog */}
      <Dialog open={openP} onOpenChange={(o) => { if (!o) { setOpenP(false); setPayQuotation(null); setResubmitMode(null); setEditNote(""); } }}>
        <DialogContent className="rounded-none max-w-2xl" data-testid="payment-form">
          <DialogHeader>
            <DialogTitle>{resubmitMode === "payment" ? "Edit & Resubmit Payment" : "Raise Payment Request"}</DialogTitle>
            <DialogDescription>
              Against QRN <strong className="font-mono">{payQuotation?.qrn}</strong> · {payQuotation?.vendor_name}
            </DialogDescription>
          </DialogHeader>
          {payQuotation && (
            <div className="space-y-3 max-h-[65vh] overflow-y-auto pr-1">
              {/* Auto-inherited from the approved quotation — locked, no re-keying */}
              <div className="text-xs bg-gray-50 border border-[var(--border)] p-3 grid grid-cols-2 gap-x-4 gap-y-1" data-testid="p-inherited">
                <div><span className="overline mr-2">QRN</span><span className="font-mono">{payQuotation.qrn || "—"}</span></div>
                <div><span className="overline mr-2">Financial Year</span>{payQuotation.financial_year ? `FY ${payQuotation.financial_year}` : "—"}</div>
                <div><span className="overline mr-2">Center</span>{payQuotation.center_name || "—"}</div>
                <div><span className="overline mr-2">Work Order</span><span className="font-mono">{payQuotation.work_order_no || "—"}</span></div>
                <div><span className="overline mr-2">Category</span><span className="capitalize">{payQuotation.category}</span></div>
                <div><span className="overline mr-2">Vendor</span>{payQuotation.vendor_name}{payQuotation.vendor_id ? <span className="text-[var(--muted)]"> · ID {String(payQuotation.vendor_id).slice(0, 8)}</span> : null}</div>
                <div className="col-span-2"><span className="overline mr-2">Description</span>{payQuotation.description}</div>
                {payQuotation.expected_delivery_date && (
                  <div><span className="overline mr-2">Expected Delivery</span>{payQuotation.expected_delivery_date}</div>
                )}
                {payQuotation.purpose && <div><span className="overline mr-2">Purpose</span>{payQuotation.purpose}</div>}
                {payQuotation.remarks && (
                  <div className="col-span-2"><span className="overline mr-2">Quotation Remarks</span>{payQuotation.remarks}</div>
                )}
                {(payQuotation.attachments || []).length > 0 && (
                  <div className="col-span-2 flex flex-wrap gap-2 pt-1" data-testid="p-inherited-attachments">
                    <span className="overline">Quotation Docs (inherited)</span>
                    {payQuotation.attachments.map((a) => (
                      <a key={a.id} href={`${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(a.path)}`} target="_blank" rel="noreferrer" className="text-[10px] text-[var(--brand)] hover:underline inline-flex items-center gap-1 border border-[var(--border)] px-1.5 py-0.5">
                        <Paperclip size={10} /> {a.filename}
                      </a>
                    ))}
                  </div>
                )}
              </div>
              {/* Payment position against the approved amount */}
              <div className="grid grid-cols-4 gap-2 text-center" data-testid="p-amount-summary">
                {[
                  ["Approved", payQuotation.approved_amount ?? payQuotation.estimated_amount, "text-[var(--ink)]"],
                  ["Already Paid", payQuotation.paid_amount_total || 0, "text-emerald-700"],
                  ["In Approval", payQuotation.pending_payment_amount || 0, "text-amber-700"],
                  ["Available", payQuotation.available_amount ?? payQuotation.estimated_amount, "text-blue-700"],
                ].map(([label, val, cls]) => (
                  <div key={label} className="border border-[var(--border)] p-2">
                    <div className="overline text-[9px]">{label}</div>
                    <div className={`num font-semibold text-sm ${cls}`}>{inr(val)}</div>
                  </div>
                ))}
              </div>
              {payQuotation.revised_amount ? (
                <div className="text-[10px] text-indigo-800 bg-indigo-50 border border-indigo-200 px-2 py-1" data-testid="p-revised-note">
                  Approved amount revised to {inr(payQuotation.revised_amount)} by {payQuotation.revised_by_name || "Accounts"}
                </div>
              ) : null}
              <div>
                <Label className="overline">Requested Payment Amount (₹) <span className="text-red-600">*</span></Label>
                <Input type="number" step="0.01" value={pForm.actual_amount} onChange={(e) => setPForm({ ...pForm, actual_amount: e.target.value })} className="rounded-none" data-testid="p-amount" />
                <div className="text-[10px] text-[var(--muted)] mt-1">
                  Full ya partial — approved amount {inr(payQuotation.approved_amount ?? payQuotation.estimated_amount)} se zyada nahi ho sakta (iske liye Admin/Accountant revised approval chahiye).
                </div>
              </div>

              {/* Phase-2: Adjust Against Advance — pick an open (released) advance to offset this payment */}
              {adjustableAdvances.length > 0 && (
                <div className="border border-indigo-300 bg-indigo-50/60 p-3 space-y-2" data-testid="p-advance-section">
                  <label className="flex items-center gap-2 text-xs font-semibold text-indigo-900 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={!!pForm.advance_request_id}
                      onChange={(e) => setPForm({
                        ...pForm,
                        advance_request_id: e.target.checked ? adjustableAdvances[0].id : "",
                        payment_mode: e.target.checked ? "advance_adjustment" : "bank",
                      })}
                      data-testid="p-advance-toggle"
                    />
                    <IndianRupee size={12} /> Adjust this payment against my open advance
                  </label>
                  {pForm.advance_request_id && (
                    <>
                      <div>
                        <Label className="overline text-indigo-900">Select Advance</Label>
                        <Select
                          value={pForm.advance_request_id}
                          onValueChange={(v) => setPForm({ ...pForm, advance_request_id: v })}
                        >
                          <SelectTrigger className="rounded-none" data-testid="p-advance-select"><SelectValue /></SelectTrigger>
                          <SelectContent>
                            {adjustableAdvances.map((a) => (
                              <SelectItem key={a.id} value={a.id}>
                                {a.advance_no} · Balance {inr(a.balance_amount)} · {(a.purpose || "").slice(0, 30)}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                        {(() => {
                          const sel = adjustableAdvances.find((a) => a.id === pForm.advance_request_id);
                          if (!sel) return null;
                          const remaining = Number(sel.balance_amount || 0) - Number(pForm.actual_amount || 0);
                          const insuff = remaining < -0.01;
                          return (
                            <div className="text-[11px] mt-2 space-y-0.5">
                              <div className="text-indigo-800">
                                Voucher: <b>{sel.voucher_no || "—"}</b> · Released: {inr(sel.paid_amount)} · Adjusted so far: {inr(sel.adjusted_amount)}
                              </div>
                              <div className={insuff ? "text-red-700 font-semibold" : "text-emerald-700"}>
                                Available: {inr(sel.balance_amount)} · After this payment: {inr(Math.max(0, remaining))}
                                {insuff && " · ⚠ EXCEEDS BALANCE"}
                              </div>
                            </div>
                          );
                        })()}
                      </div>
                      <div className="text-[10px] text-indigo-800 bg-indigo-100/80 p-2 border border-indigo-200">
                        ℹ️ No fresh outflow will be created — the advance&apos;s cash-in-hand covers this expense. Advance balance will reduce by the amount above on final approval.
                      </div>
                    </>
                  )}
                </div>
              )}

              {!pForm.advance_request_id && (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label className="overline">Payment Mode</Label>
                  <Select value={pForm.payment_mode} onValueChange={(v) => setPForm({ ...pForm, payment_mode: v })}>
                    <SelectTrigger className="rounded-none" data-testid="p-mode"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="cash">Cash</SelectItem>
                      <SelectItem value="bank">Bank Transfer</SelectItem>
                      <SelectItem value="upi">UPI</SelectItem>
                      <SelectItem value="cheque">Cheque</SelectItem>
                      <SelectItem value="card">Card</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div>
                  <Label className="overline">Payment Date</Label>
                  <Input type="date" value={pForm.payment_date} onChange={(e) => setPForm({ ...pForm, payment_date: e.target.value })} className="rounded-none" data-testid="p-date" />
                </div>
              </div>
              )}
              {pForm.advance_request_id && (
                <div>
                  <Label className="overline">Payment Date</Label>
                  <Input type="date" value={pForm.payment_date} onChange={(e) => setPForm({ ...pForm, payment_date: e.target.value })} className="rounded-none" data-testid="p-date" />
                </div>
              )}

              {/* Payee details — required for bank/cheque/upi so approver knows exactly where money will land */}
              {(pForm.payment_mode === "bank" || pForm.payment_mode === "cheque") && (
                <div className="border border-[var(--border)] bg-amber-50/40 p-3 space-y-3" data-testid="p-payee-bank">
                  <div className="overline text-amber-900">Payee Bank Details (mandatory)</div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <Label className="overline">Account Holder Name *</Label>
                      <Input value={pForm.payee_account_holder} onChange={(e) => setPForm({ ...pForm, payee_account_holder: e.target.value })} className="rounded-none" placeholder="As per bank records" data-testid="p-payee-holder" />
                    </div>
                    <div>
                      <Label className="overline">Bank Name *</Label>
                      <Input value={pForm.payee_bank_name} onChange={(e) => setPForm({ ...pForm, payee_bank_name: e.target.value })} className="rounded-none" placeholder="e.g. HDFC Bank" data-testid="p-payee-bank" />
                    </div>
                    <div>
                      <Label className="overline">Account Number *</Label>
                      <Input value={pForm.payee_account_no} onChange={(e) => setPForm({ ...pForm, payee_account_no: e.target.value })} className="rounded-none font-mono" data-testid="p-payee-acno" />
                    </div>
                    <div>
                      <Label className="overline">IFSC Code *</Label>
                      <Input value={pForm.payee_ifsc} onChange={(e) => setPForm({ ...pForm, payee_ifsc: e.target.value.toUpperCase() })} className="rounded-none font-mono uppercase" placeholder="HDFC0001234" data-testid="p-payee-ifsc" />
                    </div>
                  </div>
                </div>
              )}
              {pForm.payment_mode === "upi" && (
                <div className="border border-[var(--border)] bg-violet-50/40 p-3 space-y-3" data-testid="p-payee-upi">
                  <div className="overline text-violet-900">UPI Details (mandatory)</div>
                  <div>
                    <Label className="overline">UPI ID *</Label>
                    <Input value={pForm.payee_upi_id} onChange={(e) => setPForm({ ...pForm, payee_upi_id: e.target.value })} className="rounded-none" placeholder="name@bankupi" data-testid="p-payee-upi-id" />
                    <div className="text-[10px] text-[var(--muted)] mt-1">Also attach a QR screenshot below for verification.</div>
                  </div>
                </div>
              )}

              {/* Payee proof — cancelled cheque / QR / passbook. Only shown for bank/upi/cheque */}
              {(pForm.payment_mode === "bank" || pForm.payment_mode === "cheque" || pForm.payment_mode === "upi") && (
                <div className="space-y-2">
                  <Label className="overline">
                    {pForm.payment_mode === "upi" ? "UPI QR Screenshot *" : "Cancelled Cheque / Bank Passbook *"}
                  </Label>
                  <input
                    type="file" accept="image/*,application/pdf" onChange={(e) => uploadAttachment(e, setPForm, "payee_proof_attachments")}
                    disabled={uploading}
                    className="block w-full text-sm border border-[var(--border)] rounded-none p-2 bg-white disabled:opacity-60"
                    data-testid="p-payee-proof-input"
                  />
                  {(pForm.payee_proof_attachments || []).length > 0 && (
                    <div className="space-y-1">
                      {pForm.payee_proof_attachments.map((a) => (
                        <div key={a.id} className="flex items-center justify-between bg-amber-50 border border-amber-200 px-2 py-1 text-xs">
                          <a href={`${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(a.path)}`} target="_blank" rel="noreferrer" className="text-amber-900 hover:underline truncate flex items-center gap-2">
                            <Paperclip size={12} /> {a.filename}
                          </a>
                          <button type="button" onClick={() => removeAttachment(a.id, setPForm, "payee_proof_attachments")} className="text-red-600 hover:underline text-[10px]">Remove</button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              <div>
                <Label className="overline">Payment Remarks / Justification <span className="text-red-600">*</span></Label>
                <Textarea
                  rows={2} value={pForm.remarks}
                  onChange={(e) => setPForm({ ...pForm, remarks: e.target.value })}
                  className="rounded-none"
                  placeholder="e.g. Material deliver ho gaya, bill verify kiya — full payment release kar rahe hain"
                  data-testid="p-remarks"
                />
                <div className="text-[10px] text-[var(--muted)] mt-1">Quotation ke remarks se alag — yeh payment ke liye naya justification hai.</div>
              </div>
              <div>
                <Label className="overline">Notes (UTR / cheque no. / reference)</Label>
                <Input value={pForm.notes} onChange={(e) => setPForm({ ...pForm, notes: e.target.value })} className="rounded-none" data-testid="p-notes" />
              </div>
              {/* Payment attachments — receipt, cheque photo, UTR screenshot */}
              <div className="space-y-2">
                <Label className="overline">
                  Payment Proof / Supporting Document (bill, receipt, bank slip) <span className="text-red-600">*</span>
                </Label>
                <input
                  type="file" accept=".pdf,.jpg,.jpeg,.png,image/*,application/pdf" onChange={(e) => uploadAttachment(e, setPForm)}
                  disabled={uploading}
                  className={`block w-full text-sm border rounded-none p-2 bg-white disabled:opacity-60 ${(pForm.attachments || []).length ? "border-[var(--border)]" : "border-red-300 bg-red-50/40"}`}
                  data-testid="p-attach-input"
                />
                {(pForm.attachments || []).length > 0 && (
                  <div className="space-y-1">
                    {pForm.attachments.map((a) => (
                      <div key={a.id} className="flex items-center justify-between bg-gray-50 border border-[var(--border)] px-2 py-1 text-xs">
                        <a href={`${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(a.path)}`} target="_blank" rel="noreferrer" className="text-[var(--brand)] hover:underline truncate flex items-center gap-2">
                          <Paperclip size={12} /> {a.filename}
                        </a>
                        <button type="button" onClick={() => removeAttachment(a.id, setPForm)} className="text-red-600 hover:underline text-[10px]">Remove</button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
          {resubmitMode === "payment" && (
            <div className="border border-amber-300 bg-amber-50/60 p-3 mt-2">
              <Label className="overline text-amber-900">Edit note (mandatory) — kya change kiya as per remarks *</Label>
              <Textarea rows={2} value={editNote} onChange={(e) => setEditNote(e.target.value)} className="rounded-none mt-1" placeholder="e.g. Updated IFSC after cancelled cheque re-verified" data-testid="p-edit-note" />
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => { setOpenP(false); setPayQuotation(null); setResubmitMode(null); setEditNote(""); }}>Cancel</Button>
            <Button onClick={submitPayment} disabled={busy} className="rounded-none brand-btn" data-testid="p-submit">
              {busy ? "Saving…" : (resubmitMode === "payment" ? "Resubmit Payment" : "Raise Payment Request")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Revised approval — Admin / Accountant only */}
      <Dialog open={!!reviseFor} onOpenChange={(o) => { if (!o) setReviseFor(null); }}>
        <DialogContent className="rounded-none max-w-md" data-testid="revise-amount-modal">
          <DialogHeader>
            <DialogTitle>Revise Approved Amount</DialogTitle>
            <DialogDescription>
              {reviseFor && <>QRN <b className="font-mono">{reviseFor.qrn}</b> · {reviseFor.vendor_name} · currently {inr(reviseFor.approved_amount ?? reviseFor.estimated_amount)}</>}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div>
              <Label className="overline">Revised Approved Amount (₹) <span className="text-red-600">*</span></Label>
              <Input type="number" step="0.01" value={reviseForm.amount}
                onChange={(e) => setReviseForm({ ...reviseForm, amount: e.target.value })}
                className="rounded-none" data-testid="revise-amount-input" />
            </div>
            <div>
              <Label className="overline">Reason <span className="text-red-600">*</span></Label>
              <Textarea rows={2} value={reviseForm.reason}
                onChange={(e) => setReviseForm({ ...reviseForm, reason: e.target.value })}
                className="rounded-none" placeholder="e.g. Vendor ne GST add kiya, revised invoice ke hisaab se amount badhaya"
                data-testid="revise-reason-input" />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => setReviseFor(null)}>Cancel</Button>
            <Button onClick={submitRevise} disabled={busy} className="rounded-none brand-btn" data-testid="revise-submit">
              {busy ? "Saving…" : "Save Revised Approval"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Email Voucher to Vendor dialog */}
      <Dialog open={!!voucherEmailPayment} onOpenChange={(o) => { if (!o) setVoucherEmailPayment(null); }}>
        <DialogContent className="rounded-none max-w-lg" data-testid="voucher-email-modal">
          <DialogHeader>
            <DialogTitle>Email Voucher to Vendor</DialogTitle>
            <DialogDescription>
              {voucherEmailPayment && (
                <>Voucher <b>{voucherEmailPayment.voucher_no || "(will regenerate)"}</b> · {voucherEmailPayment.vendor_name} · {inr(voucherEmailPayment.actual_amount)}</>
              )}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div>
              <Label className="overline">Vendor Email *</Label>
              <Input type="email" placeholder="vendor@example.com" value={voucherEmailForm.to_email}
                onChange={(e) => setVoucherEmailForm({ ...voucherEmailForm, to_email: e.target.value })}
                className="rounded-none" data-testid="voucher-email-to" />
            </div>
            <div>
              <Label className="overline">CC (comma-separated, optional)</Label>
              <Input placeholder="accounts@masharaskills.com, boss@masharaskills.com"
                value={voucherEmailForm.cc}
                onChange={(e) => setVoucherEmailForm({ ...voucherEmailForm, cc: e.target.value })}
                className="rounded-none" data-testid="voucher-email-cc" />
            </div>
            <div>
              <Label className="overline">Subject</Label>
              <Input value={voucherEmailForm.subject}
                onChange={(e) => setVoucherEmailForm({ ...voucherEmailForm, subject: e.target.value })}
                className="rounded-none" />
            </div>
            <div>
              <Label className="overline">Custom Message (optional)</Label>
              <Textarea rows={3} value={voucherEmailForm.body}
                onChange={(e) => setVoucherEmailForm({ ...voucherEmailForm, body: e.target.value })}
                placeholder="Default professional message will be used if left blank."
                className="rounded-none" />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" className="rounded-none" onClick={() => setVoucherEmailPayment(null)}>Cancel</Button>
            <Button onClick={submitVoucherEmail} disabled={voucherEmailBusy} className="rounded-none brand-btn" data-testid="voucher-email-send">
              {voucherEmailBusy ? "Sending…" : "Send Voucher"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
