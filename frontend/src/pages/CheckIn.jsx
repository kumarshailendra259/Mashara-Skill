import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, formatError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { toast } from "sonner";
import {
  Camera, MapPin, CheckCircle2, LogOut, RefreshCw, Home, CalendarDays, Plane,
  Receipt, Wallet, Plus, Clock, LogIn as LogInIcon, Calendar, AlertCircle, Trash2,
  Bell, ChevronLeft, ChevronRight, Megaphone, Menu, Users, Inbox, XCircle, RotateCcw, Phone, Mail,
  UserCog, ShieldCheck, ShieldAlert, Upload as UploadIcon,
} from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogTrigger } from "@/components/ui/dialog";
import { ApprovalDialog, ApprovalBody } from "@/components/ApprovalDialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
  Sheet, SheetContent,
} from "@/components/ui/sheet";
import ApprovalTimelineModal from "@/components/ApprovalTimelineModal";

const STATUS_OPTIONS = [
  { v: "present", label: "Present" },
  { v: "half", label: "Half Day" },
  { v: "leave", label: "On Leave" },
];

const TABS = [
  { v: "home", label: "Home", icon: Home },
  { v: "attendance", label: "Attendance", icon: CalendarDays },
  { v: "leave", label: "Leave", icon: Plane },
  { v: "reimburse", label: "Claims", icon: Receipt },
  { v: "salary", label: "Salary", icon: Wallet },
];

// Manager-only extra tabs — shown when summary.is_manager or summary.is_approver
const MANAGER_TABS = [
  { v: "myteam", label: "My Team", icon: Users },
  { v: "approvals", label: "Approvals", icon: Inbox },
];

// Desktop sidebar entries — includes items that only make sense on wider screens
// (My Team, Reports, Notifications, Settings). Mobile keeps the compact bottom
// tab bar so we don't overwhelm small screens.
const SIDEBAR_ITEMS = [
  { v: "home", label: "Dashboard", icon: Home },
  { v: "attendance", label: "Attendance", icon: CalendarDays },
  { v: "leave", label: "Leave", icon: Plane },
  { v: "reimburse", label: "Claims", icon: Receipt },
  { v: "salary", label: "Salary", icon: Wallet },
  { v: "holidays", label: "Holidays", icon: Calendar },
  { v: "profile", label: "My Profile", icon: UserCog },
];

