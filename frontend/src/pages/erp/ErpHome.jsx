import React, { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Clock, History, ShieldAlert, Zap } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useErpNav, readLastModule, rememberModule } from "@/erp/useErpNav";
import { HOME_QUICK, dashboardPath } from "@/erp/registry";

const roleLabel = (role) => (role === "admin" || role === "super_admin" ? "Super Admin" : (role || "").replace(/_/g, " "));

function ModuleCard({ m, stat, isLast, delay }) {
  const Icon = m.icon;
  return (
    <Link to={dashboardPath(m.key)} data-testid={`module-card-${m.key}`}
      className="erp-card erp-card-hover erp-rise group overflow-hidden flex flex-col" style={{ animationDelay: `${delay}ms`, "--mod-border": m.theme.border }}>
      <div className="relative px-5 pt-6 pb-5 text-white" style={{ background: `linear-gradient(145deg, ${m.theme.primary} 0%, ${m.theme.bar} 100%)` }}>
        {isLast && (
          <span className="absolute top-3 right-3 inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider bg-white/20 border border-white/30 rounded-full px-2 py-0.5" data-testid={`module-last-used-${m.key}`}>
            <History size={10} /> Last used
          </span>
        )}
        <span className="w-14 h-14 rounded-2xl bg-white/15 border border-white/25 flex items-center justify-center transition-transform duration-200 group-hover:scale-105">
          <Icon size={28} strokeWidth={1.7} />
        </span>
        <h2 className="text-xl font-bold tracking-tight mt-4 leading-tight">{m.label}</h2>
      </div>
      <div className="p-5 flex-1 flex flex-col gap-4 bg-white">
        <p className="text-[13px] text-slate-600 leading-relaxed">{m.tagline}</p>
        <div className="mt-auto flex items-end justify-between gap-3">
          <div className="min-w-0">
            {stat ? (
              <>
                <div className="num text-2xl font-black tracking-tight" style={{ color: m.theme.primary }} data-testid={`module-stat-${m.key}`}>{Number(stat.value || 0).toLocaleString("en-IN")}</div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 truncate">{stat.label}</div>
              </>
            ) : <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{m.items.length} screens</div>}
          </div>
          <span className="w-10 h-10 rounded-full flex items-center justify-center text-white shrink-0 transition-transform duration-200 group-hover:translate-x-1" style={{ background: m.theme.primary }}>
            <ArrowRight size={18} />
          </span>
        </div>
      </div>
    </Link>
  );
}

