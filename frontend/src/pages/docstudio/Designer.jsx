import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { ArrowLeft, Copy, Eye, Grid2x2, Plus, Save, Trash2, Type, Upload, ZoomIn, ZoomOut } from "lucide-react";
import { ALIGNS, DATE_FORMATS, DS, FONTS, dsOpen, newPlaceholder, pill } from "./shared";

const num = (v, d = 0) => (Number.isFinite(parseFloat(v)) ? parseFloat(v) : d);

export function Designer({ templateId, meta, onBack, onSaved }) {
  const [tpl, setTpl] = useState(null);
  const [phs, setPhs] = useState([]);
  const [sel, setSel] = useState("");
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const dragRef = useRef(null);
  const boardRef = useRef(null);

  useEffect(() => {
    api.get(`${DS}/templates/${templateId}`).then((r) => {
      setTpl(r.data);
      setPhs(r.data.placeholders || []);
    }).catch((e) => toast.error(formatError(e)));
  }, [templateId]);

  const category = useMemo(
    () => (meta?.categories || []).find((c) => c.key === tpl?.category_key),
    [meta, tpl]);

  const palette = useMemo(() => {
    const all = meta?.placeholders || [];
    const wanted = new Set(category?.columns || category?.fields || []);
    const inCat = all.filter((p) => wanted.has(p.key));
    const rest = all.filter((p) => !wanted.has(p.key));
    return { inCat, rest };
  }, [meta, category]);

  const current = phs.find((p) => p.id === sel) || null;
  const pageMeta = (tpl?.pages || [])[page - 1] || { width: 595, height: 842 };
  const used = new Set(phs.filter((p) => p.field).map((p) => p.field));

  const patch = useCallback((id, over) => {
    setPhs((list) => list.map((p) => (p.id === id ? { ...p, ...over } : p)));
    setDirty(true);
  }, []);

  const add = (over) => {
    const ph = newPlaceholder({ page, y: 150 + (phs.filter((p) => p.page === page).length % 12) * 28, ...over });
    setPhs((l) => [...l, ph]);
    setSel(ph.id);
    setDirty(true);
  };

  const addField = (f) => {
    if (used.has(f.key)) return toast.message(`${f.label} is already placed on this template.`);
    add({
      field: f.key, label: f.label, kind: f.kind,
      w: f.kind === "image" ? 110 : 220, h: f.kind === "image" ? 140 : 24,
      ...(f.kind === "date" ? { date_format: "dd-mm-yyyy" } : {}),
      ...(f.kind === "money" ? { currency_symbol: true, decimals: false } : {}),
    });
  };

  const removeSel = () => {
    if (!current) return;
    setPhs((l) => l.filter((p) => p.id !== current.id));
    setSel("");
    setDirty(true);
  };

  const duplicateSel = () => {
    if (!current) return;
    const copy = { ...current, id: newPlaceholder().id, y: num(current.y) + num(current.h) + 6, field: current.kind === "table" ? current.field : "" };
    setPhs((l) => [...l, copy]);
    setSel(copy.id);
    setDirty(true);
  };

  // drag / resize -------------------------------------------------------
  const onDown = (e, ph, mode) => {
    e.stopPropagation();
    setSel(ph.id);
    const rect = boardRef.current.getBoundingClientRect();
    dragRef.current = { id: ph.id, mode, startX: e.clientX, startY: e.clientY, ox: num(ph.x), oy: num(ph.y), ow: num(ph.w, 200), oh: num(ph.h, 24), rect };
    e.currentTarget.setPointerCapture?.(e.pointerId);
  };
  const onMove = (e) => {
    const d = dragRef.current;
    if (!d) return;
    const dx = (e.clientX - d.startX) / zoom;
    const dy = (e.clientY - d.startY) / zoom;
    if (d.mode === "move") {
      patch(d.id, {
        x: Math.max(0, Math.min(pageMeta.width - 10, Math.round(d.ox + dx))),
        y: Math.max(0, Math.min(pageMeta.height - 8, Math.round(d.oy + dy))),
      });
    } else {
      patch(d.id, { w: Math.max(24, Math.round(d.ow + dx)), h: Math.max(10, Math.round(d.oh + dy)) });
    }
  };
  const onUp = () => { dragRef.current = null; };

  useEffect(() => {
    const onKey = (e) => {
      if (!sel || ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
      const step = e.shiftKey ? 10 : 1;
      const p = phs.find((x) => x.id === sel);
      if (!p) return;
      if (e.key === "ArrowLeft") patch(sel, { x: Math.max(0, num(p.x) - step) });
      else if (e.key === "ArrowRight") patch(sel, { x: num(p.x) + step });
      else if (e.key === "ArrowUp") patch(sel, { y: Math.max(0, num(p.y) - step) });
      else if (e.key === "ArrowDown") patch(sel, { y: num(p.y) + step });
      else if (e.key === "Delete" || e.key === "Backspace") removeSel();
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const save = async (publish) => {
    setBusy(true);
    try {
      const r = await api.put(`${DS}/templates/${templateId}`, { name: tpl.name, placeholders: phs });
      setTpl(r.data);
      if (publish) {
        const p = await api.post(`${DS}/templates/${templateId}/publish`);
        setTpl(p.data);
        toast.success(`Published version ${p.data.version}. New documents will use it.`);
      } else if (r.data.status === "published") {
        toast.success("Saved beside the published layout — publish it when the changes are final.");
      } else toast.success("Design saved as a draft.");
      setDirty(false);
      onSaved && onSaved();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const preview = async () => {
    if (dirty) {
      try {
        const r = await api.put(`${DS}/templates/${templateId}`, { name: tpl.name, placeholders: phs });
        setTpl(r.data);
        setDirty(false);
      } catch (e) { return toast.error(formatError(e)); }
    }
    dsOpen(`/templates/${templateId}/preview.pdf`);
  };

  if (!tpl) return <div className="swiss-card p-6 text-sm" data-testid="ds-designer-loading">Opening the template…</div>;

  return (
    <div className="space-y-3" data-testid="ds-designer">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={onBack} data-testid="ds-designer-back">
            <ArrowLeft size={13} /> Templates
          </Button>
          <div className="min-w-0">
            <div className="font-heading text-lg font-bold truncate">{tpl.name}</div>
            <div className="text-[11px] text-[var(--muted)] truncate">
              {tpl.employer_name} · {tpl.category_label} · {tpl.letterhead_name}
              <span className={`${pill} ml-2 ${tpl.status === "published" ? "bg-emerald-50 text-emerald-800 border-emerald-300" : "bg-amber-50 text-amber-900 border-amber-300"}`}>
                {tpl.status === "published" ? `Published v${tpl.version}` : "Draft"}
              </span>
            </div>
          </div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.15).toFixed(2)))} data-testid="ds-zoom-out"><ZoomOut size={13} /></Button>
          <span className="text-[11px] self-center w-10 text-center" data-testid="ds-zoom-level">{Math.round(zoom * 100)}%</span>
          <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={() => setZoom((z) => Math.min(2, +(z + 0.15).toFixed(2)))} data-testid="ds-zoom-in"><ZoomIn size={13} /></Button>
          <Button size="sm" variant="outline" className="rounded-none gap-1" onClick={preview} data-testid="ds-designer-preview"><Eye size={13} /> Preview PDF</Button>
          <Button size="sm" variant="outline" className="rounded-none gap-1" disabled={busy} onClick={() => save(false)} data-testid="ds-designer-save"><Save size={13} /> Save draft</Button>
          <Button size="sm" className="brand-btn rounded-none gap-1" disabled={busy} onClick={() => save(true)} data-testid="ds-designer-publish"><Upload size={13} /> Publish</Button>
        </div>
      </div>
      {dirty && <div className="border-l-4 border-amber-500 bg-amber-50 px-3 py-1.5 text-[11px]" data-testid="ds-designer-dirty">Unsaved changes — publish when the layout is final.</div>}
      {!dirty && tpl.has_draft_changes && (
        <div className="border-l-4 border-blue-500 bg-blue-50 px-3 py-1.5 text-[11px]" data-testid="ds-designer-unpublished">
          Saved. Documents still print the published version {tpl.version} until you publish these changes.
        </div>
      )}

      <div className="grid gap-3 xl:grid-cols-[210px_minmax(0,1fr)_280px]">
        {/* palette */}
        <div className="swiss-card p-2 space-y-2 h-fit" data-testid="ds-designer-palette">
          <div className="text-[11px] font-bold uppercase tracking-wide text-[var(--muted)]">Fields for {tpl.category_label}</div>
          <div className="space-y-1 max-h-72 overflow-auto">
            {palette.inCat.map((f) => (
              <button key={f.key} onClick={() => addField(f)} disabled={used.has(f.key)}
                className={`w-full text-left text-[11px] px-2 py-1 border ${used.has(f.key) ? "border-emerald-300 bg-emerald-50 text-emerald-800" : "border-[var(--border)] hover:bg-blue-50"}`}
                data-testid={`ds-field-${f.key}`}>
                {f.label} <span className="text-[9px] text-[var(--muted)]">{f.kind}</span>
              </button>
            ))}
          </div>
          <details className="text-[11px]">
            <summary className="cursor-pointer text-[var(--muted)]">Other fields ({palette.rest.length})</summary>
            <div className="space-y-1 mt-1 max-h-48 overflow-auto">
              {palette.rest.map((f) => (
                <button key={f.key} onClick={() => addField(f)} disabled={used.has(f.key)}
                  className={`w-full text-left px-2 py-1 border ${used.has(f.key) ? "border-emerald-300 bg-emerald-50" : "border-[var(--border)] hover:bg-blue-50"}`}
                  data-testid={`ds-field-${f.key}`}>{f.label}</button>
              ))}
            </div>
          </details>
          <div className="pt-1 space-y-1">
            <Button size="sm" variant="outline" className="rounded-none w-full h-7 text-[11px] gap-1"
              onClick={() => add({ kind: "text", static_text: "Fixed wording", label: "Fixed text", w: 380, h: 40, multiline: true })}
              data-testid="ds-add-static"><Type size={11} /> Fixed text block</Button>
            <Button size="sm" variant="outline" className="rounded-none w-full h-7 text-[11px] gap-1"
              onClick={() => add({ kind: "table", label: "Earnings table", w: 320, h: 120, row_height: 18, size: 10, show_header: true, show_total: true, total_label: "Total", grid: true, table_rows: [{ field: "basic_salary", label: "Basic" }, { field: "hra", label: "HRA" }] })}
              data-testid="ds-add-table"><Grid2x2 size={11} /> Amounts table</Button>
          </div>
        </div>

        {/* board */}
        <div className="space-y-2">
          {(tpl.pages || []).length > 1 && (
            <div className="flex gap-1" data-testid="ds-page-switch">
              {tpl.pages.map((p) => (
                <Button key={p.page} size="sm" variant={p.page === page ? "default" : "outline"}
                  className={`rounded-none h-7 text-[11px] ${p.page === page ? "brand-btn" : ""}`}
                  onClick={() => setPage(p.page)} data-testid={`ds-page-${p.page}`}>Page {p.page}</Button>
              ))}
            </div>
          )}
          <div className="overflow-auto border border-[var(--border)] bg-slate-200 p-4">
            <div ref={boardRef} onPointerMove={onMove} onPointerUp={onUp} onPointerLeave={onUp}
              onClick={() => setSel("")}
              className="relative bg-white shadow-lg mx-auto select-none"
              style={{ width: pageMeta.width * zoom, height: pageMeta.height * zoom }}
              data-testid="ds-designer-board">
              <img src={`${process.env.REACT_APP_BACKEND_URL}/api/docstudio/templates/${templateId}/page/${page}.png?zoom=2`}
                alt="Letterhead" draggable={false}
                className="absolute inset-0 w-full h-full pointer-events-none" data-testid="ds-designer-bg" />
              {phs.filter((p) => (p.page || 1) === page).map((p) => (
                <div key={p.id} onPointerDown={(e) => onDown(e, p, "move")}
                  onClick={(e) => { e.stopPropagation(); setSel(p.id); }}
                  className={`absolute cursor-move border ${sel === p.id ? "border-blue-600 bg-blue-500/10" : "border-dashed border-slate-500/70 hover:border-blue-500"}`}
                  style={{ left: num(p.x) * zoom, top: num(p.y) * zoom, width: num(p.w, 200) * zoom, height: num(p.h, 24) * zoom }}
                  data-testid={`ds-ph-${p.field || p.id}`}>
                  <div className="truncate px-0.5 leading-tight"
                    style={{
                      fontSize: Math.max(6, num(p.size, 11) * zoom), color: p.color || "#111111",
                      fontWeight: p.bold ? 700 : 400, fontStyle: p.italic ? "italic" : "normal",
                      textAlign: p.align || "left",
                      fontFamily: p.font === "Times" ? "serif" : p.font === "Courier" ? "monospace" : "sans-serif",
                    }}>
                    {p.kind === "table" ? "▦ amounts table" : p.static_text || `{${p.field || "field"}}`}
                  </div>
                  {sel === p.id && (
                    <span onPointerDown={(e) => onDown(e, p, "size")}
                      className="absolute -right-1 -bottom-1 h-3 w-3 bg-blue-600 cursor-se-resize"
                      data-testid="ds-ph-resize" />
                  )}
                </div>
              ))}
            </div>
          </div>
          <p className="text-[11px] text-[var(--muted)]">
            Drag a box to move it, pull the blue corner to resize, or nudge with the arrow keys. The letterhead behind is
            the employer's own PDF and is never altered — your text is printed on top of it.
          </p>
        </div>

        {/* properties */}
        <div className="swiss-card p-3 space-y-2 h-fit" data-testid="ds-designer-props">
          {!current && <div className="text-xs text-[var(--muted)]">Pick a field on the left to place it, then select a box to set its font, size and position.</div>}
          {current && (
            <>
              <div className="flex items-center justify-between">
                <div className="font-heading text-sm font-bold">{current.label || current.field}</div>
                <div className="flex gap-1">
                  <Button size="sm" variant="outline" className="rounded-none h-6 w-6 p-0" onClick={duplicateSel} data-testid="ds-ph-duplicate"><Copy size={11} /></Button>
                  <Button size="sm" variant="outline" className="rounded-none h-6 w-6 p-0 text-red-700" onClick={removeSel} data-testid="ds-ph-delete"><Trash2 size={11} /></Button>
                </div>
              </div>
              <Row label="Label">
                <Input value={current.label || ""} onChange={(e) => patch(current.id, { label: e.target.value })} className="h-7 rounded-none text-xs" data-testid="ds-prop-label" />
              </Row>
              {current.kind !== "table" && (
                <Row label="Fixed wording (leave empty to print sheet data)">
                  <Input value={current.static_text || ""} onChange={(e) => patch(current.id, { static_text: e.target.value })} className="h-7 rounded-none text-xs" data-testid="ds-prop-static" />
                </Row>
              )}
              <div className="grid grid-cols-4 gap-1">
                {["x", "y", "w", "h"].map((k) => (
                  <label key={k} className="space-y-0.5">
                    <span className="text-[10px] text-[var(--muted)] uppercase">{k}</span>
                    <Input type="number" value={num(current[k])} onChange={(e) => patch(current.id, { [k]: num(e.target.value) })}
                      className="h-7 rounded-none text-xs px-1" data-testid={`ds-prop-${k}`} />
                  </label>
                ))}
              </div>
              {current.kind !== "image" && (
                <>
                  <div className="grid grid-cols-3 gap-1">
                    <label className="space-y-0.5">
                      <span className="text-[10px] text-[var(--muted)] uppercase">Size</span>
                      <Input type="number" value={num(current.size, 11)} onChange={(e) => patch(current.id, { size: num(e.target.value, 11) })} className="h-7 rounded-none text-xs px-1" data-testid="ds-prop-size" />
                    </label>
                    <label className="space-y-0.5 col-span-2">
                      <span className="text-[10px] text-[var(--muted)] uppercase">Font</span>
                      <select value={current.font || "Helvetica"} onChange={(e) => patch(current.id, { font: e.target.value })}
                        className="h-7 w-full border border-[var(--border)] text-xs px-1" data-testid="ds-prop-font">
                        {FONTS.map((f) => <option key={f} value={f}>{f}</option>)}
                      </select>
                    </label>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-[11px]">
                    {[["bold", "Bold"], ["italic", "Italic"], ["underline", "Underline"], ["multiline", "Wrap lines"]].map(([k, l]) => (
                      <label key={k} className="flex items-center gap-1">
                        <Checkbox checked={!!current[k]} onCheckedChange={(v) => patch(current.id, { [k]: !!v })} data-testid={`ds-prop-${k}`} /> {l}
                      </label>
                    ))}
                  </div>
                  <div className="grid grid-cols-2 gap-1">
                    <label className="space-y-0.5">
                      <span className="text-[10px] text-[var(--muted)] uppercase">Align</span>
                      <select value={current.align || "left"} onChange={(e) => patch(current.id, { align: e.target.value })}
                        className="h-7 w-full border border-[var(--border)] text-xs px-1" data-testid="ds-prop-align">
                        {ALIGNS.map((a) => <option key={a} value={a}>{a}</option>)}
                      </select>
                    </label>
                    <label className="space-y-0.5">
                      <span className="text-[10px] text-[var(--muted)] uppercase">Colour</span>
                      <Input type="color" value={current.color || "#111111"} onChange={(e) => patch(current.id, { color: e.target.value })}
                        className="h-7 rounded-none p-0.5" data-testid="ds-prop-color" />
                    </label>
                  </div>
                </>
              )}
              {current.kind === "date" && (
                <Row label="Date format">
                  <select value={current.date_format || "dd-mm-yyyy"} onChange={(e) => patch(current.id, { date_format: e.target.value })}
                    className="h-7 w-full border border-[var(--border)] text-xs px-1" data-testid="ds-prop-dateformat">
                    {DATE_FORMATS.map((f) => <option key={f} value={f}>{f}</option>)}
                  </select>
                </Row>
              )}
              {current.kind === "money" && (
                <div className="flex gap-3 text-[11px]">
                  <label className="flex items-center gap-1"><Checkbox checked={current.currency_symbol !== false} onCheckedChange={(v) => patch(current.id, { currency_symbol: !!v })} data-testid="ds-prop-symbol" /> ₹ symbol</label>
                  <label className="flex items-center gap-1"><Checkbox checked={!!current.decimals} onCheckedChange={(v) => patch(current.id, { decimals: !!v })} data-testid="ds-prop-decimals" /> Paise</label>
                </div>
              )}
              {current.kind === "image" && (
                <label className="flex items-center gap-1 text-[11px]">
                  <Checkbox checked={current.keep_ratio !== false} onCheckedChange={(v) => patch(current.id, { keep_ratio: !!v })} data-testid="ds-prop-ratio" /> Keep the photo's proportions
                </label>
              )}
              {current.kind === "table" && <TableEditor ph={current} patch={patch} fields={meta?.placeholders || []} />}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

const Row = ({ label, children }) => (
  <label className="space-y-0.5 block">
    <span className="text-[10px] text-[var(--muted)] uppercase">{label}</span>
    {children}
  </label>
);

function TableEditor({ ph, patch, fields }) {
  const rows = ph.table_rows || [];
  const set = (i, over) => patch(ph.id, { table_rows: rows.map((r, n) => (n === i ? { ...r, ...over } : r)) });
  return (
    <div className="space-y-2 pt-1 border-t border-[var(--border)]" data-testid="ds-table-editor">
      <div className="grid grid-cols-2 gap-1">
        <label className="space-y-0.5">
          <span className="text-[10px] text-[var(--muted)] uppercase">Row height</span>
          <Input type="number" value={num(ph.row_height, 18)} onChange={(e) => patch(ph.id, { row_height: num(e.target.value, 18) })} className="h-7 rounded-none text-xs px-1" data-testid="ds-table-rowheight" />
        </label>
        <label className="space-y-0.5">
          <span className="text-[10px] text-[var(--muted)] uppercase">Total label</span>
          <Input value={ph.total_label || "Total"} onChange={(e) => patch(ph.id, { total_label: e.target.value })} className="h-7 rounded-none text-xs px-1" data-testid="ds-table-total-label" />
        </label>
      </div>
      <div className="flex flex-wrap gap-2 text-[11px]">
        {[["show_header", "Header row"], ["show_total", "Total row"], ["grid", "Grid lines"]].map(([k, l]) => (
          <label key={k} className="flex items-center gap-1">
            <Checkbox checked={k === "grid" ? ph.grid !== false : !!ph[k]} onCheckedChange={(v) => patch(ph.id, { [k]: !!v })} data-testid={`ds-table-${k}`} /> {l}
          </label>
        ))}
      </div>
      <div className="space-y-1">
        {rows.map((r, i) => (
          <div key={i} className="flex gap-1" data-testid={`ds-table-row-${i}`}>
            <Input value={r.label || ""} onChange={(e) => set(i, { label: e.target.value })} placeholder="Label" className="h-7 rounded-none text-xs px-1" />
            <select value={r.field || ""} onChange={(e) => set(i, { field: e.target.value })}
              className="h-7 border border-[var(--border)] text-xs px-1 min-w-0 flex-1">
              <option value="">column…</option>
              {fields.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}
            </select>
            <Button size="sm" variant="outline" className="rounded-none h-7 w-7 p-0 text-red-700"
              onClick={() => patch(ph.id, { table_rows: rows.filter((_, n) => n !== i) })} data-testid={`ds-table-del-${i}`}><Trash2 size={11} /></Button>
          </div>
        ))}
      </div>
      <Button size="sm" variant="outline" className="rounded-none h-7 text-[11px] gap-1"
        onClick={() => patch(ph.id, { table_rows: [...rows, { label: "", field: "" }] })} data-testid="ds-table-add-row">
        <Plus size={11} /> Add a line
      </Button>
    </div>
  );
}
