import React, { useRef, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  Plug, Unplug, RefreshCw, Activity, Upload, Pencil, Trash2, Plus, Globe, WifiOff, Clock, CalendarClock,
  MonitorPlay, Check, X, Loader2, ListChecks,
} from "lucide-react";
import { ACCOUNT_STATUS, COUNTER_LABELS, RUN_STATUS, fmtWhen, pill } from "./status";

const INTERVALS = [1, 3, 6, 12, 24];

function Counters({ counters, testid }) {
  if (!counters) return null;
  return (
    <div className="grid grid-cols-3 gap-1" data-testid={testid}>
      {COUNTER_LABELS.map(([k, label]) => (
        <div key={k} className="border border-[var(--border)] px-1.5 py-1 bg-white">
          <div className="text-[9px] uppercase tracking-wide text-[var(--muted)]">{label}</div>
          <div className="text-sm font-bold tabular-nums" data-testid={`${testid}-${k}`}>{counters[k] ?? 0}</div>
        </div>
      ))}
    </div>
  );
}

function AccountBlock({ a, names, reload, onEdit, onOpenLive, onNeedColumns }) {
  const [busy, setBusy] = useState("");
  const [confirm, setConfirm] = useState(null);
  const [custom, setCustom] = useState(!INTERVALS.includes(a.interval_hours || 6));
  const [recipes, setRecipes] = useState(null);
  const fileRef = useRef(null);
  const st = ACCOUNT_STATUS[a.status] || ACCOUNT_STATUS.awaiting_login;
  const run = a.last_run;
  const active = run && ["queued", "running"].includes(run.status);

  const call = async (key, fn, okMsg) => {
    setBusy(key);
    try { const r = await fn(); if (okMsg) toast.success(typeof okMsg === "function" ? okMsg(r) : okMsg); await reload(); return r; }
    catch (e) { toast.error(formatError(e)); return null; } finally { setBusy(""); }
  };

  const connect = () => call("connect", async () => {
    const r = await api.post(`/portal-sync/accounts/${a.id}/connect`);
    onOpenLive(r.data.session_id, a);
  });
  const test = () => call("test", () => api.post(`/portal-sync/accounts/${a.id}/test`), (r) => r.data.message);
  const sync = () => call("sync", () => api.post(`/portal-sync/accounts/${a.id}/sync`), "Sync started");
  const setAuto = (enabled, hours) => call("auto", () => api.put(`/portal-sync/accounts/${a.id}/auto-sync`, { enabled, interval_hours: hours }));
  const upload = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const r = await call("upload", () => api.post(`/portal-sync/accounts/${a.id}/upload`, fd, { headers: { "Content-Type": "multipart/form-data" } }));
    if (!r) return;
    const c = r.data.run.counters;
    if (r.data.result.needs_mapping) { toast.message("Some columns were not recognised. Match them to continue."); onNeedColumns(r.data.result.import_id); }
    else toast.success(`Report read: ${c.new} new, ${c.updated} updated, ${c.duplicate} unchanged. Open Review to check.`);
  };
  const loadRecipes = async () => {
    try { setRecipes((await api.get(`/portal-sync/accounts/${a.id}/recipes`)).data); } catch (e) { toast.error(formatError(e)); }
  };

  const mapping = [names.company[a.company_id], names.center[a.center_id] || "All centers", names.project[a.project_id]].filter(Boolean).join(" · ");

  return (
    <div className="border border-[var(--border)] bg-slate-50/60 p-3 space-y-2.5" data-testid={`ps-account-${a.id}`}>
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <div className="font-semibold text-sm truncate" data-testid={`ps-account-label-${a.id}`}>{a.label}</div>
          <div className="text-[11px] text-[var(--muted)] truncate">{a.login_id_hint}{a.account_type ? ` · ${a.account_type}` : ""}</div>
          <div className="text-[11px] text-[var(--muted)] truncate" title={mapping}>{mapping}</div>
        </div>
        <span className={`${pill} ${st.cls}`} data-testid={`ps-account-status-${a.id}`}><span className={`w-1.5 h-1.5 rounded-full ${st.dot}`} />{st.label}</span>
      </div>

      {a.reachable === false && (
        <div className="text-[11px] border border-red-200 bg-red-50 text-red-800 p-2 flex gap-1.5" data-testid={`ps-account-unreachable-${a.id}`}>
          <WifiOff size={13} className="shrink-0 mt-0.5" /> {a.reach_detail || "This portal cannot be reached from the server."}
        </div>
      )}
      {a.state_message && <div className="text-[11px] border border-amber-200 bg-amber-50 text-amber-900 p-2" data-testid={`ps-account-message-${a.id}`}>{a.state_message}</div>}

      {active && (
        <div className="text-[11px] border border-blue-200 bg-blue-50 text-blue-900 p-2 flex items-center gap-1.5" data-testid={`ps-account-progress-${a.id}`}>
          <Loader2 size={12} className="animate-spin shrink-0" /> {run.progress?.message || "Working…"}
        </div>
      )}
      {run && (
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-[10px] text-[var(--muted)]">
            <span>Last run {fmtWhen(run.started_at)}</span>
            <span className={`${pill} ${(RUN_STATUS[run.status] || RUN_STATUS.queued).cls}`}>{(RUN_STATUS[run.status] || { label: run.status }).label}</span>
          </div>
          <Counters counters={run.counters} testid={`ps-account-counters-${a.id}`} />
        </div>
      )}

      <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
        <div><span className="text-[var(--muted)]">Last successful sync</span><div className="font-semibold" data-testid={`ps-account-last-success-${a.id}`}>{fmtWhen(a.last_success_at)}</div></div>
        <div><span className="text-[var(--muted)]">Next scheduled sync</span><div className="font-semibold" data-testid={`ps-account-next-${a.id}`}>{a.auto_sync && a.status !== "session_expired" && a.status !== "awaiting_login" ? fmtWhen(a.next_sync_at) : a.auto_sync ? "Paused until reconnected" : "Auto sync off"}</div></div>
      </div>

      <div className="flex flex-wrap items-center gap-2 border-t border-[var(--border)] pt-2">
        <label className="flex items-center gap-1.5 text-[11px] font-semibold">
          <Switch checked={!!a.auto_sync} disabled={busy === "auto"} onCheckedChange={(v) => setAuto(v, a.interval_hours || 6)} data-testid={`ps-account-auto-${a.id}`} /> Auto sync
        </label>
        {a.auto_sync && (
          <>
            <Select value={custom ? "custom" : String(a.interval_hours || 6)} onValueChange={(v) => { if (v === "custom") setCustom(true); else { setCustom(false); setAuto(true, Number(v)); } }}>
              <SelectTrigger className="rounded-none h-7 w-[124px] text-[11px]" data-testid={`ps-account-interval-${a.id}`}><SelectValue /></SelectTrigger>
              <SelectContent>
                {INTERVALS.map((h) => <SelectItem key={h} value={String(h)}>Every {h} hour{h > 1 ? "s" : ""}</SelectItem>)}
                <SelectItem value="custom">Custom…</SelectItem>
              </SelectContent>
            </Select>
            {custom && (
              <span className="flex items-center gap-1 text-[11px]">
                every
                <Input type="number" min={1} max={168} defaultValue={a.interval_hours || 6} className="rounded-none h-7 w-16 text-[11px]" data-testid={`ps-account-interval-custom-${a.id}`}
                  onBlur={(e) => { const n = Math.min(168, Math.max(1, Number(e.target.value) || 6)); if (n !== a.interval_hours) setAuto(true, n); }} />
                hours
              </span>
            )}
          </>
        )}
      </div>

      <div className="flex flex-wrap gap-1.5">
        {a.status === "awaiting_login" && <Button size="sm" className="brand-btn rounded-none h-7 gap-1 text-[11px]" disabled={!!busy} onClick={connect} data-testid={`ps-account-connect-${a.id}`}><Plug size={12} /> Connect</Button>}
        {a.status === "session_expired" && <Button size="sm" className="rounded-none h-7 gap-1 text-[11px] bg-amber-600 hover:bg-amber-700 text-white" disabled={!!busy} onClick={connect} data-testid={`ps-account-reconnect-${a.id}`}><Plug size={12} /> Reconnect</Button>}
        {!["awaiting_login", "session_expired"].includes(a.status) && (
          <>
            <Button size="sm" className="brand-btn rounded-none h-7 gap-1 text-[11px]" disabled={!!busy || a.status === "syncing"} onClick={sync} data-testid={`ps-account-sync-${a.id}`}><RefreshCw size={12} className={a.status === "syncing" ? "animate-spin" : ""} /> Sync Now</Button>
            <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-[11px]" disabled={!!busy || a.status === "syncing"} onClick={connect} data-testid={`ps-account-open-${a.id}`}><MonitorPlay size={12} /> Open portal window</Button>
            <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-[11px]" disabled={!!busy} onClick={() => setConfirm("disconnect")} data-testid={`ps-account-disconnect-${a.id}`}><Unplug size={12} /> Disconnect</Button>
          </>
        )}
        <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-[11px]" disabled={!!busy} onClick={test} data-testid={`ps-account-test-${a.id}`}>{busy === "test" ? <Loader2 size={12} className="animate-spin" /> : <Activity size={12} />} Test Connection</Button>
        <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-[11px]" disabled={!!busy} onClick={() => fileRef.current?.click()} data-testid={`ps-account-upload-${a.id}`}>{busy === "upload" ? <Loader2 size={12} className="animate-spin" /> : <Upload size={12} />} Upload report</Button>
        <input ref={fileRef} type="file" accept=".xlsx,.xls,.csv,.html,.htm" className="hidden" onChange={upload} data-testid={`ps-account-upload-input-${a.id}`} />
        <Button size="sm" variant="ghost" className="rounded-none h-7 gap-1 text-[11px]" onClick={() => { if (recipes) setRecipes(null); else loadRecipes(); }} data-testid={`ps-account-screens-${a.id}`}><ListChecks size={12} /> Report screens ({a.recipe_types?.length || 0})</Button>
        <Button size="icon" variant="ghost" className="h-7 w-7 rounded-none" onClick={() => onEdit(a)} title="Edit account" data-testid={`ps-account-edit-${a.id}`}><Pencil size={12} /></Button>
        <Button size="icon" variant="ghost" className="h-7 w-7 rounded-none hover:text-red-700" onClick={() => setConfirm("remove")} title="Remove account" data-testid={`ps-account-remove-${a.id}`}><Trash2 size={12} /></Button>
      </div>

      {recipes && (
        <div className="border border-[var(--border)] bg-white p-2 text-[11px] space-y-1" data-testid={`ps-account-recipes-${a.id}`}>
          {recipes.length === 0 && <div className="text-[var(--muted)]">No report screen is set up yet. Open the portal window, go to a report and choose “Read this screen” with “Repeat on every sync” ticked.</div>}
          {recipes.map((r) => (
            <div key={r.id} className="flex items-center gap-2">
              <span className="font-semibold capitalize">{r.data_type}</span>
              <span className="text-[var(--muted)] truncate flex-1" title={r.screen_url}>{r.kind === "download" ? "Report download" : "Table on screen"} · {r.steps ? `${r.steps} recorded step(s)` : "direct address"}</span>
              <button className="text-red-700 hover:underline" data-testid={`ps-recipe-remove-${r.id}`}
                onClick={async () => { try { await api.delete(`/portal-sync/recipes/${r.id}`); await loadRecipes(); await reload(); } catch (e) { toast.error(formatError(e)); } }}>Remove</button>
            </div>
          ))}
        </div>
      )}

      <AlertDialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}>
        <AlertDialogContent data-testid="ps-account-confirm">
          <AlertDialogHeader>
            <AlertDialogTitle>{confirm === "remove" ? "Remove this portal account?" : "Disconnect this account?"}</AlertDialogTitle>
            <AlertDialogDescription>
              {confirm === "remove"
                ? "The saved login, password and session are erased. Records already fetched and the audit log are kept."
                : "The saved portal session is erased. You will need to log in again (CAPTCHA / OTP) to sync."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="ps-account-confirm-cancel">Cancel</AlertDialogCancel>
            <AlertDialogAction data-testid="ps-account-confirm-ok"
              onClick={() => (confirm === "remove"
                ? call("remove", () => api.delete(`/portal-sync/accounts/${a.id}`), "Account removed")
                : call("disconnect", () => api.post(`/portal-sync/accounts/${a.id}/disconnect`), "Disconnected"))}>
              {confirm === "remove" ? "Remove" : "Disconnect"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

export function PortalCard({ portal, names, canEditUrl, reload, onAdd, onEdit, onOpenLive, onNeedColumns }) {
  const [editUrl, setEditUrl] = useState(null);
  const [checking, setChecking] = useState(false);
  const accs = portal.accounts;
  const order = ["syncing", "failed", "session_expired", "paused", "connected", "awaiting_login"];
  const head = accs.length ? order.find((s) => accs.some((a) => a.status === s)) : "awaiting_login";
  const st = ACCOUNT_STATUS[head];

  const saveUrl = async () => {
    try { await api.put(`/portal-sync/portals/${portal.key}`, { base_url: editUrl }); toast.success("Portal address saved"); setEditUrl(null); await reload(); }
    catch (e) { toast.error(formatError(e)); }
  };
  const check = async () => {
    setChecking(true);
    try { const r = await api.post(`/portal-sync/portals/${portal.key}/check`); toast[r.data.reachable ? "success" : "error"](r.data.reachable ? "The portal can be reached from the server." : r.data.detail); await reload(); }
    catch (e) { toast.error(formatError(e)); } finally { setChecking(false); }
  };

  return (
    <section className="swiss-card flex flex-col" data-testid={`ps-card-${portal.key}`}>
      <div className="p-4 border-b border-[var(--border)]">
        <div className="flex items-start gap-3">
          <div className="flex-1 min-w-0">
            <h2 className="font-heading text-2xl font-bold tracking-tight leading-none">{portal.label}</h2>
            <div className="text-xs text-[var(--muted)] mt-1">{portal.name}</div>
          </div>
          <span className={`${pill} ${st.cls}`} data-testid={`ps-card-status-${portal.key}`}><span className={`w-1.5 h-1.5 rounded-full ${st.dot}`} />{st.label}</span>
        </div>

        <div className="mt-3 flex items-center gap-1.5 text-[11px]">
          <Globe size={12} className="text-[var(--muted)] shrink-0" />
          {editUrl === null ? (
            <>
              <span className="font-mono truncate flex-1" title={portal.base_url} data-testid={`ps-card-url-${portal.key}`}>{portal.base_url}</span>
              {canEditUrl && <button className="text-[var(--brand)] hover:underline" onClick={() => setEditUrl(portal.base_url)} data-testid={`ps-card-url-edit-${portal.key}`}>Change</button>}
            </>
          ) : (
            <>
              <Input value={editUrl} onChange={(e) => setEditUrl(e.target.value)} className="rounded-none h-7 text-[11px] font-mono" data-testid={`ps-card-url-input-${portal.key}`} />
              <Button size="icon" className="brand-btn h-7 w-7 rounded-none shrink-0" onClick={saveUrl} data-testid={`ps-card-url-save-${portal.key}`}><Check size={12} /></Button>
              <Button size="icon" variant="outline" className="h-7 w-7 rounded-none shrink-0" onClick={() => setEditUrl(null)} data-testid={`ps-card-url-cancel-${portal.key}`}><X size={12} /></Button>
            </>
          )}
        </div>

        <div className="mt-2 flex items-center gap-2 text-[11px]" data-testid={`ps-card-reach-${portal.key}`}>
          {portal.reachable === true && <span className="text-emerald-700 font-semibold">Reachable from the server</span>}
          {portal.reachable === false && <span className="text-red-700 font-semibold flex items-center gap-1"><WifiOff size={12} /> Not reachable from the server</span>}
          {portal.reachable == null && <span className="text-[var(--muted)]">Not checked yet</span>}
          <button className="text-[var(--brand)] hover:underline ml-auto" disabled={checking} onClick={check} data-testid={`ps-card-check-${portal.key}`}>{checking ? "Checking…" : "Check now"}</button>
        </div>
        {portal.reachable === false && (
          <div className="mt-2 text-[11px] border border-red-200 bg-red-50 text-red-800 p-2" data-testid={`ps-card-unreachable-${portal.key}`}>
            {portal.reach_detail} Nothing is fetched while the portal cannot be reached. Download the Excel / CSV report from the portal yourself and use “Upload report” on the account below.
          </div>
        )}

        <div className="mt-3 grid grid-cols-2 gap-2 text-[11px]">
          <div className="border border-[var(--border)] p-2"><div className="text-[var(--muted)] flex items-center gap-1"><Clock size={11} /> Last successful sync</div><div className="font-bold text-sm" data-testid={`ps-card-last-${portal.key}`}>{fmtWhen(portal.last_success_at)}</div></div>
          <div className="border border-[var(--border)] p-2"><div className="text-[var(--muted)] flex items-center gap-1"><CalendarClock size={11} /> Next scheduled sync</div><div className="font-bold text-sm" data-testid={`ps-card-next-${portal.key}`}>{fmtWhen(portal.next_sync_at)}</div></div>
        </div>
      </div>

      <div className="p-4 space-y-3 flex-1">
        {accs.length === 0 && (
          <div className="text-xs text-[var(--muted)] border border-dashed border-[var(--border)] p-4 text-center" data-testid={`ps-card-empty-${portal.key}`}>
            No account added yet. Nothing is fetched from {portal.label} until an account is added and a person completes the login.
          </div>
        )}
        {accs.map((a) => <AccountBlock key={a.id} a={a} names={names} reload={reload} onEdit={onEdit} onOpenLive={onOpenLive} onNeedColumns={onNeedColumns} />)}
        <Button variant="outline" className="w-full rounded-none gap-1 text-xs" onClick={() => onAdd(portal.key)} data-testid={`ps-card-add-${portal.key}`}><Plus size={13} /> Add Portal Account</Button>
      </div>
    </section>
  );
}
