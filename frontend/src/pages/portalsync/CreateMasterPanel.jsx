import React, { useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Plus } from "lucide-react";

const KINDS = {
  job_role: { title: "job role / course", fields: [["name", "Job Role / Course name"], ["qp_code", "QP Code"], ["sector", "Sector"], ["nsqf_level", "NSQF Level"]] },
  project: { title: "project", fields: [["name", "Project name"], ["description", "Description"]] },
  center: { title: "training centre", fields: [["name", "Centre name"], ["city", "City"], ["state", "State"]] },
};

function Picker({ label, value, onChange, items, testid }) {
  return (
    <div>
      <Label className="overline">{label} <span className="text-red-600">*</span></Label>
      <select className="w-full border border-[var(--border)] h-8 text-xs px-1 bg-white" value={value}
        onChange={(e) => onChange(e.target.value)} data-testid={testid}>
        <option value="">— choose —</option>
        {items.map((o) => <option key={o.id} value={o.id}>{o.label || o.name}{o.sub ? ` · ${o.sub}` : ""}</option>)}
      </select>
    </div>
  );
}

/** Create a master record the uploaded file refers to, then link the file's value to it. */
export function CreateMasterPanel({ kind, value, portal, reportKey, onDone }) {
  const spec = KINDS[kind];
  const [vals, setVals] = useState({ name: value || "" });
  const [map, setMap] = useState({ company_id: "", project_id: "", partner_id: "" });
  const [opts, setOpts] = useState({ company: [], project: [], partner: [] });
  const [busy, setBusy] = useState(false);

  useEffect(() => { setVals({ name: value || "" }); }, [value, kind]);
  useEffect(() => {
    if (kind !== "center") return;
    Promise.all([
      api.get("/portal-import/pending/options", { params: { kind: "company", q: "" } }).catch(() => ({ data: [] })),
      api.get("/portal-import/pending/options", { params: { kind: "project", q: "" } }).catch(() => ({ data: [] })),
      api.get("/entities/partner").catch(() => ({ data: [] })),
    ]).then(([c, p, pa]) => setOpts({ company: c.data || [], project: p.data || [], partner: (pa.data || []).map((x) => ({ id: x.id, label: x.name })) }));
  }, [kind]);

  if (!spec) return null;
  const save = async () => {
    setBusy(true);
    try {
      const fields = { ...vals, ...(kind === "center" ? { ...map, mappings: [map] } : {}) };
      const r = await api.post("/portal-import/pending/create-master", {
        kind, source_value: value, portal: portal || "", report_key: reportKey || "", fields,
      });
      toast.success(`${spec.title} created · ${r.data.cleared} waiting row(s) cleared`);
      onDone?.(r.data);
    } catch (e) { toast.error(formatError(e)); } finally { setBusy(false); }
  };

  return (
    <div className="border border-dashed border-[var(--border)] p-2 space-y-2" data-testid="pi-create-master">
      <div className="overline">Not in Mashara yet? Create this {spec.title}</div>
      <div className="grid sm:grid-cols-2 gap-2">
        {spec.fields.map(([k, lbl]) => (
          <div key={k}>
            <Label className="overline">{lbl}{k === "name" && <span className="text-red-600"> *</span>}</Label>
            <Input value={vals[k] ?? ""} onChange={(e) => setVals((o) => ({ ...o, [k]: e.target.value }))}
              className="rounded-none h-8 text-xs" data-testid={`pi-create-${k}`} />
          </div>
        ))}
        {kind === "center" && (
          <>
            <Picker label="Company" value={map.company_id} items={opts.company} testid="pi-create-company"
              onChange={(v) => setMap((o) => ({ ...o, company_id: v }))} />
            <Picker label="Project" value={map.project_id} items={opts.project} testid="pi-create-project"
              onChange={(v) => setMap((o) => ({ ...o, project_id: v }))} />
            <Picker label="Partner" value={map.partner_id} items={opts.partner} testid="pi-create-partner"
              onChange={(v) => setMap((o) => ({ ...o, partner_id: v }))} />
          </>
        )}
      </div>
      <p className="text-[11px] text-[var(--muted)]">
        It is created in the master with a fresh Mashara code, and “{value}” is remembered as pointing at it
        for every future import.
      </p>
      <Button size="sm" className="brand-btn rounded-none gap-1" disabled={busy || !vals.name}
        onClick={save} data-testid="pi-create-master-save"><Plus size={13} /> {busy ? "Creating…" : `Create ${spec.title}`}</Button>
    </div>
  );
}
