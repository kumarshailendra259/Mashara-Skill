import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, Home, LayoutDashboard, Lock, LogOut, PanelLeftClose, PanelLeftOpen, Pin, Star } from "lucide-react";
import { dashboardPath } from "@/erp/registry";

const CountBadge = ({ n, testid }) => (n > 0 ? (
  <span className="inline-flex items-center justify-center min-w-[18px] h-[18px] text-[10px] font-bold bg-[var(--sb-badge)] text-[#1f1300] rounded-full px-1.5" data-testid={testid}>
    {n > 99 ? "99+" : n}
  </span>
) : null);

function NavItem({ it, active, badge, locked, pinned, onPin, onNavigate, nested }) {
  const Icon = it.icon;
  const pad = nested ? "pl-9" : "pl-3";
  if (it.planned) {
    return (
      <div className={`sb-planned flex items-center gap-3 ${pad} pr-2 py-2 text-[13px] rounded-lg mx-2`} aria-disabled="true"
        title={it.note || "Planned — this screen is not built yet"} data-testid={`sidebar-planned-item-${it.id}`}>
        <Icon size={15} strokeWidth={1.8} className="shrink-0" />
        <span className="flex-1 min-w-0 leading-snug">{it.label}</span>
        <span className="sb-planned-chip">Planned</span>
      </div>
    );
  }
  return (
    <Link to={it.to} onClick={onNavigate} data-testid={`nav-${it.id}`} aria-current={active ? "page" : undefined}
      title={locked ? "Module locked — Subscribe to unlock" : it.label}
      className={`sb-link group/link flex items-center gap-3 ${pad} pr-2 py-2 text-[13px] rounded-lg mx-2 ${active ? "sb-link-active font-semibold" : "font-medium"} ${locked && !active ? "opacity-60" : ""}`}>
      <Icon size={15} strokeWidth={1.8} className="shrink-0" />
      <span className="flex-1 min-w-0 leading-snug">{it.label}</span>
      {locked && <Lock size={11} className="text-amber-400" data-testid={`nav-lock-${it.id}`} aria-label="module locked" />}
      <CountBadge n={badge} testid={`badge-${it.id}`} />
      {onPin && (
        <button type="button" onClick={(e) => { e.preventDefault(); e.stopPropagation(); onPin(it.to); }}
          className={`sb-pin ${pinned ? "sb-pin-active" : ""}`} data-testid={`pin-${it.id}`}
          title={pinned ? "Unpin" : "Pin to favorites"} aria-label={pinned ? "Unpin" : "Pin to favorites"}>
          <Pin size={12} fill={pinned ? "currentColor" : "none"} />
        </button>
      )}
    </Link>
  );
}

