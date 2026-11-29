import React, { useState } from "react";
import { Eye, Layers, Pencil, Plus, RefreshCw, Target, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import CenterShell, { useCenterPage } from "@/pages/center/CenterShell";
import { Btn } from "@/pages/center/kit";
import { run, useRefs } from "@/pages/center/parts";
import WorkOrderFormModal from "@/components/batch/WorkOrderFormModal";
import WorkOrderViewModal from "@/components/batch/WorkOrderViewModal";
import TargetFormDialog from "@/components/batch/TargetFormDialog";

const CLOSED = { open: false, list: [], loading: false };

export default function WorkOrdersPage() {
  const ctl = useCenterPage("work-orders");
  const refs = useRefs();
  const can = ctl.data?.can || {};
  const canBatch = Boolean(ctl.data?.pages?.includes("batches"));
  const [woForm, setWoForm] = useState({ open: false, initial: null });
  const [woView, setWoView] = useState(CLOSED);
  const [target, setTarget] = useState({ open: false, initial: null });
  const [busy, setBusy] = useState(false);

  const viewWo = async (row) => {
    setWoView({ open: true, list: [], loading: true });
    const r = await run(() => api.get(`/work-orders/${row.id}`));
    setWoView(r ? { open: true, list: [r.data], loading: false } : CLOSED);
  };
  const editWo = async (row) => {
    const r = await run(() => api.get(`/work-orders/${row.id}`));
    if (r) setWoForm({ open: true, initial: r.data });
  };
  const deleteWo = async (wo) => {
    if (!window.confirm(`Delete work order ${wo.wo_number}? This cannot be undone.`)) return;
    if (await run(() => api.delete(`/work-orders/${wo.id}`), "Work order deleted")) { setWoView(CLOSED); ctl.load(); }
  };
  const editTarget = async (row) => {
    const r = await run(() => api.get(`/batch-targets/${row.id}`));
    if (r) setTarget({ open: true, initial: r.data });
  };
  const deleteTarget = async (row) => {
    if (!window.confirm(`Delete the ${row.year} target of ${row.project}? Only a target with no batch can be deleted.`)) return;
    if (await run(() => api.delete(`/batch-targets/${row.id}`), "Target deleted")) ctl.load();
  };
  const recount = async () => {
    setBusy(true);
    const r = await run(() => api.post("/batch-management/reconcile-allocations"), "Allocated and remaining seats recalculated from the batches");
    setBusy(false);
    if (r) ctl.load();
  };

  const woActions = (r) => (
    <>
      <Btn tone="ghost" icon={Eye} onClick={() => viewWo(r)} data-testid={`wo-view-${r.id}`}>View</Btn>
      {can.write && <Btn tone="ghost" icon={Pencil} onClick={() => editWo(r)} data-testid={`wo-edit-${r.id}`}>Edit</Btn>}
      {can.admin && <Btn tone="ghost" icon={Trash2} onClick={() => deleteWo(r)} className="hover:text-red-700" data-testid={`wo-delete-${r.id}`} aria-label="Delete work order" />}
    </>
  );
  const targetActions = (r) => (
    <>
      {canBatch && r.remaining > 0 && (
        <Btn icon={Layers} onClick={() => ctl.navigate(`/center/batches?new=1&target=${r.id}`)} data-testid={`target-create-batch-${r.id}`}>Create Batch</Btn>
      )}
      {can.write && <Btn tone="ghost" icon={Pencil} onClick={() => editTarget(r)} data-testid={`target-edit-${r.id}`}>Edit</Btn>}
      {can.admin && <Btn tone="ghost" icon={Trash2} onClick={() => deleteTarget(r)} className="hover:text-red-700" data-testid={`target-delete-${r.id}`} aria-label="Delete target" />}
    </>
  );

  return (
    <>
      <CenterShell ctl={ctl} title="Work Orders & Target Allocation" subtitle="Sanctioned work orders, targets and how much is allocated to batches" icon={Target}
        views={[
          { key: "register", label: "Work Order Register", table: "main" },
          { key: "targets", label: "Target Allocation", table: "targets", rowActions: targetActions },
          { key: "unallocated", label: "Unallocated Targets", table: "unallocated", rowActions: targetActions },
          { key: "history", label: "Allocation History", table: "history" },
        ]}
        rowActions={woActions} onRowClick={viewWo}
        viewToolbar={({ view }) => (view.key === "targets" && can.write
          ? <Btn icon={RefreshCw} onClick={recount} disabled={busy} data-testid="targets-recount">{busy ? "Recalculating…" : "Recalculate allocation"}</Btn> : null)}
        headerActions={can.write && (
          <>
            <Btn icon={Plus} onClick={() => setTarget({ open: true, initial: null })} data-testid="target-add">Allocate Target</Btn>
            <Btn tone="primary" icon={Plus} onClick={() => setWoForm({ open: true, initial: null })} data-testid="wo-add">New Work Order</Btn>
          </>
        )} />

      <WorkOrderFormModal open={woForm.open} initial={woForm.initial} prefill={null} onClose={() => setWoForm({ open: false, initial: null })}
        onSaved={ctl.load} projects={refs.projects} centers={refs.centers} companies={refs.companies} />
      <WorkOrderViewModal open={woView.open} list={woView.list} loading={woView.loading} onClose={() => setWoView(CLOSED)}
        onEdit={(wo) => { setWoView(CLOSED); setWoForm({ open: true, initial: wo }); }} onDelete={deleteWo}
        canManage={Boolean(can.write)} canDelete={Boolean(can.admin)} />
      <TargetFormDialog open={target.open} initial={target.initial} onClose={() => setTarget({ open: false, initial: null })}
        onSaved={ctl.load} projects={refs.projects} centers={refs.centers} companies={refs.companies} />
    </>
  );
}