export default function ErpHome() {
  const { user } = useAuth();
  const nav = useNavigate();
  const { modules, loading } = useErpNav();
  const [info, setInfo] = useState(null);
  const uid = user?.id || "anon";
  const last = readLastModule(user?.id);

  useEffect(() => { api.get("/erp/modules").then((r) => setInfo(r.data)).catch(() => setInfo(null)); }, []);

  const primary = modules.filter((m) => !m.secondary);
  const admin = modules.find((m) => m.secondary);
  const stats = info?.modules || {};

  const quick = useMemo(() => HOME_QUICK.map((q) => {
    const m = modules.find((x) => x.key === q.module);
    const item = m?.items.find((it) => it.id === q.item);
    return item ? { ...q, item, m } : null;
  }).filter(Boolean), [modules]);

  const recent = useMemo(() => {
    try {
      return JSON.parse(localStorage.getItem(`erp_recent_${uid}`) || "[]")
        .map((r) => ({ ...r, m: modules.find((x) => x.key === r.module) }))
        .filter((r) => r.m && r.m.items.some((it) => it.to === r.to));
    } catch { return []; }
  }, [modules, uid]);

  const open = (to, moduleKey) => { rememberModule(user?.id, moduleKey); nav(to); };

  return (
    <div className="max-w-[1400px] mx-auto space-y-7" data-testid="erp-home">
      <section className="erp-home-hero rounded-2xl border border-blue-100 px-6 py-8 md:px-10 md:py-10 flex flex-wrap items-end justify-between gap-6" data-testid="erp-home-hero">
        <div>
          <div className="text-sm font-semibold text-blue-700">Welcome{user?.name ? `, ${user.name}` : ""}</div>
          <h1 className="text-4xl sm:text-5xl font-black tracking-tight text-slate-900 mt-1">Mashara Finance ERP</h1>
          <p className="text-base md:text-lg text-slate-600 mt-2 max-w-2xl">One workspace for training centers, finance, procurement and HR — pick a module to begin.</p>
        </div>
        <div className="flex flex-col items-start gap-1.5 text-xs">
          <span className="inline-flex items-center gap-1.5 bg-white border border-slate-200 rounded-full px-3 py-1 font-semibold text-slate-700 capitalize" data-testid="erp-home-role">
            Signed in as {roleLabel(user?.actual_role || user?.role)}
          </span>
          {info && (
            <span className="text-slate-500 pl-1" data-testid="erp-home-scope">
              {info.org_wide ? "Organisation-wide access"
                : user?.actual_role === "company_admin" ? "Every record of your company"
                : "Data limited to the centers mapped to you"}
            </span>
          )}
        </div>
      </section>

      {!loading && modules.length === 0 && (
        <div className="erp-card p-8 text-center" data-testid="erp-home-empty">
          <div className="w-14 h-14 rounded-full bg-amber-100 text-amber-600 flex items-center justify-center mx-auto"><ShieldAlert size={26} /></div>
          <h2 className="text-lg font-bold text-slate-900 mt-3">No module is assigned to your account yet</h2>
          <p className="text-sm text-slate-600 mt-1">Please ask your administrator to enable a module for your role.</p>
        </div>
      )}

      {primary.length > 0 && (
        <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5" data-testid="erp-module-cards">
          {primary.map((m, i) => <ModuleCard key={m.key} m={m} stat={stats[m.key]?.stat} isLast={last === m.key} delay={i * 70} />)}
        </section>
      )}

      {admin && (() => {
        const Icon = admin.icon;
        return (
          <Link to={dashboardPath(admin.key)} data-testid="module-card-admin"
            className="erp-card erp-card-hover group flex flex-wrap items-center gap-4 px-5 py-4" style={{ "--mod-border": admin.theme.border }}>
            <span className="w-12 h-12 rounded-xl flex items-center justify-center text-white shrink-0" style={{ background: admin.theme.bar }}><Icon size={22} /></span>
            <div className="flex-1 min-w-[200px]">
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-bold tracking-tight text-slate-900">{admin.label}</h2>
                {last === admin.key && <span className="text-[10px] font-bold uppercase tracking-wider bg-slate-100 text-slate-600 rounded-full px-2 py-0.5" data-testid="module-last-used-admin">Last used</span>}
              </div>
              <p className="text-[13px] text-slate-600">{admin.tagline}</p>
            </div>
            <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-700 group-hover:text-blue-600 transition-colors">
              Open <ArrowRight size={16} className="transition-transform duration-200 group-hover:translate-x-1" />
            </span>
          </Link>
        );
      })()}

      {quick.length > 0 && (
        <section data-testid="erp-home-quick-actions">
          <div className="flex items-center gap-2 mb-3">
            <Zap size={16} className="text-blue-600" />
            <h2 className="text-lg font-bold tracking-tight text-slate-900">Quick Actions</h2>
          </div>
          <div className="flex flex-wrap gap-3">
            {quick.map((q) => {
              const Icon = q.icon;
              const badge = q.badge ? stats.finance?.stat?.value : 0;
              return (
                <button key={q.item.id} type="button" onClick={() => open(q.item.to, q.m.key)} data-testid={`home-quick-${q.item.id}`}
                  className="erp-card erp-card-hover relative inline-flex items-center gap-2.5 px-4 py-3 text-sm font-semibold text-slate-800" style={{ "--mod-border": q.m.theme.border }}>
                  <span className="w-8 h-8 rounded-lg flex items-center justify-center" style={{ background: q.m.theme.soft, color: q.m.theme.primary }}><Icon size={16} /></span>
                  {q.label}
                  {badge > 0 && (
                    <span className="absolute -top-2 -right-2 min-w-[20px] h-5 px-1.5 rounded-full bg-red-500 text-white text-[10px] font-bold inline-flex items-center justify-center" data-testid="home-quick-badge">
                      {badge > 99 ? "99+" : badge}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </section>
      )}

      {recent.length > 0 && (
        <section data-testid="erp-home-recent">
          <div className="flex items-center gap-2 mb-3">
            <Clock size={16} className="text-slate-500" />
            <h2 className="text-lg font-bold tracking-tight text-slate-900">Recently Opened</h2>
          </div>
          <div className="flex flex-wrap gap-2">
            {recent.map((r) => (
              <button key={`${r.module}-${r.to}`} type="button" onClick={() => open(r.to, r.module)} data-testid={`home-recent-${r.to}`}
                className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[13px] font-medium text-slate-700 hover:border-slate-300 hover:bg-slate-50 transition-colors">
                <span className="w-2 h-2 rounded-full" style={{ background: r.m.theme.primary }} />
                {r.label}
                <span className="text-[11px] text-slate-400">· {r.m.label}</span>
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