const inr = (n) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(n || 0);
const fmtDate = (iso) => iso ? new Date(iso).toLocaleString(undefined, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";

export default function CheckIn() {
  const { user, loading, login, logout } = useAuth();
  const nav = useNavigate();
  const [tab, setTab] = useState("home");
  const [drawerOpen, setDrawerOpen] = useState(false);
  // Inline check-in flow — opened from Home page OR Attendance page.
  const [checkInOpen, setCheckInOpen] = useState(false);

  // Login state
  const [email, setEmail] = useState("");
  const [pwd, setPwd] = useState("");
  const [busyLogin, setBusyLogin] = useState(false);

  // Summary (loaded on mount)
  const [summary, setSummary] = useState(null);

  const loadSummary = async () => {
    try {
      const { data } = await api.get("/me/summary");
      setSummary(data);
    } catch {/* best-effort */}
  };

  useEffect(() => { if (user && user !== false) loadSummary(); }, [user]);

  const openCheckIn = () => setCheckInOpen(true);
  const closeCheckIn = () => setCheckInOpen(false);
  const onCheckInSuccess = async () => {
    setCheckInOpen(false);
    await loadSummary();
    toast.success("Attendance marked ✓");
  };

  const doLogin = async (e) => {
    e.preventDefault();
    setBusyLogin(true);
    const r = await login(email, pwd);
    setBusyLogin(false);
    if (!r.ok) toast.error(r.error);
  };

  if (loading) {
    return <div className="min-h-screen flex items-center justify-center bg-white"><div className="overline">Loading…</div></div>;
  }

  // ---- Mobile login form ----
  if (!user || user === false) {
    return (
      <div className="min-h-screen flex flex-col bg-[var(--bg)] relative overflow-hidden" data-testid="checkin-login">
        {/* Immersive brand hero */}
        <div
          className="relative px-5 pt-8 pb-16 text-white overflow-hidden"
          style={{
            background:
              "linear-gradient(135deg, #0b1f4d 0%, #1E3A8A 45%, #2E64C7 100%)",
          }}
        >
          {/* Decorative blobs */}
          <div className="absolute -top-24 -right-24 w-72 h-72 rounded-full bg-blue-400/25 blur-3xl pointer-events-none" aria-hidden />
          <div className="absolute -bottom-32 -left-16 w-80 h-80 rounded-full bg-indigo-500/25 blur-3xl pointer-events-none" aria-hidden />
          {/* City silhouette (SVG) */}
          <div
            className="absolute inset-0 opacity-10 pointer-events-none"
            style={{
              backgroundImage:
                "url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%22600%22 height=%22200%22><g fill=%22white%22><rect x=%22450%22 y=%2260%22 width=%2220%22 height=%22140%22/><rect x=%22475%22 y=%2290%22 width=%2225%22 height=%22110%22/><rect x=%22505%22 y=%2245%22 width=%2222%22 height=%22155%22/><rect x=%22535%22 y=%2280%22 width=%2218%22 height=%22120%22/><rect x=%22560%22 y=%2255%22 width=%2225%22 height=%22145%22/></g></svg>')",
              backgroundRepeat: "no-repeat", backgroundPosition: "right bottom",
            }}
            aria-hidden
          />
          {/* Grid overlay */}
          <div
            className="absolute inset-0 opacity-[0.07] pointer-events-none"
            style={{
              backgroundImage:
                "linear-gradient(rgba(255,255,255,0.35) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.35) 1px, transparent 1px)",
              backgroundSize: "44px 44px",
            }}
            aria-hidden
          />

          <div className="relative flex items-center gap-3 mb-6">
            <div className="h-11 w-11 bg-white text-[#0b1f4d] flex items-center justify-center font-heading font-black text-xl shadow-lg">M</div>
            <div className="leading-tight">
              <div className="font-heading font-black text-sm">MASHARA SKILLS</div>
              <div className="text-[10px] uppercase tracking-[0.22em] text-white/70">Staff App</div>
            </div>
          </div>

          <div className="relative">
            <div className="text-[11px] uppercase tracking-[0.28em] text-white/70 mb-2">Welcome back</div>
            <h1 className="font-heading font-black text-3xl leading-[1.1] tracking-tight">
              Sign in to<br />
              <span className="text-blue-300">start your shift.</span>
            </h1>
            <p className="text-xs opacity-80 mt-3 max-w-xs">
              Mark attendance, apply leave, raise claims and view your salary — all in one place.
            </p>
          </div>
        </div>

        {/* Card lifts up over hero */}
        <form
          onSubmit={doLogin}
          className="relative -mt-10 px-5 pb-8 max-w-md w-full mx-auto"
        >
          <div className="bg-white shadow-2xl border border-gray-100 p-5 space-y-4">
            <div className="space-y-2">
              <Label className="overline">Email</Label>
              <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="rounded-none h-12 text-base" autoFocus data-testid="checkin-email" />
            </div>
            <div className="space-y-2">
              <Label className="overline">Password</Label>
              <Input type="password" required value={pwd} onChange={(e) => setPwd(e.target.value)} className="rounded-none h-12 text-base" data-testid="checkin-password" />
            </div>
            <Button
              type="submit"
              disabled={busyLogin}
              className="rounded-none w-full h-12 text-base font-bold tracking-wide text-white"
              style={{ background: "linear-gradient(90deg, #2E64C7 0%, #1E3A8A 100%)" }}
              data-testid="checkin-login-btn"
            >
              {busyLogin ? "Signing in…" : "Sign In"}
            </Button>
            <div className="flex items-center justify-between pt-1">
              <button
                type="button"
                onClick={() => nav("/forgot-password", { state: { from: "/check-in" } })}
                className="text-sm text-[var(--brand)] hover:underline font-medium"
                data-testid="checkin-forgot-password"
              >
                Forgot password?
              </button>
              <button
                type="button"
                onClick={() => nav("/")}
                className="text-sm text-[var(--muted)] hover:underline"
              >
                Open full portal →
              </button>
            </div>
          </div>

          {/* Feature strip */}
          <div className="grid grid-cols-3 gap-2 mt-5 text-center">
            {[
              { label: "Geo Check-in", icon: MapPin },
              { label: "Leaves", icon: Plane },
              { label: "Salary", icon: Wallet },
            ].map((f) => (
              <div key={f.label} className="bg-white/70 backdrop-blur border border-gray-100 p-2.5 flex flex-col items-center gap-1 shadow-sm">
                <f.icon size={16} className="text-[var(--brand)]" />
                <span className="text-[10px] font-medium text-[var(--ink)]">{f.label}</span>
              </div>
            ))}
          </div>

          <div className="text-center text-[10px] text-[var(--muted)] mt-6">
            © {new Date().getFullYear()} Mashara Skills · Secure staff portal
          </div>
        </form>
      </div>
    );
  }

  // ---- Not mapped to staff ----
  if (summary && !summary.staff) {
    return (
      <div className="min-h-screen p-5 bg-[var(--bg)]" data-testid="checkin-not-staff">
        <div className="swiss-card p-6 max-w-md mx-auto text-center">
          <div className="font-heading font-bold text-lg">No staff profile linked</div>
          <p className="text-sm text-[var(--muted)] mt-2">Your login is active, but admin hasn&apos;t linked you to a staff record yet. Please contact your admin.</p>
          <Button onClick={() => logout()} variant="outline" className="rounded-none mt-4 gap-2"><LogOut size={14} /> Sign out</Button>
        </div>
      </div>
    );
  }

  const now = new Date();
  const today = now.toLocaleDateString(undefined, { weekday: "long", year: "numeric", month: "short", day: "numeric" });
  const hh = now.getHours();
  const greeting = hh < 12 ? "Good Morning" : hh < 17 ? "Good Afternoon" : "Good Evening";
  const wave = hh < 12 ? "☀️" : hh < 17 ? "👋" : "🌙";

  // Show My Team / Pending Approvals menu entries only when relevant.
  // - is_manager   → user has ≥1 direct report
  // - is_approver  → user is configured in some approval_chain step (or is a manager)
  const showManagerTabs = !!(summary?.is_manager || summary?.is_approver);
  const sidebarEntries = showManagerTabs ? [...SIDEBAR_ITEMS, ...MANAGER_TABS] : SIDEBAR_ITEMS;
  const bottomTabs = showManagerTabs
    ? [
        ...TABS.slice(0, 3),          // Home, Attendance, Leave
        MANAGER_TABS[1],              // Approvals (higher priority than Claims/Salary for managers)
        { v: "more", label: "More", icon: Menu, isMore: true },
      ]
    : TABS;

  return (
    <div className="min-h-screen bg-[var(--bg)] pb-24 md:pb-0 md:flex" data-testid="checkin-page">
      {/* Mobile drawer — mirrors desktop sidebar so users can navigate + logout easily on phone */}
      <Sheet open={drawerOpen} onOpenChange={setDrawerOpen}>
        <SheetContent side="left" className="p-0 w-72 max-w-[85vw] flex flex-col md:hidden" data-testid="checkin-mobile-drawer">
          <div className="px-5 py-5 border-b border-[var(--border)] flex items-center gap-3">
            <div className="h-9 w-9 bg-[var(--brand)] text-white flex items-center justify-center font-heading font-black text-lg">M</div>
            <div>
              <div className="font-heading font-black text-sm leading-tight">MASHARA SKILLS</div>
              <div className="overline text-[9px]">STAFF APP</div>
            </div>
          </div>
          {/* User summary card */}
          <div className="px-5 py-3 border-b border-[var(--border)] bg-blue-50/40">
            <div className="text-[10px] uppercase tracking-widest text-[var(--muted)]">Signed in as</div>
            <div className="font-semibold text-sm mt-0.5 truncate">{summary?.staff?.name || user?.name || user?.email}</div>
            <div className="text-[11px] text-[var(--muted)] truncate">{user?.email}</div>
            {summary?.staff?.center_name && (
              <div className="mt-1 text-[11px] text-[var(--brand)] flex items-center gap-1"><MapPin size={11} />{summary.staff.center_name}</div>
            )}
          </div>
          <nav className="flex-1 py-3 overflow-y-auto">
            {sidebarEntries.map((s) => {
              const Icon = s.icon;
              const active = tab === s.v;
              return (
                <button
                  key={s.v}
                  onClick={() => { setTab(s.v); setDrawerOpen(false); }}
                  className={`w-full flex items-center gap-3 px-5 py-2.5 text-sm transition-colors ${active ? "bg-blue-50 text-[var(--brand)] border-l-4 border-[var(--brand)] font-bold" : "text-[var(--muted)] hover:bg-gray-50 border-l-4 border-transparent"}`}
                  data-testid={`drawer-${s.v}`}
                >
                  <Icon size={16} strokeWidth={active ? 2.5 : 1.8} />
                  <span>{s.label}</span>
                </button>
              );
            })}
            {/* Bridge to the main workspace for admins / managers / partners */}
            {user?.role && !["staff", "center_staff"].includes(user.role) && (
              <button
                onClick={() => { setDrawerOpen(false); nav("/"); }}
                className="w-full flex items-center gap-3 px-5 py-2.5 text-sm text-[var(--muted)] hover:bg-gray-50 border-l-4 border-transparent"
                data-testid="drawer-goto-workspace"
              >
                <Home size={16} strokeWidth={1.8} />
                <span>Go to Workspace</span>
              </button>
            )}
          </nav>
          <div className="border-t border-[var(--border)]">
            <button
              onClick={() => { setDrawerOpen(false); logout(); }}
              className="w-full flex items-center gap-3 px-5 py-3 text-sm text-red-600 hover:bg-red-50 transition-colors"
              data-testid="drawer-logout"
            >
              <LogOut size={16} strokeWidth={1.8} />
              <span>Sign out</span>
            </button>
          </div>
          <div className="px-5 py-3 border-t border-[var(--border)] text-[10px] text-[var(--muted)]">
            © {new Date().getFullYear()} Mashara Skills · v1.0
          </div>
        </SheetContent>
      </Sheet>

      {/* Desktop sidebar — only visible on lg+ (mobile falls back to bottom tab bar) */}
      <aside className="hidden md:flex md:w-60 lg:w-64 shrink-0 flex-col bg-white border-r border-[var(--border)] min-h-screen sticky top-0">
        <div className="px-5 py-5 border-b border-[var(--border)] flex items-center gap-3">
          <div className="h-9 w-9 bg-[var(--brand)] text-white flex items-center justify-center font-heading font-black text-lg">M</div>
          <div>
            <div className="font-heading font-black text-sm leading-tight">MASHARA SKILLS</div>
            <div className="overline text-[9px]">STAFF APP</div>
          </div>
        </div>
        <nav className="flex-1 py-4">
          {sidebarEntries.map((t) => {
            const Icon = t.icon;
            const active = tab === t.v;
            return (
              <button
                key={t.v}
                onClick={() => setTab(t.v)}
                className={`w-full flex items-center gap-3 px-5 py-2.5 text-sm transition-colors ${active ? "bg-blue-50 text-[var(--brand)] border-l-4 border-[var(--brand)] font-bold" : "text-[var(--muted)] hover:bg-gray-50 border-l-4 border-transparent"}`}
                data-testid={`sidebar-${t.v}`}
              >
                <Icon size={16} strokeWidth={active ? 2.5 : 1.8} />
                <span>{t.label}</span>
              </button>
            );
          })}
        </nav>
        {/* Mobile app QR — static placeholder card matching the mockup */}
        <div className="mx-4 mb-4 border border-[var(--border)] bg-blue-50/50 p-3 text-center">
          <div className="text-[10px] font-bold text-[var(--brand)]">Mashara Skills Mobile App</div>
          <div className="text-[9px] text-[var(--muted)] mt-0.5">Scan to download our mobile app</div>
          <div className="mt-2 mx-auto w-20 h-20 bg-white border border-[var(--border)] flex items-center justify-center">
            {/* Inline SVG QR-code approximation — replace with real QR when app is published */}
            <svg viewBox="0 0 40 40" className="w-16 h-16">
              <rect x="2" y="2" width="10" height="10" fill="none" stroke="currentColor" strokeWidth="2" />
              <rect x="28" y="2" width="10" height="10" fill="none" stroke="currentColor" strokeWidth="2" />
              <rect x="2" y="28" width="10" height="10" fill="none" stroke="currentColor" strokeWidth="2" />
              <rect x="14" y="14" width="4" height="4" fill="currentColor" />
              <rect x="22" y="14" width="4" height="4" fill="currentColor" />
              <rect x="14" y="22" width="4" height="4" fill="currentColor" />
              <rect x="22" y="22" width="4" height="4" fill="currentColor" />
            </svg>
          </div>
        </div>
        <div className="px-5 py-3 border-t border-[var(--border)] text-[10px] text-[var(--muted)]">
          © {new Date().getFullYear()} Mashara Skills<br />All rights reserved
        </div>
      </aside>

      {/* Main content column */}
      <div className="flex-1 min-w-0">
      {/* Blue gradient hero — matches the mockup with greeting, date+time,
          location and a motivational quote on the right. Radial city silhouette
          effect via a semi-transparent SVG overlay so the whole surface stays
          reads-clean on any brand-blue shade. */}
      <div className="relative overflow-hidden text-white bg-gradient-to-br from-[#2E64C7] via-[#1E4EAB] to-[#173B85] px-5 pt-5 pb-16 md:pb-20 lg:pb-24">
        <div
          className="absolute inset-0 opacity-10 pointer-events-none"
          style={{
            backgroundImage: "url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%22600%22 height=%22200%22><g fill=%22white%22><rect x=%22450%22 y=%2260%22 width=%2220%22 height=%22140%22/><rect x=%22475%22 y=%2290%22 width=%2225%22 height=%22110%22/><rect x=%22505%22 y=%2245%22 width=%2222%22 height=%22155%22/><rect x=%22535%22 y=%2280%22 width=%2218%22 height=%22120%22/><rect x=%22560%22 y=%2255%22 width=%2225%22 height=%22145%22/></g></svg>')",
            backgroundRepeat: "no-repeat", backgroundPosition: "right bottom",
          }}
        />
        {/* Top row: mobile logo + right-side actions (bell + avatar) */}
        <div className="relative flex items-center justify-between mb-3">
          <div className="md:hidden flex items-center gap-2">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open menu"
              data-testid="checkin-mobile-menu"
              className="h-8 w-8 -ml-1 flex items-center justify-center bg-white/10 hover:bg-white/20 active:bg-white/30 transition-colors"
            >
              <Menu size={18} />
            </button>
            <div className="h-7 w-7 bg-white/20 flex items-center justify-center font-black">M</div>
            <span className="font-heading font-black text-sm">MASHARA SKILLS</span>
          </div>
          <div className="hidden md:block" />
          <div className="flex items-center gap-3">
            <button className="relative opacity-90 hover:opacity-100" title="Notifications" data-testid="header-bell">
              <Bell size={18} />
              <span className="absolute -top-1.5 -right-1.5 h-4 w-4 bg-red-500 text-white text-[9px] rounded-full flex items-center justify-center font-bold">3</span>
            </button>
            <div className="hidden md:flex items-center gap-2 bg-white/10 px-2 py-1 rounded-full">
              <div className="h-6 w-6 rounded-full bg-white/20 flex items-center justify-center text-xs font-bold">
                {(summary?.staff?.name || user.name || "U").slice(0, 1)}
              </div>
              <span className="text-sm">{summary?.staff?.name || user.name}</span>
            </div>
            <button onClick={() => logout()} className="opacity-90 hover:opacity-100" title="Sign out" data-testid="checkin-logout">
              <LogOut size={18} />
            </button>
          </div>
        </div>
        <div className="relative flex items-start justify-between max-w-6xl">
          <div>
            <div className="text-sm md:text-base opacity-90">{greeting},</div>
            <h1 className="font-heading font-black text-2xl md:text-4xl mt-0.5 leading-tight flex items-center gap-2" data-testid="checkin-greeting">
              {summary?.staff?.name || user.name} <span className="text-xl md:text-3xl">{wave}</span>
            </h1>
            <p className="text-xs md:text-sm opacity-90 mt-2 num" data-testid="checkin-datetime">
              {today} · {now.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}
            </p>
            <div className="text-xs opacity-80 mt-1 flex items-center gap-1">
              <MapPin size={12} />
              <span>{summary?.staff?.center_name || summary?.staff?.center_id?.slice(0, 8) || "—"}</span>
            </div>
          </div>
          <div className="hidden md:flex items-center">
            <div className="text-right italic text-sm opacity-95 leading-tight">
              &ldquo;Discipline today<br />Success tomorrow&rdquo;
            </div>
          </div>
        </div>
      </div>

      {/* Tab content — pulls up over the hero so the top cards sit inside the
          gradient area like the mockup. */}
      <div className="p-4 md:p-6 max-w-none -mt-12 md:-mt-16 relative z-[5]">
        {tab === "home" && <HomeTab summary={summary} reload={loadSummary} setTab={setTab} openCheckIn={openCheckIn} />}
        {tab === "attendance" && <AttendanceTab openCheckIn={openCheckIn} summary={summary} />}
        {tab === "leave" && <LeaveTab staffId={summary?.staff?.id} />}
        {tab === "reimburse" && <ReimburseTab staffId={summary?.staff?.id} />}
        {tab === "salary" && <SalaryTab />}
        {tab === "holidays" && <HolidaysTab summary={summary} />}
        {tab === "profile" && <ProfileTab />}
        {tab === "myteam" && <MyTeamTab />}
        {tab === "approvals" && <PendingApprovalsTab />}
      </div>
      </div>

      {/* Global inline Check-In flow — reachable from Home + Attendance */}
      <CheckInFlowSheet open={checkInOpen} onClose={closeCheckIn} onSuccess={onCheckInSuccess} today={summary?.today} />

      {/* Bottom tab bar — mobile only */}
      <nav className="md:hidden fixed bottom-0 left-0 right-0 bg-white border-t border-[var(--border)] flex justify-around py-2 shadow-lg z-10" data-testid="checkin-tabbar">
        {bottomTabs.map((t) => {
          const Icon = t.icon;
          const active = tab === t.v;
          const onClick = t.isMore ? () => setDrawerOpen(true) : () => setTab(t.v);
          return (
            <button
              key={t.v}
              onClick={onClick}
              className={`flex flex-col items-center gap-0.5 px-3 py-1 ${active ? "text-[var(--brand)]" : "text-[var(--muted)]"}`}
              data-testid={`tab-${t.v}`}
            >
              <Icon size={20} strokeWidth={active ? 2.5 : 1.7} />
              <span className={`text-[10px] ${active ? "font-bold" : "font-medium"}`}>{t.label}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}

/* ============================================================
   HOME TAB — Today's check-in/out + quick stats + holidays
   ============================================================ */
function HomeTab({ summary, reload, setTab, openCheckIn }) {
  const att = summary?.today;
  const checkedIn = !!att?.check_in_at || !!att?.marked_at;
  const checkedOut = !!att?.check_out_at;
  const stats = summary?.month_stats || {};
  const upcoming = summary?.upcoming_holidays || [];
  const allHolidays = summary?.all_holidays || [];
  const leaveBalances = summary?.leave_balances || [];
  const [showAllHolidays, setShowAllHolidays] = useState(false);
  const now = new Date();
  const nowLabel = now.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  const checkInTimeLabel = att?.check_in_at || att?.marked_at
    ? new Date(att.check_in_at || att.marked_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : "";
  const totalMonth = (stats.present || 0) + (stats.half || 0) + (stats.leave || 0) + (stats.absent || 0);
  const attendancePct = totalMonth > 0 ? Math.round(((stats.present || 0) + (stats.half || 0) * 0.5) / totalMonth * 100) : 0;

  return (
    <div className="space-y-4">
      {/* Top row: Ready for Work + This Month Attendance stats */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Ready for Work — green tinted card with big Check In button */}
        <div className="bg-gradient-to-br from-emerald-50 to-white border border-emerald-200 p-5 relative overflow-hidden" data-testid="ready-for-work">
          <div className="absolute right-4 top-4 h-14 w-14 rounded-full bg-emerald-500 flex items-center justify-center shadow-lg">
            <MapPin size={22} className="text-white" />
          </div>
          <div className="text-emerald-900 font-heading font-bold text-lg">
            {checkedIn && checkedOut ? "Day Complete" : checkedIn ? "You're checked in" : "Ready for Work?"}
          </div>
          <div className="text-xs text-[var(--muted)] mt-1">
            {checkedIn && !checkedOut ? "Punch out when your shift ends" : checkedIn && checkedOut ? "Great job today 👏" : "Mark your attendance and start your day"}
          </div>
          <div className="text-3xl font-heading font-black text-emerald-700 num mt-4">{nowLabel}</div>

          <div className="mt-3">
            {!checkedIn && (
              <Button onClick={openCheckIn} className="w-full bg-emerald-600 hover:bg-emerald-700 text-white rounded-none gap-2 h-12 text-base font-bold" data-testid="quick-check-in">
                CHECK IN <LogInIcon size={18} />
              </Button>
            )}
            {checkedIn && !checkedOut && (
              <Button onClick={openCheckIn} className="w-full bg-amber-600 hover:bg-amber-700 text-white rounded-none gap-2 h-12 text-sm font-bold" data-testid="quick-check-out">
                <CheckCircle2 size={16} />
                <span>Checked In{checkInTimeLabel && ` – ${checkInTimeLabel}`} · CHECK OUT</span>
                <Clock size={16} />
              </Button>
            )}
            {checkedIn && checkedOut && (
              <div className="w-full h-12 flex items-center justify-center border border-emerald-300 bg-emerald-100 text-emerald-800 gap-2 font-bold" data-testid="quick-check-done">
                <CheckCircle2 size={18} /> Both punches recorded
              </div>
            )}
          </div>
          <div className="text-[10px] text-emerald-800/80 mt-2 flex items-center gap-1">
            <CheckCircle2 size={11} /> Location will be captured
          </div>
        </div>

        {/* This Month Attendance — 4 icon-cards + progress bar */}
        <div className="md:col-span-2 swiss-card p-5">
          <div className="flex items-center justify-between mb-3">
            <div className="overline font-heading font-bold">This Month Attendance</div>
            <button onClick={() => setTab("attendance")} className="text-[10px] text-[var(--brand)] hover:underline font-bold" data-testid="view-att-details">View Details →</button>
          </div>
          <div className="grid grid-cols-4 gap-3">
            <MonthStatCard iconBg="bg-emerald-100" iconColor="text-emerald-600" iconChar="✓" label="Present" value={stats.present || 0} testid="ms-present" />
            <MonthStatCard iconBg="bg-amber-100" iconColor="text-amber-600" iconChar="◐" label="Half Day" value={stats.half || 0} testid="ms-half" />
            <MonthStatCard iconBg="bg-blue-100" iconColor="text-blue-600" iconChar="✈" label="Leave" value={stats.leave || 0} testid="ms-leave" />
            <MonthStatCard iconBg="bg-red-100" iconColor="text-red-600" iconChar="✕" label="Absent" value={stats.absent || 0} testid="ms-absent" />
          </div>
          <div className="mt-4">
            <div className="flex items-center justify-between text-xs mb-1">
              <span className="overline">Attendance %</span>
              <span className="font-heading font-bold text-lg text-[var(--brand)]">{attendancePct}%</span>
            </div>
            <div className="h-2 w-full bg-gray-100 overflow-hidden">
              <div className="h-full bg-gradient-to-r from-blue-500 to-emerald-500 transition-all duration-500" style={{ width: `${attendancePct}%` }} />
            </div>
          </div>
        </div>
      </div>

      {/* Today's check-in details — visible only after check-in */}
      {checkedIn && (
        <div className="swiss-card p-4 border-l-4 border-emerald-500" data-testid="home-status-card">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <div>
              <div className="overline text-xs">Check In</div>
              <div className="font-medium num">{fmtDate(att?.check_in_at || att?.marked_at)}</div>
            </div>
            <div>
              <div className="overline text-xs">Check Out</div>
              <div className="font-medium num">{checkedOut ? fmtDate(att?.check_out_at) : <span className="text-amber-700">Pending</span>}</div>
            </div>
            <div>
              <div className="overline text-xs">Status</div>
              <div className="font-medium uppercase">
                {checkedIn && checkedOut ? <span className="text-emerald-700">Present</span>
                  : <span className="text-amber-700">Incomplete (needs check-out)</span>}
              </div>
            </div>
            {att?.latitude != null && (
              <div>
                <div className="overline text-xs">Location</div>
                <a href={`https://www.google.com/maps?q=${att.latitude},${att.longitude}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-[var(--brand)] hover:underline">
                  <MapPin size={12} /> Open map
                </a>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Row 2: Leave Balance + Pending stats on left, quick actions grid on right */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="md:col-span-2 grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Leave Balance */}
          <div className="swiss-card p-4" data-testid="leave-balances-card">
            <div className="flex items-center justify-between mb-3">
              <div className="overline flex items-center gap-2 font-heading font-bold"><Wallet size={12} /> Leave Balance</div>
              <button onClick={() => setTab("leave")} className="text-[10px] text-[var(--brand)] hover:underline font-bold">View All</button>
            </div>
            {leaveBalances.length === 0 ? (
              <div className="text-xs text-[var(--muted)] py-4">No allocations. Ask HR.</div>
            ) : (
              <div className="space-y-3">
                {leaveBalances.slice(0, 2).map((b) => {
                  const pct = b.allocated > 0 ? Math.round((b.balance / b.allocated) * 100) : 0;
                  return (
                    <div key={b.id} data-testid={`mob-bal-${b.leave_type_code}`}>
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium">{b.leave_type_name || b.leave_type_code}</span>
                        <span className="text-[10px] text-[var(--muted)]">Days Left</span>
                      </div>
                      <div className="flex items-end justify-between mt-1">
                        <span className="text-2xl font-heading font-black text-emerald-700 num leading-none">{b.balance}</span>
                        <span className="text-[10px] text-[var(--muted)]">/ {b.allocated}</span>
                      </div>
                      <div className="h-1.5 w-full bg-gray-100 mt-1 overflow-hidden">
                        <div className={`h-full ${b.leave_type_color === "amber" ? "bg-amber-500" : b.leave_type_color === "green" ? "bg-emerald-500" : "bg-blue-500"}`} style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Pending Requests */}
          <div className="swiss-card p-4">
            <div className="overline font-heading font-bold mb-3">Pending</div>
            <button onClick={() => setTab("leave")} className="w-full flex items-center gap-3 p-3 border border-[var(--border)] hover:bg-gray-50 mb-2 text-left" data-testid="pending-leaves-card">
              <div className="h-10 w-10 bg-blue-100 flex items-center justify-center">
                <Plane size={18} className="text-blue-600" />
              </div>
              <div className="flex-1">
                <div className="text-2xl font-heading font-black leading-none">{summary?.pending_counts?.leaves || 0}</div>
                <div className="text-[10px] text-[var(--muted)] mt-0.5">Leave Requests</div>
              </div>
              <span className="text-[var(--muted)]">›</span>
            </button>
            <button onClick={() => setTab("reimburse")} className="w-full flex items-center gap-3 p-3 border border-[var(--border)] hover:bg-gray-50 text-left" data-testid="pending-claims-card">
              <div className="h-10 w-10 bg-violet-100 flex items-center justify-center">
                <Receipt size={18} className="text-violet-600" />
              </div>
              <div className="flex-1">
                <div className="text-2xl font-heading font-black leading-none">{summary?.pending_counts?.reimbursements || 0}</div>
                <div className="text-[10px] text-[var(--muted)] mt-0.5">Claims</div>
              </div>
              <span className="text-[var(--muted)]">›</span>
            </button>
          </div>
        </div>

        {/* Quick actions grid on the right — 2x3 grid of icon buttons */}
        <div className="swiss-card p-4">
          <div className="overline font-heading font-bold mb-3">Quick Actions</div>
          <div className="grid grid-cols-3 gap-2">
            <QAction icon={<Plane size={16} className="text-emerald-600" />} bg="bg-emerald-50" label="Apply Leave" onClick={() => setTab("leave")} testid="qa-leave" />
            <QAction icon={<Receipt size={16} className="text-amber-600" />} bg="bg-amber-50" label="Raise Claim" onClick={() => setTab("reimburse")} testid="qa-claim" />
            <QAction icon={<CalendarDays size={16} className="text-blue-600" />} bg="bg-blue-50" label="Attendance" onClick={() => setTab("attendance")} testid="qa-att" />
            <QAction icon={<Wallet size={16} className="text-violet-600" />} bg="bg-violet-50" label="Salary Slip" onClick={() => setTab("salary")} testid="qa-salary" />
            <QAction icon={<Calendar size={16} className="text-pink-600" />} bg="bg-pink-50" label="Holidays" onClick={() => setTab("holidays")} testid="qa-holidays" />
            <QAction icon={<AlertCircle size={16} className="text-red-600" />} bg="bg-red-50" label="Help" onClick={() => toast.info("Contact HR for help")} testid="qa-help" />
          </div>
        </div>
      </div>

      {/* Row 3: Calendar + Today's Timeline + Monthly Overview donut */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <MiniCalendar summary={summary} />
        <TodayTimeline att={att} />
        <MonthlyOverviewDonut stats={stats} totalMonth={totalMonth} />
      </div>

      {/* Row 4: Weekly bar chart + Notifications + News & Announcements */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <WeeklyAttendanceBars />
        <NotificationsCard setTab={setTab} />
        <NewsAnnouncementsCard />
      </div>

      {/* Legacy holidays block re-purposed as "Upcoming Holidays" card */}
      <div className="swiss-card p-4">
        <div className="flex items-center justify-between">
          <div className="overline flex items-center gap-2"><Calendar size={12} /> Holidays · {new Date().getFullYear()}</div>
          {allHolidays.length > 0 && (
            <button onClick={() => setShowAllHolidays((v) => !v)} className="text-[10px] text-[var(--brand)] hover:underline font-bold" data-testid="toggle-holidays">
              {showAllHolidays ? "SHOW UPCOMING" : `SEE ALL (${allHolidays.length})`}
            </button>
          )}
        </div>
        {(showAllHolidays ? allHolidays : upcoming).length === 0 ? (
          <div className="text-sm text-[var(--muted)] mt-2">No holidays configured.</div>
        ) : (
          <ul className="mt-2 space-y-2 max-h-[280px] overflow-y-auto pr-1">
            {(showAllHolidays ? allHolidays : upcoming).map((h) => {
              const d = new Date(h.date);
              const isPast = d < new Date(new Date().toDateString());
              return (
                <li key={h.id} className={`flex items-start gap-3 text-sm ${isPast ? "opacity-50" : ""}`} data-testid={`hol-${h.id}`}>
                  <div className="bg-[var(--brand)] text-white text-[10px] font-bold uppercase px-2 py-1 leading-tight text-center min-w-[44px]">
                    <div>{d.toLocaleDateString(undefined, { month: "short" })}</div>
                    <div className="text-base leading-none mt-0.5">{d.getDate()}</div>
                  </div>
                  <div className="flex-1">
                    <div className="font-medium">{h.name}</div>
                    <div className="text-xs text-[var(--muted)] capitalize">{h.type || "holiday"}{isPast ? " · past" : ""}</div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <Button variant="outline" onClick={reload} className="rounded-none w-full gap-2"><RefreshCw size={14} /> Refresh</Button>
    </div>
  );
}

// Leave-badge palette mirrors LeaveAllocationTab.jsx for visual consistency.
const LEAVE_BADGE = {
  blue:    "bg-blue-50 text-[var(--brand)] border-blue-200",
  emerald: "bg-emerald-50 text-emerald-700 border-emerald-200",
  amber:   "bg-amber-50 text-amber-700 border-amber-200",
  purple:  "bg-purple-50 text-purple-700 border-purple-200",
  rose:    "bg-rose-50 text-rose-700 border-rose-200",
  indigo:  "bg-indigo-50 text-indigo-700 border-indigo-200",
  teal:    "bg-teal-50 text-teal-700 border-teal-200",
};

const Stat = ({ label, value, color = "" }) => (
  <div>
    <div className={`text-2xl font-heading font-black ${color}`}>{value}</div>
    <div className="overline text-[9px]">{label}</div>
  </div>
);

// -------- MOCKUP: mini calendar with attendance-coloured dots --------
function MiniCalendar({ summary }) {
  const now = new Date();
  const [month, setMonth] = useState(now.getMonth());
  const [year, setYear] = useState(now.getFullYear());
  const first = new Date(year, month, 1);
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const startDay = first.getDay(); // 0 = Sun
  const monthName = first.toLocaleString(undefined, { month: "long" });
  const statusByDay = summary?.month_attendance_by_day || {};
  const todayN = (year === now.getFullYear() && month === now.getMonth()) ? now.getDate() : null;

  const cells = [];
  for (let i = 0; i < startDay; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(d);

  const cellCls = (d) => {
    if (!d) return "";
    const st = statusByDay[String(d).padStart(2, "0")];
    if (d === todayN) return "bg-[var(--brand)] text-white font-bold";
    if (st === "present") return "bg-emerald-100 text-emerald-800";
    if (st === "half") return "bg-amber-100 text-amber-800";
    if (st === "leave") return "bg-blue-100 text-blue-800";
    if (st === "absent") return "bg-red-100 text-red-800";
    return "hover:bg-gray-50 text-[var(--foreground)]";
  };

  return (
    <div className="swiss-card p-4" data-testid="mini-calendar">
      <div className="flex items-center justify-between mb-3">
        <div className="font-heading font-bold text-sm">{monthName} {year}</div>
        <div className="flex gap-1">
          <button onClick={() => { const m = month - 1; if (m < 0) { setMonth(11); setYear(y => y - 1); } else setMonth(m); }} className="p-1 hover:bg-gray-100"><ChevronLeft size={14} /></button>
          <button onClick={() => { const m = month + 1; if (m > 11) { setMonth(0); setYear(y => y + 1); } else setMonth(m); }} className="p-1 hover:bg-gray-100"><ChevronRight size={14} /></button>
        </div>
      </div>
      <div className="grid grid-cols-7 gap-0.5 text-[10px] text-center overline mb-1 text-[var(--muted)]">
        {["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"].map((d) => <div key={d}>{d}</div>)}
      </div>
      <div className="grid grid-cols-7 gap-0.5">
        {cells.map((d, i) => (
          <div key={i} className={`aspect-square flex items-center justify-center text-xs ${cellCls(d)}`}>{d || ""}</div>
        ))}
      </div>
      <div className="flex flex-wrap gap-2 mt-3 text-[9px]">
        <span className="inline-flex items-center gap-1"><span className="w-2 h-2 bg-emerald-400" /> Present</span>
        <span className="inline-flex items-center gap-1"><span className="w-2 h-2 bg-amber-400" /> Half</span>
        <span className="inline-flex items-center gap-1"><span className="w-2 h-2 bg-blue-400" /> Leave</span>
        <span className="inline-flex items-center gap-1"><span className="w-2 h-2 bg-red-400" /> Absent</span>
      </div>
    </div>
  );
}

// -------- MOCKUP: today's timeline of punch events --------
function TodayTimeline({ att }) {
  const fmt = (iso) => {
    if (!iso) return "—";
    try { return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); } catch { return "—"; }
  };
  // Compose the four punch events. Lunch break is derived if we can't detect one — we display
  // a neutral placeholder so the timeline layout stays consistent for staff without lunch tracking.
  const events = [
    { key: "in", label: "Check In", time: fmt(att?.check_in_at || att?.marked_at), status: att?.check_in_at ? "On Time" : "Pending", statusCls: att?.check_in_at ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-gray-50 border-[var(--border)] text-[var(--muted)]", dot: att?.check_in_at ? "bg-emerald-500" : "bg-gray-300" },
    { key: "lunch", label: "Lunch Break", time: "01:00 PM", status: att?.check_in_at ? "45 mins" : "—", statusCls: "bg-amber-50 border-amber-200 text-amber-800", dot: "bg-amber-500" },
    { key: "resume", label: "Resume Work", time: "01:45 PM", status: att?.check_in_at ? "Back" : "—", statusCls: "bg-blue-50 border-blue-200 text-blue-800", dot: "bg-blue-500" },
    { key: "out", label: "Check Out", time: fmt(att?.check_out_at), status: att?.check_out_at ? "Done" : "Pending", statusCls: att?.check_out_at ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-gray-50 border-[var(--border)] text-[var(--muted)]", dot: att?.check_out_at ? "bg-emerald-500" : "bg-gray-300" },
  ];
  return (
    <div className="swiss-card p-4" data-testid="today-timeline">
      <div className="font-heading font-bold text-sm mb-3">Today&apos;s Timeline</div>
      <div className="relative pl-4">
        {/* vertical connector line */}
        <div className="absolute left-1.5 top-2 bottom-2 w-0.5 bg-gray-200" />
        <div className="space-y-4">
          {events.map((e) => (
            <div key={e.key} className="flex items-center gap-3 relative">
              <span className={`h-3 w-3 rounded-full ${e.dot} absolute -left-4 ring-2 ring-white`} />
              <div className="flex-1 flex items-center justify-between">
                <div>
                  <div className="text-xs font-medium">{e.label}</div>
                  <div className="text-[10px] text-[var(--muted)] num">{e.time}</div>
                </div>
                <span className={`text-[10px] px-2 py-0.5 border ${e.statusCls}`}>{e.status}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// -------- MOCKUP: monthly overview donut with % breakdown --------
function MonthlyOverviewDonut({ stats, totalMonth }) {
  const p = stats.present || 0, h = stats.half || 0, l = stats.leave || 0, a = stats.absent || 0;
  const total = Math.max(totalMonth, 1);
  const segs = [
    { key: "p", val: p / total, color: "#10b981", label: "Present" },
    { key: "h", val: h / total, color: "#f59e0b", label: "Half Day" },
    { key: "l", val: l / total, color: "#3b82f6", label: "Leave" },
    { key: "a", val: a / total, color: "#ef4444", label: "Absent" },
  ];
  // Convert each fraction into stroke-dasharray positions on a circle of circumference 2πr.
  const R = 30, C = 2 * Math.PI * R;
  let accum = 0;
  const paths = segs.map((s) => {
    const len = s.val * C;
    const el = <circle key={s.key} cx="40" cy="40" r={R} fill="none" stroke={s.color} strokeWidth="12" strokeDasharray={`${len} ${C - len}`} strokeDashoffset={-accum} transform="rotate(-90 40 40)" />;
    accum += len;
    return el;
  });
  const pct = Math.round((p / total) * 100);
  return (
    <div className="swiss-card p-4 flex flex-col" data-testid="monthly-overview">
      <div className="font-heading font-bold text-sm mb-3">Monthly Overview</div>
      <div className="flex items-center gap-4">
        <div className="relative shrink-0">
          <svg width="80" height="80" viewBox="0 0 80 80">
            <circle cx="40" cy="40" r={R} fill="none" stroke="#f1f5f9" strokeWidth="12" />
            {paths}
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <div className="text-lg font-heading font-black leading-none">{pct}%</div>
            <div className="text-[9px] text-[var(--muted)]">Present</div>
          </div>
        </div>
        <div className="flex-1 space-y-1.5 text-xs">
          {segs.map((s) => (
            <div key={s.key} className="flex items-center justify-between">
              <span className="inline-flex items-center gap-2">
                <span className="w-2 h-2 rounded-full" style={{ background: s.color }} />
                {s.label}
              </span>
              <span className="num font-semibold">{Math.round(s.val * 100)}%</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// -------- MOCKUP: attendance overview (this week bar chart) --------
function WeeklyAttendanceBars() {
  const [rows, setRows] = useState([]);
  useEffect(() => {
    (async () => {
      // Fetch last 7 days of my attendance for the bar chart
      const end = new Date();
      const start = new Date(); start.setDate(start.getDate() - 6);
      try {
        const iso = (d) => d.toISOString().slice(0, 10);
        const { data } = await api.get(`/attendance/my?start=${iso(start)}&end=${iso(end)}`);
        setRows(data || []);
      } catch { /* keep empty */ }
    })();
  }, []);
  const days = Array.from({ length: 7 }).map((_, i) => {
    const d = new Date(); d.setDate(d.getDate() - (6 - i));
    return d;
  });
  const byDate = Object.fromEntries((rows || []).map((r) => [r.date, r]));
  const dayLabel = (d) => d.toLocaleDateString(undefined, { weekday: "short" });
  const hours = (r) => {
    if (!r?.check_in_at) return 0;
    const s = new Date(r.check_in_at);
    const e = r.check_out_at ? new Date(r.check_out_at) : new Date();
    return Math.max(0, (e - s) / (1000 * 60 * 60));
  };
  const dayHours = days.map((d) => hours(byDate[d.toISOString().slice(0, 10)]));
  const maxH = Math.max(9, ...dayHours);
  return (
    <div className="swiss-card p-4" data-testid="weekly-bars">
      <div className="font-heading font-bold text-sm mb-3">Attendance Overview · This Week</div>
      <div className="flex items-end gap-2 h-32">
        {days.map((d, i) => {
          const h = dayHours[i];
          const pct = Math.round((h / maxH) * 100);
          const hh = Math.floor(h), mm = Math.round((h - hh) * 60);
          return (
            <div key={i} className="flex-1 flex flex-col items-center gap-1">
              <div className="text-[9px] text-[var(--muted)] num h-3">{h > 0 ? `${hh}h ${mm}m` : ""}</div>
              <div className="w-full bg-gray-100 h-24 flex flex-col justify-end">
                <div className="bg-gradient-to-t from-[var(--brand)] to-blue-400 transition-all" style={{ height: `${pct}%` }} />
              </div>
              <div className="text-[10px] font-medium">{dayLabel(d)}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// -------- MOCKUP: notifications side panel --------
function NotificationsCard({ setTab }) {
  const [items, setItems] = useState([]);
  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/notifications?limit=6");
        // `/notifications` returns { items, unread } — normalise here.
        const list = Array.isArray(data) ? data : (data?.items || []);
        setItems(list);
      } catch { /* keep empty */ }
    })();
  }, []);
  const unread = items.filter((n) => !n.read).length;
  const markAll = async () => {
    try { await api.patch("/notifications/mark-all-read"); setItems(items.map((n) => ({ ...n, read: true }))); } catch { /* no-op */ }
  };
  return (
    <div className="swiss-card p-4" data-testid="notifications-card">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <div className="font-heading font-bold text-sm">Notifications</div>
          {unread > 0 && <span className="text-[9px] bg-red-500 text-white px-1.5 py-0.5 rounded-full font-bold">{unread}</span>}
        </div>
        {items.length > 0 && (
          <button onClick={markAll} className="text-[10px] text-[var(--brand)] hover:underline font-bold">Mark all as read</button>
        )}
      </div>
      {items.length === 0 ? (
        <div className="text-xs text-[var(--muted)] py-4 text-center">No notifications</div>
      ) : (
        <div className="space-y-2 max-h-48 overflow-y-auto">
          {items.slice(0, 5).map((n) => (
            <div key={n.id} className={`text-xs p-2 border-l-2 ${n.read ? "border-gray-200 bg-gray-50 opacity-70" : "border-[var(--brand)] bg-blue-50"}`}>
              <div className="line-clamp-2">{n.message || n.title}</div>
              <div className="text-[10px] text-[var(--muted)] mt-0.5">
                {n.created_at ? new Date(n.created_at).toLocaleString([], { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : ""}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// -------- MOCKUP: news & announcements card --------
function NewsAnnouncementsCard() {
  const [items, setItems] = useState([]);
  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/announcements/active");
        setItems(data || []);
      } catch { /* keep empty */ }
    })();
  }, []);
  return (
    <div className="swiss-card p-4" data-testid="news-card">
      <div className="flex items-center gap-2 mb-3">
        <Megaphone size={14} className="text-[var(--brand)]" />
        <div className="font-heading font-bold text-sm">News &amp; Announcements</div>
      </div>
      {items.length === 0 ? (
        <div className="text-xs text-[var(--muted)] py-4 text-center">No active announcements</div>
      ) : (
        <div className="space-y-2 max-h-48 overflow-y-auto">
          {items.slice(0, 4).map((a) => {
            const cls = a.priority === "urgent" ? "border-red-300 bg-red-50 text-red-900"
              : a.priority === "important" ? "border-amber-300 bg-amber-50 text-amber-900"
              : "border-blue-300 bg-blue-50 text-blue-900";
            return (
              <div key={a.id} className={`text-xs p-2 border-l-2 ${cls}`}>
                <div className="font-medium">{a.title}</div>
                <div className="line-clamp-2 mt-0.5 opacity-80">{a.body}</div>
                <div className="text-[10px] opacity-70 mt-0.5">— {a.created_by_name}</div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

const QuickStat = ({ label, value, onClick }) => (
  <button onClick={onClick} className="swiss-card p-3 text-left hover:bg-gray-50">
    <div className="overline">{label}</div>
    <div className="text-2xl font-heading font-black mt-1">{value}</div>
  </button>
);

// Mockup-styled attendance stat card — coloured icon square + big number + label.
const MonthStatCard = ({ iconBg, iconColor, iconChar, label, value, testid }) => (
  <div className="border border-[var(--border)] p-3 hover:bg-gray-50 transition-colors" data-testid={testid}>
    <div className={`h-8 w-8 ${iconBg} ${iconColor} flex items-center justify-center text-lg font-bold`}>{iconChar}</div>
    <div className="text-3xl font-heading font-black leading-none mt-2 num">{value}</div>
    <div className="overline text-[10px] mt-0.5">{label}</div>
  </div>
);

// Quick-action square button used in the mockup's 3-column grid.
const QAction = ({ icon, bg, label, onClick, testid }) => (
  <button onClick={onClick} className="flex flex-col items-center gap-1 p-2 hover:bg-gray-50 text-center" data-testid={testid}>
    <div className={`h-10 w-10 ${bg} flex items-center justify-center`}>{icon}</div>
    <span className="text-[10px] font-medium leading-tight">{label}</span>
  </button>
);

/* ============================================================
   ATTENDANCE TAB — Monthly calendar (Present / Absent / Half / Paid Leave / Week Off)
   + inline Check-In launcher + Regularisation
   ============================================================ */
const STATUS_TONES = {
  present:    { bg: "bg-emerald-500",  text: "text-white",       label: "Present" },
  half:       { bg: "bg-amber-400",    text: "text-white",       label: "Half Day" },
  paid_leave: { bg: "bg-purple-500",   text: "text-white",       label: "Paid Leave" },
  leave:      { bg: "bg-purple-300",   text: "text-white",       label: "Leave (LOP)" },
  absent:     { bg: "bg-red-500",      text: "text-white",       label: "Absent" },
  week_off:   { bg: "bg-gray-400",     text: "text-white",       label: "Week Off" },
  holiday:    { bg: "bg-pink-400",     text: "text-white",       label: "Holiday" },
  future:     { bg: "bg-gray-100",     text: "text-gray-400",    label: "Upcoming" },
};

function AttendanceTab({ openCheckIn, summary }) {
  const now = new Date();
  const [month, setMonth] = useState(now.getMonth() + 1); // 1-12
  const [year, setYear] = useState(now.getFullYear());
  const [monthly, setMonthly] = useState(null);
  const [loading, setLoading] = useState(false);
  const [selectedDate, setSelectedDate] = useState(null);
  const [myReg, setMyReg] = useState([]);
  const [regOpen, setRegOpen] = useState(false);
  const [regForm, setRegForm] = useState({ date: "", status: "present", in_time: "", out_time: "", reason: "" });
  const [regTrackId, setRegTrackId] = useState(null);

  const todayInfo = summary?.today;
  const checkedIn = !!todayInfo?.check_in_at || !!todayInfo?.marked_at;
  const checkedOut = !!todayInfo?.check_out_at;
  const todayLabel = new Date().toLocaleDateString(undefined, { day: "2-digit", month: "long", year: "numeric" });

  const loadMonthly = async () => {
    setLoading(true);
    try {
      const [{ data: m }, { data: r }] = await Promise.all([
        api.get(`/attendance/my-monthly?month=${month}&year=${year}`),
        api.get("/regularisations/my").catch(() => ({ data: [] })),
      ]);
      setMonthly(m);
      setMyReg(r || []);
    } catch { /* best effort */ }
    finally { setLoading(false); }
  };
  useEffect(() => { loadMonthly(); }, [month, year]);

  const changeMonth = (delta) => {
    const nm = month + delta;
    if (nm < 1) { setMonth(12); setYear((y) => y - 1); }
    else if (nm > 12) { setMonth(1); setYear((y) => y + 1); }
    else setMonth(nm);
  };

  const monthLabel = new Date(year, month - 1, 1).toLocaleDateString(undefined, { month: "short", year: "numeric" });
  const summaryCounts = monthly?.summary || { present: 0, absent: 0, half: 0, paid_leave: 0, week_off: 0 };
  const days = monthly?.days || {};

  // Build the calendar grid: leading blanks for Sunday-first grid
  const first = new Date(year, month - 1, 1);
  const startWeekday = first.getDay(); // 0 = Sunday
  const totalDays = monthly?.total_days || new Date(year, month, 0).getDate();
  const cells = [];
  for (let i = 0; i < startWeekday; i++) cells.push(null);
  for (let d = 1; d <= totalDays; d++) cells.push(d);

  const dayKey = (d) => `${year.toString().padStart(4, "0")}-${String(month).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
  const selected = selectedDate ? days[selectedDate] : null;

  return (
    <div className="space-y-4" data-testid="attendance-calendar-tab">
      {/* Today status banner + Check-In launcher (mobile-first) */}
      <div className={`swiss-card p-4 border-l-4 ${checkedIn && checkedOut ? "border-emerald-500" : checkedIn ? "border-amber-500" : "border-red-500"}`} data-testid="att-today-banner">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div>
            <div className="overline text-[10px]">Today · {todayLabel}</div>
            <div className="font-heading font-bold text-base mt-0.5">
              {checkedIn && checkedOut && <span className="text-emerald-700">Present · Day Complete</span>}
              {checkedIn && !checkedOut && <span className="text-amber-700">Checked In {todayInfo?.check_in_at ? "– " + new Date(todayInfo.check_in_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}</span>}
              {!checkedIn && <span className="text-red-700">Attendance Pending</span>}
            </div>
          </div>
          {!checkedOut && (
            <Button onClick={openCheckIn} className="brand-btn rounded-none gap-2 h-11" data-testid="att-open-checkin">
              {checkedIn ? <><Clock size={16} /> Check Out</> : <><LogInIcon size={16} /> Check In</>}
            </Button>
          )}
        </div>
      </div>

      {/* Attendance For [Month Year] */}
      <div className="bg-amber-50 border border-amber-200 p-4 flex items-center gap-3" data-testid="att-month-toolbar">
        <AlertCircle size={18} className="text-amber-600 shrink-0" />
        <div className="font-heading font-bold text-sm text-amber-900">Attendance For</div>
        <div className="ml-auto flex items-center gap-2 bg-white border border-amber-200 px-3 py-1.5">
          <button onClick={() => changeMonth(-1)} className="p-0.5 hover:bg-gray-100" data-testid="att-prev-month"><ChevronLeft size={16} /></button>
          <Calendar size={14} className="text-amber-700" />
          <div className="text-sm font-semibold min-w-[92px] text-center" data-testid="att-month-label">{monthLabel}</div>
          <button onClick={() => changeMonth(+1)} className="p-0.5 hover:bg-gray-100" data-testid="att-next-month"><ChevronRight size={16} /></button>
        </div>
      </div>

      {/* Monthly Summary strip */}
      <div className="grid grid-cols-5 gap-0 border border-[var(--border)] bg-white overflow-hidden" data-testid="att-summary-strip">
        <SummaryCell label="Present"    value={summaryCounts.present}    tone="bg-emerald-50 text-emerald-800" edge="bg-emerald-500"  testid="sum-present" />
        <SummaryCell label="Absent"     value={summaryCounts.absent}     tone="bg-red-50 text-red-800"        edge="bg-red-500"      testid="sum-absent" />
        <SummaryCell label="Half day"   value={summaryCounts.half}       tone="bg-amber-50 text-amber-800"    edge="bg-amber-400"    testid="sum-half" />
        <SummaryCell label="Paid Leave" value={(summaryCounts.paid_leave || 0).toFixed(1)} tone="bg-purple-50 text-purple-800" edge="bg-purple-500" testid="sum-paid-leave" />
        <SummaryCell label="Week Off"   value={summaryCounts.week_off}   tone="bg-gray-100 text-gray-800"     edge="bg-gray-400"     testid="sum-week-off" />
      </div>

      {/* Weekday header */}
      <div className="grid grid-cols-7 gap-2 text-center text-[13px] font-medium text-[var(--muted)] px-1" data-testid="att-weekday-header">
        {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => <div key={d}>{d}</div>)}
      </div>

      {/* Calendar grid */}
      <div className="grid grid-cols-7 gap-2 px-1" data-testid="att-calendar-grid">
        {loading && cells.map((_, i) => <div key={i} className="aspect-square bg-gray-50 animate-pulse" />)}
        {!loading && cells.map((d, i) => {
          if (!d) return <div key={i} />;
          const iso = dayKey(d);
          const info = days[iso];
          const st = info?.status || "future";
          const tone = STATUS_TONES[st] || STATUS_TONES.future;
          const isToday = info?.is_today;
          const isLate = info?.is_late;
          return (
            <button
              key={i}
              onClick={() => info && setSelectedDate(iso)}
              className={`aspect-square flex flex-col items-center justify-center leading-none font-heading font-bold rounded-md ${tone.bg} ${tone.text} ${isToday ? "ring-2 ring-offset-1 ring-red-600" : ""} transition-transform active:scale-95`}
              data-testid={`att-day-${d}`}
            >
              <span className="text-lg num">{String(d).padStart(2, "0")}</span>
              {isLate && <span className="text-[9px] font-bold tracking-wider mt-0.5">LATE</span>}
            </button>
          );
        })}
      </div>

      {/* Legend */}
      <div className="flex flex-wrap gap-3 text-[11px] px-1 pt-1" data-testid="att-legend">
        {[
          { k: "present", label: "Present" },
          { k: "absent", label: "Absent" },
          { k: "half", label: "Half Day" },
          { k: "paid_leave", label: "Paid Leave" },
          { k: "week_off", label: "Week Off" },
          { k: "holiday", label: "Holiday" },
        ].map((s) => (
          <span key={s.k} className="inline-flex items-center gap-1.5">
            <span className={`inline-block w-3 h-3 rounded ${STATUS_TONES[s.k].bg}`} />
            <span className="text-[var(--muted)]">{s.label}</span>
          </span>
        ))}
      </div>

      {/* Regularisation card — preserved from earlier flow so staff can still request retro attendance */}
      <div className="swiss-card p-4">
        <div className="flex items-center justify-between">
          <div className="overline">Regularisation Requests</div>
          <Dialog open={regOpen} onOpenChange={setRegOpen}>
            <DialogTrigger asChild>
              <Button size="sm" variant="outline" className="rounded-none h-8 px-2 gap-1 text-xs" data-testid="reg-open"><AlertCircle size={12} /> Regularise</Button>
            </DialogTrigger>
            <DialogContent className="rounded-none max-w-sm">
              <DialogHeader><DialogTitle className="font-heading">Regularise Attendance</DialogTitle></DialogHeader>
              <p className="text-xs text-[var(--muted)]">If you forgot to check in on a past day, submit a request — it will follow the configured approval workflow.</p>
              <div className="space-y-3">
                <div><Label className="overline">Date Missed</Label><Input type="date" value={regForm.date} max={new Date().toISOString().slice(0,10)} onChange={(e) => setRegForm({ ...regForm, date: e.target.value })} className="rounded-none h-11" data-testid="reg-date" /></div>
                <div><Label className="overline">Status Requested</Label>
                  <Select value={regForm.status} onValueChange={(v) => setRegForm({ ...regForm, status: v })}>
                    <SelectTrigger className="rounded-none h-11"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="present">Present</SelectItem>
                      <SelectItem value="half">Half Day</SelectItem>
                      <SelectItem value="leave">Leave</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                {regForm.status !== "leave" && (
                  <div className="grid grid-cols-2 gap-3">
                    <div><Label className="overline">In Time</Label><Input type="time" value={regForm.in_time} onChange={(e) => setRegForm({ ...regForm, in_time: e.target.value })} className="rounded-none h-11" data-testid="reg-in-time" /></div>
                    <div><Label className="overline">Out Time</Label><Input type="time" value={regForm.out_time} onChange={(e) => setRegForm({ ...regForm, out_time: e.target.value })} className="rounded-none h-11" data-testid="reg-out-time" /></div>
                  </div>
                )}
                <div><Label className="overline">Reason</Label><Textarea value={regForm.reason} onChange={(e) => setRegForm({ ...regForm, reason: e.target.value })} placeholder="Why was attendance missed?" className="rounded-none" rows={3} data-testid="reg-reason" /></div>
              </div>
              <DialogFooter>
                <Button variant="outline" onClick={() => setRegOpen(false)} className="rounded-none">Cancel</Button>
                <Button onClick={async () => {
                  if (!regForm.date || !regForm.reason.trim()) { toast.error("Date and reason required"); return; }
                  if (regForm.status !== "leave" && !regForm.in_time) { toast.error("In Time is required"); return; }
                  if (regForm.in_time && regForm.out_time && regForm.out_time <= regForm.in_time) { toast.error("Out Time must be after In Time"); return; }
                  try {
                    await api.post("/regularisations", regForm);
                    setRegOpen(false);
                    setRegForm({ date: "", status: "present", in_time: "", out_time: "", reason: "" });
                    loadMonthly();
                    toast.success("Submitted — awaiting approval");
                  } catch (e) { toast.error(formatError(e)); }
                }} className="brand-btn rounded-none" data-testid="reg-submit">Submit</Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </div>
        {myReg.length === 0 ? (
          <div className="text-xs text-[var(--muted)] mt-2">No regularisation requests yet.</div>
        ) : (
          <ul className="mt-2 divide-y divide-[var(--border)]">
            {myReg.slice(0, 10).map((r) => {
              const hasChain = (r.chain_snapshot || []).length > 0 || (r.chain_history || []).length > 0;
              const inFlight = r.current_level > 0 && (r.chain_snapshot || []).length > 0;
              return (
                <li key={r.id} className="py-2 text-sm" data-testid={`reg-row-${r.id}`}>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1 min-w-0">
                      <div className="font-medium">
                        {new Date(r.date).toLocaleDateString(undefined, { weekday: "short", day: "2-digit", month: "short", year: "numeric" })}
                        <span className="text-xs text-[var(--muted)] font-normal"> · {r.attendance_status || r.status_requested}</span>
                      </div>
                      {r.reason && <div className="text-xs text-[var(--muted)] mt-0.5">{r.reason}</div>}
                      {hasChain && (
                        <button
                          onClick={() => setRegTrackId(r.id)}
                          className="text-[10px] text-[var(--brand)] mt-1 font-medium hover:underline"
                          data-testid={`track-reg-${r.id}`}
                        >
                          Track approval {inFlight && `· Level ${r.current_level} of ${r.chain_snapshot.length}`} →
                        </button>
                      )}
                    </div>
                    <span className={`text-[10px] uppercase font-bold px-2 py-0.5 shrink-0 ${
                      r.status === "approved" ? "bg-green-100 text-green-700" :
                      r.status === "rejected" ? "bg-red-100 text-red-700" :
                      "bg-amber-100 text-amber-700"
                    }`}>{r.status}</span>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Date detail modal */}
      <Dialog open={!!selectedDate} onOpenChange={(o) => !o && setSelectedDate(null)}>
        <DialogContent className="rounded-none max-w-sm" data-testid="att-date-detail">
          <DialogHeader>
            <DialogTitle className="font-heading">
              {selectedDate && new Date(selectedDate).toLocaleDateString(undefined, { day: "2-digit", month: "long", year: "numeric" })}
            </DialogTitle>
            <DialogDescription className="text-xs text-[var(--muted)]">Attendance details for the selected day.</DialogDescription>
          </DialogHeader>
          {selected ? (
            <div className="space-y-3 text-sm">
              <div className="flex items-center gap-2">
                <span className={`inline-block w-3 h-3 rounded ${STATUS_TONES[selected.status]?.bg}`} />
                <span className="font-semibold">{STATUS_TONES[selected.status]?.label}</span>
                {selected.is_late && <span className="text-[10px] font-bold bg-red-100 text-red-700 px-1.5 py-0.5">LATE</span>}
                {selected.is_today && <span className="text-[10px] font-bold bg-blue-100 text-blue-700 px-1.5 py-0.5">TODAY</span>}
              </div>
              {selected.holiday_name && (
                <div className="text-xs text-pink-800 bg-pink-50 border border-pink-200 px-2 py-1">🎉 {selected.holiday_name}</div>
              )}
              {selected.check_in_at && (
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <div className="overline text-[9px]">Check In</div>
                    <div className="font-medium num">{new Date(selected.check_in_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</div>
                  </div>
                  <div>
                    <div className="overline text-[9px]">Check Out</div>
                    <div className="font-medium num">{selected.check_out_at ? new Date(selected.check_out_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : <span className="text-amber-700">Pending</span>}</div>
                  </div>
                  {selected.check_in_at && selected.check_out_at && (() => {
                    const ms = new Date(selected.check_out_at) - new Date(selected.check_in_at);
                    const h = Math.floor(ms / 3600000);
                    const m = Math.floor((ms % 3600000) / 60000);
                    return (
                      <div>
                        <div className="overline text-[9px]">Working Hours</div>
                        <div className="font-medium num">{h}h {m}m</div>
                      </div>
                    );
                  })()}
                  {selected.office_distance_m != null && (
                    <div>
                      <div className="overline text-[9px]">Office Distance</div>
                      <div className="font-medium num">{Math.round(selected.office_distance_m)}m</div>
                    </div>
                  )}
                </div>
              )}
              {selected.address && (
                <div>
                  <div className="overline text-[9px]">Location</div>
                  <div className="text-xs">{selected.address}</div>
                </div>
              )}
              {selected.latitude != null && (
                <a href={`https://www.google.com/maps?q=${selected.latitude},${selected.longitude}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-[var(--brand)] hover:underline">
                  <MapPin size={12} /> Open on map
                </a>
              )}
              {selected.status === "absent" && !selected.check_in_at && (
                <div className="text-xs text-[var(--muted)] italic">No attendance marked for this day.</div>
              )}
            </div>
          ) : (
            <div className="text-xs text-[var(--muted)]">No details available.</div>
          )}
        </DialogContent>
      </Dialog>

      <ApprovalTimelineModal type="regularisation" requestId={regTrackId} onClose={() => setRegTrackId(null)} />
    </div>
  );
}

const SummaryCell = ({ label, value, tone, edge, testid }) => (
  <div className={`relative px-3 py-3 ${tone}`} data-testid={testid}>
    <div className={`absolute left-0 top-0 bottom-0 w-1 ${edge}`} />
    <div className="text-[11px] font-medium leading-tight">{label}</div>
    <div className="text-2xl font-heading font-black leading-none mt-1 num">{value}</div>
  </div>
);

/* ============================================================
   LEAVE TAB — Apply + my list
   ============================================================ */
function LeaveTab({ staffId }) {
  const [list, setList] = useState([]);
  const [types, setTypes] = useState([]);
  const [balances, setBalances] = useState([]);
  const [form, setForm] = useState({ start_date: new Date().toISOString().slice(0, 10), end_date: new Date().toISOString().slice(0, 10), reason: "", leave_type_id: "" });
  const [submitting, setSubmitting] = useState(false);
  const [trackId, setTrackId] = useState(null);

  const load = async () => {
    try {
      const [my, lt, summ] = await Promise.all([
        api.get("/leaves/my"),
        api.get("/leave-types"),
        api.get("/me/summary").catch(() => ({ data: {} })),
      ]);
      setList(my.data || []);
      setTypes(lt.data || []);
      setBalances(summ.data?.leave_balances || []);
    } catch {/* best-effort */}
  };
  useEffect(() => { load(); }, []);

  const balOf = (lt_id) => balances.find((b) => b.leave_type_id === lt_id);

  const submit = async () => {
    if (!staffId) { toast.error("Staff record not linked yet"); return; }
    if (!form.leave_type_id) { toast.error("Pick a leave type — balance won't deduct otherwise"); return; }
    if (!form.start_date || !form.end_date) { toast.error("Pick dates"); return; }
    setSubmitting(true);
    try {
      await api.post("/leaves", { staff_id: staffId, ...form });
      toast.success("Leave applied");
      setForm({ start_date: new Date().toISOString().slice(0, 10), end_date: new Date().toISOString().slice(0, 10), reason: "", leave_type_id: "" });
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setSubmitting(false); }
  };

  return (
    <div className="space-y-4">
      <div className="swiss-card p-4">
        <div className="font-heading font-bold text-lg">Apply for Leave</div>
        <div className="space-y-3 mt-3">
          <div>
            <Label className="overline">Leave Type *</Label>
            <Select value={form.leave_type_id} onValueChange={(v) => setForm({ ...form, leave_type_id: v })}>
              <SelectTrigger className="rounded-none h-11" data-testid="mob-leave-type"><SelectValue placeholder="Select type" /></SelectTrigger>
              <SelectContent>
                {types.map((t) => {
                  const b = balOf(t.id);
                  return (
                    <SelectItem key={t.id} value={t.id}>
                      {t.code} — {t.name}{b ? ` · ${b.balance}/${b.allocated} left` : " · no balance"}
                    </SelectItem>
                  );
                })}
              </SelectContent>
            </Select>
            {form.leave_type_id && (() => {
              const b = balOf(form.leave_type_id);
              return b ? (
                <div className="text-[10px] text-[var(--muted)] mt-1 num">Available: <b>{b.balance}</b> of {b.allocated} ({b.used} used)</div>
              ) : (
                <div className="text-[10px] text-amber-700 mt-1">⚠ No allocation — leave will be applied but balance won&apos;t deduct.</div>
              );
            })()}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div><Label className="overline">From</Label><Input type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} className="rounded-none h-11" data-testid="leave-start" /></div>
            <div><Label className="overline">To</Label><Input type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} className="rounded-none h-11" data-testid="leave-end" /></div>
          </div>
          <div>
            <Label className="overline">Reason</Label>
            <Textarea value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} placeholder="e.g. Family function" className="rounded-none" rows={3} data-testid="leave-reason" />
          </div>
          <Button onClick={submit} disabled={submitting} className="brand-btn rounded-none w-full h-12 gap-2" data-testid="leave-submit">
            <Plus size={16} /> {submitting ? "Submitting…" : "Submit Leave"}
          </Button>
        </div>
      </div>

      <div className="swiss-card p-4">
        <div className="overline">My Leaves</div>
        {list.length === 0 ? (
          <div className="text-sm text-[var(--muted)] mt-2">No leave requests yet.</div>
        ) : (
          <ul className="mt-2 divide-y divide-[var(--border)]">
            {list.map((l) => {
              const hasChain = (l.chain_snapshot || []).length > 0 || (l.chain_history || []).length > 0;
              const inFlight = l.current_level > 0 && (l.chain_snapshot || []).length > 0;
              return (
              <li key={l.id} className="py-3 text-sm" data-testid={`leave-row-${l.id}`}>
                <div className="flex justify-between items-start">
                  <div className="flex-1">
                    <div className="font-medium">{new Date(l.start_date).toLocaleDateString(undefined, { day: "2-digit", month: "short" })} → {new Date(l.end_date).toLocaleDateString(undefined, { day: "2-digit", month: "short" })}</div>
                    {l.reason && <div className="text-xs text-[var(--muted)] mt-0.5">{l.reason}</div>}
                    {inFlight && (l.pending_with || []).length > 0 && (
                      <div className="text-[10px] mt-1 text-amber-800 bg-amber-50 border border-amber-200 px-2 py-0.5" data-testid={`leave-pending-${l.id}`}>
                        ⏳ Pending with <strong>{l.current_step_label || `Level ${l.current_level}`}</strong> — {l.pending_with.slice(0, 2).map((u) => u.name).join(", ")}
                        {l.pending_with.length > 2 && ` +${l.pending_with.length - 2}`}
                      </div>
                    )}
                    {inFlight && (l.pending_with || []).length === 0 && (
                      <div className="text-[10px] mt-1 text-amber-800 bg-amber-50 border border-amber-200 px-2 py-0.5" data-testid={`leave-pending-${l.id}`}>
                        ⏳ Pending at step: <strong>{l.current_step_label || `Level ${l.current_level}`}</strong> <span className="text-[var(--muted)] italic">(approver not resolved)</span>
                      </div>
                    )}
                    {hasChain ? (
                      <button onClick={() => setTrackId(l.id)} className="text-[10px] text-[var(--brand)] mt-1 font-medium hover:underline" data-testid={`track-leave-${l.id}`}>
                        Track approval {inFlight && `· Level ${l.current_level} of ${l.chain_snapshot.length}`} →
                      </button>
                    ) : l.status === "pending" ? (
                      <div className="text-[10px] text-[var(--muted)] mt-1 italic">Awaiting approval — no chain configured yet</div>
                    ) : null}
                  </div>
                  <span className={`text-xs uppercase font-bold px-2 py-1 ${
                    l.status === "approved" ? "bg-green-100 text-green-700" :
                    l.status === "rejected" ? "bg-red-100 text-red-700" :
                    "bg-amber-100 text-amber-700"
                  }`}>{l.status}</span>
                </div>
              </li>
              );
            })}
          </ul>
        )}
      </div>

      <ApprovalTimelineModal type="leave" requestId={trackId} onClose={() => setTrackId(null)} />
    </div>
  );
}

/* ============================================================
   REIMBURSE TAB — Apply + my list
   ============================================================ */
function ReimburseTab({ staffId }) {
  const [list, setList] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [form, setForm] = useState({ amount: "", date: new Date().toISOString().slice(0, 10), category: "", description: "", attachments: [] });
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [trackId, setTrackId] = useState(null);
  const [viewAtt, setViewAtt] = useState(null); // claim row whose attachments to view
  const fileRef = useRef(null);

  const load = async () => {
    try {
      const [{ data: claims }, { data: tpls }] = await Promise.all([
        api.get("/reimbursements/my"),
        api.get("/reimbursement-templates?active_only=true").catch(() => ({ data: [] })),
      ]);
      setList(claims || []);
      setTemplates(tpls || []);
    } catch {/* best-effort */}
  };
  useEffect(() => { load(); }, []);

  const upload = async (e) => {
    const f = e.target.files?.[0]; if (!f) return;
    setUploading(true);
    try {
      const fd = new FormData(); fd.append("file", f);
      const { data } = await api.post("/files/upload", fd, { headers: { "Content-Type": "multipart/form-data" } });
      setForm((s) => ({ ...s, attachments: [...s.attachments, data] }));
      toast.success("Attached");
    } catch (err) { toast.error(formatError(err)); }
    finally { setUploading(false); if (fileRef.current) fileRef.current.value = ""; }
  };

  const submit = async () => {
    if (!staffId) { toast.error("Staff record not linked yet"); return; }
    const amt = parseFloat(form.amount);
    if (!amt || amt <= 0) { toast.error("Enter a valid amount"); return; }
    setSubmitting(true);
    try {
      await api.post("/reimbursements", { staff_id: staffId, amount: amt, date: form.date, category: form.category, description: form.description, attachments: form.attachments });
      toast.success("Claim submitted");
      setForm({ amount: "", date: new Date().toISOString().slice(0, 10), category: "", description: "", attachments: [] });
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setSubmitting(false); }
  };

  return (
    <div className="space-y-4">
      {/* Downloadable HR-managed claim templates */}
      {templates.length > 0 && (
        <div className="swiss-card p-4" data-testid="reimb-templates-card">
          <div className="flex items-center gap-2 mb-2">
            <div className="font-heading font-bold text-sm">Claim Form Templates</div>
            <span className="text-[10px] text-[var(--muted)]">Download &amp; fill offline</span>
          </div>
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {templates.map((t) => (
              <li key={t.id} className="flex items-center gap-3 border border-[var(--border)] px-3 py-2 text-sm hover:bg-gray-50" data-testid={`tpl-item-${t.id}`}>
                <div className="h-8 w-8 bg-blue-50 text-[var(--brand)] flex items-center justify-center text-lg">📄</div>
                <div className="flex-1 min-w-0">
                  <div className="font-medium truncate">{t.name}</div>
                  <div className="text-[10px] text-[var(--muted)] truncate">{t.category ? `${t.category} · ` : ""}{t.filename}</div>
                </div>
                <a
                  href={`${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(t.file_path)}`}
                  target="_blank" rel="noreferrer"
                  className="text-xs text-[var(--brand)] hover:underline font-medium"
                  data-testid={`tpl-dl-${t.id}`}
                >
                  Download
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="swiss-card p-4">
        <div className="font-heading font-bold text-lg">New Reimbursement Claim</div>
        <div className="space-y-3 mt-3">
          <div className="grid grid-cols-2 gap-3">
            <div><Label className="overline">Amount (₹)</Label><Input type="number" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} placeholder="0" className="rounded-none h-11" data-testid="reimb-amount" /></div>
            <div><Label className="overline">Date</Label><Input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} className="rounded-none h-11" data-testid="reimb-date" /></div>
          </div>
          <div>
            <Label className="overline">Category</Label>
            <Input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} placeholder="e.g. Travel, Food, Phone" className="rounded-none h-11" />
          </div>
          <div>
            <Label className="overline">Description</Label>
            <Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="What was the expense for?" className="rounded-none" rows={2} data-testid="reimb-desc" />
          </div>
          <div>
            <Label className="overline">Bill / Receipt</Label>
            <Button onClick={() => fileRef.current?.click()} disabled={uploading} variant="outline" className="rounded-none w-full gap-2 mt-1"><Camera size={14} /> {uploading ? "Uploading…" : "Attach Photo / PDF"}</Button>
            <input ref={fileRef} type="file" accept="image/*,application/pdf" className="hidden" onChange={upload} />
            {form.attachments.length > 0 && <div className="text-xs text-[var(--muted)] mt-1">{form.attachments.length} file(s) attached</div>}
          </div>
          <Button onClick={submit} disabled={submitting} className="brand-btn rounded-none w-full h-12 gap-2" data-testid="reimb-submit">
            <Plus size={16} /> {submitting ? "Submitting…" : "Submit Claim"}
          </Button>
        </div>
      </div>

      <div className="swiss-card p-4">
        <div className="overline">My Claims</div>
        {list.length === 0 ? (
          <div className="text-sm text-[var(--muted)] mt-2">No claims yet.</div>
        ) : (
          <ul className="mt-2 divide-y divide-[var(--border)]">
            {list.map((r) => {
              const hasChain = (r.chain_snapshot || []).length > 0 || (r.chain_history || []).length > 0;
              const inFlight = r.current_level > 0 && (r.chain_snapshot || []).length > 0;
              return (
              <li key={r.id} className="py-3 text-sm" data-testid={`claim-row-${r.id}`}>
                <div className="flex justify-between items-start">
                  <div className="flex-1">
                    <div className="font-medium">{inr(r.amount)} <span className="text-xs text-[var(--muted)] font-normal">· {r.category || "—"}</span></div>
                    <div className="text-xs text-[var(--muted)] mt-0.5">{new Date(r.date).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" })}</div>
                    {r.description && <div className="text-xs mt-1">{r.description}</div>}
                    {(r.attachments || []).length > 0 && (
                      <button
                        type="button"
                        onClick={() => setViewAtt(r)}
                        className="text-[10px] text-blue-700 mt-1 font-medium hover:underline inline-flex items-center gap-1"
                        data-testid={`claim-view-attach-${r.id}`}
                      >
                        📎 View {r.attachments.length} attachment{r.attachments.length > 1 ? "s" : ""}
                      </button>
                    )}
                    {inFlight && (r.pending_with || []).length > 0 && (
                      <div className="text-[10px] mt-1 text-amber-800 bg-amber-50 border border-amber-200 px-2 py-0.5" data-testid={`claim-pending-${r.id}`}>
                        ⏳ Pending with <strong>{r.current_step_label}</strong> — {r.pending_with.slice(0, 2).map((u) => u.name).join(", ")}
                        {r.pending_with.length > 2 && ` +${r.pending_with.length - 2}`}
                      </div>
                    )}
                    {inFlight && (r.pending_with || []).length === 0 && (
                      <div className="text-[10px] mt-1 text-amber-800 bg-amber-50 border border-amber-200 px-2 py-0.5" data-testid={`claim-pending-${r.id}`}>
                        ⏳ Pending at step: <strong>{r.current_step_label || `Level ${r.current_level}`}</strong> <span className="text-[var(--muted)] italic">(approver not resolved)</span>
                      </div>
                    )}
                    {hasChain ? (
                      <button onClick={() => setTrackId(r.id)} className="text-[10px] text-[var(--brand)] mt-1 font-medium hover:underline" data-testid={`track-claim-${r.id}`}>
                        Track approval {inFlight && `· Level ${r.current_level} of ${r.chain_snapshot.length}`} →
                      </button>
                    ) : ["submitted", "pending"].includes(r.status) ? (
                      <div className="text-[10px] text-[var(--muted)] mt-1 italic">Awaiting approval — no chain configured yet</div>
                    ) : null}
                  </div>
                  <span className={`text-xs uppercase font-bold px-2 py-1 ${
                    r.status === "paid" ? "bg-green-100 text-green-700" :
                    r.status === "rejected" ? "bg-red-100 text-red-700" :
                    "bg-amber-100 text-amber-700"
                  }`}>{r.status}</span>
                </div>
              </li>
              );
            })}
          </ul>
        )}
      </div>

      <ApprovalTimelineModal type="reimbursement" requestId={trackId} onClose={() => setTrackId(null)} />

      {/* Attachments viewer modal — image preview, PDF iframe, download links */}
      <Dialog open={!!viewAtt} onOpenChange={(o) => !o && setViewAtt(null)}>
        <DialogContent className="rounded-none max-w-lg" data-testid="claim-attach-modal">
          <DialogHeader>
            <DialogTitle className="font-heading">Claim Attachments</DialogTitle>
          </DialogHeader>
          <div className="space-y-2 max-h-[65vh] overflow-y-auto">
            {viewAtt?.description && (
              <div className="text-xs bg-gray-50 border border-[var(--border)] p-2">{viewAtt.description}</div>
            )}
            {(viewAtt?.attachments || []).map((a) => {
              const url = `${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(a.path)}`;
              const isImg = (a.content_type || "").startsWith("image/");
              const isPdf = (a.content_type || "").includes("pdf") || (a.filename || "").toLowerCase().endsWith(".pdf");
              return (
                <div key={a.id} className="border border-[var(--border)] p-2" data-testid={`claim-attach-${a.id}`}>
                  <div className="flex items-center justify-between gap-3 text-sm">
                    <a href={url} target="_blank" rel="noreferrer" className="text-[var(--brand)] hover:underline truncate">📎 {a.filename}</a>
                    <a href={url} target="_blank" rel="noreferrer" className="text-xs text-[var(--brand)] hover:underline">Download</a>
                  </div>
                  {isImg && <img src={url} alt={a.filename} className="mt-2 max-h-56 border object-contain w-full bg-gray-50" />}
                  {isPdf && <iframe src={url} title={a.filename} className="mt-2 w-full h-56 border bg-white" />}
                </div>
              );
            })}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

/* ============================================================
   SALARY TAB — Profile + Bank Verification + Documents + Payroll history
   ============================================================ */
function SalaryTab() {
  const [data, setData] = useState(null);
  const [docs, setDocs] = useState([]);
  const [docForm, setDocForm] = useState({ doc_type: "aadhaar", title: "", notes: "" });
  const [uploading, setUploading] = useState(false);
  const docRef = useRef(null);

  const load = async () => {
    try {
      const [r, d] = await Promise.all([api.get("/payroll/my"), api.get("/staff-documents/my").catch(() => ({ data: [] }))]);
      setData(r.data);
      setDocs(d.data || []);
    } catch {/* best-effort */}
  };
  useEffect(() => { load(); }, []);

  const uploadDoc = async (e) => {
    const f = e.target.files?.[0]; if (!f) return;
    if (!docForm.title.trim()) { toast.error("Enter a title first (e.g., Aadhaar Front)"); if (docRef.current) docRef.current.value = ""; return; }
    setUploading(true);
    try {
      const fd = new FormData(); fd.append("file", f);
      const up = await api.post("/files/upload", fd, { headers: { "Content-Type": "multipart/form-data" } });
      await api.post("/staff-documents", { doc_type: docForm.doc_type, title: docForm.title.trim(), notes: docForm.notes || null, file_path: up.data.path, file_name: up.data.filename });
      setDocForm({ doc_type: "aadhaar", title: "", notes: "" });
      toast.success("Document uploaded");
      load();
    } catch (err) { toast.error(formatError(err)); }
    finally { setUploading(false); if (docRef.current) docRef.current.value = ""; }
  };

  const removeDoc = async (id) => {
    if (!window.confirm("Delete this document?")) return;
    try { await api.delete(`/staff-documents/${id}`); load(); toast.success("Deleted"); } catch (e) { toast.error(formatError(e)); }
  };

  if (!data) return <div className="overline text-center py-8 text-[var(--muted)]">Loading…</div>;
  const s = data.staff || {};
  const rows = data.payroll || [];
  const ytd = rows.filter((r) => r.year === new Date().getFullYear()).reduce((acc, r) => acc + (r.net || 0), 0);

  const printMobilePayslip = (p, staffRow) => {
    const monthName = new Date(p.year, p.month - 1).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
    const w = window.open("", "_blank");
    if (!w) { toast.error("Popup blocked"); return; }
    const earn = [["Basic", p.basic], ["HRA", p.hra], ["DA", p.da], ["Conveyance", p.conveyance], ["Bonus", p.bonus], ["Incentive", p.incentive]].filter(([, v]) => v && v > 0);
    const ded = [["PF", p.pf_deduction], ["ESI", p.esi_deduction], ["Late", p.late_deduction], ...((p.other_deductions || []).map((li) => [li.label, li.amount]))].filter(([, v]) => v && v > 0);
    const rowsHtml = (arr) => arr.map(([k, v]) => `<tr><td style="padding:6px 10px;border-bottom:1px solid #eee">${k}</td><td style="padding:6px 10px;border-bottom:1px solid #eee;text-align:right">${inr(v)}</td></tr>`).join("");
    w.document.write(`<!doctype html><html><head><title>Payslip ${monthName}</title>
      <style>body{font-family:Helvetica,Arial,sans-serif;color:#111;max-width:680px;margin:24px auto;padding:0 16px}h1{font-size:20px;margin:0 0 4px}.meta{font-size:10px;color:#666;text-transform:uppercase;letter-spacing:1px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-top:20px}h3{font-size:10px;text-transform:uppercase;letter-spacing:1px;color:#666;border-bottom:2px solid #111;padding-bottom:4px;margin-bottom:8px}table{width:100%;border-collapse:collapse;font-size:12px}.total{font-weight:700;border-top:2px solid #111}.net{font-size:22px;font-weight:900;margin-top:20px;padding:14px;background:#f0f9f3;border-left:4px solid #16a34a}@media print{body{margin:0}}</style></head><body>
      <div class="meta">Mashara Skills · Payslip</div>
      <h1>${staffRow.name || ""}</h1>
      <div style="font-size:11px;color:#444">${staffRow.designation || ""} · ${monthName} · ${p.days_present || 0} days</div>
      <div class="grid">
        <div><h3>Earnings</h3><table>${rowsHtml(earn) || '<tr><td colspan="2" style="padding:6px 10px;color:#999">—</td></tr>'}<tr class="total"><td style="padding:8px 10px">Gross</td><td style="padding:8px 10px;text-align:right">${inr(p.gross || 0)}</td></tr></table></div>
        <div><h3>Deductions</h3><table>${rowsHtml(ded) || '<tr><td colspan="2" style="padding:6px 10px;color:#999">—</td></tr>'}<tr class="total"><td style="padding:8px 10px">Total</td><td style="padding:8px 10px;text-align:right">${inr(p.deductions || 0)}</td></tr></table></div>
      </div>
      <div class="net">Net Pay <span style="float:right">${inr(p.net || 0)}</span></div>
      <div style="margin-top:32px;font-size:9px;color:#999;text-align:center">Generated ${new Date().toLocaleString("en-IN")}</div>
      <script>window.onload=()=>window.print()</script></body></html>`);
    w.document.close();
  };

  return (
    <div className="space-y-4">
      <div className="swiss-card p-4 border-l-4 border-[var(--brand)]">
        <div className="overline">Salary Profile</div>
        <div className="font-heading font-bold text-2xl mt-1">{inr(s.monthly_salary || 0)}</div>
        <div className="text-xs text-[var(--muted)] mt-0.5">Monthly salary · Per-day rate: {inr(s.per_day_rate || 0)}</div>
        <div className="grid grid-cols-2 gap-3 mt-3 text-sm">
          <div><div className="overline">Bank</div><div className="font-medium">{s.bank_name || "—"}</div></div>
          <div><div className="overline">A/C</div><div className="font-medium">{s.bank_account_no_masked || "—"}</div></div>
        </div>
        {/* Bank verification status */}
        <div className="mt-3 pt-3 border-t border-[var(--border)]">
          {!s.bank_account_no_masked ? (
            <div className="text-xs text-[var(--muted)]">No bank details on file. Ask HR to add for payroll.</div>
          ) : s.bank_verified ? (
            <div className="flex items-center gap-2 text-xs text-[var(--success)]">
              <CheckCircle2 size={14} /> Bank verified by HR{s.bank_verified_at ? ` · ${new Date(s.bank_verified_at).toLocaleDateString()}` : ""}
            </div>
          ) : (
            <div className="flex items-center gap-2 text-xs text-amber-700 bg-amber-50 border border-amber-200 px-2 py-1.5">
              <AlertCircle size={14} /> Pending verification by HR
            </div>
          )}
        </div>
      </div>

      <div className="swiss-card p-4">
        <div className="overline">Year-to-Date Earned</div>
        <div className="font-heading font-bold text-2xl mt-1 text-[var(--success)]">{inr(ytd)}</div>
        <div className="text-xs text-[var(--muted)] mt-0.5">Across {rows.filter((r) => r.year === new Date().getFullYear()).length} payslip(s) in {new Date().getFullYear()}</div>
      </div>

      {/* Documents section */}
      <div className="swiss-card p-4">
        <div className="overline">My Documents</div>
        <div className="grid grid-cols-2 gap-2 mt-3">
          <div>
            <Label className="overline text-[10px]">Type</Label>
            <Select value={docForm.doc_type} onValueChange={(v) => setDocForm({ ...docForm, doc_type: v })}>
              <SelectTrigger className="rounded-none h-10"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="aadhaar">Aadhaar</SelectItem>
                <SelectItem value="pan">PAN Card</SelectItem>
                <SelectItem value="education">Education Certificate</SelectItem>
                <SelectItem value="experience">Experience Letter</SelectItem>
                <SelectItem value="photo">Photograph</SelectItem>
                <SelectItem value="bank_proof">Bank Proof (cheque/passbook)</SelectItem>
                <SelectItem value="other">Other</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div>
            <Label className="overline text-[10px]">Title</Label>
            <Input value={docForm.title} onChange={(e) => setDocForm({ ...docForm, title: e.target.value })} placeholder="e.g. Aadhaar Front" className="rounded-none h-10" data-testid="doc-title" />
          </div>
        </div>
        <Button onClick={() => docRef.current?.click()} disabled={uploading} variant="outline" className="rounded-none w-full mt-2 gap-2" data-testid="doc-upload-btn">
          <Camera size={14} /> {uploading ? "Uploading…" : "Take Photo / Pick File"}
        </Button>
        <input ref={docRef} type="file" accept="image/*,application/pdf" className="hidden" onChange={uploadDoc} />

        {docs.length === 0 ? (
          <div className="text-sm text-[var(--muted)] mt-3 text-center">No documents uploaded yet.</div>
        ) : (
          <ul className="mt-3 divide-y divide-[var(--border)]">
            {docs.map((d) => (
              <li key={d.id} className="py-2 text-sm flex items-center justify-between gap-2">
                <div className="flex-1 min-w-0">
                  <div className="font-medium truncate">{d.title}</div>
                  <div className="text-[10px] text-[var(--muted)] capitalize">{d.doc_type} · {new Date(d.uploaded_at).toLocaleDateString()}</div>
                </div>
                <a href={`${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(d.file_path)}`} target="_blank" rel="noreferrer" className="text-[var(--brand)] text-xs hover:underline">View</a>
                <Button size="sm" variant="outline" onClick={() => removeDoc(d.id)} className="rounded-none h-8 w-8 p-0 text-[var(--danger)] hover:bg-red-50"><Trash2 size={14} /></Button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="swiss-card p-4">
        <div className="overline">Payslip History</div>
        {rows.length === 0 ? (
          <div className="text-sm text-[var(--muted)] mt-2">No payslips yet.</div>
        ) : (
          <ul className="mt-2 divide-y divide-[var(--border)]">
            {rows.map((r) => (
              <li key={r.id} className="py-3 text-sm">
                <div className="flex justify-between items-start">
                  <div>
                    <div className="font-medium">{new Date(r.year, r.month - 1).toLocaleDateString(undefined, { month: "long", year: "numeric" })}</div>
                    <div className="text-xs text-[var(--muted)] mt-0.5">{r.days_present || 0} days{r.late_days ? ` · ${r.late_days} late day(s)` : ""}</div>
                    {(r.basic || r.hra || r.bonus) && (
                      <div className="text-[10px] text-[var(--muted)] mt-1 leading-tight">
                        Earn: {[
                          r.basic ? `Basic ${inr(r.basic)}` : null,
                          r.hra ? `HRA ${inr(r.hra)}` : null,
                          r.da ? `DA ${inr(r.da)}` : null,
                          r.conveyance ? `Conv ${inr(r.conveyance)}` : null,
                          r.bonus ? `Bonus ${inr(r.bonus)}` : null,
                          r.incentive ? `Inct ${inr(r.incentive)}` : null,
                        ].filter(Boolean).join(" · ")}
                      </div>
                    )}
                    {(r.pf_deduction || r.esi_deduction || r.late_deduction || (r.other_deductions || []).length > 0) && (
                      <div className="text-[10px] text-[var(--danger)] mt-0.5 leading-tight">
                        Deduct: {[
                          r.pf_deduction ? `PF ${inr(r.pf_deduction)}` : null,
                          r.esi_deduction ? `ESI ${inr(r.esi_deduction)}` : null,
                          r.late_deduction ? `Late ${inr(r.late_deduction)}` : null,
                          ...((r.other_deductions || []).map((li) => `${li.label} ${inr(li.amount)}`)),
                        ].filter(Boolean).join(" · ")}
                      </div>
                    )}
                  </div>
                  <div className="text-right">
                    <div className="font-heading font-bold">{inr(r.net || 0)}</div>
                    <span className={`text-xs uppercase font-bold px-2 py-0.5 ${r.status === "paid" ? "bg-green-100 text-green-700" : "bg-amber-100 text-amber-700"}`}>{r.status}</span>
                    <button onClick={() => printMobilePayslip(r, s)} className="block mt-1 text-[10px] text-[var(--brand)] hover:underline" data-testid={`payslip-pdf-mob-${r.id}`}>Print</button>
                    {r.slip_released_at && (
                      <button
                        onClick={async () => {
                          try {
                            const res = await api.get(`/payroll/${r.id}/slip/download`, { responseType: "blob" });
                            const url = URL.createObjectURL(new Blob([res.data]));
                            const a = document.createElement("a");
                            a.href = url; a.download = r.slip_filename || `salary_slip_${r.id}.pdf`;
                            document.body.appendChild(a); a.click(); a.remove();
                            URL.revokeObjectURL(url);
                          } catch (e) { toast.error(formatError(e)); }
                        }}
                        className="block mt-0.5 text-[10px] font-bold text-[var(--brand)] hover:underline"
                        data-testid={`slip-download-${r.id}`}
                      >Download HR Slip</button>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/* ============================================================
   MY TEAM TAB — Direct reports of the logged-in staff (manager)
   Shows name, employee code, designation, center, mobile,
   today's attendance status + View Profile (no salary).
   ============================================================ */
function MyTeamTab() {
  const [team, setTeam] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/staff/my-team");
        setTeam(data?.team || []);
      } catch (e) { toast.error(formatError(e)); }
      finally { setLoading(false); }
    })();
  }, []);

  const badge = (s) => {
    const map = {
      present: "bg-green-100 text-green-700",
      incomplete: "bg-amber-100 text-amber-700",
      leave: "bg-blue-100 text-blue-700",
      half: "bg-yellow-100 text-yellow-700",
      absent: "bg-red-100 text-red-700",
    };
    return `text-[10px] font-bold uppercase px-2 py-0.5 tracking-wider ${map[s] || "bg-gray-100 text-gray-600"}`;
  };

  if (loading) return <div className="swiss-card p-6 text-center text-sm text-[var(--muted)]">Loading team…</div>;

  if (team.length === 0) {
    return (
      <div className="swiss-card p-6 text-center" data-testid="myteam-empty">
        <Users size={28} className="mx-auto text-[var(--muted)]" />
        <div className="font-heading font-bold text-base mt-2">No Team Members</div>
        <p className="text-sm text-[var(--muted)] mt-1">
          You currently don&apos;t have any staff reporting to you.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-3" data-testid="myteam-list">
      <div className="flex items-center justify-between">
        <h2 className="font-heading font-black text-xl tracking-tight">My Team</h2>
        <div className="text-xs text-[var(--muted)]">{team.length} member{team.length !== 1 && "s"}</div>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {team.map((m) => (
          <div key={m.id} className="swiss-card p-4" data-testid={`myteam-row-${m.id}`}>
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div className="h-10 w-10 shrink-0 bg-[var(--brand)]/10 text-[var(--brand)] flex items-center justify-center font-heading font-black text-sm">
                  {(m.name || "?").slice(0, 1).toUpperCase()}
                </div>
                <div className="min-w-0">
                  <div className="font-semibold text-sm truncate">{m.name}</div>
                  <div className="text-[11px] text-[var(--muted)] truncate">{m.designation || "—"}</div>
                </div>
              </div>
              <span className={badge(m.attendance_today)}>{m.attendance_today}</span>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5 text-[11px]">
              <div><span className="text-[var(--muted)]">Emp Code</span><div className="font-medium">{m.employee_code || "—"}</div></div>
              <div><span className="text-[var(--muted)]">Center</span><div className="font-medium truncate">{m.center_name || "—"}</div></div>
              <div className="col-span-2 flex items-center gap-3 flex-wrap">
                {m.mobile && (
                  <a href={`tel:${m.mobile}`} className="flex items-center gap-1 text-[var(--brand)] hover:underline"><Phone size={12} />{m.mobile}</a>
                )}
                {m.email && (
                  <a href={`mailto:${m.email}`} className="flex items-center gap-1 text-[var(--muted)] hover:underline truncate"><Mail size={12} />{m.email}</a>
                )}
              </div>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setSelected(m)}
              className="rounded-none w-full mt-3 text-xs font-semibold"
              data-testid={`myteam-view-${m.id}`}
            >
              View Profile
            </Button>
          </div>
        ))}
      </div>

      {/* Profile modal — deliberately excludes salary. */}
      <Dialog open={!!selected} onOpenChange={(o) => !o && setSelected(null)}>
        <DialogContent className="rounded-none max-w-md" data-testid="myteam-profile-modal">
          <DialogHeader>
            <DialogTitle className="font-heading tracking-tight">{selected?.name}</DialogTitle>
          </DialogHeader>
          {selected && (
            <div className="space-y-3 text-sm">
              <div className="flex items-center gap-3">
                <div className="h-12 w-12 bg-[var(--brand)]/10 text-[var(--brand)] flex items-center justify-center font-heading font-black text-lg">
                  {(selected.name || "?").slice(0, 1).toUpperCase()}
                </div>
                <div>
                  <div className="font-semibold">{selected.name}</div>
                  <div className="text-xs text-[var(--muted)]">{selected.designation || "—"} · {selected.employee_code || "—"}</div>
                </div>
                <span className={`ml-auto ${badge(selected.attendance_today)}`}>{selected.attendance_today}</span>
              </div>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div><span className="text-[var(--muted)]">Center</span><div className="font-medium">{selected.center_name || "—"}</div></div>
                <div><span className="text-[var(--muted)]">Joining Date</span><div className="font-medium">{selected.joining_date || "—"}</div></div>
                <div><span className="text-[var(--muted)]">Mobile</span><div className="font-medium">{selected.mobile || "—"}</div></div>
                <div className="col-span-2"><span className="text-[var(--muted)]">Email</span><div className="font-medium break-all">{selected.email || "—"}</div></div>
              </div>
              {(selected.check_in_at || selected.check_out_at) && (
                <div className="border-t border-[var(--border)] pt-2 text-xs">
                  <div className="overline">Today</div>
                  <div className="flex items-center gap-3 mt-1">
                    <div><span className="text-[var(--muted)]">In</span> <span className="font-medium num">{selected.check_in_at ? new Date(selected.check_in_at).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }) : "—"}</span></div>
                    <div><span className="text-[var(--muted)]">Out</span> <span className="font-medium num">{selected.check_out_at ? new Date(selected.check_out_at).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }) : "—"}</span></div>
                  </div>
                </div>
              )}
              <div className="text-[10px] text-[var(--muted)] italic pt-1">
                Salary & bank details are hidden. Only HR / Admin can view compensation records.
              </div>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setSelected(null)} className="rounded-none" data-testid="myteam-close">Close</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

/* ============================================================
   PENDING APPROVALS TAB — Requests where the logged-in user is
   the configured approver for the current step of a workflow.
   Supports Approve / Reject / Send Back with remarks.
   ============================================================ */
function PendingApprovalsTab() {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [action, setAction] = useState(null); // { row, action: 'approve'|'reject'|'send_back' }
  const [remarks, setRemarks] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/approvals/pending");
      setRows(Array.isArray(data) ? data : (data?.items || []));
    } catch (e) { toast.error(formatError(e)); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const openAction = (row, act) => {
    setAction({ row, action: act });
    setRemarks("");
  };

  const submitAction = async () => {
    if (!action) return;
    if ((action.action === "reject" || action.action === "send_back") && !remarks.trim()) {
      toast.error("Remarks are required"); return;
    }
    setSubmitting(true);
    try {
      await api.post("/approvals/act", {
        request_type: action.row.request_type,
        request_id: action.row.request_id,
        action: action.action,
        remarks: remarks.trim() || null,
      });
      toast.success(`Request ${action.action.replace("_", " ")}d`);
      setAction(null); setRemarks("");
      await load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setSubmitting(false); }
  };

  const typeLabel = (t) => ({
    leave: "Leave",
    reimbursement: "Reimbursement / Claim",
    regularisation: "Attendance Regularisation",
    quotation: "Quotation",
    payment: "Payment Request",
    asset_purchase: "Asset Purchase",
    employee_transfer: "Employee Transfer",
    tour: "Tour Request",
    advance: "Advance",
    expense: "Expense",
    daily_report: "Daily Report",
  })[t] || t;

  if (loading) return <div className="swiss-card p-6 text-center text-sm text-[var(--muted)]">Loading pending approvals…</div>;

  if (rows.length === 0) {
    return (
      <div className="swiss-card p-6 text-center" data-testid="approvals-empty">
        <Inbox size={28} className="mx-auto text-[var(--muted)]" />
        <div className="font-heading font-bold text-base mt-2">No Pending Approvals</div>
        <p className="text-sm text-[var(--muted)] mt-1">
          You&apos;re all caught up. Requests routed to you will appear here.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-3" data-testid="approvals-list">
      <div className="flex items-center justify-between">
        <h2 className="font-heading font-black text-xl tracking-tight">Pending Approvals</h2>
        <div className="text-xs text-[var(--muted)]">{rows.length} awaiting your action</div>
      </div>
      <div className="space-y-2.5">
        {rows.map((r) => {
          const summary = r.summary || {};
          const reqName = r.requester_name || r.requester?.name;
          const reqMeta = [r.requester?.employee_code, r.requester?.designation || r.requester?.department].filter(Boolean).join(" · ");
          const isLeave = r.request_type === "leave";
          const leaveDays = (isLeave && summary.start_date && summary.end_date)
            ? (() => { try { const s = new Date(summary.start_date); const e = new Date(summary.end_date); const d = Math.round((e - s) / 86400000) + 1; return d > 0 ? d : null; } catch { return null; } })()
            : null;
          return (
            <div key={`${r.request_type}-${r.request_id}`} className="swiss-card p-4" data-testid={`approval-row-${r.request_id}`}>
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-[10px] uppercase tracking-widest text-[var(--brand)] font-bold">{typeLabel(r.request_type)}</div>
                  <div className="font-semibold text-sm mt-0.5 truncate">
                    {summary.description || summary.purpose || "Approval request"}
                  </div>
                  {reqName && (
                    <div className="flex items-center gap-1.5 text-[12px] text-[var(--foreground)] mt-1.5" data-testid={`approval-requester-${r.request_id}`}>
                      <Users size={13} className="text-[var(--muted)] shrink-0" />
                      <span className="font-medium truncate">{reqName}</span>
                      {reqMeta && <span className="text-[var(--muted)] truncate">· {reqMeta}</span>}
                    </div>
                  )}
                  {isLeave && (summary.start_date || summary.end_date) && (
                    <div className="flex items-center gap-1.5 text-[12px] text-[var(--foreground)] mt-1" data-testid={`approval-leave-period-${r.request_id}`}>
                      <CalendarDays size={13} className="text-[var(--muted)] shrink-0" />
                      <span>{summary.start_date || "—"} <span className="text-[var(--muted)]">→</span> {summary.end_date || "—"}</span>
                      {leaveDays != null && <span className="text-[var(--muted)]">· {leaveDays} day{leaveDays === 1 ? "" : "s"}</span>}
                    </div>
                  )}
                  <div className="text-[11px] text-[var(--muted)] mt-1 flex items-center gap-3 flex-wrap">
                    {summary.amount != null && <span>₹ <span className="num font-medium">{inr(summary.amount).replace("₹", "").trim()}</span></span>}
                    {!isLeave && summary.date && <span>Date: {summary.date}</span>}
                    <span>Step {r.current_level}/{r.total_steps}</span>
                    <span className="text-[var(--muted)]">· {r.step_label}</span>
                  </div>
                </div>
                <span className="text-[10px] font-bold uppercase px-2 py-0.5 tracking-wider bg-amber-100 text-amber-700 shrink-0">Pending</span>
              </div>
              <div className="mt-3 flex items-center gap-2">
                <Button
                  size="sm"
                  onClick={() => openAction(r, "approve")}
                  className="flex-1 rounded-none bg-[var(--success)] text-white hover:bg-emerald-700"
                  data-testid={`approve-${r.request_id}`}
                >
                  <CheckCircle2 size={14} className="mr-1" /> Approve
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => openAction(r, "send_back")}
                  className="flex-1 rounded-none"
                  data-testid={`sendback-${r.request_id}`}
                >
                  <RotateCcw size={14} className="mr-1" /> Send Back
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => openAction(r, "reject")}
                  className="flex-1 rounded-none text-red-600 border-red-200 hover:bg-red-50"
                  data-testid={`reject-${r.request_id}`}
                >
                  <XCircle size={14} className="mr-1" /> Reject
                </Button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Action modal — Approve / Reject / Send Back */}
      <ApprovalDialog
        open={!!action}
        onOpenChange={(o) => !o && setAction(null)}
        size="compact"
        testId="approvals-action-modal"
        title={
          action?.action === "approve" ? "Approve request"
            : action?.action === "reject" ? "Reject request" : "Send back for edits"
        }
        meta={action && (
          <>
            <span className="border border-slate-300 bg-slate-50 px-1.5 py-0.5 font-mono text-slate-700">ID: {String(action.row.request_id || "").slice(0, 10)}</span>
            <span className="border border-slate-300 bg-slate-50 px-1.5 py-0.5 uppercase text-slate-700">{typeLabel(action.row.request_type)}</span>
            <span className="border border-amber-300 bg-amber-50 px-1.5 py-0.5 font-bold uppercase text-amber-900">Pending</span>
          </>
        )}
        footer={(
          <div className="space-y-2">
            <div className="space-y-1.5">
              <Label className="overline">
                Remarks
                {action?.action !== "approve" && <span className="text-[var(--danger)] ml-1">*</span>}
              </Label>
              <Textarea
                value={remarks}
                onChange={(e) => setRemarks(e.target.value)}
                placeholder={action?.action === "approve" ? "Optional note for the approval history" : "Reason for rejection / edits needed"}
                rows={2}
                className="rounded-none resize-none"
                data-testid="approval-remarks"
              />
            </div>
            <div className="flex items-center justify-end gap-2">
              <Button variant="outline" onClick={() => setAction(null)} className="rounded-none" data-testid="approval-cancel">Cancel</Button>
              <Button
                onClick={submitAction}
                disabled={submitting || ((action?.action === "reject" || action?.action === "send_back") && !remarks.trim())}
                className={`rounded-none text-white ${action?.action === "approve" ? "bg-[var(--success)] hover:bg-emerald-700" : action?.action === "reject" ? "bg-red-600 hover:bg-red-700" : "bg-[var(--brand)] hover:opacity-90"}`}
                data-testid="approval-confirm"
              >
                {submitting ? "Submitting…" :
                  action?.action === "approve" ? "Approve" :
                  action?.action === "reject" ? "Reject" : "Send Back"}
              </Button>
            </div>
          </div>
        )}
      >
        <ApprovalBody>
          <div className="space-y-3 text-sm">
            {action?.row?.summary?.description ? (
              <div className="text-xs bg-gray-50 border border-[var(--border)] p-2">
                <div className="overline">{typeLabel(action.row.request_type)}</div>
                <div className="font-medium mt-1">{action.row.summary.description}</div>
              </div>
            ) : (
              <div className="text-xs text-[var(--muted)]">Review the request and add your remarks below.</div>
            )}
          </div>
        </ApprovalBody>
      </ApprovalDialog>
    </div>
  );
}


/* ApprovalTimelineModal moved to /components/ApprovalTimelineModal.jsx for reuse */

/* ============================================================
   HOLIDAYS TAB — Weekly Off card + Full year holidays list
   ============================================================ */
function HolidaysTab({ summary }) {
  const [all, setAll] = useState([]);
  const [weeklyOff, setWeeklyOff] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        // Prefer freshly-fetched data so this tab always reflects the latest
        // HR-policy + holiday additions even when the parent summary is stale.
        const [{ data: sum }, { data: hols }] = await Promise.all([
          api.get("/me/summary").catch(() => ({ data: null })),
          api.get("/holidays").catch(() => ({ data: [] })),
        ]);
        setWeeklyOff(sum?.weekly_off_days || summary?.weekly_off_days || ["sunday"]);
        setAll(hols || sum?.all_holidays || []);
      } finally { setLoading(false); }
    })();
  }, []);

  const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);
  const today = new Date().toISOString().slice(0, 10);
  const upcoming = all.filter((h) => h.date >= today).sort((a, b) => a.date.localeCompare(b.date));
  const past = all.filter((h) => h.date < today).sort((a, b) => b.date.localeCompare(a.date));

  return (
    <div className="space-y-4" data-testid="holidays-tab">
      <div>
        <div className="overline">Staff App · Time-Off</div>
        <h1 className="font-heading text-2xl md:text-3xl font-black">Holidays &amp; Weekly Off</h1>
      </div>

      {/* Weekly Off card */}
      <div className="swiss-card p-5" data-testid="weekly-off-card">
        <div className="flex items-center gap-2 mb-2">
          <div className="h-8 w-8 bg-blue-100 text-[var(--brand)] flex items-center justify-center">
            <CalendarDays size={16} />
          </div>
          <div className="font-heading font-bold text-base">Weekly Off Days</div>
        </div>
        <p className="text-xs text-[var(--muted)] mb-3">
          Yeh din aap ki weekly off hote hain. Company policy ke tehat in dino par salary deduction nahi hoti.
        </p>
        <div className="flex flex-wrap gap-2">
          {["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].map((d) => {
            const off = weeklyOff.includes(d);
            return (
              <span
                key={d}
                className={`px-3 py-1.5 text-xs font-semibold border ${off ? "bg-emerald-50 text-emerald-700 border-emerald-300" : "bg-gray-50 text-[var(--muted)] border-[var(--border)]"}`}
                data-testid={`wo-${d}`}
              >
                {cap(d).slice(0, 3)}
                {off && <span className="ml-1 text-[10px]">✓ Off</span>}
              </span>
            );
          })}
        </div>
        <div className="mt-3 text-[11px] text-[var(--muted)]">
          To change these, ask HR/Admin to update the HR Policy.
        </div>
      </div>

      {/* Upcoming holidays */}
      <div className="swiss-card p-5" data-testid="upcoming-holidays-card">
        <div className="flex items-center justify-between mb-3">
          <div className="font-heading font-bold text-base flex items-center gap-2">
            <Calendar size={14} className="text-[var(--brand)]" /> Upcoming Holidays
          </div>
          <span className="text-[10px] text-[var(--muted)]">{upcoming.length} scheduled</span>
        </div>
        {loading ? (
          <div className="text-sm text-[var(--muted)] py-6 text-center">Loading…</div>
        ) : upcoming.length === 0 ? (
          <div className="text-sm text-[var(--muted)] py-6 text-center">No upcoming holidays configured.</div>
        ) : (
          <ul className="space-y-2">
            {upcoming.map((h) => {
              const d = new Date(h.date);
              const dayName = d.toLocaleDateString(undefined, { weekday: "long" });
              return (
                <li key={h.id} className="flex items-start gap-3 p-2 hover:bg-gray-50 border-l-4 border-[var(--brand)]" data-testid={`up-hol-${h.id}`}>
                  <div className="bg-[var(--brand)] text-white text-[10px] font-bold uppercase px-2 py-1 leading-tight text-center min-w-[46px]">
                    <div>{d.toLocaleDateString(undefined, { month: "short" })}</div>
                    <div className="text-base leading-none mt-0.5">{d.getDate()}</div>
                  </div>
                  <div className="flex-1">
                    <div className="font-semibold text-sm">{h.name}</div>
                    <div className="text-[11px] text-[var(--muted)]">
                      {dayName} · <span className="capitalize">{h.type || "holiday"}</span>
                      {h.is_recurring ? " · Recurring" : ""}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Past holidays (collapsed) */}
      {past.length > 0 && (
        <div className="swiss-card p-5" data-testid="past-holidays-card">
          <div className="font-heading font-bold text-base mb-3 text-[var(--muted)]">Past Holidays (this year)</div>
          <ul className="space-y-1.5">
            {past.map((h) => {
              const d = new Date(h.date);
              return (
                <li key={h.id} className="flex items-center gap-3 text-xs opacity-70">
                  <span className="num w-20 text-[var(--muted)]">{d.toLocaleDateString(undefined, { day: "2-digit", month: "short" })}</span>
                  <span className="flex-1">{h.name}</span>
                  <span className="capitalize text-[10px] text-[var(--muted)]">{h.type || "holiday"}</span>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}

/* ============================================================
   PROFILE TAB — Self-service profile edit (photo, contact, bank)
   ============================================================ */
function ProfileTab() {
  const [staff, setStaff] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [form, setForm] = useState({});
  const fileRef = useRef(null);

  const load = () =>
    api.get("/me/staff-profile")
      .then((r) => {
        setStaff(r.data);
        setForm({
          mobile: r.data.mobile || "",
          address: r.data.address || "",
          bank_name: r.data.bank_name || "",
          bank_account_no: r.data.bank_account_no || "",
          ifsc: r.data.ifsc || "",
          account_holder_name: r.data.account_holder_name || "",
          upi_id: r.data.upi_id || "",
        });
      })
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));

  useEffect(() => { load(); }, []);

  const save = async () => {
    setSaving(true);
    try {
      const r = await api.put("/me/staff-profile", form);
      setStaff(r.data);
      toast.success("Profile saved. HR will verify your bank details.");
    } catch (e) { toast.error(formatError(e)); }
    finally { setSaving(false); }
  };

  const uploadPhoto = async (e) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    if (f.size > 3 * 1024 * 1024) { toast.error("Photo must be under 3 MB"); return; }
    setUploading(true);
    const fd = new FormData();
    fd.append("file", f);
    try {
      const r = await api.post("/me/staff-profile/photo", fd, { headers: { "Content-Type": "multipart/form-data" } });
      setStaff((s) => ({ ...(s || {}), photo_url: r.data.photo_url }));
      toast.success("Photo uploaded");
    } catch (err) { toast.error(formatError(err)); }
    finally { setUploading(false); }
  };

  if (loading) return <div className="swiss-card p-6 text-sm text-[var(--muted)]" data-testid="profile-loading">Loading…</div>;
  if (!staff) return null;

  return (
    <div className="max-w-3xl space-y-4" data-testid="profile-tab">
      <div>
        <div className="overline">Staff App · Self Service</div>
        <h1 className="font-heading text-2xl md:text-3xl font-black">My Profile</h1>
      </div>

      {staff.is_user_only && (
        <div className="border border-indigo-300 bg-indigo-50 text-indigo-800 px-3 py-2 text-sm" data-testid="profile-user-only-banner">
          ℹ️ Aap ka account HR staff record se linked nahi hai (role-based access). Fir bhi aap yahaan
          apna <b>photo, mobile, address aur bank details</b> save kar sakte ho.
        </div>
      )}

      {/* Identity + photo */}
      <div className="swiss-card p-5 flex items-center gap-4">
        <div className="w-20 h-20 border border-[var(--border)] flex-shrink-0 overflow-hidden">
          {staff.photo_url ? (
            <img src={staff.photo_url} alt={staff.name} className="w-full h-full object-cover" />
          ) : (
            <div className="w-full h-full bg-gray-100 flex items-center justify-center text-2xl font-bold text-[var(--muted)]">
              {(staff.name || "?").split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("")}
            </div>
          )}
        </div>
        <div className="flex-1 min-w-0">
          <div className="font-heading text-xl font-bold truncate">{staff.name}</div>
          <div className="text-sm text-[var(--muted)]">{staff.designation || "—"}</div>
          {staff.employee_code && (
            <div className="text-xs font-mono text-[var(--brand)] mt-0.5">{staff.employee_code}</div>
          )}
        </div>
        <div>
          <input ref={fileRef} type="file" accept="image/*" onChange={uploadPhoto} className="hidden" data-testid="profile-upload-photo-input" />
          <Button variant="outline" className="rounded-none gap-2" onClick={() => fileRef.current?.click()} disabled={uploading} data-testid="profile-upload-photo-btn">
            <UploadIcon size={14} /> {uploading ? "Uploading…" : (staff.photo_url ? "Change Photo" : "Add Photo")}
          </Button>
        </div>
      </div>

      {/* Contact */}
      <div className="swiss-card p-5 space-y-3">
        <div className="font-heading font-bold">Contact Details</div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <Label className="overline">Mobile</Label>
            <Input value={form.mobile} onChange={(e) => setForm({ ...form, mobile: e.target.value })}
              className="rounded-none" data-testid="profile-mobile" />
          </div>
          <div className="sm:col-span-2">
            <Label className="overline">Address</Label>
            <Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })}
              className="rounded-none" data-testid="profile-address" />
          </div>
        </div>
      </div>

      {/* Bank Details */}
      <div className="swiss-card p-5 space-y-3">
        <div className="flex items-center gap-3 flex-wrap">
          <div className="font-heading font-bold">Bank Details</div>
          {staff.bank_verified ? (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-semibold uppercase border bg-emerald-50 text-emerald-700 border-emerald-300" data-testid="profile-bank-verified">
              <ShieldCheck size={12} /> Verified
            </span>
          ) : (form.bank_account_no || staff.bank_account_no) ? (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-semibold uppercase border bg-amber-50 text-amber-700 border-amber-300" data-testid="profile-bank-pending">
              <ShieldAlert size={12} /> Pending HR Approval
            </span>
          ) : (
            <span className="text-xs text-[var(--muted)]">Fill in and submit — HR will approve.</span>
          )}
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <Label className="overline">Account Holder Name</Label>
            <Input value={form.account_holder_name} onChange={(e) => setForm({ ...form, account_holder_name: e.target.value })}
              className="rounded-none" data-testid="profile-holder" />
          </div>
          <div>
            <Label className="overline">Bank Name</Label>
            <Input value={form.bank_name} onChange={(e) => setForm({ ...form, bank_name: e.target.value })}
              className="rounded-none" data-testid="profile-bank-name" />
          </div>
          <div>
            <Label className="overline">Account Number</Label>
            <Input value={form.bank_account_no} onChange={(e) => setForm({ ...form, bank_account_no: e.target.value })}
              className="rounded-none font-mono" data-testid="profile-account-no" />
          </div>
          <div>
            <Label className="overline">IFSC</Label>
            <Input value={form.ifsc} onChange={(e) => setForm({ ...form, ifsc: e.target.value.toUpperCase() })}
              className="rounded-none font-mono uppercase" data-testid="profile-ifsc" />
          </div>
          <div className="sm:col-span-2">
            <Label className="overline">UPI ID (optional)</Label>
            <Input value={form.upi_id} onChange={(e) => setForm({ ...form, upi_id: e.target.value })}
              className="rounded-none" data-testid="profile-upi" placeholder="yourname@paytm" />
          </div>
        </div>
      </div>

      <div className="flex justify-end">
        <Button onClick={save} disabled={saving} className="brand-btn rounded-none" data-testid="profile-save">
          {saving ? "Saving…" : "Save Changes"}
        </Button>
      </div>
    </div>
  );
}

/* ============================================================
   CHECK-IN FLOW SHEET — full-screen inline attendance marker.
   Steps: request GPS → check geofence → capture selfie → submit.
   Used by Home tab + Attendance tab so users NEVER leave home.
   ============================================================ */
function CheckInFlowSheet({ open, onClose, onSuccess, today }) {
  const checkedIn = !!today?.check_in_at || !!today?.marked_at;
  const checkedOut = !!today?.check_out_at;
  const isCheckOut = checkedIn && !checkedOut;

  const [step, setStep] = useState("location"); // location | out_of_range | selfie | submitting
  const [coords, setCoords] = useState(null);
  const [locBusy, setLocBusy] = useState(false);
  const [locErr, setLocErr] = useState("");
  const [locDenied, setLocDenied] = useState(false);
  const [outOfRange, setOutOfRange] = useState(null); // {distance_m, site_name, radius_m, message}
  const [selfieBusy, setSelfieBusy] = useState(false);
  const [selfie, setSelfie] = useState(null); // {path, filename, preview}
  const [submitting, setSubmitting] = useState(false);
  const streamRef = useRef(null);
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const [facingMode, setFacingMode] = useState("user");
  const [cameraErr, setCameraErr] = useState("");

  // Reset state when opened
  useEffect(() => {
    if (open) {
      setStep("location");
      setCoords(null); setLocErr(""); setLocDenied(false); setOutOfRange(null);
      setSelfie(null); setCameraErr("");
      captureLocation();
    } else {
      // Stop camera on close
      stopCamera();
    }
  }, [open]);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  };

  const captureLocation = () => {
    setLocErr(""); setLocDenied(false); setLocBusy(true); setOutOfRange(null);
    if (!navigator.geolocation) {
      setLocErr("Geolocation not supported on this device"); setLocBusy(false); return;
    }
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const { latitude, longitude, accuracy } = pos.coords;
        setCoords({ latitude, longitude, accuracy });
        setLocBusy(false);
        // Fire-and-forget reverse geocode
        try {
          const r = await fetch(
            `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${latitude}&lon=${longitude}&zoom=18&addressdetails=1`,
            { headers: { "Accept-Language": "en" } },
          );
          if (r.ok) {
            const j = await r.json();
            setCoords((c) => c && c.latitude === latitude ? { ...c, address: j?.display_name || null } : c);
          }
        } catch {/* no-op */}
        // Move to selfie step
        setStep("selfie");
      },
      (err) => {
        setLocBusy(false);
        const denied = err.code === 1 || /denied/i.test(err.message || "");
        setLocDenied(denied);
        setLocErr(denied
          ? "Location permission blocked. Enable it in your browser/app settings."
          : (err.message || "Could not read location. Try again."));
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 30000 },
    );
  };

  // Start camera stream once we enter the selfie step
  useEffect(() => {
    if (step !== "selfie" || !open) return;
    (async () => {
      setCameraErr("");
      stopCamera();
      try {
        const s = await navigator.mediaDevices.getUserMedia({
          video: { facingMode, width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        });
        streamRef.current = s;
        if (videoRef.current) {
          videoRef.current.srcObject = s;
          try { await videoRef.current.play(); } catch {/* autoplay is fine */}
        }
      } catch (e) {
        setCameraErr(e?.message || "Camera unavailable. Please grant camera permission.");
      }
    })();
    return () => stopCamera();
  }, [step, open, facingMode]);

  const switchCamera = () => setFacingMode((f) => (f === "user" ? "environment" : "user"));

  const captureSelfie = async () => {
    if (!videoRef.current || !canvasRef.current) return;
    setSelfieBusy(true);
    try {
      const v = videoRef.current;
      const c = canvasRef.current;
      const w = v.videoWidth || 720;
      const h = v.videoHeight || 720;
      c.width = w; c.height = h;
      const ctx = c.getContext("2d");
      ctx.drawImage(v, 0, 0, w, h);
      const blob = await new Promise((resolve) => c.toBlob(resolve, "image/jpeg", 0.78));
      if (!blob) throw new Error("Could not capture image");
      const file = new File([blob], "selfie.jpg", { type: "image/jpeg" });
      const fd = new FormData(); fd.append("file", file);
      const { data } = await api.post("/files/upload", fd, { headers: { "Content-Type": "multipart/form-data" } });
      const preview = URL.createObjectURL(blob);
      setSelfie({ ...data, preview });
      // Auto-submit as soon as selfie is captured to match "one-tap" expectation
      await submit({ ...data });
    } catch (e) {
      toast.error(formatError(e));
    } finally {
      setSelfieBusy(false);
    }
  };

  const submit = async (selfieData) => {
    if (!coords) { toast.error("Location missing — refresh and try again."); return; }
    setSubmitting(true);
    setStep("submitting");
    try {
      const payload = {
        latitude: coords.latitude, longitude: coords.longitude, accuracy: coords.accuracy,
        address: coords.address || undefined,
      };
      if (selfieData?.path) {
        payload.selfie_path = selfieData.path;
        payload.selfie_filename = selfieData.filename;
      }
      if (isCheckOut) {
        await api.post("/attendance/checkout", payload);
      } else {
        payload.status = "present";
        await api.post("/attendance/self", payload);
      }
      stopCamera();
      onSuccess?.();
    } catch (e) {
      // Handle structured geofence error → show "Xm away" screen
      const detail = e?.response?.data?.detail;
      if (detail && typeof detail === "object" && detail.code === "outside_geofence") {
        setOutOfRange(detail);
        setStep("out_of_range");
      } else {
        toast.error(formatError(e));
        setStep("selfie");
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[60] bg-black flex flex-col" data-testid="checkin-sheet">
      {/* Top bar */}
      <div className="flex items-center justify-between px-4 py-3 bg-white border-b border-[var(--border)]">
        <div className="flex items-center gap-2">
          <button onClick={() => { stopCamera(); onClose(); }} className="p-1.5 hover:bg-gray-100" data-testid="checkin-close">
            <ChevronLeft size={20} />
          </button>
          <div className="font-heading font-bold text-sm">
            {new Date().toLocaleDateString(undefined, { day: "2-digit", month: "long" })}
            <span className={`ml-2 text-xs font-semibold ${isCheckOut ? "text-amber-700" : "text-red-600"}`}>
              {isCheckOut ? "Check Out" : "Absent"}
            </span>
          </div>
        </div>
        {step === "selfie" && (
          <button onClick={switchCamera} className="p-1.5 hover:bg-gray-100 border border-[var(--border)]" data-testid="checkin-switch-cam" title="Switch camera">
            <RotateCcw size={16} />
          </button>
        )}
      </div>

      {/* Body */}
      <div className="flex-1 relative overflow-hidden bg-black">
        {step === "location" && (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-white p-6" data-testid="checkin-step-location">
            <MapPin size={48} className="text-emerald-400 mb-4" />
            {locBusy && <div className="text-lg font-heading font-bold">Locating you…</div>}
            {!locBusy && locErr && (
              <>
                <div className="text-lg font-heading font-bold text-center">{locDenied ? "Location Permission Needed" : "Location Error"}</div>
                <div className="text-sm text-white/80 mt-2 text-center max-w-xs">{locErr}</div>
                <Button onClick={captureLocation} className="mt-6 bg-emerald-500 hover:bg-emerald-600 text-white rounded-none gap-2 h-12 px-6" data-testid="checkin-retry-loc">
                  <RefreshCw size={16} /> Retry
                </Button>
              </>
            )}
          </div>
        )}

        {step === "selfie" && (
          <div className="absolute inset-0" data-testid="checkin-step-selfie">
            {/* Camera preview */}
            <video ref={videoRef} playsInline autoPlay muted className={`absolute inset-0 w-full h-full object-cover ${facingMode === "user" ? "scale-x-[-1]" : ""}`} />
            <canvas ref={canvasRef} className="hidden" />
            {/* Circular vignette overlay */}
            <div className="absolute inset-0 pointer-events-none" style={{
              background: "radial-gradient(circle at center, transparent 42%, rgba(0,0,0,0.55) 62%)",
            }} />
            {/* Circular selfie ring guide */}
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
              <div className="w-64 h-64 rounded-full border-2 border-white/80" />
            </div>
            {cameraErr && (
              <div className="absolute top-4 left-4 right-4 text-center text-white bg-red-600/80 px-3 py-2 text-sm">{cameraErr}</div>
            )}
            {/* Bottom capture area */}
            <div className="absolute bottom-0 left-0 right-0 p-6 flex flex-col items-center gap-4 bg-gradient-to-t from-black/80 via-black/40 to-transparent">
              {coords?.address ? (
                <div className="text-white/90 text-xs text-center max-w-sm line-clamp-2 flex items-center gap-1">
                  <MapPin size={11} /> {coords.address}
                </div>
              ) : coords ? (
                <div className="text-white/70 text-[11px] num">
                  {coords.latitude.toFixed(5)}, {coords.longitude.toFixed(5)} · ±{Math.round(coords.accuracy)}m
                </div>
              ) : null}
              <Button
                onClick={captureSelfie}
                disabled={selfieBusy || !!cameraErr}
                className="w-20 h-20 rounded-full bg-white hover:bg-gray-100 text-black shadow-2xl border-4 border-white/50 p-0 disabled:opacity-50"
                data-testid="checkin-capture-btn"
              >
                <div className="w-16 h-16 rounded-full bg-emerald-500 flex items-center justify-center">
                  {selfieBusy ? <RefreshCw size={22} className="animate-spin text-white" /> : <Camera size={26} className="text-white" />}
                </div>
              </Button>
              <div className="text-white/80 text-xs">
                {selfieBusy ? "Uploading…" : "Tap to capture selfie & mark attendance"}
              </div>
            </div>
          </div>
        )}

        {step === "out_of_range" && outOfRange && (
          <div className="absolute inset-0" data-testid="checkin-step-out-of-range">
            {/* Keep camera preview as backdrop */}
            <video ref={videoRef} playsInline autoPlay muted className={`absolute inset-0 w-full h-full object-cover opacity-40 ${facingMode === "user" ? "scale-x-[-1]" : ""}`} />
            <div className="absolute inset-0 bg-black/60" />
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
              <div className="w-64 h-64 rounded-full border-2 border-white/80 opacity-40" />
            </div>
            <div className="absolute bottom-0 left-0 right-0 p-6 flex flex-col items-center gap-4">
              <div className="text-white text-lg text-center font-semibold leading-tight">
                You are <span className="font-heading font-black text-red-300">{formatMeters(outOfRange.distance_m)}</span> away from {outOfRange.site_name || "office"}
              </div>
              <div className="text-white/80 text-sm text-center">Please move closer and try again</div>
              <Button
                onClick={() => { setOutOfRange(null); setStep("location"); captureLocation(); }}
                className="w-full max-w-xs h-12 bg-emerald-400 hover:bg-emerald-500 text-black font-bold rounded-md"
                data-testid="checkin-refresh-location"
              >
                Refresh Location
              </Button>
            </div>
          </div>
        )}

        {step === "submitting" && (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-white" data-testid="checkin-step-submitting">
            <RefreshCw size={40} className="animate-spin text-emerald-400 mb-3" />
            <div className="text-lg font-heading font-bold">{isCheckOut ? "Checking you out…" : "Marking attendance…"}</div>
          </div>
        )}
      </div>
    </div>
  );
}

// Human-readable distance formatting: 199090 → "199.1 km" · 850 → "850m"
function formatMeters(m) {
  const n = Number(m || 0);
  if (n >= 1000) return `${(n / 1000).toFixed(1)} km`;
  return `${Math.round(n)}m`;
}
