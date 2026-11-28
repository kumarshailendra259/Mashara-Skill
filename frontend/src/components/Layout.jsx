import React, { useCallback, useEffect, useMemo, useState, Suspense } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { useLang } from "@/context/LangContext";
import { api } from "@/lib/api";
import { AlertCircle, ChevronRight, CreditCard, Fingerprint, Home, Inbox, Lock, MoreHorizontal, Users } from "lucide-react";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import AnnouncementBanner from "@/components/AnnouncementBanner";
import TrialBanner from "@/components/TrialBanner";
import TopBar from "@/components/layout/TopBar";
import GlobalSearch from "@/components/layout/GlobalSearch";
import { ModuleSidebar, ModuleRail, ModuleList } from "@/components/layout/ModuleSidebar";
import { MODULES, HOME_THEME, themeVars } from "@/erp/registry";
import { useErpNav, rememberModule } from "@/erp/useErpNav";

// URL path -> gated subscription module (drives the "Module Locked" screen).
const ROUTE_TO_SUB = MODULES.flatMap((m) => m.categories.flatMap((c) => c.items))
  .filter((it) => it.sub && it.to)
  .map((it) => ({ to: it.to.split("?")[0], sub: it.sub }));

function subForPath(path) {
  let best = null;
  for (const r of ROUTE_TO_SUB) {
    if ((path === r.to || path.startsWith(r.to + "/")) && (!best || r.to.length > best.to.length)) best = r;
  }
  return best;
}

const HOME_VARS = { "--mod-bar": HOME_THEME.bar, "--mod": HOME_THEME.primary, "--mod-hover": "#1D4ED8", "--mod-soft": "#EFF6FF", "--mod-border": "#BFDBFE" };

