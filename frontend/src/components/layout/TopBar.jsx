import React from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell, Check, ChevronDown, Home, Inbox, Landmark, Languages, LayoutGrid, LogOut, Menu, Search, UserCog } from "lucide-react";
import {
  DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuLabel,
} from "@/components/ui/dropdown-menu";
import CompanySwitcher from "@/components/CompanySwitcher";
import FYSwitcher from "@/components/FYSwitcher";
import { dashboardPath } from "@/erp/registry";

const roleLabel = (role) => (role === "admin" || role === "super_admin" ? "Super Admin" : (role || "").replace(/_/g, " "));

export default function TopBar({
  module, modules, user, lang, switchLang, pending, notifs, onNotifClick, onMarkAllRead, onOpenSearch, onOpenMenu, onLogout,
}) {
  const nav = useNavigate();
  const MIcon = module ? module.icon : LayoutGrid;
  const initial = (user?.name || user?.email || "U").trim().charAt(0).toUpperCase();

  return (
    <header className="erp-bar h-14 flex items-center gap-1.5 md:gap-2 px-3 md:px-4 sticky top-0 z-40 shadow-sm min-w-0" data-testid="erp-topbar">
      <button type="button" onClick={onOpenMenu} className="md:hidden erp-bar-btn px-2" aria-label="Open menu" data-testid="mobile-menu-toggle">
        <Menu size={19} />
      </button>
      <Link to="/" className="hidden sm:flex items-center gap-2 shrink-0" data-testid="brand-link" title="Mashara Finance ERP">
        <span className="w-8 h-8 rounded-lg bg-white/15 border border-white/20 flex items-center justify-center"><Landmark size={17} /></span>
        <span className="hidden xl:block font-bold text-[15px] tracking-tight leading-none">Mashara Finance ERP</span>
      </Link>
      <Link to="/" className="erp-bar-btn hidden sm:inline-flex" data-testid="global-home-btn" title="Back to all modules">
        <Home size={15} /> <span className="hidden lg:inline">Home</span>
      </Link>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button type="button" className="erp-bar-btn erp-mod-btn min-w-0" data-testid="module-switcher-btn">
            <MIcon size={15} />
            <span className="max-w-[96px] sm:max-w-[180px] truncate">{module ? module.label : "Select Module"}</span>
            <ChevronDown size={14} />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-72 rounded-xl p-1.5" data-testid="module-switcher-menu">
          <DropdownMenuLabel className="text-[11px] uppercase tracking-wider text-slate-500">Switch module</DropdownMenuLabel>
          {modules.map((m) => {
            const Icon = m.icon;
            return (
              <DropdownMenuItem key={m.key} onClick={() => nav(dashboardPath(m.key))} data-testid={`module-switch-${m.key}`}
                className="gap-3 cursor-pointer rounded-lg py-2">
                <span className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0" style={{ background: m.theme.primary }}>
                  <Icon size={16} className="text-white" />
                </span>
                <span className="flex-1 min-w-0">
                  <span className="block text-sm font-semibold truncate">{m.label}</span>
                  <span className="block text-[11px] text-slate-500 truncate">{m.tagline}</span>
                </span>
                {module?.key === m.key && <Check size={15} style={{ color: m.theme.primary }} />}
              </DropdownMenuItem>
            );
          })}
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={() => nav("/")} className="gap-3 cursor-pointer rounded-lg" data-testid="module-switch-home">
            <Home size={15} /> ERP Home — all modules
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      <button type="button" onClick={onOpenSearch} className="erp-search-trigger hidden lg:flex max-w-sm ml-1" data-testid="global-search-trigger">
        <Search size={14} className="shrink-0" />
        <span className="flex-1 text-left truncate">Search screens &amp; records</span>
        <kbd className="text-[10px] font-semibold border border-slate-200 rounded px-1.5 py-0.5 text-slate-500">Ctrl K</kbd>
      </button>

      <div className="flex-1" />

      <button type="button" onClick={onOpenSearch} className="lg:hidden erp-bar-btn px-2" aria-label="Search" data-testid="global-search-trigger-mobile">
        <Search size={17} />
      </button>
      <div className="hidden md:block erp-light-control"><FYSwitcher /></div>
      <div className="erp-light-control"><CompanySwitcher /></div>
      {pending > 0 && (
        <button type="button" onClick={() => nav("/pending-approvals")} data-testid="pending-requests-pill" title="Pending requests"
          className="hidden sm:inline-flex items-center gap-1.5 h-9 px-2.5 rounded-lg text-xs font-bold bg-amber-400 text-amber-950 hover:bg-amber-300 transition-colors">
          <Inbox size={14} /> <span>{pending > 99 ? "99+" : pending}</span><span className="hidden xl:inline">Pending</span>
        </button>
      )}

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button type="button" className="erp-bar-btn px-2 relative" data-testid="notif-bell" aria-label="Notifications">
            <Bell size={17} />
            {notifs.unread > 0 && (
              <span className="absolute -top-1 -right-1 inline-flex items-center justify-center min-w-[17px] h-[17px] text-[10px] font-bold bg-red-500 text-white rounded-full px-1" data-testid="notif-badge">
                {notifs.unread > 9 ? "9+" : notifs.unread}
              </span>
            )}
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="rounded-xl w-80 max-h-96 overflow-y-auto p-0">
          <div className="px-3 py-2 flex items-center justify-between border-b border-[var(--border)]">
            <DropdownMenuLabel className="p-0 font-heading tracking-tight">Notifications</DropdownMenuLabel>
            {notifs.unread > 0 && (
              <button type="button" onClick={onMarkAllRead} className="text-xs text-[var(--brand)] hover:underline" data-testid="mark-all-read">Mark all read</button>
            )}
          </div>
          {notifs.items.length === 0 ? (
            <div className="py-6 text-center overline text-xs">No notifications</div>
          ) : (
            <ul className="divide-y divide-[var(--border)]">
              {notifs.items.map((n) => (
                <li key={n.id}>
                  <button type="button" onClick={() => onNotifClick(n)} data-testid={`notif-item-${n.id}`}
                    className={`w-full text-left px-3 py-2 hover:bg-gray-50 ${n.read ? "" : "bg-[#f3f5fb]"}`}>
                    <div className="flex items-start gap-2">
                      {!n.read && <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-[var(--brand)] shrink-0" />}
                      <div className="flex-1 min-w-0">
                        <div className={`text-sm ${n.read ? "text-[var(--muted)]" : "font-medium"} truncate`}>{n.message}</div>
                        <div className="overline text-[10px] mt-0.5">{new Date(n.created_at).toLocaleString()}</div>
                      </div>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </DropdownMenuContent>
      </DropdownMenu>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button type="button" className="erp-bar-btn hidden xl:inline-flex" data-testid="lang-toggle"><Languages size={14} /> {lang.toUpperCase()}</button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="rounded-xl">
          <DropdownMenuLabel>Language</DropdownMenuLabel>
          <DropdownMenuItem onClick={() => switchLang("en")} data-testid="lang-en">English</DropdownMenuItem>
          <DropdownMenuItem onClick={() => switchLang("hi")} data-testid="lang-hi">हिन्दी</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button type="button" className="erp-bar-btn pl-1.5 pr-2" data-testid="user-menu">
            <span className="w-7 h-7 rounded-full bg-white text-slate-800 text-[12px] font-bold flex items-center justify-center shrink-0">{initial}</span>
            <span className="hidden md:block text-left leading-tight min-w-0">
              <span className="block truncate max-w-[130px] text-[12.5px]">{user?.name || user?.email}</span>
              <span className="block text-[10px] font-medium opacity-80 capitalize">{roleLabel(user?.actual_role || user?.role)}</span>
            </span>
            <ChevronDown size={13} className="hidden md:block opacity-80" />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="rounded-xl w-56">
          <DropdownMenuLabel className="text-xs">
            <div className="font-medium truncate" data-testid="user-menu-email">{user?.email}</div>
            <div className="text-[var(--muted)] overline mt-1" data-testid="user-menu-role">{roleLabel(user?.actual_role || user?.role)}</div>
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={() => nav("/me/profile")} className="gap-2 cursor-pointer" data-testid="user-menu-profile"><UserCog size={14} /> My Profile</DropdownMenuItem>
          <DropdownMenuItem onClick={() => switchLang(lang === "en" ? "hi" : "en")} className="gap-2 cursor-pointer xl:hidden" data-testid="user-menu-lang">
            <Languages size={14} /> {lang === "en" ? "हिन्दी" : "English"}
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={onLogout} data-testid="logout-button" className="gap-2 cursor-pointer"><LogOut size={14} /> Logout</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  );
}
