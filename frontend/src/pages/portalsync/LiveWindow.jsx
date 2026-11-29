import React, { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ArrowLeft, RotateCw, KeyRound, UserRound, Save, X, TableProperties, CornerDownLeft, Loader2, Keyboard, PanelRightClose, PanelRightOpen } from "lucide-react";
import { ColumnMapDialog } from "./ColumnMapDialog";

const SPECIAL = ["Enter", "Tab", "Backspace", "Delete", "Escape", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End"];
const LEVEL_CLS = {
  success: "border-emerald-300 bg-emerald-50 text-emerald-900", error: "border-red-300 bg-red-50 text-red-800",
  warn: "border-amber-300 bg-amber-50 text-amber-900", info: "border-slate-200 bg-slate-50 text-slate-700",
};

// The portal's own screen, shown live. The admin clicks and types here exactly as on the portal:
// CAPTCHA and OTP are always entered by the person, never by Mashara.
// Opens in its own browser tab (/portal-sync/window?account=…) so the portal screen gets the whole window.
export default function PortalWindow() {
  const [params] = useSearchParams();
  const accountId = params.get("account");
  const label = params.get("label") || "Portal";
  const [sessionId, setSessionId] = useState(null);
  const [openError, setOpenError] = useState("");
  const [meta, setMeta] = useState(null);
  const [importId, setImportId] = useState(null);
  const [panel, setPanel] = useState(true);
  const [live, setLive] = useState(null);
  const [img, setImg] = useState(null);
  const [text, setText] = useState("");
  const [dataType, setDataType] = useState("auto");
  const [follow, setFollow] = useState(true);
  const [remember, setRemember] = useState(true);
  const [auto, setAuto] = useState(true);
  const [picker, setPicker] = useState(null);
  const [working, setWorking] = useState("");
  const seqRef = useRef(-1);
  const seenRef = useRef(new Set());
  const bufRef = useRef("");
  const timerRef = useRef(null);
  const urlRef = useRef(null);
  const wrapRef = useRef(null);
  const onNeedColumns = setImportId;

  useEffect(() => {
    document.title = `${label} · Portal window`;
    api.get("/portal-sync/meta").then((r) => setMeta(r.data)).catch(() => {});
    if (!accountId) { setOpenError("No portal account was chosen. Open this window from the Portals page."); return; }
    api.post(`/portal-sync/accounts/${accountId}/connect`).then((r) => setSessionId(r.data.session_id)).catch((e) => setOpenError(formatError(e)));
  }, [accountId, label]);

  const send = useCallback(async (body) => {
    try { await api.post(`/portal-sync/sessions/${sessionId}/action`, body); }
    catch (e) { toast.error(formatError(e)); }
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId) return undefined;
    let stop = false;
    const tick = async () => {
      try {
        const { data } = await api.get(`/portal-sync/sessions/${sessionId}`);
        if (stop) return;
        setLive(data);
        (data.events || []).forEach((ev) => {
          if (seenRef.current.has(ev.id)) return;
          seenRef.current.add(ev.id);
          if (ev.kind === "select") setPicker(ev.data);
          if (ev.kind === "needs_columns" && ev.data?.import_id) onNeedColumns(ev.data.import_id);
          if (["saved", "imported", "captured", "remembered", "error", "needs_columns"].includes(ev.kind)) setWorking("");
        });
        if (data.seq !== seqRef.current && data.seq > 0) {
          seqRef.current = data.seq;
          const f = await api.get(`/portal-sync/sessions/${sessionId}/frame`, { responseType: "blob", params: { s: data.seq } });
          if (stop) return;
          const url = URL.createObjectURL(f.data);
          if (urlRef.current) URL.revokeObjectURL(urlRef.current);
          urlRef.current = url;
          setImg(url);
        }
      } catch { /* keep polling */ }
    };
    let id;
    const loop = async () => { await tick(); if (!stop) id = setTimeout(loop, 250); };
    loop();
    return () => { stop = true; clearTimeout(id); if (urlRef.current) URL.revokeObjectURL(urlRef.current); };
  }, [sessionId]); // eslint-disable-line react-hooks/exhaustive-deps

  const flush = useCallback(() => {
    if (bufRef.current) { send({ type: "type", text: bufRef.current }); bufRef.current = ""; }
  }, [send]);

  const onKeyDown = (e) => {
    if (e.ctrlKey || e.metaKey) return;
    if (e.key.length === 1) {
      e.preventDefault();
      bufRef.current += e.key;
      clearTimeout(timerRef.current);
      timerRef.current = setTimeout(flush, 250);
    } else if (SPECIAL.includes(e.key)) {
      e.preventDefault();
      flush();
      send({ type: "key", key: e.shiftKey && e.key === "Tab" ? "Shift+Tab" : e.key });
    }
  };

  const onPaste = (e) => {
    const t = e.clipboardData.getData("text");
    if (t) { e.preventDefault(); flush(); send({ type: "type", text: t }); }
  };

  const onClick = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    flush();
    const im = e.currentTarget;
    send({ type: "click", x: Math.round(((e.clientX - r.left) / r.width) * im.naturalWidth), y: Math.round(((e.clientY - r.top) / r.height) * im.naturalHeight) });
    e.currentTarget.parentElement.focus();
  };

  const wheelRef = useRef({ dy: 0, timer: null });
  const onWheel = (e) => {
    const w = wheelRef.current;
    w.dy += e.deltaY;
    if (w.timer) return;
    w.timer = setTimeout(() => { send({ type: "scroll", dy: Math.round(w.dy) }); w.dy = 0; w.timer = null; }, 120);
  };

  // The portal is drawn at the size of this window, so nothing is cut off or shrunk.
  const isLiveNow = live?.status === "live";
  useEffect(() => {
    const el = wrapRef.current;
    if (!el || !isLiveNow) return undefined;
    let t;
    const fit = () => { clearTimeout(t); t = setTimeout(() => send({ type: "resize", w: Math.floor(el.clientWidth), h: Math.floor(el.clientHeight) }), 300); };
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => { clearTimeout(t); ro.disconnect(); };
  }, [isLiveNow, send]);

  const closeAll = async () => {
    if (live && ["starting", "live"].includes(live.status)) await send({ type: "close" });
    window.close();
    window.location.assign("/portal-sync");
  };

  const isLive = live?.status === "live";
  const ended = live && ["closed", "failed"].includes(live.status);
  const saved = !!live?.saved;
  const events = (live?.events || []).filter((e) => e.kind !== "select").slice(-6).reverse();

  return (
    <div className="fixed inset-0 flex flex-col bg-white" data-testid="ps-live-window">
        <div className="flex items-center gap-2 px-3 py-2 border-b border-[var(--border)] bg-slate-50 shrink-0">
          <h1 className="text-sm font-bold whitespace-nowrap" data-testid="ps-live-title">Portal window · {label}</h1>
          <Button size="icon" variant="ghost" className="h-7 w-7" disabled={!isLive} onClick={() => send({ type: "back" })} title="Back" data-testid="ps-live-back"><ArrowLeft size={14} /></Button>
          <Button size="icon" variant="ghost" className="h-7 w-7" disabled={!isLive} onClick={() => send({ type: "reload" })} title="Reload" data-testid="ps-live-reload"><RotateCw size={14} /></Button>
          <div className="flex-1 min-w-0 text-[11px] font-mono text-[var(--muted)] truncate bg-white border border-[var(--border)] px-2 py-1" data-testid="ps-live-url">
            {live?.url || "…"}
          </div>
          <Button size="sm" variant="outline" className="rounded-none h-7 gap-1" onClick={() => setPanel((v) => !v)} data-testid="ps-live-panel-toggle">
            {panel ? <PanelRightClose size={13} /> : <PanelRightOpen size={13} />} {panel ? "Hide tools" : "Show tools"}
          </Button>
          <Button size="sm" variant="outline" className="rounded-none h-7 gap-1" onClick={closeAll} data-testid="ps-live-close"><X size={13} /> Close window</Button>
        </div>

        <div className="flex flex-1 min-h-0">
          <div ref={wrapRef} className="relative flex-1 min-w-0 bg-slate-800 overflow-auto outline-none" tabIndex={0} onKeyDown={onKeyDown} onPaste={onPaste} data-testid="ps-live-screen-wrap">
            {live?.blocked && !ended && (
              <div className="sticky top-0 z-10 border-l-4 border-red-500 bg-red-50 text-red-800 text-xs p-3" data-testid="ps-live-not-served">
                {live.message}
              </div>
            )}
            {img && !ended ? (
              <img src={img} alt="Portal screen" draggable={false} onClick={onClick} onWheel={onWheel}
                className="w-full h-auto cursor-pointer select-none block" data-testid="ps-live-screen" />
            ) : (
              <div className="h-full flex flex-col items-center justify-center text-slate-300 text-sm gap-2" data-testid="ps-live-placeholder">
                {!ended && !openError && <Loader2 className="animate-spin" size={22} />}
                <span className="px-6 text-center">{openError || live?.message || "Opening the portal in the background…"}</span>
              </div>
            )}
          </div>

          <div className={`${panel ? "" : "hidden"} w-[300px] shrink-0 border-l border-[var(--border)] p-3 space-y-3 overflow-y-auto text-xs bg-white`} data-testid="ps-live-tools">
            <div className={`border p-2 ${live?.blocked ? LEVEL_CLS.error : ended ? LEVEL_CLS.warn : LEVEL_CLS.info}`} data-testid="ps-live-message">{openError || live?.message || "Starting…"}</div>

            {!saved && (
              <div className="space-y-2" data-testid="ps-live-login-tools">
                <div className="overline">Log in</div>
                <p className="text-[11px] text-[var(--muted)]">Click a box on the portal screen, then use these to enter the saved details. Type the CAPTCHA and OTP yourself.</p>
                <div className="grid grid-cols-2 gap-2">
                  <Button size="sm" variant="outline" className="rounded-none gap-1 h-8" disabled={!isLive} onClick={() => send({ type: "fill_login" })} data-testid="ps-live-fill-login"><UserRound size={13} /> Login ID</Button>
                  <Button size="sm" variant="outline" className="rounded-none gap-1 h-8" disabled={!isLive} onClick={() => send({ type: "fill_password" })} data-testid="ps-live-fill-password"><KeyRound size={13} /> Password</Button>
                </div>
              </div>
            )}

            <div className="space-y-1.5">
              <div className="overline flex items-center gap-1"><Keyboard size={11} /> Type into the portal</div>
              <div className="flex gap-1">
                <Input value={text} onChange={(e) => setText(e.target.value)} className="rounded-none h-8 text-xs" placeholder="CAPTCHA / OTP / text"
                  onKeyDown={(e) => { if (e.key === "Enter" && text) { send({ type: "type", text }); setText(""); } }} data-testid="ps-live-text" />
                <Button size="sm" className="brand-btn rounded-none h-8" disabled={!isLive || !text} onClick={() => { send({ type: "type", text }); setText(""); }} data-testid="ps-live-type">Type</Button>
              </div>
              <div className="flex gap-1">
                {["Enter", "Tab", "Backspace"].map((k) => (
                  <Button key={k} size="sm" variant="outline" className="rounded-none h-7 px-2 text-[10px] flex-1" disabled={!isLive} onClick={() => send({ type: "key", key: k })} data-testid={`ps-live-key-${k.toLowerCase()}`}>
                    {k === "Enter" ? <><CornerDownLeft size={10} className="mr-1" />Enter</> : k}
                  </Button>
                ))}
              </div>
              <p className="text-[10px] text-[var(--muted)]">You can also click the portal screen and type directly on your keyboard.</p>
            </div>

            {!saved ? (
              <Button className="w-full rounded-none gap-1 bg-emerald-600 hover:bg-emerald-700 text-white" disabled={!isLive || working === "save"}
                onClick={() => { setWorking("save"); send({ type: "save" }); }} data-testid="ps-live-save">
                {working === "save" ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />} I am logged in — Save login
              </Button>
            ) : (
              <div className="space-y-2 border-t border-[var(--border)] pt-3" data-testid="ps-live-read-tools">
                <div className="overline flex items-center gap-1"><TableProperties size={11} /> Read portal screens</div>
                <label className="flex items-start gap-2 cursor-pointer border border-emerald-200 bg-emerald-50 p-2" data-testid="ps-live-auto-label">
                  <Checkbox checked={auto} className="mt-0.5" onCheckedChange={(v) => { setAuto(!!v); send({ type: "set_auto", auto: !!v }); }} data-testid="ps-live-auto" />
                  <span><b>Read every screen I open automatically.</b> Batch details, candidates, attendance and results go to Review. Any other table is kept as-is under “Other Pages”.</span>
                </label>
                <p className="text-[11px] text-[var(--muted)]">To read one screen yourself, open it and press the button below. The portal's own Excel / CSV download button also works.</p>
                <div>
                  <Label className="overline">This screen shows</Label>
                  <Select value={dataType} onValueChange={setDataType}>
                    <SelectTrigger className="rounded-none h-8 text-xs" data-testid="ps-live-datatype"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="auto">Detect automatically</SelectItem>
                      {(meta?.data_types || []).map((d) => <SelectItem key={d.key} value={d.key}>{d.label}</SelectItem>)}
                      <SelectItem value="other" data-testid="ps-live-datatype-other">Any other page — keep it as-is</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <label className="flex items-center gap-2 cursor-pointer"><Checkbox checked={follow} onCheckedChange={(v) => setFollow(!!v)} data-testid="ps-live-follow" /> Read all pages (follows “Next”)</label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <Checkbox checked={remember} onCheckedChange={(v) => { setRemember(!!v); send({ type: "set_remember", remember: !!v }); }} data-testid="ps-live-remember" />
                  Repeat on every sync
                </label>
                <Button className="w-full brand-btn rounded-none gap-1" disabled={!isLive || working === "read"} data-testid="ps-live-read"
                  onClick={() => { setWorking("read"); send({ type: "set_remember", remember }); send({ type: "read_tables", data_type: dataType === "auto" ? null : dataType, follow_pages: follow, remember }); }}>
                  {working === "read" ? <Loader2 size={14} className="animate-spin" /> : <TableProperties size={14} />} Read this screen
                </Button>
              </div>
            )}

            <div className="space-y-1.5 border-t border-[var(--border)] pt-3" data-testid="ps-live-events">
              <div className="overline">Activity</div>
              {events.length === 0 && <div className="text-[var(--muted)]">Nothing yet.</div>}
              {events.map((ev) => <div key={ev.id} className={`border p-1.5 ${LEVEL_CLS[ev.level] || LEVEL_CLS.info}`} data-testid={`ps-live-event-${ev.kind}`}>{ev.message}</div>)}
            </div>
          </div>
        </div>

        {picker && (
          <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" data-testid="ps-live-select-picker">
            <div className="bg-white border border-[var(--border)] w-80 max-h-[60vh] flex flex-col">
              <div className="px-3 py-2 border-b border-[var(--border)] text-sm font-bold flex items-center">Choose an option<button className="ml-auto" onClick={() => setPicker(null)} data-testid="ps-live-select-cancel"><X size={14} /></button></div>
              <div className="overflow-y-auto">
                {(picker.options || []).map((o, i) => (
                  <button key={`${o.value}-${i}`} className={`w-full text-left px-3 py-2 text-xs hover:bg-[var(--brand-soft)] border-b border-slate-100 ${o.selected ? "font-bold" : ""}`}
                    onClick={() => { send({ type: "select", sel: picker.sel, value: o.value }); setPicker(null); }} data-testid={`ps-live-select-option-${i}`}>
                    {o.label || "(blank)"}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}
        <ColumnMapDialog importId={importId} meta={meta} onClose={() => setImportId(null)} onDone={() => setImportId(null)} />
    </div>
  );
}
