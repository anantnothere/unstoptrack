"use client";
import { useState } from "react";
import { qs, useApi } from "@/lib/api";
import { fmtDate, fmtNum, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { FilterBar, useFilters } from "@/components/filters";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Input, Select } from "@/components/ui/form";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { DonutChart, HBarChart, CHART } from "@/components/charts";

export default function ClicksPage() {
  const { f, setF, query } = useFilters();
  const [status, setStatus] = useState(""); const [source, setSource] = useState(""); const [q, setQ] = useState("");
  const extra = qs({ status, source, q }).replace("?", "");
  const { data } = useApi<any>(`/api/admin/clicks${query}${query ? "&" : "?"}${extra}`, { live: true });
  return (
    <>
      <PageHeader title="Click Intelligence" description="Every referral click, its Click ID, and how it was classified. Clicks never earn commission." />
      <FilterBar f={f} setF={setF} show={["date", "campaign", "partner", "agency", "synthetic"]} />
      <div className="grid gap-4 lg:grid-cols-4">
        <Card><CardHeader title="Classification" /><CardBody><DonutChart height={200} data={data?.by_status || []} nameKey="status" dataKey="n" colors={[CHART.navy, "#B91C1C", CHART.grey, CHART.yellow, CHART.teal, "#E07B39"]} /></CardBody></Card>
        <Card><CardHeader title="Device" /><CardBody><DonutChart height={200} data={data?.by_device || []} nameKey="device" dataKey="n" /></CardBody></Card>
        <Card><CardHeader title="Source" description="Link vs QR scans" /><CardBody><DonutChart height={200} data={data?.by_source || []} nameKey="source" dataKey="n" colors={[CHART.navy, CHART.yellow]} /></CardBody></Card>
        <Card><CardHeader title="Hour of day (UTC)" /><CardBody><HBarChart height={200} data={(data?.by_hour || []).map((h: any) => ({ ...h, label: `${h.h}:00` }))} dataKey="n" nameKey="label" color={CHART.teal} /></CardBody></Card>
      </div>
      <Card className="mt-4">
        <CardHeader title="Click log" action={<div className="flex gap-2">
          <Input className="h-8 w-56 text-[13px]" placeholder="Click ID or referral code" value={q} onChange={(e) => setQ(e.target.value)} />
          <Select className="h-8 w-40 text-[13px]" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status"><option value="">All statuses</option>{["valid", "bot", "invalid_code", "campaign_inactive", "partner_inactive", "rate_limited"].map((s) => <option key={s}>{s}</option>)}</Select>
          <Select className="h-8 w-28 text-[13px]" value={source} onChange={(e) => setSource(e.target.value)} aria-label="Source"><option value="">Any</option><option value="link">Link</option><option value="qr">QR</option></Select></div>} />
        <Table><THead><tr><TH>Time</TH><TH>Click ID</TH><TH>Partner</TH><TH>Campaign</TH><TH>Status</TH><TH>Source</TH><TH>Device</TH><TH>Flags</TH></tr></THead><tbody>
          {data?.items.map((c: any) => (
            <TR key={c.id}><TD className="whitespace-nowrap text-ink-muted">{fmtDate(c.created_at, true)}</TD><TD className="max-w-[200px] truncate font-mono text-[11px]">{c.click_id || <span className="text-ink-faint">none issued</span>}</TD>
              <TD className="font-mono text-[12px]">{c.partner_code || "—"}</TD><TD className="max-w-[160px] truncate">{c.campaign_name || <span className="font-mono text-[11px] text-ink-faint">{c.referral_code}</span>}</TD>
              <TD><StatusBadge status={c.status} />{!c.is_unique && c.status === "valid" && <Badge className="ml-1">repeat</Badge>}</TD><TD>{c.source.toUpperCase()}</TD>
              <TD className="text-ink-muted">{c.device_category} · {c.browser}</TD>
              <TD>{(c.risk_flags || []).map((fl: any) => <Badge key={fl.rule} tone="warning">{titleCase(fl.rule)}</Badge>)}{c.is_synthetic && <Badge className="ml-1">synthetic</Badge>}</TD></TR>
          ))}
          {data && !data.items.length && <EmptyRow cols={8} />}
        </tbody></Table>
        <p className="border-t border-line px-4 py-2.5 text-[11px] text-ink-faint">Showing latest 100. {fmtNum(data?.by_status?.reduce((s: number, r: any) => s + r.n, 0))} clicks match the filters. IPs are stored only as salted hashes.</p>
      </Card>
    </>
  );
}
