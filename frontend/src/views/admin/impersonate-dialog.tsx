"use client";
import { useEffect, useState } from "react";
import { Eye, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/form";
import { ErrorNote } from "@/components/ui/misc";

export type ImpTarget = { id: number; name: string; email: string; partner_code: string };

/** Confirmation modal for "Login as Partner". Creates a server-side, time-limited session. */
export function ImpersonateDialog({ target, onClose, perms, defaultMode = "view" }: {
  target: ImpTarget | null; onClose: () => void; perms: string[]; defaultMode?: "view" | "manage";
}) {
  const canView = perms.includes("partners.impersonate_view");
  const canManage = perms.includes("partners.impersonate_manage");
  const [mode, setMode] = useState<"view" | "manage">(defaultMode);
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setReason(""); setErr(null); setMode(defaultMode === "manage" && canManage ? "manage" : canView ? "view" : "manage"); }, [target, defaultMode, canManage, canView]);
  async function start() {
    setBusy(true); setErr(null);
    try {
      const r = await api<{ redirect: string }>(`/api/admin/partners/${target!.id}/impersonate`, { json: { reason, mode } });
      window.location.href = r.redirect;
    } catch (e) { setErr(e); setBusy(false); }
  }
  const opt = (m: "view" | "manage", title: string, desc: string, allowed: boolean) => (
    <button type="button" disabled={!allowed} onClick={() => setMode(m)}
      className={cn("rounded-lg border p-3 text-left text-[12px] disabled:cursor-not-allowed disabled:opacity-40",
        mode === m ? "border-navy bg-navy-soft" : "border-line hover:bg-canvas")}>
      <div className="flex items-center gap-1.5 text-[13px] font-semibold text-navy">{m === "view" ? <Eye className="size-3.5" /> : <ShieldCheck className="size-3.5" />}{title}</div>
      <p className="mt-0.5 text-ink-muted">{desc}</p>
      {!allowed && <p className="mt-1 text-danger">Not granted to your role</p>}
    </button>
  );
  return (
    <Dialog open={!!target} onOpenChange={(o) => !o && onClose()} title="Login as Partner"
      description="You will see the partner's dashboard exactly as they do. The session is time-limited and fully audited."
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button>
        <Button onClick={start} loading={busy} disabled={reason.trim().length < 5}>Confirm & access account</Button></>}>
      {target && (
        <div className="space-y-4 text-[13px]">
          <div className="grid grid-cols-3 gap-2 rounded-lg bg-canvas p-3">
            <div><div className="text-[11px] text-ink-muted">Partner</div><div className="font-medium">{target.name}</div></div>
            <div className="min-w-0"><div className="text-[11px] text-ink-muted">Email</div><div className="truncate">{target.email}</div></div>
            <div><div className="text-[11px] text-ink-muted">Partner ID</div><div className="font-mono">{target.partner_code}</div></div>
          </div>
          <div className="grid grid-cols-2 gap-2">
            {opt("view", "View only", "Inspect everything. No changes can be made.", canView)}
            {opt("manage", "Support / Manage", "Permitted actions on their behalf, each confirmed and logged as yours.", canManage)}
          </div>
          <Field label="Reason for access (recorded in the audit log)"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Ticket #1234 – partner cannot see their QR code" /></Field>
          <p className="text-[11px] text-ink-faint">You never see or need the partner&apos;s password. Admin pages are unavailable until you exit.</p>
          <ErrorNote error={err} />
        </div>
      )}
    </Dialog>
  );
}
