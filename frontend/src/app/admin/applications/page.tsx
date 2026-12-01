"use client";
import { useState } from "react";
import Link from "next/link";
import { api, qs, useApi } from "@/lib/api";
import { fmtDate, fmtNum, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Select, Textarea } from "@/components/ui/form";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";

export default function ApplicationsPage() {
  const [status, setStatus] = useState("applied");
  const { data, mutate } = useApi<any>(`/api/admin/applications${qs({ status })}`, { live: true });
  const [open, setOpen] = useState<any>(null); const [notes, setNotes] = useState("");
  const toast = useToast();
  async function decide(a: any, action: string) {
    try { await api(`/api/admin/applications/${a.id}/decision`, { json: { action, internal_notes: notes || a.internal_notes || null } }); toast("success", `Application ${action === "approve" ? "approved" : action === "reject" ? "rejected" : "marked under review"}`); setOpen(null); mutate(); }
    catch (e: any) { toast("error", e.message); }
  }
  return (
    <>
      <PageHeader title="Applications" description="Partners applying to public and private campaigns. Approval grants referral-link access." />
      <div className="mb-4"><Select className="w-48" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
        <option value="">All</option>{["applied", "under_review", "approved", "rejected", "withdrawn"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select></div>
      <Card><Table><THead><tr><TH>Partner</TH><TH>Campaign</TH><TH>Pitch</TH><TH>Status</TH><TH>Applied</TH><TH /></tr></THead><tbody>
        {data?.items.map((a: any) => (
          <TR key={a.id}>
            <TD><Link className="font-medium text-navy hover:underline" href={`/admin/partners/${a.partner.id}`}>{a.partner.name}</Link><div className="text-[11px] text-ink-faint"><span className="font-mono">{a.partner.partner_code}</span> · {titleCase(a.partner.partner_type)}</div></TD>
            <TD>{a.campaign.name} <Badge tone="navy">{titleCase(a.campaign.visibility)}</Badge></TD>
            <TD className="max-w-[260px] truncate text-ink-muted">{a.pitch || "—"}</TD><TD><StatusBadge status={a.status} /></TD><TD className="text-ink-muted">{fmtDate(a.created_at)}</TD>
            <TD className="text-right"><Button size="sm" variant="outline" onClick={() => { setOpen(a); setNotes(a.internal_notes || ""); }}>Review</Button></TD>
          </TR>
        ))}
        {data && !data.items.length && <EmptyRow cols={6}>Nothing to review.</EmptyRow>}
      </tbody></Table></Card>
      <Dialog open={!!open} onOpenChange={(o) => !o && setOpen(null)} title="Review application" description={open ? `${open.partner.name} → ${open.campaign.name}` : ""}
        footer={open && <><Button variant="outline" onClick={() => decide(open, "under_review")}>Under review</Button><Button variant="danger-outline" onClick={() => decide(open, "reject")}>Reject</Button><Button onClick={() => decide(open, "approve")}>Approve</Button></>}>
        {open && <div className="space-y-3 text-[13px]">
          <div className="grid grid-cols-2 gap-2 rounded-lg bg-canvas p-3">
            <div><span className="text-ink-muted">Email</span><div>{open.partner.email}</div></div><div><span className="text-ink-muted">Type</span><div>{titleCase(open.partner.partner_type)}</div></div>
            <div><span className="text-ink-muted">Organisation</span><div>{open.partner.organization || "—"}</div></div><div><span className="text-ink-muted">Audience</span><div>{fmtNum(open.partner.audience_size)}</div></div>
            <div className="col-span-2"><span className="text-ink-muted">Social</span><div>{open.partner.social_handle || "—"}</div></div>
          </div>
          <div><span className="text-ink-muted">Pitch</span><p>{open.pitch || "—"}</p></div>
          <Field label="Internal notes (never shown to the partner)"><Textarea value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
        </div>}
      </Dialog>
    </>
  );
}
