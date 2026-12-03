"use client";
import { useApi } from "@/lib/api";
import { fmtINR, fmtNum } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { Kpi, KpiGrid } from "@/components/kpi";
import { EarningsChart } from "@/components/charts";

export default function Earnings() {
  const { data } = useApi<any>("/api/portal/earnings", { live: true });
  const s = data?.summary || {};
  return (
    <>
      <PageHeader title="Earnings" description="Money from referrals Unstop has confirmed. It's paid out in batches to the account in your profile." />
      <KpiGrid cols={s.show_pending ? 5 : 3}>
        <Kpi label="Total earned" value={fmtINR(s.total)} accent="brand" />
        <Kpi label="Paid to you" value={fmtINR(s.paid)} accent="success" />
        {s.show_pending ? (<>
          <Kpi label="Awaiting confirmation" value={fmtINR(s.pending)} />
          <Kpi label="Ready for payout" value={fmtINR(s.available_for_payout)} />
          <Kpi label="Payout in progress" value={fmtINR(s.processing_payout)} />
        </>) : <Kpi label="Successful referrals" value={fmtNum((data?.by_campaign || []).reduce((n: number, c: any) => n + (c.conversions || 0), 0))} hint="confirmed by Unstop" />}
      </KpiGrid>
      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <Card className="xl:col-span-3"><CardHeader title="Earned per day" description="Last 60 days" /><CardBody><EarningsChart data={data?.timeseries || []} /></CardBody></Card>
        <Card className="xl:col-span-2"><CardHeader title="By campaign" /><Table><THead><tr><TH>Campaign</TH><TH className="text-right">Successful</TH><TH className="text-right">Earned</TH></tr></THead><tbody>
          {data?.by_campaign.map((c: any) => <TR key={c.id}><TD>{c.name}</TD><TD className="text-right tabular">{fmtNum(c.conversions)}</TD><TD className="text-right font-semibold tabular text-success">{fmtINR(c.earnings)}</TD></TR>)}
          {data && !data.by_campaign.length && <EmptyRow cols={3}>No confirmed referrals yet.</EmptyRow>}</tbody></Table></Card>
      </div>
    </>
  );
}