export function ModuleSidebar({
  module, activeItem, isDashboard, badgeFor, blocked = [], favorites = [], favItems = [], toggleFav,
  onNavigate, onPickFav, onLogout, companyLine, onCollapse, initialCat,
}) {
  const activeCat = activeItem?.category?.key;
  const [open, setOpen] = useState(() => ({ [initialCat || activeCat || module.categories.find((c) => !c.flat)?.key]: true }));
  useEffect(() => { if (activeCat) setOpen((cur) => ({ ...cur, [activeCat]: true })); }, [activeCat]);
  const MIcon = module.icon;

  const renderItem = (it, nested) => (
    <NavItem key={it.id} it={it} nested={nested} active={activeItem?.id === it.id} badge={it.badge ? badgeFor(it.badge) : 0}
      locked={!!it.sub && blocked.includes(it.sub)} pinned={favorites.includes(it.to)} onPin={toggleFav} onNavigate={onNavigate} />
  );

  return (
    <>
      <div className="px-4 py-3.5 border-b border-[var(--sb-divider)] flex items-center gap-2.5">
        <div className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0 shadow-md" style={{ background: "var(--mod)" }}>
          <MIcon size={18} className="text-white" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="text-[14px] font-bold tracking-tight text-white leading-tight" data-testid="sidebar-module-name">{module.label}</div>
          <div className="text-[9px] uppercase tracking-[0.15em] text-[var(--sb-text2)]">Workspace</div>
        </div>
        {onCollapse && (
          <button type="button" onClick={onCollapse} data-testid="sidebar-collapse-btn" title="Collapse sidebar" aria-label="Collapse sidebar"
            className="hidden md:inline-flex items-center justify-center h-7 w-7 rounded-md text-[var(--sb-text2)] hover:bg-[var(--sb-hover)] hover:text-white transition-colors">
            <PanelLeftClose size={16} />
          </button>
        )}
      </div>

      <nav className="flex-1 py-2 overflow-y-auto sb-scroll" data-testid="sidebar-nav">
        <Link to="/" onClick={onNavigate} data-testid="sidebar-back-home"
          className="sb-link flex items-center gap-3 px-3 py-2 text-[13px] rounded-lg mx-2 font-medium">
          <Home size={15} strokeWidth={1.9} /> <span className="flex-1">All Modules</span>
        </Link>
        <Link to={dashboardPath(module.key)} onClick={onNavigate} data-testid="nav-dashboard"
          className={`sb-link flex items-center gap-3 px-3 py-2.5 text-[13px] rounded-lg mx-2 ${isDashboard ? "sb-link-active font-semibold" : "font-medium"}`}>
          <LayoutDashboard size={16} strokeWidth={1.9} /> <span className="flex-1">Dashboard</span>
        </Link>

        {favItems.length > 0 && (
          <div className="mt-2 mb-1" data-testid="sidebar-favorites">
            <div className="px-4 py-1.5 flex items-center gap-2">
              <Star size={11} className="text-[var(--sb-badge)]" fill="currentColor" />
              <span className="sb-section-label flex-1">Favorites</span>
            </div>
            {favItems.map(({ item, module: m }) => (
              <div key={`fav-${item.to}`} className="sb-fav-row">
                <NavItem it={item} active={false} pinned onPin={toggleFav} onNavigate={() => { onPickFav(m.key); if (onNavigate) onNavigate(); }} />
              </div>
            ))}
          </div>
        )}

        <div className="my-2 mx-4 border-t border-[var(--sb-divider)]" />

        {module.categories.map((cat) => {
          if (cat.flat) return <div key={cat.key} className="mb-0.5">{cat.items.map((it) => renderItem(it, false))}</div>;
          const isOpen = !!open[cat.key];
          const CIcon = cat.icon;
          const hasActive = activeCat === cat.key;
          const catBadge = cat.items.reduce((s, it) => s + (it.badge ? badgeFor(it.badge) || 0 : 0), 0);
          return (
            <div key={cat.key} className="mb-0.5" data-testid={`navcat-${cat.key}`}>
              <button type="button" onClick={() => setOpen((cur) => ({ ...cur, [cat.key]: !cur[cat.key] }))}
                data-testid={`navcat-toggle-${cat.key}`} aria-expanded={isOpen}
                className={`sb-group flex items-center gap-3 px-3 py-2.5 text-left rounded-lg mx-2 ${hasActive ? "sb-group-active" : ""}`}
                style={{ width: "calc(100% - 1rem)" }}>
                <CIcon size={16} strokeWidth={1.9} className="shrink-0" />
                <span className="flex-1 min-w-0 text-[13px] font-semibold leading-snug">{cat.label}</span>
                {!isOpen && <CountBadge n={catBadge} testid={`navcat-badge-${cat.key}`} />}
                <ChevronDown size={14} strokeWidth={2.2} className="sb-chevron text-[var(--sb-text2)]" style={{ transform: isOpen ? "rotate(0deg)" : "rotate(-90deg)" }} />
              </button>
              {isOpen && <div className="pb-1 pt-0.5" data-testid={`navcat-body-${cat.key}`}>{cat.items.map((it) => renderItem(it, true))}</div>}
            </div>
          );
        })}

        <div className="mt-2 mb-1 px-2">
          <button type="button" onClick={onLogout} data-testid="sidebar-logout"
            className="sb-link w-full flex items-center gap-3 px-3 py-2.5 text-[13px] rounded-lg font-medium">
            <LogOut size={15} strokeWidth={1.8} /> <span>Logout</span>
          </button>
        </div>
      </nav>

      <div className="px-4 py-2 border-t border-[var(--sb-divider)]">
        <div className="text-[10px] leading-tight text-[var(--sb-text2)]" data-testid="company-banner">
          <span className="font-bold text-white truncate block" data-testid="company-banner-name">{companyLine || "—"}</span>
        </div>
      </div>
    </>
  );
}

