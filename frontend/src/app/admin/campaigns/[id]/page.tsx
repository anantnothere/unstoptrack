"use client";
import { use, useMemo, useState } from "react";
import Link from "next/link";
import { Archive, Pause, Play, Search, UserPlus, X } from "lucide-react";
import { api, qs, useApi } from "@/lib/api";
import { fmtDate, fmtINR, fmtNum, fmtPct, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Tabs } from "@/components/ui/tabs";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Input, Select } from "@/components/ui/form";
import { CopyButton, ErrorNote, Spinner } from "@/components/ui/misc";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { Kpi, KpiGrid } from "@/components/kpi";
import { DonutChart, TrafficChart } from "@/components/charts";
import { useToast } from "@/components/ui/toast";
import { CampaignForm } from "@/views/admin/campaign-form";

export default function CampaignDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, mutate } = useApi<any>(`/api/admin/campaigns/${id}`, { live: true });
  const [tab, setTab] = useState<"overview" | "partners" | "links" | "edit">("overview");
  const [assignOpen, setAssignOpen] = useState(false);
  const toast = useToast();
  if (!data) return <Spinner />;
  const c = data.campaign; const k = data.kpis;

  async function setStatus(status: string) {
    try { await api(`/api/admin/campaigns/${id}/status`, { json: { status } }); toast("success", `Campaign ${status}`); mutate(); }
    catch (e: any) { toast("error", e.message); }
  }
  async function unassign(pid: number) {
    await api(`/api/admin/campaigns/${id}/assignments/${pid}`, { method: "DELETE" }); toast("success", "Assignment removed"); mutate();
  }

  return (
    <>
      <PageHeader title={c.name} description={<span className="flex flex-wrap items-center gap-2"><span className="font-mono">{c.campaign_code}</span><StatusBadge status={c.status} /><Badge tone="navy">{titleCase(c.visibility)}</Badge><span>{titleCase(c.attribution_model)} · {c.attribution_window_days}-day window</span></span>}
        actions={<>
          {c.status !== "active" && <Button onClick={() => setStatus("active")}><Play />Publish / activate</Button>}
          {c.status === "active" && <Button variant="outline" onClick={() => setStatus("paused")}><Pause />Pause</Button>}
          <Button variant="outline" onClick={() => setAssignOpen(true)}><UserPlus />Assign partners</Button>
          {c.status !== "archived" && <Button variant="ghost" onClick={() => setStatus("archived")}><Archive />Archive</Button>}
        </>} />
      <Tabs value={tab} onChange={setTab} className="mb-5" items={[{ value: "overview", label: "Performance" }, { value: "partners", label: `Partners (${data.assignments.length})` }, { value: "links", label: `Referral links (${data.links.length})` }, { value: "edit", label: "Edit campaign" }]} />

      {tab === "overview" && (<>
        <KpiGrid cols={6}>
          <Kpi label="Clicks" value={fmtNum(k.total_clicks)} hint={`${fmtNum(k.qr_clicks)} via QR`} />
          <Kpi label="Unique clicks" value={fmtNum(k.unique_clicks)} />
          <Kpi label="Conversions" value={fmtNum(k.total_conversions)} hint={`CR ${fmtPct(k.conversion_rate)}`} accent="brand" />
          <Kpi label="Pending" value={fmtNum(k.pending_conversions)} />
          <Kpi label="Commission" value={fmtINR(k.total_earnings)} />
          <Kpi label="Budget" value={c.max_budget ? fmtINR(c.max_budget) : "Unlimited"} hint={c.max_conversions ? `max ${fmtNum(c.max_conversions)} conversions` : undefined} />
        </KpiGrid>
        <div className="mt-4 grid gap-4 xl:grid-cols-3">
          <Card className="xl:col-span-2"><CardHeader title="Traffic" /><CardBody><TrafficChart data={data.timeseries} /></CardBody></Card>
          <Card><CardHeader title="Event mix" /><CardBody><DonutChart data={data.events} nameKey="event_type" dataKey="conversions" /></CardBody></Card>
        </div>
        <div className="mt-4 grid gap-4 xl:grid-cols-2">
          <Card><CardHeader title="Commission rules" />
            <Table><THead><tr><TH>Event</TH><TH>Type</TH><TH>Payout</TH><TH>Status</TH></tr></THead><tbody>
              {c.rules.map((r: any) => <TR key={r.id}><TD className="font-mono text-[12px]">{r.event_type}</TD><TD>{titleCase(r.commission_type)}</TD>
                <TD>{r.commission_type === "percentage" ? `${r.percentage}%${r.max_commission ? ` (cap ${fmtINR(r.max_commission)})` : ""}` : r.commission_type === "tiered" ? r.tiers.map((t: any) => `#${t.min_conversions}+ ${fmtINR(t.amount)}`).join(" · ") : fmtINR(r.amount)}</TD>
                <TD><StatusBadge status={r.is_active ? "active" : "draft"} label={r.is_active ? "Active" : "Inactive"} /></TD></TR>)}
            </tbody></Table></Card>
          <Card><CardHeader title="Partner performance" />
            <Table><THead><tr><TH>Partner</TH><TH className="text-right">Clicks</TH><TH className="text-right">Conv.</TH><TH className="text-right">Earnings</TH><TH className="text-right">Avg risk</TH></tr></THead><tbody>
              {data.partners.map((p: any) => <TR key={p.id}><TD><Link className="text-navy hover:underline" href={`/admin/partners/${p.id}`}>{p.name}</Link> <span className="font-mono text-[11px] text-ink-faint">{p.partner_code}</span></TD>
                <TD className="text-right tabular">{fmtNum(p.clicks)}</TD><TD className="text-right tabular">{fmtNum(p.conversions)}</TD><TD className="text-right tabular">{fmtINR(p.earnings)}</TD><TD className="text-right tabular">{p.avg_risk}</TD></TR>)}
              {!data.partners.length && <EmptyRow cols={5} />}
            </tbody></Table></Card>
        </div>
      </>)}

      {tab === "partners" && (
        <Card><Table><THead><tr><TH>Partner</TH><TH>Type</TH><TH>Access</TH><TH>Source</TH><TH>Since</TH><TH /></tr></THead><tbody>
          {data.assignments.map((a: any) => (
            <TR key={a.id}><TD><Link className="font-medium text-navy hover:underline" href={`/admin/partners/${a.partner.id}`}>{a.partner.name}</Link><div className="font-mono text-[11px] text-ink-faint">{a.partner.partner_code}{a.partner.agency_name ? ` · ${a.partner.agency_name}` : ""}</div></TD>
              <TD>{titleCase(a.partner.partner_type)}</TD><TD><StatusBadge status={a.status} /></TD><TD>{titleCase(a.source)}</TD><TD className="text-ink-muted">{fmtDate(a.created_at)}</TD>
              <TD className="text-right">{a.status !== "removed" && <Button size="sm" variant="ghost" onClick={() => unassign(a.partner.id)}><X />Remove</Button>}</TD></TR>
          ))}
          {!data.assignments.length && <EmptyRow cols={6}>No partners yet. Use “Assign partners”, or approve applications.</EmptyRow>}
        </tbody></Table></Card>
      )}

      {tab === "links" && (
        <Card><Table><THead><tr><TH>Partner</TH><TH>Channel</TH><TH>Referral URL</TH><TH>Created</TH></tr></THead><tbody>
          {data.links.map((l: any) => (
            <TR key={l.id}><TD>{l.partner_name} <span className="font-mono text-[11px] text-ink-faint">{l.partner_code}</span></TD><TD><Badge tone={l.channel === "qr" ? "teal" : "navy"}>{l.channel.toUpperCase()}</Badge></TD>
              <TD><div className="flex items-center gap-2"><code className="text-[12px]">{l.url}</code><CopyButton value={l.url} /></div></TD><TD className="text-ink-muted">{fmtDate(l.created_at)}</TD></TR>
          ))}
          {!data.links.length && <EmptyRow cols={4}>Partners generate links from their dashboard once approved.</EmptyRow>}
        </tbody></Table>
          <p className="border-t border-line px-4 py-3 text-[12px] text-ink-muted">Destination: <code>{c.destination_url}</code>. Updating the destination (Edit tab) re-points every link and QR code without reprinting; the change is audit-logged.</p>
        </Card>
      )}

      {tab === "edit" && <CampaignForm initial={c} submitLabel="Save changes" onSaved={() => { toast("success", "Campaign saved"); mutate(); setTab("overview"); }} />}

      <AssignDialog open={assignOpen} onOpenChange={setAssignOpen} campaignId={Number(id)} visibility={c.visibility} assigned={new Set(data.assignments.filter((a: any) => a.status !== "removed").map((a: any) => a.partner.id))} onDone={() => mutate()} />
    </>
  );
}

