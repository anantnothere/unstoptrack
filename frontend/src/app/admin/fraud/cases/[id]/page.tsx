"use client";
import { use, useState } from "react";
import Link from "next/link";
import { api, useApi } from "@/lib/api";
import { fmtDate, fmtINR, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, RiskBadge, StatusBadge } from "@/components/ui/badge";
import { Textarea } from "@/components/ui/form";
import { Spinner } from "@/components/ui/misc";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export default function CaseDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, mutate } = useApi<any>(`/api/admin/fraud/cases/${id}`);
  const [note, setNote] = useState("");
  const toast = useToast();
  if (!data) return <Spinner />;
  const c = data.case;
  async function act(action: string, confirmText?: string) {
    if (confirmText && !window.confirm(confirmText)) return;
    try { const r = await api<any>(`/api/admin/fraud/cases/${id}/action`, { json: { action, note: note || null } });
      toast("success", `${titleCase(action)} done${r.conversions_updated !== undefined ? ` (${r.conversions_updated} conversions)` : ""}`); setNote(""); mutate(); }
    catch (e: any) { toast("error", e.message); }
  }
  return (
    <>
      <PageHeader title={c.title} description={<span className="flex flex-wrap items-center gap-2"><span className="font-mono">{c.case_code}</span><RiskBadge score={c.risk_score} level={c.risk_level} /><StatusBadge status={c.status} />{c.is_synthetic && <Badge>synthetic data</Badge>}</span>}
        actions={<Button variant="outline" asChild><Link href="/admin/fraud">Back to Fraud Intelligence</Link></Button>} />
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Card><CardHeader title="Triggered signals" description="Each signal is independent evidence; together they form the score." />
            <CardBody className="space-y-2">
              {(c.signals || []).map((s: any) => (
                <div key={s.rule} className="flex gap-3 rounded-lg border border-line p-3">
                  <span className="w-10 shrink-0 font-mono text-[13px] font-semibold text-danger">+{s.points}</span>
                  <div className="min-w-0"><div className="flex items-center gap-2 text-[13px] font-semibold">{titleCase(s.rule)}<Badge tone="teal">{s.family}</Badge></div>
                    <p className="text-[13px] text-ink-muted">{s.explanation}</p>
                    {s.evidence && Object.keys(s.evidence).length > 0 && <p className="mt-1 font-mono text-[11px] text-ink-faint">{JSON.stringify(s.evidence)}</p>}</div>
                </div>))}
              <div className="rounded-lg bg-warning-soft p-3 text-[12px] text-warning"><b>Uncertainty:</b> {c.uncertainty_note}</div>
            </CardBody></Card>
          {data.timeline.length > 0 && <Card><CardHeader title="Timeline (14 days, hourly)" description="Conversions vs. flagged conversions for this partner" /><CardBody>
            <ResponsiveContainer width="100%" height={180}><BarChart data={data.timeline}><XAxis dataKey="t" tickFormatter={(t) => new Date(t).toLocaleDateString("en-IN", { day: "2-digit", month: "short" })} minTickGap={40} tickLine={false} axisLine={false} /><YAxis width={30} tickLine={false} axisLine={false} /><Tooltip labelFormatter={(t) => fmtDate(String(t), true)} />
              <Bar dataKey="conversions" stackId="a" fill="#9DB7D5" /><Bar dataKey="flagged" stackId="b" fill="#B91C1C" /></BarChart></ResponsiveContainer></CardBody></Card>}
          <Card><CardHeader title="Related conversions" />
            <Table><THead><tr><TH>Conversion</TH><TH>Event</TH><TH>Click → conv.</TH><TH className="text-right">Commission</TH><TH>Risk</TH><TH>Status</TH></tr></THead><tbody>
              {data.conversions.map((v: any) => <TR key={v.id}><TD className="font-mono text-[12px]">{v.conversion_code}<div className="text-[10px] text-ink-faint">{v.click_id}</div></TD><TD className="font-mono text-[11px]">{v.event_type}</TD><TD className="tabular">{v.seconds_from_click}s</TD><TD className="text-right tabular">{fmtINR(v.commission_amount)}</TD><TD><RiskBadge score={v.risk_score} level={v.risk_level} /></TD><TD><StatusBadge status={v.status} /></TD></TR>)}
              {!data.conversions.length && <EmptyRow cols={6} />}
            </tbody></Table></Card>
        </div>
        <div className="space-y-4">
          <Card><CardHeader title="Subject" /><CardBody className="space-y-1.5 text-[13px]">
            {c.partner && <div className="flex justify-between"><span className="text-ink-muted">Partner</span><Link className="text-navy hover:underline" href={`/admin/partners/${c.partner.id}`}>{c.partner.name} ({c.partner.partner_code})</Link></div>}
            {c.partner && <div className="flex justify-between"><span className="text-ink-muted">Account</span><StatusBadge status={c.partner.status} /></div>}
            {c.campaign && <div className="flex justify-between"><span className="text-ink-muted">Campaign</span><span>{c.campaign.name}</span></div>}
            <div className="flex justify-between"><span className="text-ink-muted">Opened</span><span>{fmtDate(c.created_at, true)}</span></div>
            {c.model_score !== null && c.model_score !== undefined && <div className="flex justify-between"><span className="text-ink-muted">Anomaly score</span><span className="font-mono">{Number(c.model_score).toFixed(2)}</span></div>}
            <div className="mt-2 rounded-md bg-navy-soft p-2.5 text-navy"><b>Recommended:</b> {c.recommended_action}</div>
          </CardBody></Card>
          <Card><CardHeader title="Actions" description="Every action is audit-logged." /><CardBody className="space-y-2">
            <Textarea placeholder="Investigation note (optional, saved with the action)" value={note} onChange={(e) => setNote(e.target.value)} />
            <div className="grid grid-cols-2 gap-2">
              <Button variant="outline" onClick={() => act("investigate")}>Investigating</Button>
              <Button variant="outline" onClick={() => act("mark_legitimate")}>Mark legitimate</Button>
              <Button variant="outline" onClick={() => act("approve_conversions")}>Approve pending</Button>
              <Button variant="danger-outline" onClick={() => act("reject_conversions", "Reject all related pending/approved conversions?")}>Reject conversions</Button>
              <Button variant="danger-outline" onClick={() => act("confirm_fraud")}>Confirm fraud</Button>
              {c.partner && <Button variant="danger" onClick={() => act("suspend_partner", "Suspend this partner? They are signed out immediately.")}>Suspend partner</Button>}
              <Button variant="ghost" onClick={() => note && api(`/api/admin/fraud/cases/${id}/notes`, { json: { body: note } }).then(() => { setNote(""); mutate(); })}>Add note only</Button>
              <Button variant="ghost" onClick={() => act("close")}>Close case</Button>
            </div>
          </CardBody></Card>
          <Card><CardHeader title="Investigation notes" /><CardBody className="space-y-2">
            {data.notes.map((n: any) => <div key={n.id} className="rounded-md bg-canvas p-2.5 text-[13px]"><p>{n.body}</p><p className="mt-1 text-[11px] text-ink-faint">{n.author} · {fmtDate(n.created_at, true)}</p></div>)}
            {!data.notes.length && <p className="text-[13px] text-ink-faint">No notes yet.</p>}
          </CardBody></Card>
        </div>
      </div>
    </>
  );
}
