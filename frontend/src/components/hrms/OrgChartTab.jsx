import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { ChevronDown, ChevronRight, Network, RefreshCw, Users } from "lucide-react";
import { toast } from "sonner";

// Tree flattened into rows (expand state kept in a Set) — no recursive component.
const flattenDepts = (roots, expanded) => {
  const out = [];
  const stack = [...roots].reverse().map((n) => ({ node: n, depth: 0 }));
  while (stack.length) {
    const { node, depth } = stack.pop();
    const open = expanded.has(node.id);
    out.push({ node, depth, open });
    if (open) {
      const kids = [...(node.children || [])].reverse();
      kids.forEach((k) => stack.push({ node: k, depth: depth + 1 }));
    }
  }
  return out;
};

const DeptRow = ({ node, depth, open, onToggle }) => {
  const hasChildren = (node.children?.length || 0) > 0 || (node.designations?.length || 0) > 0;
  return (
    <div data-testid={`org-node-${node.id}`}>
      <div className="flex items-center gap-2 py-1.5" style={{ paddingLeft: depth * 22 }}>
        <button type="button" onClick={() => onToggle(node.id)}
          className={`h-5 w-5 flex items-center justify-center rounded ${hasChildren ? "hover:bg-[var(--mod-soft)]" : "opacity-0"}`}
          disabled={!hasChildren} data-testid={`org-toggle-${node.id}`}>
          {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
        <span className="h-2 w-2 rounded-full" style={{ background: node.active === false ? "#cbd5e1" : "var(--mod)" }} />
        <span className="font-medium text-sm">{node.name}</span>
        <span className="font-mono text-[11px] text-[var(--muted)]">{node.code}</span>
        {node.head_name && <span className="text-[11px] text-[var(--muted)]">· Head: {node.head_name}</span>}
        <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ background: "var(--mod-soft)", color: "var(--mod)" }}>
          {node.employee_count} employee{node.employee_count === 1 ? "" : "s"}
        </span>
      </div>
      {open && (node.designations || []).map((g) => (
        <div key={g.id} className="flex items-center gap-2 py-1 text-sm"
          style={{ paddingLeft: depth * 22 + 46 }} data-testid={`org-desig-${g.id}`}>
          <span className="h-1.5 w-1.5 rounded-full bg-slate-300" />
          <span>{g.name}</span>
          {g.grade && <span className="text-[11px] text-[var(--muted)]">· {g.grade}</span>}
          <span className="text-[11px] text-[var(--muted)]">· L{g.level}</span>
          <span className="text-[11px] text-[var(--muted)]">· {g.employee_count} emp</span>
        </div>
      ))}
    </div>
  );
};

export const OrgChartTab = ({ companyId, ready }) => {
  const [data, setData] = useState({ roots: [], designations_without_department: [] });
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState(new Set());
  const toggle = (id) => setExpanded((prev) => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });

  const load = useCallback(async () => {
    if (!ready) return;
    setLoading(true);
    try {
      const r = await api.get("/hrms/org-chart", { params: { company_id: companyId || undefined } });
      setData(r.data || { roots: [] });
      setExpanded(new Set((r.data?.roots || []).map((n) => n.id)));
    } catch (e) { toast.error(formatError(e)); }
    finally { setLoading(false); }
  }, [companyId, ready]);
  useEffect(() => { load(); }, [load]);

  const backfill = async () => {
    try {
      const r = await api.post("/hrms/org-backfill", null, { params: { company_id: companyId || undefined } });
      toast.success(`${r.data.departments_created} departments · ${r.data.designations_created} designations created · ${r.data.employees_linked} employees linked`);
      load();
    } catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-4" data-testid="org-chart-tab">
      <div className="swiss-card p-3 flex items-center justify-between flex-wrap gap-2">
        <p className="text-xs text-[var(--muted)]">
          Department → sub-department → designation, with live employee counts from the staff records.
        </p>
        <div className="flex gap-2">
          <Button variant="outline" className="h-9" onClick={load} data-testid="org-chart-refresh">
            <RefreshCw size={14} /> Refresh
          </Button>
          <Button variant="outline" className="h-9" onClick={backfill} data-testid="org-backfill-btn">
            <Users size={14} /> Build from existing employees
          </Button>
        </div>
      </div>
      <div className="swiss-card p-4">
        {loading && <div className="text-sm text-[var(--muted)] py-6 text-center">Loading…</div>}
        {!loading && data.roots?.length === 0 && (
          <div className="py-10 text-center" data-testid="org-chart-empty">
            <Network size={22} className="mx-auto mb-2 opacity-40" />
            <div className="text-sm font-medium">No organisation structure yet</div>
            <div className="text-xs text-[var(--muted)]">
              Add departments, or press “Build from existing employees” to create them from the
              department / designation text already on your staff records.
            </div>
          </div>
        )}
        {!loading && flattenDepts(data.roots || [], expanded).map(({ node, depth, open }) => (
          <DeptRow key={node.id} node={node} depth={depth} open={open} onToggle={toggle} />
        ))}
        {!loading && (data.designations_without_department?.length > 0) && (
          <div className="mt-4 pt-3 border-t">
            <div className="text-[11px] uppercase tracking-wide text-[var(--muted)] mb-1">Designations without a department</div>
            {data.designations_without_department.map((g) => (
              <div key={g.id} className="text-sm py-0.5" data-testid={`org-orphan-${g.id}`}>
                • {g.name} <span className="text-[11px] text-[var(--muted)]">· {g.employee_count} emp</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default OrgChartTab;
