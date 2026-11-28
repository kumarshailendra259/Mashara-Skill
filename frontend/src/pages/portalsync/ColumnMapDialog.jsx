import React, { useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const NONE = "none";

// Shown when a report's column titles were not recognised: the admin says which column is which.
export function ColumnMapDialog({ importId, onClose, onDone, meta }) {
  const [imp, setImp] = useState(null);
  const [tableIdx, setTableIdx] = useState(null);
  const [dataType, setDataType] = useState("");
  const [map, setMap] = useState({});
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!importId) return;
    setImp(null); setMap({}); setDataType("");
    api.get(`/portal-sync/imports/${importId}`).then((r) => {
      setImp(r.data);
      const t = (r.data.tables || []).find((x) => x.state === "needs_mapping");
      setTableIdx(t ? t.idx : null);
      setDataType(t?.detected_type || "");
    }).catch((e) => { toast.error(formatError(e)); onClose(); });
  }, [importId]); // eslint-disable-line react-hooks/exhaustive-deps

  const table = imp?.tables?.find((t) => t.idx === tableIdx);
  const fields = (meta?.fields || {})[dataType] || [];

  const submit = async () => {
    setBusy(true);
    try {
      await api.post(`/portal-sync/imports/${importId}/map`, { table_idx: tableIdx, data_type: dataType, column_map: map });
      toast.success("Columns matched. The report has been read and sent to Review.");
      onDone();
      onClose();
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  return (
    <Dialog open={!!importId} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="ps-colmap-dialog">
        <DialogHeader>
          <DialogTitle>Match the report columns</DialogTitle>
          <DialogDescription>
            Mashara could not tell which column is which in this report. Choose the matching column for each item.
            Your choice is remembered for this portal.
          </DialogDescription>
        </DialogHeader>
        {!table ? <div className="text-sm text-[var(--muted)] py-6">Loading…</div> : (
          <div className="space-y-3">
            <div className="text-xs text-[var(--muted)]">{table.name} · {table.n_rows} row(s)</div>
            <div>
              <Label className="overline">This report contains *</Label>
              <Select value={dataType || NONE} onValueChange={(v) => { setDataType(v === NONE ? "" : v); setMap({}); }}>
                <SelectTrigger className="rounded-none" data-testid="ps-colmap-type"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>Choose…</SelectItem>
                  {(meta?.data_types || []).map((d) => <SelectItem key={d.key} value={d.key}>{d.label}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            {dataType && (
              <div className="grid sm:grid-cols-2 gap-x-4 gap-y-2">
                {fields.map((f) => (
                  <div key={f.field}>
                    <Label className="overline">{f.label}{f.required ? " *" : ""}</Label>
                    <Select value={map[f.field] || NONE}
                      onValueChange={(v) => setMap((m) => { const n = { ...m }; if (v === NONE) delete n[f.field]; else n[f.field] = v; return n; })}>
                      <SelectTrigger className="rounded-none h-8 text-xs" data-testid={`ps-colmap-${f.field}`}><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value={NONE}>Detect automatically / not in report</SelectItem>
                        {table.headers.map((h) => <SelectItem key={h} value={h}>{h}</SelectItem>)}
                      </SelectContent>
                    </Select>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" className="rounded-none" onClick={onClose} data-testid="ps-colmap-cancel">Cancel</Button>
          <Button className="brand-btn rounded-none" disabled={busy || !dataType} onClick={submit} data-testid="ps-colmap-submit">
            {busy ? "Reading…" : "Read report"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
