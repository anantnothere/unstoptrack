"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/form";
import { useToast } from "@/components/ui/toast";

/** Approve / reject / suspend / reactivate an account (partner or agency). */
export function AccountActions({ status, endpoint, onDone, size = "sm" }: { status: string; endpoint: string; onDone: () => void; size?: "sm" | "md" }) {
  const [confirm, setConfirm] = useState<null | "reject" | "suspend">(null);
  const [reason, setReason] = useState("");
  const toast = useToast();
  async function run(action: string, r?: string) {
    try { await api(endpoint, { json: { action, reason: r || null } }); toast("success", `Account ${action === "approve" ? "approved" : action + "ed"}`); onDone(); }
    catch (e: any) { toast("error", e.message); }
  }
  return (
    <div className="flex gap-1.5">
      {status === "pending" && <><Button size={size} onClick={() => run("approve")}>Approve</Button><Button size={size} variant="danger-outline" onClick={() => setConfirm("reject")}>Reject</Button></>}
      {status === "active" && <Button size={size} variant="danger-outline" onClick={() => setConfirm("suspend")}>Suspend</Button>}
      {(status === "suspended" || status === "rejected") && <Button size={size} variant="outline" onClick={() => run("reactivate")}>Reactivate</Button>}
      <Dialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)} title={confirm === "suspend" ? "Suspend account" : "Reject registration"}
        description={confirm === "suspend" ? "Signs the user out immediately. Their links stop attributing new conversions." : "The applicant will not be able to sign in."}
        footer={<><Button variant="outline" onClick={() => setConfirm(null)}>Cancel</Button><Button variant="danger" onClick={() => { run(confirm!, reason); setConfirm(null); setReason(""); }}>Confirm</Button></>}>
        <Field label="Reason (audit log)"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
      </Dialog>
    </div>
  );
}
