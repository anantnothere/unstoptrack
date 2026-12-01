"use client";
import { Download } from "lucide-react";
import { PageHeader } from "@/components/page";
import { FilterBar, useFilters } from "@/components/filters";
import { Button } from "@/components/ui/button";
import { Card, CardBody } from "@/components/ui/card";

const REPORTS = [
  { kind: "conversions", title: "Conversions", desc: "Every attributed conversion with partner, campaign, event, commission, status and risk." },
  { kind: "clicks", title: "Clicks", desc: "Click log with Click IDs, source (link/QR), classification and device. Up to 200k rows." },
  { kind: "partners", title: "Partner performance", desc: "Clicks, conversions, conversion rate and earnings per partner." },
  { kind: "payouts", title: "Payout statements", desc: "All payouts with batch, amount, status and transaction reference." },
];

export default function ReportsPage() {
  const { f, setF, query } = useFilters();
  return (
    <>
      <PageHeader title="Reports" description="CSV and Excel exports from live data. Exports are audit-logged." />
      <FilterBar f={f} setF={setF} />
      <div className="grid gap-4 md:grid-cols-2">
        {REPORTS.map((r) => (
          <Card key={r.kind}><CardBody className="flex items-start justify-between gap-4">
            <div><h3 className="text-[14px] font-semibold text-navy">{r.title}</h3><p className="mt-1 text-[13px] text-ink-muted">{r.desc}</p></div>
            <div className="flex shrink-0 gap-2">
              <Button variant="outline" size="sm" asChild><a href={`/api/admin/reports/${r.kind}.csv${query}`}><Download />CSV</a></Button>
              <Button size="sm" asChild><a href={`/api/admin/reports/${r.kind}.xlsx${query}`}><Download />Excel</a></Button>
            </div>
          </CardBody></Card>
        ))}
      </div>
    </>
  );
}
