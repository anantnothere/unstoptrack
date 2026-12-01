"use client";
import { useState } from "react";
import Link from "next/link";
import { Plus, Search } from "lucide-react";
import { qs, useApi } from "@/lib/api";
import { fmtDate, fmtINR, fmtNum, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";

export default function CampaignsPage() {
  const [q, setQ] = useState(""); const [status, setStatus] = useState(""); const [vis, setVis] = useState("");
  const { data } = useApi<any>(`/api/admin/campaigns${qs({ q, status, visibility: vis })}`, { live: true });
  return (
    <>
      <PageHeader title="Campaign Management" description="Create campaigns, configure commission and control who can promote them."
        actions={<Button asChild><Link href="/admin/campaigns/new"><Plus />New campaign</Link></Button>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative"><Search className="absolute left-2.5 top-2.5 size-4 text-ink-faint" /><Input className="w-64 pl-8" placeholder="Search campaigns" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <Select className="w-40" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status"><option value="">Any status</option>{["draft", "active", "paused", "ended", "archived"].map((s) => <option key={s}>{s}</option>)}</Select>
        <Select className="w-44" value={vis} onChange={(e) => setVis(e.target.value)} aria-label="Visibility"><option value="">Any visibility</option>{["public", "private", "invite_only", "direct"].map((s) => <option key={s}>{s}</option>)}</Select>
      </div>
      <Card>
        <Table>
          <THead><tr><TH>Campaign</TH><TH>Status</TH><TH>Visibility</TH><TH>Events</TH><TH className="text-right">Partners</TH><TH className="text-right">Clicks</TH><TH className="text-right">Conv.</TH><TH className="text-right">Commission</TH><TH>Ends</TH></tr></THead>
          <tbody>
            {data?.items.map((c: any) => (
              <TR key={c.id}>
                <TD><Link href={`/admin/campaigns/${c.id}`} className="font-medium text-navy hover:underline">{c.name}</Link><div className="font-mono text-[11px] text-ink-faint">{c.campaign_code}</div></TD>
                <TD><StatusBadge status={c.status} /></TD>
                <TD><Badge tone="navy">{titleCase(c.visibility)}</Badge></TD>
                <TD className="max-w-[220px]"><div className="flex flex-wrap gap-1">{c.rules.filter((r: any) => r.is_active).map((r: any) => <Badge key={r.id} tone="neutral">{r.event_type.replace(/_completed|_submitted/, "")}</Badge>)}</div></TD>
                <TD className="text-right tabular">{c.active_partners}{c.pending_applications > 0 && <Badge tone="brand" className="ml-1">{c.pending_applications} new</Badge>}</TD>
                <TD className="text-right tabular">{fmtNum(c.stats?.clicks)}</TD>
                <TD className="text-right tabular">{fmtNum(c.stats?.conversions)}</TD>
                <TD className="text-right tabular">{fmtINR(c.stats?.earnings)}</TD>
                <TD className="text-ink-muted">{fmtDate(c.end_at)}</TD>
              </TR>
            ))}
            {data && !data.items.length && <EmptyRow cols={9}>No campaigns match.</EmptyRow>}
          </tbody>
        </Table>
      </Card>
    </>
  );
}