function AssignDialog({ open, onOpenChange, campaignId, visibility, assigned, onDone }: { open: boolean; onOpenChange: (o: boolean) => void; campaignId: number; visibility: string; assigned: Set<number>; onDone: () => void }) {
  const [q, setQ] = useState(""); const [type, setType] = useState("");
  const [sel, setSel] = useState<Set<number>>(new Set());
  const defaultMode = visibility === "invite_only" ? "invite" : visibility === "private" ? "private" : "direct";
  const [mode, setMode] = useState<string>(defaultMode);
  const [err, setErr] = useState<unknown>(null); const [busy, setBusy] = useState(false);
  const { data } = useApi<any>(open ? `/api/admin/partners${qs({ q, status: "active", partner_type: type, page_size: 200 })}` : null);
  const agencies = useApi<any>(open ? `/api/admin/partners?kind=agency&status=active&page_size=200` : null);
  const rows = useMemo(() => [...(data?.items || []).filter((p: any) => p.kind === "individual"), ...((agencies.data?.items || []).filter((a: any) => !q || a.name.toLowerCase().includes(q.toLowerCase())))], [data, agencies.data, q]);
  const toast = useToast();
  async function submit() {
    setBusy(true); setErr(null);
    try {
      const r = await api<any>(`/api/admin/campaigns/${campaignId}/assignments`, { json: { partner_ids: [...sel], mode } });
      toast("success", `${r.assigned.length} partner(s) ${mode === "invite" ? "invited" : "assigned"}`); setSel(new Set()); onOpenChange(false); onDone();
    } catch (e) { setErr(e); } finally { setBusy(false); }
  }
  return (
    <Dialog open={open} onOpenChange={onOpenChange} wide title="Assign partners" description="Search, filter and select one or many partners or agencies."
      footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button><Button onClick={submit} loading={busy} disabled={!sel.size}>{mode === "invite" ? "Send invitations" : "Assign"} ({sel.size})</Button></>}>
      <div className="mb-3 flex flex-wrap gap-2">
        <div className="relative flex-1"><Search className="absolute left-2.5 top-2.5 size-4 text-ink-faint" /><Input className="pl-8" placeholder="Name, email, code, college, city" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <Select className="w-44" value={type} onChange={(e) => setType(e.target.value)} aria-label="Partner type"><option value="">All types</option>{["ambassador", "student_ambassador", "affiliate", "influencer", "other"].map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</Select>
        <Select className="w-52" value={mode} onChange={(e) => setMode(e.target.value)} aria-label="Assignment mode">
          <option value="direct">Direct (can promote now)</option><option value="invite">Invite (partner accepts)</option><option value="private">Private access (partner applies)</option>
        </Select>
      </div>
      <div className="max-h-[50vh] overflow-y-auto rounded-lg border border-line">
        <Table><THead><tr><TH className="w-8"><input type="checkbox" aria-label="Select all" onChange={(e) => setSel(e.target.checked ? new Set(rows.filter((p: any) => !assigned.has(p.id)).map((p: any) => p.id)) : new Set())} /></TH><TH>Partner</TH><TH>Type</TH><TH>City</TH><TH className="text-right">Conv.</TH></tr></THead><tbody>
          {rows.map((p: any) => (
            <TR key={p.id} className={assigned.has(p.id) ? "opacity-50" : ""}>
              <TD><input type="checkbox" aria-label={`Select ${p.name}`} disabled={assigned.has(p.id)} checked={sel.has(p.id)} onChange={(e) => { const s = new Set(sel); if (e.target.checked) s.add(p.id); else s.delete(p.id); setSel(s); }} /></TD>
              <TD>{p.kind === "agency" ? p.agency_name || p.name : p.name} <span className="font-mono text-[11px] text-ink-faint">{p.partner_code}</span>{assigned.has(p.id) && <Badge className="ml-1">assigned</Badge>}</TD>
              <TD>{titleCase(p.kind === "agency" ? "agency" : p.partner_type)}</TD><TD className="text-ink-muted">{p.city || "—"}</TD><TD className="text-right tabular">{fmtNum(p.stats?.conversions)}</TD>
            </TR>
          ))}
          {!rows.length && <EmptyRow cols={5}>No active partners match.</EmptyRow>}
        </tbody></Table>
      </div>
      <div className="mt-3"><ErrorNote error={err} /></div>
    </Dialog>
  );
}
