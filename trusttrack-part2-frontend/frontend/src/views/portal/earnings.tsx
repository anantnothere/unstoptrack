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
      <PageHeader title="Earnings" description="Pending commission becomes payable only after the conversion is approved. Rejected or reversed conversions do not pay." />
      <KpiGrid cols={5}>
        <Kpi label="Total earnings" value={fmtINR(s.total)} accent="brand" hint="pending + approved + paid" />
        <Kpi label="Pending" value={fmtINR(s.pending)} hint="awaiting review" />
        <Kpi label="Approved" value={fmtINR(s.approved)} hint="payable" />
        <Kpi label="In payout processing" value={fmtINR(s.processing_payout)} />
        <Kpi label="Paid" value={fmtINR(s.paid)} accent="success" />
      </KpiGrid>
      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <Card className="xl:col-span-3"><CardHeader title="Commission accrued (60 days)" /><CardBody><EarningsChart data={data?.timeseries || []} /></CardBody></Card>
        <Card className="xl:col-span-2"><CardHeader title="By campaign" /><Table><THead><tr><TH>Campaign</TH><TH className="text-right">Conv.</TH><TH className="text-right">Earned</TH></tr></THead><tbody>
          {data?.by_campaign.map((c: any) => <TR key={c.id}><TD>{c.name}</TD><TD className="text-right tabular">{fmtNum(c.conversions)}</TD><TD className="text-right tabular">{fmtINR(c.earnings)}</TD></TR>)}
          {data && !data.by_campaign.length && <EmptyRow cols={3} />}</tbody></Table></Card>
      </div>
    </>
  );
}
