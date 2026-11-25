import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { MessageSquare } from "lucide-react";

// Compact per-request WhatsApp indicator. Lazy-fetches the approval-notification
// log for a request and shows whether a message went out, was skipped, or failed.
export const WaSentBadge = ({ requestId }) => {
  const [s, setS] = useState(null);
  useEffect(() => {
    let on = true;
    if (!requestId) return undefined;
    api
      .get(`/notifications/for-request?event_id=${encodeURIComponent(requestId)}`)
      .then((r) => { if (on) setS(r.data); })
      .catch(() => {});
    return () => { on = false; };
  }, [requestId]);

  if (!s || s.total === 0) return null;
  const ok = s.sent > 0;
  return (
    <span
      data-testid={`wa-badge-${requestId}`}
      title={`WhatsApp — ${s.sent} sent · ${s.skipped} skipped · ${s.failed} failed`}
      className={`inline-flex items-center gap-1 ${ok ? "text-emerald-700" : "text-amber-700"}`}
    >
      <MessageSquare size={12} />
      {ok ? `WhatsApp sent${s.sent > 1 ? ` ×${s.sent}` : ""}` : "WhatsApp not sent"}
    </span>
  );
};

export default WaSentBadge;
