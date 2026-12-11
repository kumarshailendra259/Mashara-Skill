import { useEffect, useMemo } from "react";
import { useLocation } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { usePerm } from "@/context/PermissionContext";
import { visibleModules, bestMatch, dashboardPath } from "@/erp/registry";

const lastKey = (uid) => `erp_last_module_${uid || "anon"}`;

export function readLastModule(uid) {
  try { return localStorage.getItem(lastKey(uid)) || null; } catch { return null; }
}

export function rememberModule(uid, key) {
  try { localStorage.setItem(lastKey(uid), key); } catch { /* ignore */ }
}

// Resolves the authorised modules, the module that owns the current URL and the active sidebar item.
export function useErpNav() {
  const { user, isSuperAdmin } = useAuth();
  const { can, loading } = usePerm();
  const { pathname, search } = useLocation();
  const uid = user?.id;

  const modules = useMemo(() => visibleModules(user?.role, can, isSuperAdmin), [user?.role, can, isSuperAdmin]);

  const resolved = useMemo(() => {
    if (pathname === "/") return { module: null, item: null, isDashboard: false };
    const dash = pathname.match(/^\/m\/([a-z]+)\/?$/);
    if (dash) return { module: modules.find((m) => m.key === dash[1]) || null, item: null, isDashboard: true };
    const last = readLastModule(uid);
    const hits = modules.map((m) => ({ module: m, hit: bestMatch(m, pathname, search) })).filter((x) => x.hit);
    if (!hits.length) return { module: modules.find((m) => m.key === last) || null, item: null, isDashboard: false };
    const pick = hits.find((x) => x.module.key === last) || hits.reduce((a, b) => (b.hit.score > a.hit.score ? b : a));
    return { module: pick.module, item: pick.hit.item, isDashboard: false };
  }, [modules, pathname, search, uid]);

  const activeKey = resolved.module?.key;
  useEffect(() => {
    if (!activeKey) return;
    try { localStorage.setItem(lastKey(uid), activeKey); } catch { /* ignore */ }
  }, [activeKey, uid]);

  const breadcrumb = useMemo(() => {
    const m = resolved.module;
    if (!m) return [];
    const trail = [{ label: m.label, to: dashboardPath(m.key) }];
    if (resolved.isDashboard) trail.push({ label: "Dashboard" });
    else if (resolved.item) {
      if (resolved.item.category?.label) trail.push({ label: resolved.item.category.label });
      trail.push({ label: resolved.item.label });
    }
    return trail;
  }, [resolved]);

  return { modules, ...resolved, breadcrumb, loading };
}