export default function Layout({ children }) {
  const { user, logout, scope } = useAuth();
  const { lang, switchLang } = useLang();
  const nav = useNavigate();
  const location = useLocation();
  const { modules, module, item: activeItem, isDashboard, breadcrumb } = useErpNav();
  const [tasks, setTasks] = useState({ txn_pending: 0, reimb_l1: 0, reimb_accountant: 0, reimb_pay: 0, payroll_pay: 0, total: 0 });
  const [notifs, setNotifs] = useState({ items: [], unread: 0 });
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [companyLine, setCompanyLine] = useState("");
  const [railCat, setRailCat] = useState(null);
  const uid = user?.id || "anon";

  const [collapsed, setCollapsedState] = useState(() => localStorage.getItem("sb_collapsed") === "1");
  const setCollapsed = useCallback((v) => {
    setCollapsedState(v);
    localStorage.setItem("sb_collapsed", v ? "1" : "0");
  }, []);

  const [favorites, setFavorites] = useState([]);
  useEffect(() => {
    try { setFavorites(JSON.parse(localStorage.getItem(`sb_fav_${uid}`) || "[]")); } catch { setFavorites([]); }
  }, [uid]);
  const toggleFav = useCallback((to) => {
    setFavorites((prev) => {
      const next = prev.includes(to) ? prev.filter((x) => x !== to) : [...prev, to];
      localStorage.setItem(`sb_fav_${uid}`, JSON.stringify(next));
      return next;
    });
  }, [uid]);
  const favItems = useMemo(() => favorites.map((to) => {
    for (const m of modules) {
      const item = m.items.find((it) => it.to === to);
      if (item) return { item, module: m };
    }
    return null;
  }).filter(Boolean), [favorites, modules]);

  useEffect(() => {
    if (!user) return undefined;
    const load = () => {
      api.get("/tasks/my").then((r) => setTasks(r.data)).catch(() => {});
      api.get("/notifications?limit=10").then((r) => setNotifs(r.data)).catch(() => {});
    };
    load();
    const id = setInterval(load, 30000);
    return () => clearInterval(id);
  }, [user]);

  useEffect(() => {
    if (!user) { setCompanyLine(""); return; }
    api.get("/entities/company")
      .then((r) => {
        const names = (r.data || []).map((c) => c.name).filter(Boolean);
        setCompanyLine(names.length === 0 ? "—" : names.slice(0, 3).join(" · ") + (names.length > 3 ? ` +${names.length - 3}` : ""));
      })
      .catch(() => setCompanyLine("—"));
  }, [user]);

  // Recently opened screens (shown on the ERP home).
  useEffect(() => {
    if (!activeItem || !module) return;
    try {
      const key = `erp_recent_${uid}`;
      const prev = JSON.parse(localStorage.getItem(key) || "[]").filter((r) => r.to !== activeItem.to);
      localStorage.setItem(key, JSON.stringify([{ to: activeItem.to, label: activeItem.label, module: module.key }, ...prev].slice(0, 6)));
    } catch { /* ignore */ }
  }, [activeItem, module, uid]);

  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) {
        e.preventDefault();
        setSearchOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => { setMobileOpen(false); }, [location.pathname, location.search]);

  const markAllRead = async () => {
    try {
      await api.patch("/notifications/mark-all-read");
      setNotifs((n) => ({ items: n.items.map((it) => ({ ...it, read: true })), unread: 0 }));
    } catch { /* best-effort */ }
  };

  const onNotifClick = async (n) => {
    if (!n.read) {
      try { await api.patch(`/notifications/${n.id}/read`); } catch { /* best-effort */ }
      setNotifs((s) => ({ items: s.items.map((it) => (it.id === n.id ? { ...it, read: true } : it)), unread: Math.max(0, s.unread - 1) }));
    }
    if (n.link) nav(n.link);
  };

  const badgeFor = (key) => {
    if (key === "transactions") return tasks.txn_pending;
    if (key === "HRMS") return tasks.reimb_l1 + tasks.reimb_accountant + tasks.reimb_pay + tasks.payroll_pay;
    if (key === "pending_approvals") return tasks.pending_approvals || 0;
    return 0;
  };

  const handleLogout = async () => {
    await logout();
    nav("/login");
  };

  const pickModule = useCallback((key) => rememberModule(uid, key), [uid]);
  const totalApprovalBadge = (tasks.pending_approvals || 0) + (tasks.txn_pending || 0);
  const blocked = scope?.blocked_modules || [];
  const themeStyle = module ? themeVars(module.theme) : HOME_VARS;

  const sidebarProps = module ? {
    module, activeItem, isDashboard, badgeFor, blocked, favorites, favItems, toggleFav,
    onPickFav: pickModule, onLogout: handleLogout, companyLine,
  } : null;

  const bottomTabs = [
    { to: "/", key: "home", icon: Home, label: "Home", end: true },
    { to: "/check-in", key: "checkin", icon: Fingerprint, label: "Check-in" },
    { to: "/pending-approvals", key: "pending_approvals", icon: Inbox, label: "Approvals", badge: totalApprovalBadge },
    { to: "/hrms", key: "HRMS", icon: Users, label: "HRMS" },
  ];

  return (
    <div className="min-h-screen flex flex-col" data-testid="app-layout" data-module={module?.key || "home"} style={themeStyle}>
      <TopBar
        module={module} modules={modules} user={user} lang={lang} switchLang={switchLang}
        pending={totalApprovalBadge} notifs={notifs} onNotifClick={onNotifClick} onMarkAllRead={markAllRead}
        onOpenSearch={() => setSearchOpen(true)} onOpenMenu={() => setMobileOpen(true)} onLogout={handleLogout}
      />
      <GlobalSearch open={searchOpen} onOpenChange={setSearchOpen} modules={modules} onPickModule={pickModule} />

      <div className="flex flex-1 min-w-0">
        {module && (
          <aside
            className={`sb-aside shrink-0 bg-[var(--sb-bg)] hidden md:flex md:flex-col sticky top-14 h-[calc(100vh-3.5rem)] ${collapsed ? "w-[4.75rem]" : "w-64"}`}
            data-testid="desktop-sidebar" data-collapsed={collapsed ? "1" : "0"}
          >
            {collapsed ? (
              <ModuleRail module={module} activeItem={activeItem} isDashboard={isDashboard} onLogout={handleLogout}
                onExpand={(cat) => { setRailCat(cat || null); setCollapsed(false); }} />
            ) : (
              <ModuleSidebar key={module.key} {...sidebarProps} initialCat={railCat} onCollapse={() => setCollapsed(true)} />
            )}
          </aside>
        )}

        <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
          <SheetContent side="left" className="p-0 w-72 max-w-[85vw] flex flex-col md:hidden bg-[var(--sb-bg)] border-r-0" style={themeStyle} data-testid="mobile-drawer">
            {module ? (
              <ModuleSidebar key={`m-${module.key}`} {...sidebarProps} onNavigate={() => setMobileOpen(false)} />
            ) : (
              <ModuleList modules={modules} onNavigate={() => setMobileOpen(false)} onLogout={handleLogout} />
            )}
          </SheetContent>
        </Sheet>

        <div className="flex-1 flex flex-col min-w-0">
          {module && breadcrumb.length > 0 && (
            <div className="no-print h-9 shrink-0 px-4 md:px-6 flex items-center gap-1.5 text-[12px] bg-white border-b border-[var(--border)] overflow-x-auto whitespace-nowrap" data-testid="breadcrumb">
              <Link to="/" className="inline-flex items-center gap-1 text-[var(--muted)] hover:text-[var(--mod)] transition-colors" data-testid="breadcrumb-home">
                <Home size={12} /> Home
              </Link>
              {breadcrumb.map((b, i) => {
                const last = i === breadcrumb.length - 1;
                return (
                  <React.Fragment key={`${b.label}-${i}`}>
                    <ChevronRight size={12} className="text-slate-400 shrink-0" />
                    {b.to && !last ? (
                      <Link to={b.to} className="text-[var(--muted)] hover:text-[var(--mod)] transition-colors" data-testid="breadcrumb-module">{b.label}</Link>
                    ) : (
                      <span className={last ? "font-semibold text-[var(--mod)]" : "text-[var(--muted)]"} data-testid={last ? "breadcrumb-page" : "breadcrumb-group"}>{b.label}</span>
                    )}
                  </React.Fragment>
                );
              })}
            </div>
          )}

          <AnnouncementBanner />

          {scope?.needs_mapping && (
            <div className="mx-4 md:mx-6 mt-3 mb-1 bg-amber-50 border-l-4 border-amber-500 text-amber-900 px-4 py-3 flex items-start gap-3" data-testid="no-center-mapping-banner">
              <div className="bg-amber-500 text-white p-1.5 shrink-0 mt-0.5"><AlertCircle size={16} /></div>
              <div className="text-sm">
                <div className="font-bold">No Centers Assigned</div>
                <div className="text-xs mt-0.5">
                  Aapko abhi tak koi center map nahi hua hai — isliye data lists khali dikh rahi hain.
                  <br />
                  Apne <b>Admin</b> ko contact karein aur unhe kaho ki <b>User Management</b> me aapko relevant centers assign karein.
                  Aapka role: <span className="font-mono bg-amber-100 px-1 border border-amber-200">{scope.role}</span>
                </div>
              </div>
            </div>
          )}

          <main className="flex-1 overflow-auto p-4 md:p-6 bg-[var(--bg)] pb-[calc(64px+env(safe-area-inset-bottom))] md:pb-6" data-testid="main-content">
            <TrialBanner />
            <Suspense fallback={<div className="flex items-center justify-center py-20 text-sm overline" data-testid="content-loading">Loading…</div>}>
              {(() => {
                const match = subForPath(location.pathname);
                if (match && blocked.includes(match.sub)) {
                  return (
                    <div className="max-w-2xl mx-auto py-16" data-testid="module-locked-page">
                      <div className="bg-white border border-amber-200 rounded-xl p-8 text-center shadow-sm">
                        <div className="w-16 h-16 rounded-full bg-amber-100 flex items-center justify-center mx-auto">
                          <Lock className="text-amber-600" size={28} />
                        </div>
                        <h2 className="text-2xl font-black tracking-tight text-slate-900 mt-4">Not Authorised For This Service</h2>
                        <div className="text-slate-600 mt-3 leading-relaxed">
                          Aapki company ne <span className="font-bold text-slate-800">{match.sub}</span> module abhi tak activate nahi kiya hai.
                          Please go through the <b>Subscription &amp; Billing</b> menu and complete the payment to access this service.
                        </div>
                        <div className="mt-6 flex items-center justify-center gap-3">
                          <button type="button" onClick={() => nav("/subscription")} className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-sm font-bold rounded-md hover:bg-blue-700 transition-colors" data-testid="locked-goto-subscription">
                            <CreditCard size={14} /> Open Subscription &amp; Billing
                          </button>
                          <button type="button" onClick={() => nav("/")} className="inline-flex items-center gap-2 px-4 py-2 border border-slate-200 text-slate-600 text-sm font-medium rounded-md hover:bg-slate-50 transition-colors" data-testid="locked-goto-home">
                            Back to Home
                          </button>
                        </div>
                        <div className="text-[11px] text-slate-400 mt-6">Module code: <span className="font-mono">{match.sub}</span></div>
                      </div>
                    </div>
                  );
                }
                return children;
              })()}
            </Suspense>
          </main>
        </div>
      </div>

      <nav className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white border-t border-[var(--border)] flex items-stretch h-16 pb-[env(safe-area-inset-bottom)] shadow-[0_-2px_10px_rgba(15,23,42,0.06)]" data-testid="mobile-bottom-nav" aria-label="Primary">
        {bottomTabs.map((tab) => {
          const Icon = tab.icon;
          return (
            <NavLink key={tab.to} to={tab.to} end={tab.end} data-testid={`mobile-tab-${tab.key}`}
              className={({ isActive }) => `flex-1 flex flex-col items-center justify-center gap-0.5 text-[10px] font-medium relative transition-colors ${isActive ? "text-[var(--mod)]" : "text-[var(--muted)] hover:text-[var(--ink)]"}`}>
              {({ isActive }) => (
                <>
                  {isActive && <span className="absolute top-0 left-1/2 -translate-x-1/2 w-8 h-[3px] bg-[var(--mod)] rounded-b" />}
                  <div className="relative">
                    <Icon size={20} strokeWidth={isActive ? 2 : 1.7} />
                    {tab.badge > 0 && (
                      <span className="absolute -top-1.5 -right-2 inline-flex items-center justify-center min-w-[16px] h-[16px] text-[9px] font-bold bg-[var(--danger)] text-white rounded-full px-1" data-testid={`mobile-tab-badge-${tab.key}`}>{tab.badge > 9 ? "9+" : tab.badge}</span>
                    )}
                  </div>
                  <span className="leading-none">{tab.label}</span>
                </>
              )}
            </NavLink>
          );
        })}
        <button type="button" onClick={() => setMobileOpen(true)} className="flex-1 flex flex-col items-center justify-center gap-0.5 text-[10px] font-medium text-[var(--muted)] hover:text-[var(--ink)] transition-colors" data-testid="mobile-tab-menu" aria-label="Open menu">
          <MoreHorizontal size={20} strokeWidth={1.7} />
          <span className="leading-none">Menu</span>
        </button>
      </nav>
    </div>
  );
}
