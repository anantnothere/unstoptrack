"use client";
import Link from "next/link";
import { ArrowRight, Coins, MousePointerClick, Target } from "lucide-react";
import { useApi } from "@/lib/api";
import { fmtINR, fmtNum, fmtPct } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { Kpi, KpiGrid } from "@/components/kpi";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { TrafficChart } from "@/components/charts";
import { StatusBadge } from "@/components/ui/badge";
import { NetworkGraphic } from "@/components/network";
import { useBase } from "./common";

export default function PortalOverview() {
  const me = useMe(); const base = useBase();
  const { data, isLoading } = useApi<any>("/api/portal/overview", { live: true });
  const live = useApi<any>("/api/portal/live", { live: true, refreshInterval: 5000 });
  const k = live.data?.kpis || data?.kpis || {};
  const scope = me.role === "agency" ? "your agency (owner + members)" : "your account";
  return (
    <>
      <div className="relative mb-5 overflow-hidden rounded-[var(--radius-card)] bg-navy px-6 py-5 text-white">
        <NetworkGraphic tone="dark" className="absolute -right-10 -top-16 w-[380px]" />
        <div className="relative">
          <div className="text-[11px] uppercase tracking-wider text-white/60">{me.agency ? `${me.agency.name} · ${me.agency.agency_code}` : me.partner?.partner_code}</div>
          <h1 className="mt-1 text-[20px] font-semibold">Welcome back, {me.name.split(" ")[0]}</h1>
          <p className="mt-0.5 text-[13px] text-white/70">Performance for {scope}. Updates automatically as conversions are confirmed.</p>
          {me.role !== "agency_member" && <Button asChild size="sm" className="mt-3"><Link href={`${base}/marketplace`}>Find campaigns<ArrowRight /></Link></Button>}
        </div>
      </div>
      <KpiGrid cols={5}>
        <Kpi loading={isLoading} label="Total clicks" value={fmtNum(k.total_clicks)} icon={<MousePointerClick />} hint={`${fmtNum(k.qr_clicks)} from QR`} />
        <Kpi loading={isLoading} label="Total referrals" value={fmtNum(k.total_referrals)} hint="people who converted" />
        <Kpi loading={isLoading} label="Successful conversions" value={fmtNum(k.successful_conversions)} accent="success" icon={<Target />} hint="approved + paid" />
        <Kpi loading={isLoading} label="Pending conversions" value={fmtNum(k.pending_conversions)} hint="under review" />
        <Kpi loading={isLoading} label="Approved (unpaid)" value={fmtNum(k.approved_conversions)} />
        <Kpi loading={isLoading} label="Conversion rate" value={fmtPct(k.conversion_rate)} />
        <Kpi loading={isLoading} label="Total earnings" value={fmtINR(k.total_earnings)} accent="brand" icon={<Coins />} />
        <Kpi loading={isLoading} label="Pending earnings" value={fmtINR(k.pending_earnings)} hint="not yet payable" />
        <Kpi loading={isLoading} label="Approved earnings" value={fmtINR(k.approved_earnings)} hint="payable" />
        <Kpi loading={isLoading} label="Paid earnings" value={fmtINR(k.paid_earnings)} accent="success" />
      </KpiGrid>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2"><CardHeader title="Clicks & conversions (30 days)" /><CardBody><TrafficChart data={data?.timeseries || []} /></CardBody></Card>
        <Card><CardHeader title="Latest conversions" />
          <div className="divide-y divide-line text-[12px]">
            {(live.data?.recent || []).map((c: any) => (
              <div key={c.conversion_code} className="flex items-center justify-between gap-2 px-4 py-2.5">
                <div className="min-w-0"><div className="truncate font-medium">{c.campaign_name}</div><div className="text-ink-faint">{c.event_type.replace(/_/g, " ")}</div></div>
                <div className="text-right"><div className="tabular">{fmtINR(c.commission_amount)}</div><StatusBadge status={c.status} label={c.status_label} /></div>
              </div>))}
            {!live.data?.recent?.length && <p className="px-4 py-10 text-center text-ink-faint">No conversions yet. Share your links to get started.</p>}
          </div></Card>
      </div>
      <Card className="mt-4"><CardHeader title="Campaign performance" action={<Button size="sm" variant="ghost" asChild><Link href={`${base}/campaigns`}>My campaigns<ArrowRight /></Link></Button>} />
        <Table><THead><tr><TH>Campaign</TH><TH className="text-right">Clicks</TH><TH className="text-right">Conversions</TH><TH className="text-right">Pending</TH><TH className="text-right">Earnings</TH></tr></THead><tbody>
          {(data?.campaigns || []).map((c: any) => <TR key={c.id}><TD className="font-medium">{c.name}</TD><TD className="text-right tabular">{fmtNum(c.clicks)}</TD><TD className="text-right tabular">{fmtNum(c.conversions)}</TD><TD className="text-right tabular">{fmtNum(c.pending)}</TD><TD className="text-right tabular">{fmtINR(c.earnings)}</TD></TR>)}
          {data && !data.campaigns.length && <EmptyRow cols={5}>No activity yet.</EmptyRow>}
        </tbody></Table></Card>
    </>
  );
}
