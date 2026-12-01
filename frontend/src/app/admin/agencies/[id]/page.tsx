"use client";
import { use } from "react";
import Link from "next/link";
import { useApi } from "@/lib/api";
import { fmtINR, fmtNum, fmtPct } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Card, CardHeader } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { Spinner } from "@/components/ui/misc";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { Kpi, KpiGrid } from "@/components/kpi";
import { AccountActions } from "@/views/admin/status-actions";

export default function AgencyDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, mutate } = useApi<any>(`/api/admin/agencies/${id}`, { live: true });
  if (!data) return <Spinner />;
  const a = data.agency; const k = data.kpis;
  return (
    <>
      <PageHeader title={a.name} description={<span className="flex items-center gap-2"><span className="font-mono">{a.agency_code}</span><StatusBadge status={a.status} /><span>{a.city}</span></span>}
        actions={<AccountActions size="md" status={a.owner.status} endpoint={`/api/admin/agencies/${a.id}/status`} onDone={() => mutate()} />} />
      <KpiGrid cols={5}><Kpi label="Clicks" value={fmtNum(k.total_clicks)} /><Kpi label="Conversions" value={fmtNum(k.total_conversions)} hint={`CR ${fmtPct(k.conversion_rate)}`} />
        <Kpi label="Pending" value={fmtNum(k.pending_conversions)} /><Kpi label="Earnings" value={fmtINR(k.total_earnings)} /><Kpi label="Paid" value={fmtINR(k.paid_earnings)} /></KpiGrid>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card><CardHeader title="Members & owner performance" /><Table><THead><tr><TH>Partner</TH><TH className="text-right">Clicks</TH><TH className="text-right">Conv.</TH><TH className="text-right">Earnings</TH><TH className="text-right">Avg risk</TH></tr></THead><tbody>
          {data.partners.map((p: any) => <TR key={p.id}><TD><Link className="text-navy hover:underline" href={`/admin/partners/${p.id}`}>{p.name}</Link> <span className="font-mono text-[11px] text-ink-faint">{p.partner_code}</span></TD><TD className="text-right tabular">{fmtNum(p.clicks)}</TD><TD className="text-right tabular">{fmtNum(p.conversions)}</TD><TD className="text-right tabular">{fmtINR(p.earnings)}</TD><TD className="text-right tabular">{p.avg_risk}</TD></TR>)}
          {!data.partners.length && <EmptyRow cols={5} />}</tbody></Table></Card>
        <Card><CardHeader title="Members" /><Table><THead><tr><TH>Name</TH><TH>Email</TH><TH>Status</TH></tr></THead><tbody>
          {data.members.map((m: any) => <TR key={m.id}><TD>{m.name} <span className="font-mono text-[11px] text-ink-faint">{m.partner_code}</span></TD><TD className="text-ink-muted">{m.email}</TD><TD><StatusBadge status={m.status} /></TD></TR>)}
          {!data.members.length && <EmptyRow cols={3}>No members</EmptyRow>}</tbody></Table></Card>
      </div>
    </>
  );
}
