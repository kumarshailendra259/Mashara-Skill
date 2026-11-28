import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { AlertTriangle } from "lucide-react";

const PORTALS = [["sidh", "SIDH"], ["sankalp", "Sankalp"], ["jsdms", "JSDMS"]];

// Loads the portal status of every batch the current user is allowed to see.
export function usePortalBatchStatus() {
  const [map, setMap] = useState({});
  useEffect(() => {
    api.get("/portal-sync/batch-status").then((r) => setMap(r.data || {})).catch(() => setMap({}));
  }, []);
  return map;
}

export function PortalStatusHeaders() {
  return (
    <>
      {PORTALS.map(([k, label]) => <th key={k}>{label} Status</th>)}
      <th>Last Synced</th>
    </>
  );
}

const when = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");

export function PortalStatusCells({ status, batchId }) {
  const s = status || {};
  const last = PORTALS.map(([k]) => s[k]?.last_synced).filter(Boolean).sort().pop();
  const reasons = PORTALS.flatMap(([k, label]) => (s[k]?.reasons || []).map((r) => `${label}: ${r}`));
  return (
    <>
      {PORTALS.map(([k, label]) => {
        const p = s[k];
        if (!p) return <td key={k} data-testid={`portal-status-${k}-${batchId}`}><span className="text-[var(--muted)] text-[10px]">Not linked</span></td>;
        const tip = [`${label} ID ${p.ext_id}`, p.portal_enrolled != null ? `Enrolled on portal: ${p.portal_enrolled}` : "",
          p.portal_completed != null ? `Completed on portal: ${p.portal_completed}` : "",
          p.portal_attendance_pct != null ? `Portal attendance: ${p.portal_attendance_pct}%` : ""].filter(Boolean).join("\n");
        return (
          <td key={k} data-testid={`portal-status-${k}-${batchId}`}>
            <span title={tip} className={`inline-flex items-center px-1.5 py-0.5 text-[10px] font-bold uppercase border ${p.differs ? "bg-amber-50 text-amber-900 border-amber-300" : "bg-emerald-50 text-emerald-800 border-emerald-300"}`}>
              {p.status}
            </span>
          </td>
        );
      })}
      <td data-testid={`portal-last-synced-${batchId}`}>
        <span className="text-[11px]">{when(last)}</span>
        {reasons.length > 0 && (
          <span title={reasons.join("\n")} className="ml-1.5 inline-flex items-center gap-1 px-1.5 py-0.5 text-[9px] font-bold uppercase bg-amber-100 border border-amber-300 text-amber-900" data-testid={`portal-differs-${batchId}`}>
            <AlertTriangle size={9} /> Differs
          </span>
        )}
      </td>
    </>
  );
}
