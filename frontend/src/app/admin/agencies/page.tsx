"use client";
import Link from "next/link";
import { useApi } from "@/lib/api";
import { fmtDate, fmtINR, fmtNum } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Card } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { AccountActions } from "@/views/admin/status-actions";

export default function AgenciesPage() {
  const { data, mutate } = useApi<any>("/api/admin/agencies", { live: true });
  return (
    <>
      <PageHeader title="Agencies" description="Marketing agencies and their member teams." />
      <Card><Table><THead><tr><TH>Agency</TH><TH>Owner</TH><TH>Status</TH><TH className="text-right">Members</TH><TH className="text-right">Clicks</TH><TH className="text-right">Conv.</TH><TH className="text-right">Earnings</TH><TH>Since</TH><TH /></tr></THead>
        <tbody>
          {data?.items.map((a: any) => (
            <TR key={a.id}><TD><Link className="font-medium text-navy hover:underline" href={`/admin/agencies/${a.id}`}>{a.name}</Link><div className="font-mono text-[11px] text-ink-faint">{a.agency_code}</div></TD>
              <TD>{a.owner.name}<div className="text-[11px] text-ink-faint">{a.owner.email}</div></TD><TD><StatusBadge status={a.status} /></TD>
              <TD className="text-right tabular">{a.member_count}</TD><TD className="text-right tabular">{fmtNum(a.kpis.total_clicks)}</TD><TD className="text-right tabular">{fmtNum(a.kpis.total_conversions)}</TD><TD className="text-right tabular">{fmtINR(a.kpis.total_earnings)}</TD>
              <TD className="text-ink-muted">{fmtDate(a.created_at)}</TD><TD><AccountActions status={a.owner.status} endpoint={`/api/admin/agencies/${a.id}/status`} onDone={() => mutate()} /></TD></TR>
          ))}
          {data && !data.items.length && <EmptyRow cols={9}>No agencies yet.</EmptyRow>}
        </tbody></Table></Card>
    </>
  );
}
