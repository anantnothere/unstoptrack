"use client";
import { useState } from "react";
import { Plus, UserMinus } from "lucide-react";
import { api, useApi } from "@/lib/api";
import { fmtINR, fmtNum } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/form";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { CopyButton, ErrorNote } from "@/components/ui/misc";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";

export default function Members() {
  const { data, mutate } = useApi<any>("/api/portal/agency/members", { live: true });
  const camps = useApi<any>("/api/portal/my-campaigns");
  const [open, setOpen] = useState(false); const [f, setF] = useState({ name: "", email: "", title: "" });
  const [invite, setInvite] = useState<string | null>(null); const [err, setErr] = useState<unknown>(null);
  const toast = useToast();
  const active = (camps.data?.items || []).filter((c: any) => c.assignment_status === "active");
  async function send() {
    setErr(null);
    try { const r = await api<any>("/api/portal/agency/members", { json: { ...f, title: f.title || null } }); toast("success", "Invitation created"); setInvite(r.dev_invite_link || "sent"); mutate(); }
    catch (e) { setErr(e); }
  }
  async function assign(mid: number, cid: string) { if (!cid) return; try { await api(`/api/portal/agency/members/${mid}/campaigns`, { json: { campaign_id: Number(cid) } }); toast("success", "Campaign assigned"); mutate(); } catch (e: any) { toast("error", e.message); } }
  async function unassign(mid: number, cid: number) { await api(`/api/portal/agency/members/${mid}/campaigns/${cid}`, { method: "DELETE" }); mutate(); }
  async function remove(mid: number) { if (!window.confirm("Remove this member? Their access ends immediately.")) return; await api(`/api/portal/agency/members/${mid}`, { method: "DELETE" }); mutate(); }
  return (
    <>
      <PageHeader title="Members" description="Invite your team and give each member access to specific campaigns your agency is approved for."
        actions={<Button onClick={() => { setOpen(true); setInvite(null); setF({ name: "", email: "", title: "" }); }}><Plus />Invite member</Button>} />
      <Card><Table><THead><tr><TH>Member</TH><TH>Status</TH><TH>Campaign access</TH><TH className="text-right">Clicks</TH><TH className="text-right">Conv.</TH><TH className="text-right">Earnings</TH><TH /></tr></THead><tbody>
        {data?.items.map((m: any) => (
          <TR key={m.id}>
            <TD>{m.name}<div className="text-[11px] text-ink-faint"><span className="font-mono">{m.partner_code}</span> · {m.email}</div></TD><TD><StatusBadge status={m.status} /></TD>
            <TD><div className="flex flex-wrap items-center gap-1">
              {m.campaigns.map((c: any) => <Badge key={c.id} tone="navy">{c.name}{m.status !== "removed" && <button aria-label={`Remove ${c.name}`} className="ml-1 text-ink-faint hover:text-danger" onClick={() => unassign(m.id, c.id)}>×</button>}</Badge>)}
              {m.status !== "removed" && <Select aria-label="Assign campaign" className="h-7 w-40 text-[12px]" value="" onChange={(e) => assign(m.id, e.target.value)}>
                <option value="">+ Assign campaign</option>{active.filter((c: any) => !m.campaigns.some((x: any) => x.id === c.id)).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>}
            </div></TD>
            <TD className="text-right tabular">{fmtNum(m.clicks)}</TD><TD className="text-right tabular">{fmtNum(m.conversions)}</TD><TD className="text-right tabular">{fmtINR(m.earnings)}</TD>
            <TD>{m.status !== "removed" && <Button size="sm" variant="ghost" onClick={() => remove(m.id)}><UserMinus />Remove</Button>}</TD>
          </TR>
        ))}
        {data && !data.items.length && <EmptyRow cols={7}>No members yet.</EmptyRow>}
      </tbody></Table></Card>
      <Dialog open={open} onOpenChange={setOpen} title="Invite a member" description="They receive a link to set their password and join your agency."
        footer={!invite && <Button onClick={send}>Send invitation</Button>}>
        {invite ? (<div className="space-y-2 text-[13px]"><p className="text-success">Invitation created.</p>
          {invite !== "sent" && <><p className="text-ink-muted">Development mode (no email server). Share this link:</p><div className="flex items-center gap-2"><code className="min-w-0 flex-1 truncate rounded bg-canvas p-2 text-[11px]">{invite}</code><CopyButton value={invite} /></div></>}</div>) : (
          <div className="space-y-3">
            <Field label="Full name"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
            <Field label="Email"><Input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
            <Field label="Title (optional)"><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
            <ErrorNote error={err} />
          </div>)}
      </Dialog>
    </>
  );
}
