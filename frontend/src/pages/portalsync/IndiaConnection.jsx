import React, { useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Globe2, Loader2 } from "lucide-react";

// Shows whether the background browser goes through an India internet connection (some portals only open from India).
export function IndiaConnection({ on }) {
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);

  const check = async () => {
    setBusy(true);
    try { setRes((await api.get("/portal-sync/india-connection")).data); }
    catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  const ok = res?.working && res.country === "IN" && res.sidh_admin_ok;
  return (
    <div className={`border-l-4 p-3 text-xs flex flex-wrap items-center gap-2 ${on ? "border-emerald-500 bg-emerald-50" : "border-amber-500 bg-amber-50"}`} data-testid="ps-india-connection">
      <Globe2 size={14} className={on ? "text-emerald-700" : "text-amber-700"} />
      <span className="flex-1 min-w-[240px]" data-testid="ps-india-connection-text">
        <b>India connection: {on ? "On" : "Off"}.</b>{" "}
        {on ? "The background browser opens portals through the India connection. The SIDH admin portal only opens through a home/mobile-type (residential) Indian connection."
          : "The SIDH admin portal, Sankalp and JSDMS do not open from server (cloud) internet connections, and Mashara's browser runs on a server. Until a home/mobile-type India connection is turned on, their screens stay empty here — use 'Upload report' instead."}
      </span>
      <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 bg-white" onClick={check} disabled={busy} data-testid="ps-india-connection-check">
        {busy && <Loader2 size={12} className="animate-spin" />} Check connection
      </Button>
      {res && (
        <div className={`basis-full ${ok && !res.unstable ? "text-emerald-800" : "text-red-700"}`} data-testid="ps-india-connection-result">
          {res.working
            ? `Portals see this server as ${[res.city, res.country].filter(Boolean).join(", ") || "an unknown place"}${res.org ? ` (${res.org})` : ""}. SIDH admin portal ${res.sidh_admin_ok ? "opens" : "does not open"} from here.${res.unstable ? " The connection is unstable — it refused some requests." : ""}`
            : res.detail}
        </div>
      )}
    </div>
  );
}
