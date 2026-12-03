"use client";
import { useApi } from "@/lib/api";
import { fmtDate, fmtINR } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Card } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";

export default function Payouts() {
  const { data } = useApi<any>("/api/portal/payouts", { live: true });
  return (
    <>
      <PageHeader title="Payout history" description="Every payment sent to you, with its bank or UPI reference. Add your payout details in Profile." />
      <Card><Table><THead><tr><TH>Payout</TH><TH className="text-right">Amount</TH><TH>Status</TH><TH>Method</TH><TH>Reference</TH><TH>Created</TH><TH>Paid</TH></tr></THead><tbody>
        {data?.items.map((p: any) => <TR key={p.payout_code}><TD className="font-mono text-[12px]">{p.payout_code}</TD><TD className="text-right font-medium tabular">{fmtINR(p.amount)}</TD><TD><StatusBadge status={p.status} /></TD><TD>{p.method || "—"}</TD><TD className="font-mono text-[11px]">{p.reference || "—"}</TD><TD className="text-ink-muted">{fmtDate(p.created_at)}</TD><TD className="text-ink-muted">{fmtDate(p.paid_at)}</TD></TR>)}
        {data && !data.items.length && <EmptyRow cols={7}>No payouts yet. Completed payments show up here with their reference number.</EmptyRow>}
      </tbody></Table></Card>
    </>
  );
}
