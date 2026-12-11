import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { ShieldCheck, Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import Seo from "@/components/Seo";
import { api, formatError } from "@/lib/api";

export default function AcceptInvite() {
  const { token } = useParams();
  const navigate = useNavigate();
  const [info, setInfo] = useState(null);
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try { setInfo((await api.get(`/auth/invite/${token}`)).data); }
      catch (e) {
        const offline = !e?.response;
        setInfo({
          valid: false,
          reason: offline
            ? "Server se connect nahi ho paya. Internet check karke page reload kijiye — link abhi bhi valid hai."
            : formatError(e),
          retry: offline,
        });
      }
    })();
  }, [token]);

  const submit = async (e) => {
    e.preventDefault();
    if (pw.length < 8) return toast.error("Password must be at least 8 characters");
    if (pw !== pw2) return toast.error("Both passwords must match");
    setBusy(true);
    try {
      await api.post("/auth/invite/accept", { token, password: pw });
      toast.success("Password set — please sign in");
      navigate("/login", { replace: true });
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg)] p-6" data-testid="accept-invite-page">
      <Seo title="Set Your Password · Mashara Finance ERP Invitation" description="Accept your Mashara Finance ERP invitation and set a password for your company administrator account." path="/invite" noindex />
      <div className="swiss-card w-full max-w-md space-y-5 p-8">
        <div className="border-l-2 border-[var(--brand)] pl-3">
          <div className="overline text-[var(--brand)]">Mashara Finance ERP</div>
          <div className="font-heading text-base font-bold tracking-tight">Account invitation</div>
        </div>

        {!info && <div className="overline py-8 text-center text-[var(--muted)]">Checking invitation…</div>}

        {info && !info.valid && (
          <div className="space-y-3" data-testid="invite-invalid">
            <div className="border border-red-300 bg-red-50 p-3 text-sm text-red-800">{info.reason || "This invitation link is no longer valid."}</div>
            {info.retry && (
              <Button onClick={() => window.location.reload()} className="brand-btn w-full rounded-none" data-testid="invite-retry">Try again</Button>
            )}
            <Button variant="outline" onClick={() => navigate("/login")} className="w-full rounded-none">Go to sign in</Button>
          </div>
        )}

        {info?.valid && (
          <form onSubmit={submit} className="space-y-4" data-testid="invite-form">
            <h1 className="font-heading text-2xl font-black tracking-tight">Set your password</h1>
            <div className="border border-[var(--border)] bg-slate-50 p-3 text-xs">
              <div><span className="text-slate-500">Name:</span> <b>{info.name}</b></div>
              <div><span className="text-slate-500">Email:</span> <b>{info.email}</b></div>
              {info.company_name && <div><span className="text-slate-500">Company:</span> <b>{info.company_name}</b></div>}
            </div>
            <div>
              <Label className="overline">New password</Label>
              <Input type="password" value={pw} onChange={(e) => setPw(e.target.value)} className="rounded-none" placeholder="At least 8 characters" data-testid="invite-password" />
            </div>
            <div>
              <Label className="overline">Confirm password</Label>
              <Input type="password" value={pw2} onChange={(e) => setPw2(e.target.value)} className="rounded-none" data-testid="invite-password2" />
            </div>
            <Button type="submit" disabled={busy} className="brand-btn w-full rounded-none gap-1" data-testid="invite-submit">
              {busy ? "Saving…" : <><ShieldCheck size={15} /> Set password & continue</>}
            </Button>
            <div className="flex items-center gap-1 text-[11px] text-[var(--muted)]"><Lock size={11} /> This link works once and expires in 7 days.</div>
          </form>
        )}
      </div>
    </div>
  );
}
