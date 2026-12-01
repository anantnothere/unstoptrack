"use client";
import Link from "next/link";
import { Activity, AlertTriangle, Coins, MousePointerClick, Target, Users } from "lucide-react";
import { useApi } from "@/lib/api";
import { fmtINR, fmtNum, fmtPct, timeAgo, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { FilterBar, useFilters } from "@/components/filters";
import { Kpi, KpiGrid } from "@/components/kpi";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { DonutChart, EarningsChart, HBarChart, RiskBars, TrafficChart } from "@/components/charts";
import { StatusBadge } from "@/components/ui/badge";
import { Table, TD, TH, THead, TR, EmptyRow } from "@/components/ui/table";
import { NetworkGraphic } from "@/components/network";

export default function AdminOverview() {
  const { f, setF, query } = useFilters();
  const { data, isLoading } = useApi<any>(`/api/admin/overview${query}`, { live: true });
  const live = useApi<any>("/api/admin/live", { live: true, refreshInterval: 5000 });
  const k = data?.kpis || {};
  return (
    <>
      <div className="relative mb-5 overflow-hidden rounded-[var(--radius-card)] border border-line bg-surface px-6 py-5">
        <NetworkGraphic className="absolute -right-6 -top-10 w-[340px] opacity-70" />
        <div className="relative">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-teal">Admin Console</div>
          <h1 className="mt-1 text-[20px] font-semibold text-navy">Partner network overview</h1>
          <p className="mt-0.5 text-[13px] text-ink-muted">All figures are live database queries. Auto-refreshes every few seconds.</p>
        </div>
      </div>
      <FilterBar f={f} setF={setF} />
      <KpiGrid cols={6}>
        <Kpi loading={isLoading} label="Total partners" value={fmtNum(k.total_partners)} hint={`${fmtNum(k.active_partners)} active`} icon={<Users />} />
        <Kpi loading={isLoading} label="Agencies" value={fmtNum(k.total_agencies)} hint={`${fmtNum(k.active_agencies)} active`} />
        <Kpi loading={isLoading} label="Active campaigns" value={fmtNum(k.active_campaigns)} accent="brand" />
        <Kpi loading={isLoading} label="Total clicks" value={fmtNum(k.total_clicks)} hint={`${fmtNum(k.filtered_clicks)} filtered (bots, invalid)`} icon={<MousePointerClick />} />
        <Kpi loading={isLoading} label="Unique clicks" value={fmtNum(k.unique_clicks)} hint={`${fmtNum(k.qr_clicks)} via QR`} />
        <Kpi loading={isLoading} label="Conversions" value={fmtNum(k.total_conversions)} hint={`CR ${fmtPct(k.conversion_rate)}`} icon={<Target />} />
        <Kpi loading={isLoading} label="Approved" value={fmtNum((k.approved_conversions || 0) + (k.paid_conversions || 0))} accent="success" hint="incl. paid" />
        <Kpi loading={isLoading} label="Pending" value={fmtNum(k.pending_conversions)} />
        <Kpi loading={isLoading} label="Flagged" value={fmtNum(k.flagged_conversions)} accent="danger" hint={`${fmtNum(k.open_cases)} open cases`} icon={<AlertTriangle />} />
        <Kpi loading={isLoading} label="Commission liability" value={fmtINR(k.commission_liability)} hint="pending + approved, unpaid" icon={<Coins />} />
        <Kpi loading={isLoading} label="Total payouts" value={fmtINR(k.total_payouts)} />
        <Kpi loading={isLoading} label="Earned (period)" value={fmtINR(k.total_earnings)} hint={`${fmtINR(k.pending_earnings)} pending`} />
      </KpiGrid>

      <div className="mt-5 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2"><CardHeader title="Clicks & conversions" description="Valid clicks vs. recorded conversions per day" /><CardBody><TrafficChart data={data?.timeseries || []} /></CardBody></Card>
        <Card>
          <CardHeader title="Live activity" description="Latest persisted events" action={<Activity className="size-4 text-success" />} />
          <div className="max-h-[290px] divide-y divide-line overflow-y-auto text-[12px]">
            {(live.data?.conversions || []).slice(0, 8).map((c: any) => (
              <div key={c.conversion_code} className="flex items-center gap-2 px-4 py-2">
                <span className="size-1.5 rounded-full bg-brand" />
                <div className="min-w-0 flex-1"><div className="truncate"><b>{c.partner_code}</b> · {titleCase(c.event_type)}</div><div className="truncate text-ink-faint">{c.campaign_name}</div></div>
                <StatusBadge status={c.risk_level === "low" ? c.status : c.risk_level} />
                <span className="w-14 text-right text-ink-faint">{timeAgo(c.created_at)}</span>
              </div>
            ))}
            {(live.data?.alerts || []).map((a: any) => (
              <Link key={a.id} href={`/admin/fraud/cases/${a.id}`} className="flex items-center gap-2 bg-danger-soft/50 px-4 py-2 text-danger">
                <AlertTriangle className="size-3.5" /><span className="flex-1 truncate">{a.title}</span><span>{a.risk_score}</span>
              </Link>
            ))}
            {!live.data?.conversions?.length && !live.data?.alerts?.length && <p className="px-4 py-8 text-center text-ink-faint">No events in the last 30 minutes</p>}
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card><CardHeader title="Conversions by event" /><CardBody><DonutChart data={data?.events || []} nameKey="event_type" dataKey="conversions" /></CardBody></Card>
        <Card><CardHeader title="Fraud risk distribution" description="Conversions by risk band" /><CardBody><RiskBars data={data?.risk || []} /></CardBody></Card>
        <Card><CardHeader title="Earnings trend" description="Commission accrued per day" /><CardBody><EarningsChart data={data?.timeseries || []} height={200} /></CardBody></Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title="Campaign performance" />
          <Table><THead><tr><TH>Campaign</TH><TH className="text-right">Clicks</TH><TH className="text-right">Conv.</TH><TH className="text-right">CR</TH><TH className="text-right">Earnings</TH></tr></THead>
            <tbody>{(data?.campaigns || []).map((c: any) => (
              <TR key={c.id}><TD><Link className="font-medium text-navy hover:underline" href={`/admin/campaigns/${c.id}`}>{c.name}</Link></TD>
                <TD className="text-right tabular">{fmtNum(c.clicks)}</TD><TD className="text-right tabular">{fmtNum(c.conversions)}</TD>
                <TD className="text-right tabular">{fmtPct(c.conversion_rate)}</TD><TD className="text-right tabular">{fmtINR(c.earnings)}</TD></TR>
            ))}{!data?.campaigns?.length && <EmptyRow cols={5} />}</tbody></Table>
        </Card>
        <Card><CardHeader title="Top partners by conversions" /><CardBody><HBarChart data={(data?.partners || []).map((p: any) => ({ ...p, label: `${p.partner_code} ${p.name.split(" ")[0]}` }))} dataKey="conversions" nameKey="label" height={280} /></CardBody></Card>
      </div>
    </>
  );
}
