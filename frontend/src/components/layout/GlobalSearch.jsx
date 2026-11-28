import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CornerDownLeft, FileSignature, GraduationCap, Layers, Loader2, Search, Users, Users2 } from "lucide-react";
import { api } from "@/lib/api";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { dashboardPath } from "@/erp/registry";

const RECORD_ICON = { candidate: GraduationCap, batch: Layers, staff: Users, vendor: Users2, payment: FileSignature };

// Ctrl+K palette: authorised screens + records at the user's mapped centers.
export default function GlobalSearch({ open, onOpenChange, modules, onPickModule }) {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [groups, setGroups] = useState([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => { if (!open) { setQ(""); setGroups([]); } }, [open]);

  useEffect(() => {
    const needle = q.trim();
    if (needle.length < 2) { setGroups([]); setBusy(false); return undefined; }
    let stale = false;
    setBusy(true);
    const id = setTimeout(() => {
      api.get("/erp/search", { params: { q: needle } })
        .then((r) => { if (!stale) setGroups(r.data?.groups || []); })
        .catch(() => { if (!stale) setGroups([]); })
        .finally(() => { if (!stale) setBusy(false); });
    }, 250);
    return () => { stale = true; clearTimeout(id); };
  }, [q]);

  const screens = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const dashboards = modules.map((m) => ({ id: `dash-${m.key}`, label: `${m.label} Dashboard`, to: dashboardPath(m.key), icon: m.icon, module: m }));
    if (!needle) return dashboards;
    const all = [...dashboards, ...modules.flatMap((m) => m.items.map((it) => ({ ...it, module: m })))];
    return all.filter((s) => `${s.label} ${s.module.label}`.toLowerCase().includes(needle)).slice(0, 8);
  }, [q, modules]);

  const go = (to, moduleKey) => {
    if (moduleKey) onPickModule(moduleKey);
    onOpenChange(false);
    nav(to);
  };

  const typed = q.trim().length >= 2;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="overflow-hidden p-0 max-w-xl top-[18%] translate-y-0" aria-describedby={undefined} data-testid="global-search-dialog">
        <DialogTitle className="sr-only">Search screens and records</DialogTitle>
        <Command shouldFilter={false} className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:text-[11px] [&_[cmdk-group-heading]]:font-bold [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-slate-500">
          <CommandInput value={q} onValueChange={setQ} placeholder="Search screens, candidates, batches, staff, vendors, payments…" data-testid="global-search-input" className="h-12" />
          <CommandList className="max-h-[60vh]">
            {typed && !busy && screens.length === 0 && groups.length === 0 && (
              <CommandEmpty data-testid="global-search-empty">No matching screen or record in your centers.</CommandEmpty>
            )}
            {screens.length > 0 && (
              <CommandGroup heading={typed ? "Screens" : "Module dashboards"}>
                {screens.map((s) => {
                  const Icon = s.icon;
                  return (
                    <CommandItem key={`${s.module.key}-${s.id}`} value={`${s.module.key}-${s.id}`} onSelect={() => go(s.to, s.module.key)}
                      className="gap-3 cursor-pointer" data-testid={`search-screen-${s.id}`}>
                      <span className="w-7 h-7 rounded-md flex items-center justify-center shrink-0" style={{ background: s.module.theme.soft, color: s.module.theme.primary }}>
                        <Icon size={15} />
                      </span>
                      <span className="flex-1 min-w-0">
                        <span className="block text-sm font-medium truncate">{s.label}</span>
                        <span className="block text-[11px] text-slate-500 truncate">{s.module.label}</span>
                      </span>
                      <CornerDownLeft size={13} className="text-slate-400" />
                    </CommandItem>
                  );
                })}
              </CommandGroup>
            )}
            {groups.map((g) => {
              const Icon = RECORD_ICON[g.type] || Search;
              return (
                <CommandGroup key={g.type} heading={g.label}>
                  {g.items.map((r) => (
                    <CommandItem key={`${g.type}-${r.id}`} value={`${g.type}-${r.id}`} onSelect={() => go(r.link)}
                      className="gap-3 cursor-pointer" data-testid={`search-record-${g.type}-${r.id}`}>
                      <span className="w-7 h-7 rounded-md bg-slate-100 text-slate-600 flex items-center justify-center shrink-0"><Icon size={15} /></span>
                      <span className="flex-1 min-w-0">
                        <span className="block text-sm font-medium truncate">{r.title}</span>
                        {r.sub && <span className="block text-[11px] text-slate-500 truncate">{r.sub}</span>}
                      </span>
                    </CommandItem>
                  ))}
                </CommandGroup>
              );
            })}
            {busy && (
              <div className="flex items-center gap-2 px-4 py-3 text-xs text-slate-500" data-testid="global-search-loading">
                <Loader2 size={13} className="animate-spin" /> Searching records in your centers…
              </div>
            )}
          </CommandList>
          <div className="border-t px-3 py-2 text-[11px] text-slate-500 flex items-center justify-between">
            <span>Records are limited to the centers mapped to you.</span>
            <kbd className="border rounded px-1.5 py-0.5 font-semibold">Esc</kbd>
          </div>
        </Command>
      </DialogContent>
    </Dialog>
  );
}
