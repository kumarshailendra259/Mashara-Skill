import React, { useEffect, useMemo, useState } from "react";
import { api, formatError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";
import { MessageSquare, Send, RefreshCw, Phone, CheckCircle2, XCircle, Clock, Bell } from "lucide-react";

const STATUS_TONE = {
  skipped:     { cls: "bg-amber-100 text-amber-800 border-amber-300", icon: XCircle, label: "Skipped" },
  queued:      { cls: "bg-slate-100 text-slate-700 border-slate-300", icon: Clock, label: "Queued" },
  sending:     { cls: "bg-blue-100 text-blue-700 border-blue-300", icon: Clock, label: "Sending" },
  sent:        { cls: "bg-indigo-100 text-indigo-700 border-indigo-300", icon: Clock, label: "Sent" },
  delivered:   { cls: "bg-emerald-100 text-emerald-800 border-emerald-300", icon: CheckCircle2, label: "Delivered" },
  read:        { cls: "bg-emerald-100 text-emerald-800 border-emerald-300", icon: CheckCircle2, label: "Read" },
  failed:      { cls: "bg-red-100 text-red-700 border-red-300", icon: XCircle, label: "Failed" },
  undelivered: { cls: "bg-red-100 text-red-700 border-red-300", icon: XCircle, label: "Undelivered" },
};

export default function Notifications() {
  const [config, setConfig] = useState(null);
  const [form, setForm] = useState({ channel: "sms", recipient: "", body: "", event_type: "manual", content_sid: "", vars: [] });
  const [busy, setBusy] = useState(false);
  const [logs, setLogs] = useState([]);
  const [filter, setFilter] = useState("all");
  const [syncing, setSyncing] = useState(false);
  const [editingSender, setEditingSender] = useState(false);
  const [senderForm, setSenderForm] = useState({ sms_from: "", whatsapp_from: "" });
  const [savingSender, setSavingSender] = useState(false);
  const [waSet, setWaSet] = useState(null);         // approval WhatsApp automation settings
  const [waSaving, setWaSaving] = useState(false);
  const [tpl, setTpl] = useState(null);             // Twilio Content templates + event map
  const [mapForm, setMapForm] = useState({});
  const [mapSaving, setMapSaving] = useState(false);
  const [lastResult, setLastResult] = useState(null);

  const loadTemplates = async () => {
    try {
      const r = await api.get("/notifications/templates");
      setTpl(r.data);
      setMapForm(r.data.mapping || {});
    } catch { /* admin/hr only */ }
  };
  const saveMapping = async () => {
    setMapSaving(true);
    try {
      const r = await api.put("/notifications/templates", { templates: mapForm });
      setMapForm(r.data.mapping);
      toast.success("Template mapping saved — automatic WhatsApp will use these.");
    } catch (e) { toast.error(formatError(e)); }
    finally { setMapSaving(false); }
  };

  const loadApprovalSettings = async () => {
    try {
      const r = await api.get("/notifications/approval-settings");
      setWaSet(r.data);
    } catch { /* admin-only */ }
  };
  const saveApprovalSettings = async (next) => {
    setWaSet(next);           // optimistic
    setWaSaving(true);
    try {
      const r = await api.put("/notifications/approval-settings", {
        enabled: next.enabled, events: next.events,
      });
      setWaSet(r.data);
      toast.success("Approval notifications updated");
    } catch (e) { toast.error(formatError(e)); await loadApprovalSettings(); }
    finally { setWaSaving(false); }
  };
  const toggleWa = (key) => {
    if (!waSet) return;
    if (key === "enabled") return saveApprovalSettings({ ...waSet, enabled: !waSet.enabled });
    return saveApprovalSettings({ ...waSet, events: { ...waSet.events, [key]: !waSet.events[key] } });
  };

  const loadConfig = async () => {
    try {
      const r = await api.get("/notifications/config");
      setConfig(r.data);
      setSenderForm({
        sms_from: r.data.sms_override_active ? r.data.sms_from : "",
        whatsapp_from: r.data.whatsapp_override_active ? r.data.whatsapp_from : "",
      });
    } catch { /* admin-only — hide config panel for non-admin */ }
  };
  const saveSender = async () => {
    setSavingSender(true);
    try {
      await api.patch("/notifications/config", senderForm);
      toast.success("Twilio senders updated");
      setEditingSender(false);
      await loadConfig();
    } catch (e) { toast.error(formatError(e)); }
    finally { setSavingSender(false); }
  };
  const loadLogs = async () => {
    try { const r = await api.get("/notifications/logs?limit=100"); setLogs(r.data || []); }
    catch (e) { toast.error(formatError(e)); }
  };
  const syncStatus = async (silent = false) => {
    setSyncing(true);
    try {
      const r = await api.post("/notifications/sync-status");
      if (!silent && r.data.synced > 0) toast.success(`Synced ${r.data.synced} message${r.data.synced > 1 ? "s" : ""} from Twilio`);
      await loadLogs();
    } catch (e) { if (!silent) toast.error(formatError(e)); }
    finally { setSyncing(false); }
  };
  useEffect(() => {
    (async () => {
      await loadConfig();
      await loadApprovalSettings();
      await loadTemplates();
      await loadLogs();
      // Auto-sync once on mount so users see fresh Twilio status even if the
      // async delivery webhook didn't reach us (e.g. env pointing at preview).
      await syncStatus(true);
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const send = async () => {
    if (!form.recipient.trim()) { toast.error("Recipient phone required"); return; }
    if (!form.body.trim() && !form.content_sid) { toast.error("Pick a template or write a message"); return; }
    setBusy(true);
    setLastResult(null);
    try {
      const picked = (tpl?.templates || []).find((t) => t.sid === form.content_sid);
      const varCount = Object.keys(picked?.variables || {}).length;
      const payload = {
        ...form,
        body: form.body || (picked ? `[template] ${picked.name}` : ""),
        content_sid: form.channel === "whatsapp" ? (form.content_sid || null) : null,
        content_variables: varCount
          ? Object.fromEntries(Object.keys(picked.variables).map((k, i) => [k, (form.vars?.[i] || "").trim() || "-"]))
          : null,
      };
      const r = await api.post("/notifications/send", payload);
      setLastResult({ ok: true, ...r.data });
      toast.success(`Queued — ${r.data.message_sid}. Fetching real Twilio status…`);
      setForm({ ...form, body: "" });
      // Twilio needs a moment to move from queued → sent/delivered/failed.
      // Poll twice: at 2 s and 8 s for a snappy UX.
      await loadLogs();
      setTimeout(() => syncStatus(true), 2000);
      setTimeout(() => syncStatus(true), 8000);
    } catch (e) {
      const detail = e?.response?.data?.detail;
      if (detail && typeof detail === "object") setLastResult({ ok: false, ...detail });
      toast.error(formatError(e));
      await loadLogs();
    } finally { setBusy(false); }
  };

  const filtered = useMemo(
    () => filter === "all" ? logs : logs.filter((l) => l.channel === filter),
    [logs, filter],
  );

  return (
    <div className="space-y-6 p-6 max-w-6xl mx-auto" data-testid="notifications-page">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="overline">Communications</div>
          <h1 className="font-heading font-black tracking-tight text-3xl flex items-center gap-2">
            <MessageSquare size={28} className="text-[var(--brand)]" />
            SMS & WhatsApp Notifications
          </h1>
          <div className="text-sm text-[var(--muted)] mt-1">
            Send Twilio SMS / WhatsApp messages and track delivery status.
          </div>
        </div>
        <Button variant="outline" onClick={loadLogs} className="rounded-none gap-1" data-testid="btn-refresh-logs">
          <RefreshCw size={14} /> Refresh
        </Button>
        <Button onClick={() => syncStatus(false)} disabled={syncing} className="brand-btn rounded-none gap-1" data-testid="btn-sync-twilio">
          <RefreshCw size={14} className={syncing ? "animate-spin" : ""} /> {syncing ? "Syncing…" : "Sync from Twilio"}
        </Button>
      </div>

      {/* Twilio config panel — admin only */}
      {config && (
        <div className="swiss-card p-4 border-l-4 border-purple-500" data-testid="notif-config">
          <div className="flex items-start justify-between gap-3 flex-wrap">
            <div className="overline text-[10px]">Twilio Configuration</div>
            <Button
              size="sm" variant="outline"
              onClick={() => setEditingSender(!editingSender)}
              className="rounded-none h-7 text-xs"
              data-testid="btn-edit-sender"
            >
              {editingSender ? "Cancel" : "Edit Senders"}
            </Button>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs mt-2">
            <div><div className="overline text-[9px]">Status</div><div className="font-bold">{config.configured ? <span className="text-emerald-700">✓ Configured</span> : <span className="text-red-700">✗ Not Configured</span>}</div></div>
            <div>
              <div className="overline text-[9px]">SMS From {config.sms_override_active && <span className="ml-1 text-[9px] bg-indigo-100 text-indigo-800 px-1 border border-indigo-200 font-bold">DB Override</span>}</div>
              <div className="font-mono">{config.sms_from || "—"}</div>
            </div>
            <div>
              <div className="overline text-[9px]">WhatsApp From {config.whatsapp_override_active && <span className="ml-1 text-[9px] bg-indigo-100 text-indigo-800 px-1 border border-indigo-200 font-bold">DB Override</span>}</div>
              <div className="font-mono">{config.whatsapp_from || "—"}</div>
            </div>
            <div><div className="overline text-[9px]">Webhook Base</div><div className="font-mono truncate" title={config.public_base}>{config.public_base || "—"}</div></div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs mt-3 pt-3 border-t border-[var(--border)]">
            <div>
              <div className="overline text-[9px]">WhatsApp Mode</div>
              <div className="font-bold" data-testid="wa-mode">
                {config.whatsapp_mode === "production"
                  ? <span className="text-emerald-700">✓ PRODUCTION SENDER</span>
                  : config.whatsapp_mode === "sandbox"
                    ? <span className="text-red-700">✗ SANDBOX (blocked)</span>
                    : <span className="text-amber-700">Not set</span>}
              </div>
            </div>
            <div>
              <div className="overline text-[9px]">Sender Status</div>
              <div className="font-bold" data-testid="wa-sender-status">{config.sender_status || "—"}</div>
            </div>
            <div>
              <div className="overline text-[9px]">Business Name</div>
              <div data-testid="wa-sender-profile">{config.sender_profile || "—"}</div>
            </div>
            <div>
              <div className="overline text-[9px]">Twilio Account</div>
              <div className="truncate" title={config.account_name}>{config.account_name || "—"} · {config.account_status || "—"}</div>
            </div>
          </div>

          {logs.some((l) => String(l.error_code) === "63112") && (
            <div className="mt-3 p-3 border border-red-300 bg-red-50 text-xs text-red-900" data-testid="meta-blocked-alert">
              <div className="font-bold mb-1">⚠ Meta-side blocker — Twilio error 63112</div>
              Twilio ka sender <b>ONLINE</b> hai aur templates approved hain, lekin Meta is WhatsApp Business Account
              se bheja gaya har message reject kar raha hai. Twilio code 63112 ka matlab:
              <b> Meta ne WABA / Business Portfolio disable kiya hai, ya business verification abhi pending hai.</b>
              <div className="mt-1">
                Fix (Meta side, app me kuchh change nahi hoga):{" "}
                <a className="underline font-semibold" href="https://business.facebook.com/settings/security" target="_blank" rel="noreferrer">
                  Meta Business → Security Center
                </a>{" "}
                me business verification complete karein, aur WhatsApp Manager me WABA notifications check karein.
                Verification ke baad yahin se dobara send karke confirm karein.
              </div>
            </div>
          )}

          {editingSender && (
            <div className="mt-4 p-3 border border-purple-300 bg-purple-50/40" data-testid="sender-editor">
              <div className="overline text-[10px] mb-2 text-purple-900">Swap Senders (no restart needed)</div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <Label className="text-xs">SMS From (E.164)</Label>
                  <Input
                    value={senderForm.sms_from}
                    onChange={(e) => setSenderForm({ ...senderForm, sms_from: e.target.value })}
                    placeholder={`Env default: ${config.sms_from_env || "—"}`}
                    className="rounded-none font-mono"
                    data-testid="sender-sms-input"
                  />
                  <div className="text-[10px] text-purple-800 mt-1">Leave empty to use env default</div>
                </div>
                <div>
                  <Label className="text-xs">WhatsApp From (whatsapp:+E164)</Label>
                  <Input
                    value={senderForm.whatsapp_from}
                    onChange={(e) => setSenderForm({ ...senderForm, whatsapp_from: e.target.value })}
                    placeholder={`Env default: ${config.whatsapp_from_env || "—"}`}
                    className="rounded-none font-mono"
                    data-testid="sender-wa-input"
                  />
                  <div className="text-[10px] text-purple-800 mt-1">e.g. <span className="font-mono">whatsapp:+919876543210</span> (production WABA)</div>
                </div>
              </div>
              <div className="mt-3 text-[11px] text-purple-900 bg-white border border-purple-200 p-2">
                📖 <b>Production ke liye:</b> Twilio Console → Messaging → Senders → <a href="https://console.twilio.com/us1/develop/sms/senders/whatsapp-senders" target="_blank" rel="noreferrer" className="underline font-bold">WhatsApp Senders</a> pe naya WhatsApp Business Sender register karo (Meta business verification chahiye hoga). Approve hone ke baad wo number yahaan paste kar do — Sandbox se production pe swap ho jayega, zero downtime.
              </div>
              <div className="mt-3 flex justify-end gap-2">
                <Button size="sm" variant="outline" onClick={() => setEditingSender(false)} className="rounded-none">Cancel</Button>
                <Button size="sm" onClick={saveSender} disabled={savingSender} className="brand-btn rounded-none" data-testid="btn-save-sender">
                  {savingSender ? "Saving…" : "Save Senders"}
                </Button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Approval WhatsApp automation — master switch + per-event toggles (admin) */}
      {waSet && (
        <div className="swiss-card p-4 border-l-4 border-emerald-500" data-testid="wa-approval-settings">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <div className="flex items-center gap-2">
              <Bell size={16} className="text-emerald-600" />
              <div>
                <div className="overline text-[10px]">Approval WhatsApp Automation</div>
                <div className="text-xs text-[var(--muted)]">Auto-messages approvers & requesters across the approval workflow.</div>
              </div>
            </div>
            <label className="flex items-center gap-2 cursor-pointer">
              <span className={`text-xs font-bold ${waSet.enabled ? "text-emerald-700" : "text-slate-400"}`}>
                {waSet.enabled ? "ON" : "OFF"}
              </span>
              <Switch checked={waSet.enabled} disabled={waSaving} onCheckedChange={() => toggleWa("enabled")} data-testid="wa-master-switch" />
            </label>
          </div>
          <div className={`grid grid-cols-1 md:grid-cols-2 gap-2 mt-3 ${waSet.enabled ? "" : "opacity-40 pointer-events-none"}`}>
            {[
              { key: "pending", label: "New request → approver", desc: "Sent when a request is raised or reaches an approver" },
              { key: "approved", label: "Approved → requester", desc: "Sent when a request is approved" },
              { key: "rejected", label: "Rejected / sent back → requester", desc: "Sent when a request is rejected or returned" },
              { key: "completed", label: "Fully paid / completed → requester", desc: "Sent when a payment completes" },
              { key: "reminder", label: "Pending reminders", desc: "Every 3 days while pending · capped at 5" },
            ].map((e) => (
              <div key={e.key} className="flex items-start justify-between gap-3 border border-slate-200 rounded-lg px-3 py-2" data-testid={`wa-event-${e.key}`}>
                <div className="min-w-0">
                  <div className="text-sm font-medium text-slate-800">{e.label}</div>
                  <div className="text-[11px] text-[var(--muted)]">{e.desc}</div>
                </div>
                <Switch checked={!!waSet.events?.[e.key]} disabled={waSaving} onCheckedChange={() => toggleWa(e.key)} data-testid={`wa-switch-${e.key}`} />
              </div>
            ))}
          </div>
          <div className="text-[10px] text-[var(--muted)] mt-2">
            Numbers come from each person&apos;s profile mobile (missing/invalid are skipped & logged). Recipients can reply <b>STOP</b> to opt out.
          </div>
        </div>
      )}

      {/* Sandbox alert — only while the sandbox sender is still configured. */}
      {config?.whatsapp_mode === "sandbox" && (
        <div className="swiss-card p-4 border-l-4 border-red-500 bg-red-50/60" data-testid="sandbox-alert">
          <div className="flex items-start gap-3">
            <div className="bg-red-500 text-white p-2 shrink-0"><MessageSquare size={18} /></div>
            <div className="flex-1 text-sm space-y-1.5">
              <div className="font-bold text-red-900">⚠️ WhatsApp sender is still the Twilio sandbox — sending is blocked</div>
              <div className="text-red-900">
                Mashara never falls back to the sandbox number. Put your registered WhatsApp Business Sender in
                <b> Edit Senders</b> above (for example <span className="font-mono bg-white px-1 border border-red-200">whatsapp:+15558346360</span>)
                and the block clears straight away.
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Event → approved template mapping (business-initiated WhatsApp) */}
      {tpl && (
        <div className="swiss-card p-4 border-l-4 border-blue-500" data-testid="wa-template-map">
          <div className="flex items-start justify-between gap-3 flex-wrap">
            <div>
              <div className="overline text-[10px]">Approved WhatsApp Templates</div>
              <div className="text-xs text-[var(--muted)]">
                A production sender can only start a chat with an approved template, so each automatic event uses one.
              </div>
            </div>
            <Button size="sm" onClick={saveMapping} disabled={mapSaving} className="brand-btn rounded-none h-7 text-xs" data-testid="btn-save-template-map">
              {mapSaving ? "Saving…" : "Save mapping"}
            </Button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2 mt-3">
            {Object.entries(tpl.events || {}).map(([key, label]) => (
              <div key={key} className="flex items-center justify-between gap-2 border border-slate-200 px-3 py-2" data-testid={`wa-tplmap-${key}`}>
                <div className="text-sm text-slate-800 min-w-0">{label}</div>
                <select
                  value={mapForm[key] || ""}
                  onChange={(e) => setMapForm({ ...mapForm, [key]: e.target.value })}
                  className="h-7 border border-[var(--border)] text-xs px-1 max-w-[230px]"
                  data-testid={`wa-tplselect-${key}`}
                >
                  <option value="">No template (will not send)</option>
                  {(tpl.templates || []).map((t) => (
                    <option key={t.sid} value={t.sid}>{t.name} ({t.language})</option>
                  ))}
                </select>
              </div>
            ))}
          </div>
          <div className="text-[10px] text-[var(--muted)] mt-2">
            {(tpl.templates || []).length} template(s) found on this Twilio account.
            {(tpl.templates || []).some((t) => !Object.keys(t.variables || {}).length)
              && " Templates without {{1}} placeholders send fixed wording — add a variable template in Twilio's Content Builder if you want request details inside the message."}
          </div>
        </div>
      )}

      {/* Compose */}
      <div className="swiss-card p-5" data-testid="notif-compose">
        <div className="overline text-[10px] mb-3">Send a message</div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <Label className="text-xs">Channel</Label>
            <Select value={form.channel} onValueChange={(v) => setForm({ ...form, channel: v })}>
              <SelectTrigger className="rounded-none" data-testid="channel-select"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="sms">📱 SMS</SelectItem>
                <SelectItem value="whatsapp">💬 WhatsApp</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div>
            <Label className="text-xs">Recipient phone</Label>
            <Input
              value={form.recipient}
              onChange={(e) => setForm({ ...form, recipient: e.target.value })}
              placeholder="e.g. 9876543210 or +919876543210"
              className="rounded-none"
              data-testid="recipient-input"
            />
          </div>
          <div>
            <Label className="text-xs">Event tag (audit)</Label>
            <Input
              value={form.event_type}
              onChange={(e) => setForm({ ...form, event_type: e.target.value })}
              placeholder="e.g. bg_expiry, payroll_paid"
              className="rounded-none"
              data-testid="event-input"
            />
          </div>
        </div>
        <div className="mt-3">
          {form.channel === "whatsapp" && (
            <div className="mb-3 border border-blue-200 bg-blue-50/50 p-3">
              <Label className="text-xs">Approved template (needed to start a WhatsApp chat)</Label>
              <select
                value={form.content_sid || ""}
                onChange={(e) => setForm({ ...form, content_sid: e.target.value, vars: [] })}
                className="h-8 w-full border border-[var(--border)] text-xs px-2 mt-1"
                data-testid="template-select"
              >
                <option value="">No template — free text (only inside a 24-hour reply window)</option>
                {(tpl?.templates || []).map((t) => (
                  <option key={t.sid} value={t.sid}>{t.name} ({t.language})</option>
                ))}
              </select>
              {(() => {
                const picked = (tpl?.templates || []).find((t) => t.sid === form.content_sid);
                if (!picked) return null;
                const keys = Object.keys(picked.variables || {});
                return (
                  <div className="mt-2 space-y-2">
                    <div className="text-[11px] whitespace-pre-wrap bg-white border border-blue-200 p-2 text-slate-700" data-testid="template-preview">
                      {picked.body || "(no text body)"}
                    </div>
                    {keys.length ? keys.map((k, i) => (
                      <div key={k}>
                        <Label className="text-[11px]">Variable {k}</Label>
                        <Input
                          value={form.vars?.[i] || ""}
                          onChange={(e) => {
                            const next = [...(form.vars || [])];
                            next[i] = e.target.value;
                            setForm({ ...form, vars: next });
                          }}
                          className="rounded-none h-7 text-xs"
                          data-testid={`template-var-${k}`}
                        />
                      </div>
                    )) : (
                      <div className="text-[11px] text-blue-900">
                        This template has no variables — it sends exactly the wording above.
                      </div>
                    )}
                  </div>
                );
              })()}
            </div>
          )}
          <Label className="text-xs">Message</Label>
          <Textarea
            rows={4}
            value={form.body}
            onChange={(e) => setForm({ ...form, body: e.target.value })}
            placeholder="e.g. BG-1042 expires in 30 days on 2026-10-01. Please initiate renewal."
            className="rounded-none"
            data-testid="body-input"
          />
          <div className="text-[10px] text-[var(--muted)] mt-1">
            {form.body.length} chars · SMS Unicode split at 70 chars, GSM-7 at 160 chars
          </div>
        </div>
        <div className="mt-4 flex justify-end">
          <Button onClick={send} disabled={busy} className="brand-btn rounded-none gap-1" data-testid="btn-send">
            {busy ? "Sending…" : <><Send size={14} /> Send</>}
          </Button>
        </div>
        {lastResult && (
          <div className={`mt-3 p-3 border text-xs ${lastResult.ok ? "border-emerald-300 bg-emerald-50" : "border-red-300 bg-red-50"}`}
            data-testid="send-result">
            <div className="font-bold mb-1">{lastResult.ok ? "Twilio accepted the message" : "Twilio refused the message"}</div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-0.5 font-mono">
              <div>Message SID: {lastResult.message_sid || "—"}</div>
              <div>Status: {lastResult.status || "—"}</div>
              <div>From: {lastResult.sender || "—"}</div>
              <div>To: {lastResult.to || lastResult.recipient || "—"}</div>
              {lastResult.content_sid && <div>Template: {lastResult.content_sid}</div>}
              {(lastResult.code || lastResult.error) && (
                <div className="text-red-800">Error: {lastResult.code || lastResult.error} {lastResult.message ? `· ${lastResult.message}` : ""}</div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Filter tabs */}
      <div className="flex gap-1 border-b border-[var(--border)]">
        {[
          { key: "all", label: "All" },
          { key: "sms", label: "SMS" },
          { key: "whatsapp", label: "WhatsApp" },
        ].map((t) => (
          <button
            key={t.key}
            onClick={() => setFilter(t.key)}
            data-testid={`filter-${t.key}`}
            className={`px-4 py-2 text-sm border-b-2 transition-colors -mb-px ${
              filter === t.key
                ? "border-[var(--brand)] text-[var(--brand)] font-semibold"
                : "border-transparent hover:text-[var(--brand)]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Logs */}
      {filtered.length === 0 ? (
        <div className="swiss-card p-12 text-center overline">No messages yet.</div>
      ) : (
        <div className="space-y-2">
          {filtered.map((l) => {
            const tone = STATUS_TONE[l.status] || STATUS_TONE.queued;
            const Icon = tone.icon;
            return (
              <div key={l.id} className="swiss-card p-3 flex items-start gap-3 flex-wrap" data-testid={`log-row-${l.id}`}>
                <div className="p-2 bg-slate-50">
                  <Phone size={14} className="text-slate-700" />
                </div>
                <div className="flex-1 min-w-[200px]">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="overline text-[10px] font-bold">{l.channel?.toUpperCase()}</span>
                    <span className={`text-[10px] font-bold uppercase px-1.5 py-0.5 border ${tone.cls} inline-flex items-center gap-1`}>
                      <Icon size={10} /> {tone.label}
                    </span>
                    {l.event_type && <span className="text-[10px] px-1.5 py-0.5 bg-indigo-50 text-indigo-800 border border-indigo-200 font-medium">{l.event_type}</span>}
                    {l.request_type && <span className="text-[10px] px-1.5 py-0.5 bg-slate-100 text-slate-700 border border-slate-200">{l.request_type}</span>}
                    <span className="font-mono text-xs text-slate-800">{l.recipient || "—"}</span>
                    {l.recipient_name && <span className="text-xs text-slate-600">· {l.recipient_name}</span>}
                  </div>
                  <div className="text-sm text-slate-900 mt-1 whitespace-pre-wrap break-words">{l.body}</div>
                  <div className="text-[10px] text-[var(--muted)] mt-1 flex items-center gap-2 flex-wrap">
                    {l.message_sid && <span className="font-mono">SID: {l.message_sid.slice(0, 14)}…</span>}
                    {l.sent_by_name && <span>· by <b>{l.sent_by_name}</b></span>}
                    <span>· {new Date(l.created_at).toLocaleString("en-IN")}</span>
                    {l.error_code && <span className="text-red-700">· Err {l.error_code}: {l.error_message || "(no detail)"}</span>}
                    {l.status === "skipped" && l.skip_reason && <span className="text-amber-700">· {l.skip_reason === "no_valid_mobile" ? "No valid mobile on profile" : l.skip_reason === "opted_out" ? "Recipient opted out (STOP)" : l.skip_reason}</span>}
                  </div>
                  {/* Human-readable fix hint for the most common Twilio errors. */}
                  {l.error_code == 63015 && (
                    <div className="mt-2 text-[11px] bg-amber-50 border border-amber-300 text-amber-900 px-2 py-1.5">
                      🩹 <b>Fix:</b> This went out on the old Twilio sandbox number. Set your registered WhatsApp Business
                      Sender in <b>Edit Senders</b> above and send again — the sandbox is now blocked.
                    </div>
                  )}
                  {l.error_code === "sandbox_blocked" && (
                    <div className="mt-2 text-[11px] bg-red-50 border border-red-300 text-red-900 px-2 py-1.5">
                      🩹 <b>Blocked on purpose:</b> the sender was still the Twilio sandbox. Put your production sender
                      (<span className="font-mono">whatsapp:+15558346360</span>) in <b>Edit Senders</b> above.
                    </div>
                  )}
                  {(l.error_code == 30003 || l.error_code == 30005 || l.error_code == 30006) && (
                    <div className="mt-2 text-[11px] bg-amber-50 border border-amber-300 text-amber-900 px-2 py-1.5">
                      🩹 <b>Fix:</b> Recipient device / carrier reachable nahi hai. Number verify karo aur dobara try karo.
                    </div>
                  )}
                  {l.error_code == 30008 && (
                    <div className="mt-2 text-[11px] bg-amber-50 border border-amber-300 text-amber-900 px-2 py-1.5">
                      🩹 <b>Fix:</b> Number invalid ya unreachable — Twilio ne "Unknown error" return kiya. Real, verified E.164 number try karo.
                    </div>
                  )}
                  {l.error_code == 21608 && (
                    <div className="mt-2 text-[11px] bg-amber-50 border border-amber-300 text-amber-900 px-2 py-1.5">
                      🩹 <b>Fix:</b> Twilio trial account — recipient number Twilio Console → Verified Caller IDs me add karo pehle.
                    </div>
                  )}
                  {l.error_code == 63016 && (
                    <div className="mt-2 text-[11px] bg-amber-50 border border-amber-300 text-amber-900 px-2 py-1.5">
                      🩹 <b>Fix:</b> Business-initiated WhatsApp message 24-hour window ke bahar bheja — approved Content Template use karo (<span className="font-mono">content_sid</span>).
                    </div>
                  )}
                  {l.error_code == 63112 && (
                    <div className="mt-2 text-[11px] bg-red-50 border border-red-300 text-red-900 px-2 py-1.5">
                      🩹 <b>Meta side block:</b> WhatsApp Business Account disabled hai ya Meta business verification pending hai.
                      Sender aur template theek hain — Meta Business → Security Center me verification complete karke dobara bhejein.
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
