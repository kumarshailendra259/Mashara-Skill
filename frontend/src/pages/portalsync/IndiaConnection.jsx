import React, { useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Globe2, Loader2 } from "lucide-react";

const portalLine = (p) => {
  if (p.reachable) return `opens ${p.via === "india" ? `through India connection ${p.connection || 1}` : "directly from this server"}${p.refused ? " (the India connection service does not allow this site)" : ""}`;
  if (p.refused) return "does not open — the India connection service refuses this government (.gov.in) site, and the portal accepts Indian connections only";
  return `does not open${p.detail ? ` — ${p.detail}` : ""}`;
};

// Shows which internet route the background browser uses for each portal (some portals only open from India).
export function IndiaConnection({ on }) {
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);

  const check = async () => {
    setBusy(true);
    try { setRes((await api.get("/portal-sync/india-connection")).data); }
    catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const portals = res?.portals || [];
  return (
    <div className={`border-l-4 p-3 text-xs flex flex-wrap items-center gap-2 ${on ? "border-emerald-500 bg-emerald-50" : "border-amber-500 bg-amber-50"}`} data-testid="ps-india-connection">
      <Globe2 size={14} className={on ? "text-emerald-700" : "text-amber-700"} />
      <span className="flex-1 min-w-[240px]" data-testid="ps-india-connection-text">
        <b>India connection: {on ? "On" : "Off"}.</b>{" "}
        {on ? "The background browser opens each portal through the first India connection that allows it. A site that no connection allows is opened directly from this server instead."
          : "Sankalp and JSDMS accept Indian connections only, and Mashara's browser runs on a server outside India. Until an India connection is turned on they do not open here — use 'Upload report' instead."}
      </span>
      <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 bg-white" onClick={check} disabled={busy} data-testid="ps-india-connection-check">
        {busy && <Loader2 size={12} className="animate-spin" />} Check connection
      </Button>
      {res && (
        <div className="basis-full space-y-1" data-testid="ps-india-connection-result">
          {(res.connections || []).map((c) => (
            <div key={c.n} className={c.working && !c.unstable ? "text-emerald-800" : "text-red-700"} data-testid={`ps-india-connection-exit-${c.n}`}>
              {c.working
                ? `India connection ${c.n} exits at ${[c.city, c.country].filter(Boolean).join(", ") || "an unknown place"}${c.org ? ` (${c.org})` : ""}.${c.unstable ? " It is unstable — it refused some requests." : ""}`
                : `India connection ${c.n} did not respond. Check the address, user name and password given by the proxy service.`}
            </div>
          ))}
          {portals.map((p) => (
            <div key={p.portal} className={p.reachable ? "text-emerald-800" : "text-red-700"} data-testid={`ps-india-connection-portal-${p.portal}`}>
              <b>{p.label}</b> {portalLine(p)}.
            </div>
          ))}
          {!res.sidh_admin_ok && (
            <div className="text-amber-800" data-testid="ps-india-connection-sidh-admin">
              SIDH admin screens (admin.skillindiadigital.gov.in) are sending an empty page from SIDH's own servers right now, so they may stay blank after login.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
