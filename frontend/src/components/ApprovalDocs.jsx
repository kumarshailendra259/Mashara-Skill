import React, { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { ZoomIn, ZoomOut, Maximize2, Download, ExternalLink, FileText, Image as ImageIcon, X } from "lucide-react";

const fileUrl = (p) => `${process.env.REACT_APP_BACKEND_URL}/api/files/view?path=${encodeURIComponent(p)}`;

const kindOf = (a) => {
  const n = (a?.filename || "").toLowerCase();
  const ct = (a?.content_type || "").toLowerCase();
  if (ct.startsWith("image/") || /\.(png|jpe?g|webp|gif|bmp|heic)$/.test(n)) return "image";
  if (ct.includes("pdf") || n.endsWith(".pdf")) return "pdf";
  return "other";
};

// Attachment panel for the approval modal: chip list + one preview pane with
// zoom, full-screen, download and open-in-new-tab.
export function ApprovalDocs({ groups = [] }) {
  const docs = useMemo(
    () => groups.flatMap((g) => (g.items || []).map((it) => ({ ...it, group: g.label }))),
    [groups],
  );
  const [idx, setIdx] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [fs, setFs] = useState(false);

  // Esc closes only the full-screen preview (captured before Radix closes the dialog).
  useEffect(() => {
    if (!fs) return undefined;
    const onKey = (e) => {
      if (e.key === "Escape") { e.stopPropagation(); e.preventDefault(); setFs(false); }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [fs]);

  if (!docs.length) {
    return (
      <div className="border border-dashed border-slate-300 bg-white px-3 py-10 text-center text-xs text-slate-400" data-testid="approval-docs-empty">
        No bills, quotations or proofs attached to this request.
      </div>
    );
  }

  const doc = docs[Math.min(idx, docs.length - 1)];
  const url = fileUrl(doc.path);
  const kind = kindOf(doc);

  const preview = (scale, full) => {
    if (kind === "image") {
      return (
        <img
          src={url}
          alt={doc.filename}
          style={{ transform: `scale(${scale})`, transformOrigin: "top center" }}
          className="mx-auto block max-w-full origin-top transition-transform"
          loading="lazy"
          data-testid="approval-doc-image"
        />
      );
    }
    if (kind === "pdf") {
      return (
        <iframe
          title={doc.filename}
          src={`${url}#toolbar=0&navpanes=0&view=FitH&zoom=${Math.round(scale * 100)}`}
          className={`w-full border-0 ${full ? "h-full" : "h-full"}`}
          data-testid="approval-doc-pdf"
        />
      );
    }
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 text-xs text-slate-400">
        <FileText size={28} />
        Preview not available — use Open or Download.
      </div>
    );
  };

  const toolbar = (full) => (
    <div className="flex flex-wrap items-center gap-1">
      <button type="button" onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))} title="Zoom out"
        className={`inline-flex h-7 w-7 items-center justify-center border ${full ? "border-white/30 text-white hover:bg-white/10" : "border-slate-300 bg-white text-slate-600 hover:bg-slate-100"}`}
        data-testid="doc-zoom-out"><ZoomOut size={13} /></button>
      <span className={`num min-w-[42px] text-center text-[10px] font-bold ${full ? "text-white" : "text-slate-600"}`} data-testid="doc-zoom-level">{Math.round(zoom * 100)}%</span>
      <button type="button" onClick={() => setZoom((z) => Math.min(3, +(z + 0.25).toFixed(2)))} title="Zoom in"
        className={`inline-flex h-7 w-7 items-center justify-center border ${full ? "border-white/30 text-white hover:bg-white/10" : "border-slate-300 bg-white text-slate-600 hover:bg-slate-100"}`}
        data-testid="doc-zoom-in"><ZoomIn size={13} /></button>
      {!full && (
        <button type="button" onClick={() => setFs(true)} title="Full screen preview"
          className="inline-flex h-7 w-7 items-center justify-center border border-slate-300 bg-white text-slate-600 hover:bg-slate-100"
          data-testid="doc-fullscreen"><Maximize2 size={13} /></button>
      )}
      <a href={url} download={doc.filename} title="Download"
        className={`inline-flex h-7 w-7 items-center justify-center border ${full ? "border-white/30 text-white hover:bg-white/10" : "border-slate-300 bg-white text-slate-600 hover:bg-slate-100"}`}
        data-testid="doc-download"><Download size={13} /></a>
      <a href={url} target="_blank" rel="noreferrer" title="Open in new tab"
        className={`inline-flex h-7 w-7 items-center justify-center border ${full ? "border-white/30 text-white hover:bg-white/10" : "border-slate-300 bg-white text-slate-600 hover:bg-slate-100"}`}
        data-testid="doc-open"><ExternalLink size={13} /></a>
    </div>
  );

  return (
    <div className="space-y-2" data-testid="approval-docs">
      <div className="flex flex-wrap gap-1">
        {docs.map((d, i) => (
          <button
            key={d.id || `${d.path}-${i}`}
            type="button"
            onClick={() => { setIdx(i); setZoom(1); }}
            className={`inline-flex max-w-full items-center gap-1 border px-2 py-1 text-[10px] font-semibold ${
              i === idx ? "border-[var(--brand)] bg-blue-50 text-[var(--brand)]" : "border-slate-300 bg-white text-slate-600 hover:bg-slate-100"
            }`}
            data-testid={`doc-chip-${i}`}
          >
            {kindOf(d) === "image" ? <ImageIcon size={11} className="shrink-0" /> : <FileText size={11} className="shrink-0" />}
            <span className="truncate max-w-[180px]">{d.filename}</span>
          </button>
        ))}
      </div>

      <div className="border border-slate-300 bg-white">
        <div className="flex items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-2 py-1.5">
          <div className="min-w-0">
            <div className="truncate text-[11px] font-bold text-slate-800" data-testid="doc-active-name">{doc.filename}</div>
            <div className="overline text-[9px] text-slate-500">{doc.group}</div>
          </div>
          {toolbar(false)}
        </div>
        <div className="h-[40dvh] min-h-[220px] max-h-[520px] overflow-auto bg-slate-100 p-2" data-testid="doc-preview-pane">
          {preview(zoom, false)}
        </div>
      </div>

      {/* Portalled to body — the dialog itself is transformed, which would otherwise
          trap a `fixed` overlay inside the modal box. */}
      {fs && createPortal(
        <div className="pointer-events-auto fixed inset-0 z-[70] flex flex-col bg-black/95" data-testid="doc-fullscreen-overlay">
          <div className="flex items-center justify-between gap-2 border-b border-white/20 px-3 py-2">
            <div className="min-w-0 truncate text-xs font-semibold text-white">{doc.filename}</div>
            <div className="flex items-center gap-1">
              {toolbar(true)}
              <button type="button" onClick={() => setFs(false)} title="Close full screen"
                className="inline-flex h-7 w-7 items-center justify-center border border-white/30 text-white hover:bg-white/10"
                data-testid="doc-fullscreen-close"><X size={14} /></button>
            </div>
          </div>
          <div className="flex-1 overflow-auto p-3">{preview(zoom, true)}</div>
        </div>,
        document.body,
      )}
    </div>
  );
}
