import React, { useEffect, useState } from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { Dialog, DialogOverlay, DialogPortal } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { Maximize2, Minimize2, X } from "lucide-react";

// Centralized approval modal used by every approval surface.
// Layout contract: sticky header · scrollable middle · sticky footer.
// Desktop 95vw / max 1600px / max 92dvh · mobile full-screen 100dvh.
const SIZES = {
  wide: "sm:w-[95vw] sm:max-w-[1600px] sm:max-h-[92dvh]",
  compact: "sm:w-[95vw] sm:max-w-[820px] sm:max-h-[92dvh]",
};

export function ApprovalDialog({
  open, onOpenChange, title, meta = null, footer = null,
  size = "wide", allowMaximize = true, testId = "approval-dialog", children,
}) {
  const [maxed, setMaxed] = useState(false);
  useEffect(() => { if (!open) setMaxed(false); }, [open]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogPortal>
        <DialogOverlay className="bg-black/70" />
        <DialogPrimitive.Content
          aria-describedby={undefined}
          onOpenAutoFocus={(e) => e.preventDefault()}
          data-testid={testId}
          className={cn(
            "fixed left-1/2 top-1/2 z-50 flex -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden",
            "w-screen h-[100dvh] max-w-none border border-[var(--border)] bg-white shadow-2xl outline-none",
            "data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=closed]:animate-out data-[state=closed]:fade-out-0",
            maxed ? "sm:w-screen sm:h-[100dvh] sm:max-w-none" : cn("sm:h-auto", SIZES[size] || SIZES.wide),
          )}
        >
          <div className="shrink-0 flex items-start gap-3 border-b border-[var(--border)] bg-white px-4 py-3 pt-[max(0.75rem,env(safe-area-inset-top))] sm:pt-3">
            <div className="min-w-0 flex-1">
              <DialogPrimitive.Title className="font-heading text-base md:text-lg font-bold text-slate-900 truncate" data-testid="approval-dialog-title">
                {title}
              </DialogPrimitive.Title>
              {meta && <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">{meta}</div>}
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {allowMaximize && (
                <button
                  type="button"
                  onClick={() => setMaxed((m) => !m)}
                  title={maxed ? "Restore size" : "Maximize"}
                  className="hidden sm:inline-flex h-8 w-8 items-center justify-center border border-[var(--border)] text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                  data-testid="approval-dialog-maximize"
                >
                  {maxed ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
                </button>
              )}
              <DialogPrimitive.Close
                className="inline-flex h-8 w-8 items-center justify-center border border-[var(--border)] text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                data-testid="approval-dialog-close"
              >
                <X size={16} />
                <span className="sr-only">Close</span>
              </DialogPrimitive.Close>
            </div>
          </div>

          {children}

          {footer && (
            <div className="shrink-0 border-t border-[var(--border)] bg-white px-4 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]" data-testid="approval-dialog-footer">
              {footer}
            </div>
          )}
        </DialogPrimitive.Content>
      </DialogPortal>
    </Dialog>
  );
}

// 55 / 45 split on desktop, stacked on mobile. Each column scrolls on its own so
// long attachment previews can never push the modal past the viewport.
export function ApprovalColumns({ left, right, rightLabel = "Documents" }) {
  return (
    <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain lg:flex lg:flex-col lg:overflow-hidden" data-testid="approval-dialog-body">
      {/* lg: flex chain (not h-full) — the dialog is h-auto + max-h, so a % height never
          resolves and the columns would be clipped instead of scrolling. */}
      <div className="grid grid-cols-1 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,55fr)_minmax(0,45fr)] lg:grid-rows-[minmax(0,1fr)]">
        <div className="min-w-0 space-y-3 px-4 py-4 lg:min-h-0 lg:overflow-y-auto lg:overscroll-contain" data-testid="approval-col-left">
          {left}
        </div>
        <div className="min-w-0 border-t border-[var(--border)] bg-slate-50/70 px-4 py-4 lg:min-h-0 lg:overflow-y-auto lg:overscroll-contain lg:border-l lg:border-t-0" data-testid="approval-col-right">
          <div className="overline text-[10px] font-bold text-slate-600 mb-2">{rightLabel}</div>
          {right}
        </div>
      </div>
    </div>
  );
}

// Single-column scrollable body for the smaller approval modals.
export function ApprovalBody({ children }) {
  return (
    <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain px-4 py-4" data-testid="approval-dialog-body">
      {children}
    </div>
  );
}
