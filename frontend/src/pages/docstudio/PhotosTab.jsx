import React, { useCallback, useEffect, useState } from "react";
import { api, formatError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ImageUp, Link2, Trash2 } from "lucide-react";
import { DS, dsUrl, pill } from "./shared";

export function PhotosTab() {
  const [rows, setRows] = useState([]);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [keys, setKeys] = useState({});

  const load = useCallback(async () => {
    try { setRows((await api.get(`${DS}/photos`, { params: { status } })).data || []); }
    catch (e) { toast.error(formatError(e)); }
  }, [status]);
  useEffect(() => { load(); }, [load]);

  const upload = async (files) => {
    if (!files?.length) return;
    setBusy(true);
    try {
      const fd = new FormData();
      Array.from(files).forEach((f) => fd.append("files", f));
      const r = await api.post(`${DS}/photos`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      const { matched, unmatched, oversized } = r.data;
      toast.success(`${matched.length} photo(s) matched by file name, ${unmatched.length} need a candidate ID.`);
      if (oversized.length) toast.error(`${oversized.length} file(s) were over 3 MB and were not stored.`);
      load();
    } catch (e) { toast.error(formatError(e)); }
    finally { setBusy(false); }
  };

  const attach = async (p) => {
    const key = (keys[p.id] || "").trim();
    if (!key) return toast.error("Type the candidate or employee ID this photo belongs to.");
    try { await api.post(`${DS}/photos/${p.id}/attach`, { match_key: key }); toast.success("Photo attached."); load(); }
    catch (e) { toast.error(formatError(e)); }
  };

  const remove = async (p) => {
    if (!window.confirm(`Delete ${p.filename}?`)) return;
    try { await api.delete(`${DS}/photos/${p.id}`); load(); }
    catch (e) { toast.error(formatError(e)); }
  };

  return (
    <div className="space-y-3" data-testid="ds-photos-tab">
      <div className="swiss-card p-3 space-y-2">
        <div className="font-heading text-sm font-bold">Candidate photographs</div>
        <p className="text-[11px] text-[var(--muted)] max-w-3xl">
          Name each file after the candidate ID — <code>CAND-0001.jpg</code> — and it attaches itself. Photos are printed only
          where a template has a photo box, such as an ID card.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Input type="file" accept="image/*" multiple onChange={(e) => upload(e.target.files)}
            className="h-8 rounded-none text-xs w-80" data-testid="ds-photos-file" />
          <span className="text-[11px] text-[var(--muted)]">{busy ? "Uploading…" : "Up to 3 MB each"}</span>
          <select value={status} onChange={(e) => setStatus(e.target.value)}
            className="h-8 border border-[var(--border)] text-xs px-2 ml-auto" data-testid="ds-photos-filter">
            <option value="">All photos</option>
            <option value="matched">Matched</option>
            <option value="unmatched">Needs a candidate ID</option>
          </select>
        </div>
      </div>

      <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-5 xl:grid-cols-6">
        {rows.map((p) => (
          <div key={p.id} className="swiss-card p-2 space-y-1.5" data-testid={`ds-photo-${p.id}`}>
            <img src={dsUrl(`/photos/${p.id}/file`)} alt={p.filename} className="w-full h-28 object-cover border border-[var(--border)]" />
            <div className="text-[10px] truncate" title={p.filename}>{p.filename}</div>
            <span className={`${pill} ${p.status === "matched" ? "bg-emerald-50 text-emerald-800 border-emerald-300" : "bg-amber-50 text-amber-900 border-amber-300"}`}>
              {p.status === "matched" ? p.match_key : "no ID"}
            </span>
            {p.status !== "matched" && (
              <div className="flex gap-1">
                <Input value={keys[p.id] || ""} onChange={(e) => setKeys({ ...keys, [p.id]: e.target.value })}
                  placeholder="Candidate ID" className="h-6 rounded-none text-[10px] px-1" data-testid={`ds-photo-key-${p.id}`} />
                <Button size="sm" variant="outline" className="rounded-none h-6 w-6 p-0" onClick={() => attach(p)} data-testid={`ds-photo-attach-${p.id}`}>
                  <Link2 size={11} />
                </Button>
              </div>
            )}
            <Button size="sm" variant="outline" className="rounded-none h-6 w-full text-[10px] gap-1 text-red-700"
              onClick={() => remove(p)} data-testid={`ds-photo-del-${p.id}`}><Trash2 size={10} /> Remove</Button>
          </div>
        ))}
        {!rows.length && (
          <div className="swiss-card p-6 text-sm text-[var(--muted)] col-span-full flex items-center gap-2" data-testid="ds-photos-empty">
            <ImageUp size={16} /> No photo uploaded yet.
          </div>
        )}
      </div>
    </div>
  );
}
