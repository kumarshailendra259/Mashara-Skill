import React, { useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Download, FileSpreadsheet, Info } from "lucide-react";
import { PORTAL_THEME, download, pill } from "./importshared";

export function TemplatesTab({ meta }) {
  const [withData, setWithData] = useState(true);
  const reports = meta?.reports || [];
  return (
    <div className="space-y-4" data-testid="pi-templates-tab">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-[var(--muted)] max-w-4xl">
          Every template is built from this application as it stands right now — the columns, dropdowns, accepted values
          and rules come from the live database, master data and your own company and centre access. A template you fill in
          and upload maps itself: no column matching is needed.
        </p>
        <label className="flex items-center gap-2 text-xs whitespace-nowrap">
          <Checkbox checked={withData} onCheckedChange={(v) => setWithData(!!v)} data-testid="pi-tpl-with-data" />
          Include my authorised master data (IDs + dropdowns)
        </label>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button className="brand-btn rounded-none gap-1" onClick={() => download(`/portal-import/templates.zip?with_data=${withData}`, "Mashara-import-templates.zip")} data-testid="pi-tpl-all">
          <Download size={14} /> Download all {reports.length} templates (ZIP)
        </Button>
        {Object.entries(PORTAL_THEME).map(([k, th]) => (
          <Button key={k} variant="outline" className="rounded-none gap-1" onClick={() => download(`/portal-import/templates.zip?portal=${k}&with_data=${withData}`, `${th.label}-templates.zip`)} data-testid={`pi-tpl-zip-${k}`}>
            <Download size={14} /> All {th.label} templates
          </Button>
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        {Object.entries(PORTAL_THEME).map(([k, th]) => (
          <div key={k} className="swiss-card overflow-hidden" data-testid={`pi-tpl-card-${k}`}>
            <div className={`${th.bar} h-1`} />
            <div className="p-4 space-y-2">
              <h3 className={`font-heading text-lg font-bold ${th.text}`}>{th.label}</h3>
              {reports.filter((r) => r.portal === k).map((r) => (
                <div key={r.key} className="border border-[var(--border)] p-2 space-y-1" data-testid={`pi-tpl-${r.key}`}>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-xs font-semibold flex items-center gap-1"><FileSpreadsheet size={12} className="text-[var(--muted)]" /> {r.label}</div>
                      <div className="text-[10px] text-[var(--muted)]">{r.file} → {r.module} · {r.fields.length} columns, {r.fields.filter((f) => f.required).length} mandatory</div>
                    </div>
                    <Button size="sm" variant="outline" className="rounded-none h-7 gap-1 text-[11px]" onClick={() => download(`/portal-import/templates/${r.key}.xlsx?with_data=${withData}`, "")} data-testid={`pi-tpl-dl-${r.key}`}>
                      <Download size={11} /> Excel
                    </Button>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {r.companion && <span className={`${pill} bg-sky-50 text-sky-900 border-sky-300`}>+ “{r.companion}” sheet</span>}
                    {r.financial && <span className={`${pill} bg-purple-50 text-purple-800 border-purple-300`}>Reconciled only</span>}
                    <span className={`${pill} bg-amber-50 text-amber-900 border-amber-300`}>Format: verification required</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="border-l-4 border-amber-500 bg-amber-50 p-3 text-xs flex gap-2" data-testid="pi-tpl-note">
        <Info size={14} className="shrink-0 mt-0.5 text-amber-700" />
        <span>
          <b>Format: verification required.</b> The exact column titles the portals print are not published, so the import engine
          matches them by meaning instead of assuming a layout. The first time you upload an original portal report, confirm the
          columns once and tick “remember this mapping” — that report format is then recognised automatically from then on.
          You can always avoid matching altogether by filling in the Mashara template above.
        </span>
      </div>
    </div>
  );
}
