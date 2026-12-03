"use client";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { qs, useApi } from "@/lib/api";
import { fmtDate, fmtINR, fmtNum, fmtPct, titleCase } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { PageHeader } from "@/components/page";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Select } from "@/components/ui/form";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { Kpi, KpiGrid } from "@/components/kpi";
import { DonutChart, TrafficChart } from "@/components/charts";

function Inner() {
  const me = useMe();
  const sp = useSearchParams();
  const [campaign, setCampaign] = useState(sp.get("campaign") || "");
  const [status, setStatus] = useState(""); const [page, setPage] = useState(1);
  const { data } = useApi<any>(`/api/portal/performance${qs({ campaign_id: campaign })}`, { live: true });
  const conv = useApi<any>(`/api/portal/conversions${qs({ campaign_id: campaign, status, page })}`, { live: true });
  const mine = useApi<any>("/api/portal/my-campaigns");
  const k = data?.kpis || {};
  return (
    <>
      <PageHeader title="Performance" description="Clicks on your links and the referrals Unstop has confirmed."
        actions={<Select className="w-56" value={campaign} onChange={(e) => { setCampaign(e.target.value); setPage(1); }} aria-label="Campaign"><option value="">All campaigns</option>{mine.data?.items.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>} />
      <KpiGrid cols={k.show_pending ? 5 : 4}>
        <Kpi label="Link clicks" value={fmtNum(k.total_clicks)} hint={`${fmtNum(k.unique_clicks)} different people`} />
        <Kpi label="Successful referrals" value={fmtNum(k.show_pending ? (k.approved_conversions || 0) + (k.paid_conversions || 0) : k.total_conversions)} hint="confirmed by Unstop" />
        {k.show_pending && <Kpi label="Awaiting confirmation" value={fmtNum(k.pending_conversions)} />}
        <Kpi label="Conversion rate" value={fmtPct(k.conversion_rate)} hint="successful ÷ clicks" />
        <Kpi label="Earned" value={fmtINR(k.total_earnings)} accent="success" />
      </KpiGrid>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2"><CardHeader title="Daily trend (60 days)" /><CardBody><TrafficChart data={data?.timeseries || []} /></CardBody></Card>
        <Card><CardHeader title="By event" /><CardBody><DonutChart data={data?.events || []} nameKey="event_type" dataKey="conversions" /></CardBody></Card>
      </div>
      {me.role === "agency" && data?.members && (
        <Card className="mt-4"><CardHeader title="Team performance" description="Agency owner and members" />
          <Table><THead><tr><TH>Member</TH><TH className="text-right">Clicks</TH><TH className="text-right">Conversions</TH><TH className="text-right">CR</TH><TH className="text-right">Earnings</TH></tr></THead><tbody>
            {data.members.map((m: any) => <TR key={m.id}><TD>{m.name} <span className="font-mono text-[11px] text-ink-faint">{m.partner_code}</span></TD><TD className="text-right tabular">{fmtNum(m.clicks)}</TD><TD className="text-right tabular">{fmtNum(m.conversions)}</TD><TD className="text-right tabular">{fmtPct(m.conversion_rate)}</TD><TD className="text-right tabular">{fmtINR(m.earnings)}</TD></TR>)}
          </tbody></Table></Card>)}
      <Card className="mt-4"><CardHeader title="Conversions" action={<Select className="h-8 w-40 text-[13px]" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Status"><option value="">All statuses</option>{(k.show_pending ? ["pending", "approved", "paid", "rejected", "reversed"] : ["approved", "paid"]).map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select>} />
        <Table><THead><tr><TH>Reference</TH><TH>Campaign</TH><TH>Event</TH>{me.role === "agency" && <TH>Member</TH>}<TH className="text-right">Commission</TH><TH>Status</TH><TH>Date</TH></tr></THead><tbody>
          {conv.data?.items.map((c: any) => <TR key={c.conversion_code}><TD className="font-mono text-[12px]">{c.conversion_code}</TD><TD>{c.campaign_name}</TD><TD>{titleCase(c.event_type)}</TD>{me.role === "agency" && <TD className="font-mono text-[12px]">{c.partner_code}</TD>}
            <TD className="text-right tabular">{fmtINR(c.commission_amount)}</TD><TD><StatusBadge status={c.status} label={c.status_label} /></TD><TD className="text-ink-muted">{fmtDate(c.created_at, true)}</TD></TR>)}
          {conv.data && !conv.data.items.length && <EmptyRow cols={7}>No conversions yet.</EmptyRow>}
        </tbody></Table>
        <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-[12px] text-ink-muted"><span>{fmtNum(conv.data?.total)} conversions</span>
          <div className="flex gap-2"><Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button><Button size="sm" variant="outline" disabled={!conv.data || page * 50 >= conv.data.total} onClick={() => setPage(page + 1)}>Next</Button></div></div>
      </Card>
    </>
  );
}
export default function Performance() { return <Suspense><Inner /></Suspense>; }