// Collapsed desktop rail: icons only.
export function ModuleRail({ module, activeItem, isDashboard, onExpand, onLogout }) {
  const MIcon = module.icon;
  const cls = (active) => `sb-rail-btn relative w-full flex items-center justify-center h-11 rounded-lg ${active ? "sb-rail-active" : ""}`;
  return (
    <div className="flex flex-col h-full py-3">
      <div className="px-2 flex flex-col items-center gap-2 border-b border-[var(--sb-divider)] pb-3">
        <div className="w-9 h-9 rounded-lg flex items-center justify-center shadow-md" style={{ background: "var(--mod)" }}>
          <MIcon size={18} className="text-white" />
        </div>
        <button type="button" onClick={() => onExpand()} className={cls(false)} style={{ height: "2.25rem" }} data-testid="sidebar-expand-btn" title="Expand sidebar">
          <PanelLeftOpen size={16} /><span className="sb-tip">Expand sidebar</span>
        </button>
      </div>
      <div className="flex-1 overflow-y-auto sb-scroll px-2 mt-2 flex flex-col gap-1">
        <Link to="/" className={cls(false)} data-testid="rail-home" title="All Modules"><Home size={18} /><span className="sb-tip">All Modules</span></Link>
        <Link to={dashboardPath(module.key)} className={cls(isDashboard)} data-testid="rail-dashboard" title="Dashboard">
          <LayoutDashboard size={18} /><span className="sb-tip">Dashboard</span>
        </Link>
        <div className="h-px bg-[var(--sb-divider)] my-1" />
        {module.categories.map((cat) => {
          const Icon = cat.icon || cat.items[0].icon;
          const name = cat.label || cat.items[0].label;
          return (
            <button key={cat.key} type="button" onClick={() => onExpand(cat.key)} className={cls(activeItem?.category?.key === cat.key)}
              data-testid={`rail-cat-${cat.key}`} title={name}>
              <Icon size={18} strokeWidth={1.9} /><span className="sb-tip">{name}</span>
            </button>
          );
        })}
      </div>
      <div className="px-2 pt-2 border-t border-[var(--sb-divider)]">
        <button type="button" onClick={onLogout} className={cls(false)} data-testid="rail-logout" title="Logout">
          <LogOut size={18} /><span className="sb-tip">Logout</span>
        </button>
      </div>
    </div>
  );
}

// Mobile drawer content on the Home screen (no module selected yet).
export function ModuleList({ modules, onNavigate, onLogout }) {
  return (
    <nav className="flex-1 py-3 overflow-y-auto sb-scroll" data-testid="drawer-module-list">
      <Link to="/" onClick={onNavigate} className="sb-link flex items-center gap-3 px-3 py-2.5 text-[13px] rounded-lg mx-2 font-medium" data-testid="drawer-home">
        <Home size={16} /> <span>Home</span>
      </Link>
      <div className="px-4 pt-3 pb-1.5"><span className="sb-section-label">Modules</span></div>
      {modules.map((m) => {
        const Icon = m.icon;
        return (
          <Link key={m.key} to={dashboardPath(m.key)} onClick={onNavigate} data-testid={`drawer-module-${m.key}`}
            className="sb-link flex items-center gap-3 px-3 py-2.5 text-[13px] rounded-lg mx-2 font-medium">
            <span className="w-7 h-7 rounded-md flex items-center justify-center shrink-0" style={{ background: m.theme.primary }}><Icon size={15} className="text-white" /></span>
            <span className="flex-1 truncate text-white">{m.label}</span>
          </Link>
        );
      })}
      <div className="mt-3 px-2">
        <button type="button" onClick={onLogout} data-testid="sidebar-logout" className="sb-link w-full flex items-center gap-3 px-3 py-2.5 text-[13px] rounded-lg font-medium">
          <LogOut size={15} /> <span>Logout</span>
        </button>
      </div>
    </nav>
  );
}
