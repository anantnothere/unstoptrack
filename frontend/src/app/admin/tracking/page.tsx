"use client";
import { useState } from "react";
import { ExternalLink, Radar } from "lucide-react";
import { qs, useApi } from "@/lib/api";
import { fmtDate, fmtNum, timeAgo, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { CodeBlock, CopyButton, Spinner } from "@/components/ui/misc";
import { Select } from "@/components/ui/form";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { Kpi, KpiGrid } from "@/components/kpi";

const FLOW = ["Partner link", "Redirect + Click ID", "Unstop page", "trusttrack.js stores ID", "Success → track()", "pixel.gif", "Attribution", "Dashboards + fraud"];

export default function TrackingPage() {
  const { data } = useApi<any>("/api/admin/tracking", { live: true });
  const [status, setStatus] = useState("");
  const log = useApi<any>(`/api/admin/tracking/pixel-events${qs({ status })}`, { live: true });
  if (!data) return <Spinner />;
  const t = data.totals;
  return (
    <>
      <PageHeader title="Tracking & Pixels" description="One global tracker, one pixel receiver, five configurable conversion events."
        actions={data.test_page && <Button asChild variant="outline"><a href={data.test_page} target="_blank" rel="noreferrer"><ExternalLink />Open pixel tester</a></Button>} />
      <Card className="mb-5 overflow-x-auto"><CardBody className="flex min-w-[760px] items-center gap-0 py-4">
        {FLOW.map((s, i) => (
          <div key={s} className="flex flex-1 items-center">
            <div className="flex flex-col items-center text-center">
              <span className={`grid size-7 place-items-center rounded-full border text-[11px] font-semibold ${i === 5 ? "border-brand bg-brand text-ink" : "border-teal/40 bg-teal-soft text-teal"}`}>{i + 1}</span>
              <span className="mt-1.5 max-w-[92px] text-[11px] leading-tight text-ink-muted">{s}</span>
            </div>
            {i < FLOW.length - 1 && <div className="mx-1 h-px flex-1 bg-teal/30" />}
          </div>
        ))}
      </CardBody></Card>

      <KpiGrid cols={5}>
        <Kpi label="Tracker version" value={`v${data.tracker_version}`} icon={<Radar />} accent="brand" />
        <Kpi label="Pixel requests" value={fmtNum(t.total)} hint={`last ${timeAgo(t.last)}`} />
        <Kpi label="Accepted" value={fmtNum(t.accepted)} accent="success" />
        <Kpi label="Duplicates blocked" value={fmtNum(t.duplicates)} />
        <Kpi label="Failed / rejected" value={fmtNum(t.failed)} accent="danger" hint="missing/invalid click, expired…" />
      </KpiGrid>

      <div className="mt-5 grid gap-4 xl:grid-cols-2">
        <Card><CardHeader title="1. Global JavaScript tracker" description="Install once on every Unstop page, before </head>." />
          <CardBody className="space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-[13px]"><span className="text-ink-muted">Script URL</span><code className="rounded bg-canvas px-2 py-1">{data.tracker_url}</code><CopyButton value={data.tracker_url} /></div>
            <div className="flex flex-wrap items-center gap-2 text-[13px]"><span className="text-ink-muted">Pixel endpoint</span><code className="rounded bg-canvas px-2 py-1">{data.pixel_endpoint}</code></div>
            <div className="flex flex-wrap items-center gap-2 text-[13px]"><span className="text-ink-muted">Redirect base</span><code className="rounded bg-canvas px-2 py-1">{data.redirect_base}</code></div>
            <CodeBlock code={data.global_snippet} />
          </CardBody></Card>
        <Card><CardHeader title="Tracker versions" description="Versioned URL /v1/ receives non-breaking updates." />
          <Table><THead><tr><TH>Version</TH><TH>Released</TH><TH>SHA-256</TH><TH /></tr></THead><tbody>
            {data.tracker_versions.map((v: any) => <TR key={v.version}><TD className="font-mono">v{v.version}</TD><TD>{fmtDate(v.released_at)}</TD><TD className="font-mono text-[11px] text-ink-faint">{v.sha256?.slice(0, 16)}…</TD><TD>{v.is_current && <Badge tone="success">current</Badge>}</TD></TR>)}
          </tbody></Table>
          <p className="border-t border-line px-4 py-3 text-[12px] text-ink-muted">{data.noscript_note}</p></Card>
      </div>

      <h2 className="mb-2.5 mt-6 text-[12px] font-semibold uppercase tracking-wide text-ink-muted">2. Event-specific conversion pixels</h2>
      <div className="grid gap-4 xl:grid-cols-2">
        {data.events.map((e: any) => (
          <Card key={e.key}>
            <CardHeader title={<span className="flex items-center gap-2">{e.name}<code className="rounded bg-canvas px-1.5 text-[11px] font-normal">{e.key}</code></span>} description={e.description}
              action={<StatusBadge status={e.install_status} label={e.install_status === "verified" ? "Verified" : e.install_status === "receiving_errors" ? "Receiving errors" : "Not verified"} />} />
            <CardBody className="space-y-3">
              <CodeBlock code={e.snippet} />
              <p className="text-[12px] text-ink-muted"><b className="text-ink">Placement:</b> {e.placement_hint}</p>
              <div className="grid grid-cols-5 gap-2 text-center text-[11px]">
                {[["Total", e.total], ["Accepted", e.accepted], ["Duplicates", e.duplicates], ["Failed", e.failed], ["Tests", e.tests]].map(([l, v]) => (
                  <div key={l as string} className="rounded-md bg-canvas py-1.5"><div className="text-[14px] font-semibold tabular">{fmtNum(v as number)}</div><div className="text-ink-faint">{l}</div></div>))}
              </div>
              <p className="text-[11px] text-ink-faint">Last received {timeAgo(e.last_received)} · Verified only after a real request is received{e.last_verified ? ` (${fmtDate(e.last_verified, true)})` : ""}.</p>
            </CardBody>
          </Card>
        ))}
      </div>

      <Card className="mt-6"><CardHeader title="Pixel request log" description="Every request received by the pixel endpoint, accepted or not."
        action={<Select className="h-8 w-52 text-[13px]" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter status"><option value="">All outcomes</option>
          {["accepted", "duplicate_event", "duplicate_conversion", "missing_click_id", "invalid_click_id", "expired", "invalid_event_type", "not_configured", "missing_event_id", "cap_reached", "ineligible_click", "test_received"].map((s) => <option key={s} value={s}>{s}</option>)}</Select>} />
        <Table><THead><tr><TH>Received</TH><TH>Event</TH><TH>Outcome</TH><TH>Click ID</TH><TH>Event ID</TH><TH>Detail</TH></tr></THead><tbody>
          {log.data?.items.map((p: any) => <TR key={p.id}><TD className="whitespace-nowrap text-ink-muted">{fmtDate(p.received_at, true)}</TD><TD className="font-mono text-[12px]">{p.event_type || "—"}</TD>
            <TD><StatusBadge status={p.status === "accepted" ? "accepted" : p.status === "test_received" ? "test_received" : p.status.startsWith("duplicate") ? "pending" : "failed"} label={titleCase(p.status)} /></TD>
            <TD className="max-w-[180px] truncate font-mono text-[11px]">{p.click_id || "—"}</TD><TD className="max-w-[180px] truncate font-mono text-[11px]">{p.event_id || "—"}</TD><TD className="text-[12px] text-ink-muted">{p.detail || ""}</TD></TR>)}
          {log.data && !log.data.items.length && <EmptyRow cols={6} />}
        </tbody></Table></Card>
    </>
  );
}
