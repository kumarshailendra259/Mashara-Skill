import React, { useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Download, Eye, RefreshCw, ShieldCheck } from "lucide-react";
import { ALL, Empty, Field, Loading, SelectBox, downloadCsv } from "./common";

const MODULES = ["billing_draft", "invoice", "income_receipt", "policy", "recovery",
  "tds_receivable", "mandays", "report"];

export default function AuditTab() {
  const [module, setModule] = useState(ALL);
  const [recordId, setRecordId] = useState("");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(null);

  const load = () => {
    setLoading(true);
    api.get("/income/audit", {
      params: { module: module === ALL ? undefined : module, record_id: recordId || undefined, limit: 300 },
    })
      .then((r) => setRows(r.data.rows || []))
      .catch((e) => toast.error(formatError(e)))
      .finally(() => setLoading(false));
  };
  useEffect(load, [module]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="space-y-4" data-testid="income-audit">
      <div className="swiss-card p-3 grid grid-cols-1 md:grid-cols-4 gap-3 no-print">
        <Field label="Module">
          <SelectBox value={module} onChange={setModule} testId="au-module" allLabel="All modules"
            options={MODULES.map((m) => ({ value: m, label: m.replace("_", " ") }))} />
        </Field>
        <Field label="Record id">
          <Input value={recordId} onChange={(e) => setRecordId(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()}
            className="rounded-none" placeholder="Invoice / bill / receipt id" data-testid="au-record" />
        </Field>
        <div className="flex items-end gap-2 md:col-span-2">
          <Button variant="outline" className="rounded-none gap-1" onClick={load} data-testid="au-refresh">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} /> Search
          </Button>
          <Button variant="outline" className="rounded-none gap-1" onClick={() => downloadCsv("audit_trail", {})}
            data-testid="au-export"><Download size={13} /> CSV</Button>
        </div>
      </div>

      <div className="swiss-card overflow-x-auto" data-testid="au-table">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-[var(--border)] overline bg-gray-50">
            <th className="text-left p-3">When</th>
            <th className="text-left p-3">User</th>
            <th className="text-left p-3">Action</th>
            <th className="text-left p-3">Module</th>
            <th className="text-left p-3">Record</th>
            <th className="text-left p-3">Reason</th>
            <th className="text-right p-3">Detail</th>
          </tr></thead>
          <tbody>
            {loading && <Loading cols={7} />}
            {!loading && !rows.length && <Empty cols={7} icon={ShieldCheck} label="No audit entry for this filter" />}
            {!loading && rows.map((r) => (
              <tr key={r.id} className="border-b border-[var(--border)] hover:bg-gray-50" data-testid={`au-row-${r.id}`}>
                <td className="p-3 num text-xs">{String(r.at || "").slice(0, 19).replace("T", " ")}</td>
                <td className="p-3 text-xs">{r.user_name || "—"}</td>
                <td className="p-3 text-xs font-semibold">{r.action}</td>
                <td className="p-3 text-xs">{(r.module || "").replace("_", " ")}</td>
                <td className="p-3 text-[10px] text-[var(--muted)] font-mono">{(r.record_id || "").slice(0, 12)}…</td>
                <td className="p-3 text-xs max-w-xs truncate" title={r.reason}>{r.reason || "—"}</td>
                <td className="p-3 text-right">
                  <Button size="sm" variant="ghost" className="rounded-none" onClick={() => setOpen(r)}
                    data-testid={`au-open-${r.id}`}><Eye size={13} /></Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={!!open} onOpenChange={(v) => !v && setOpen(null)}>
        <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto rounded-none" data-testid="au-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading">{open?.action} · {open?.module}</DialogTitle>
          </DialogHeader>
          <div className="text-xs space-y-2">
            <div><span className="overline">User</span> — {open?.user_name} · {String(open?.at || "").slice(0, 19).replace("T", " ")}</div>
            {open?.reason && <div><span className="overline">Reason</span> — {open.reason}</div>}
            {open?.before && (
              <div>
                <div className="overline">Before</div>
                <pre className="bg-gray-50 p-2 overflow-x-auto text-[10px] max-h-48">{JSON.stringify(open.before, null, 1)}</pre>
              </div>
            )}
            {open?.after && (
              <div>
                <div className="overline">After</div>
                <pre className="bg-gray-50 p-2 overflow-x-auto text-[10px] max-h-48">{JSON.stringify(open.after, null, 1)}</pre>
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
