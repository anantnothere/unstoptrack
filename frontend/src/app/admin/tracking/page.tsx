"use client";
import { useState } from "react";
import { ExternalLink, KeyRound, Plus, Radar, Trash2 } from "lucide-react";
import { api, qs, useApi } from "@/lib/api";
import { Dialog } from "@/components/ui/dialog";
import { useToast } from "@/components/ui/toast";
import { fmtDate, fmtNum, timeAgo, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { CodeBlock, CopyButton, Spinner } from "@/components/ui/misc";
import { Field, Input, Select } from "@/components/ui/form";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { Kpi, KpiGrid } from "@/components/kpi";
import { Tabs } from "@/components/ui/tabs";
import { TrackingGuide } from "@/views/admin/tracking-guide";

const FLOW = ["Partner link", "Redirect + Click ID", "Unstop page", "trusttrack.js stores ID", "Success → track()", "pixel.gif", "Attribution", "Dashboards + fraud"];

export default function TrackingPage() {
  const { data } = useApi<any>("/api/admin/tracking", { live: true });
  const [status, setStatus] = useState("");
  const [tab, setTab] = useState<"guide" | "status">("guide");
  const log = useApi<any>(`/api/admin/tracking/pixel-events${qs({ status })}`, { live: true });
  if (!data) return <Spinner />;
  const t = data.totals;
  return (
    <>
      <PageHeader title="Tracking & Pixels" description="How to connect Unstop, step by step, and live status of every signal TrustTrack receives."
        actions={data.test_page && <Button asChild variant="outline" className="print:hidden"><a href={data.test_page} target="_blank" rel="noreferrer"><ExternalLink />Open pixel tester</a></Button>} />
      <Tabs className="mb-6 print:hidden" value={tab} onChange={setTab} items={[{ value: "guide", label: "Setup guide" }, { value: "status", label: "Status & logs" }]} />
      {tab === "guide" ? <TrackingGuide data={data} /> : <>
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

      <h2 className="mb-2.5 mt-7 text-[16px] font-bold text-ink">2. Event-specific conversion pixels</h2>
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

      <PostbackSection endpoint={data.postback_endpoint} stats={data.by_source?.postback} />
      <TrackierSection base={data.trackier_base_url} events={data.events.filter((e: any) => e.is_active)} />

      <Card className="mt-6"><CardHeader title="Pixel request log" description="Every request received by the pixel endpoint, accepted or not."
        action={<Select className="h-8 w-52 text-[13px]" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter status"><option value="">All outcomes</option>
          {["accepted", "duplicate_event", "duplicate_conversion", "missing_click_id", "invalid_click_id", "expired", "invalid_event_type", "not_configured", "missing_event_id", "cap_reached", "ineligible_click", "test_received"].map((s) => <option key={s} value={s}>{s}</option>)}</Select>} />
        <Table><THead><tr><TH>Received</TH><TH>Event</TH><TH>Outcome</TH><TH>Click ID</TH><TH>Event ID</TH><TH>Detail</TH></tr></THead><tbody>
          {log.data?.items.map((p: any) => <TR key={p.id}><TD className="whitespace-nowrap text-ink-muted">{fmtDate(p.received_at, true)}</TD><TD className="font-mono text-[12px]">{p.event_type || "—"} {p.source === "postback" && <Badge tone="teal">server</Badge>}</TD>
            <TD><StatusBadge status={p.status === "accepted" ? "accepted" : p.status === "test_received" ? "test_received" : p.status.startsWith("duplicate") ? "pending" : "failed"} label={titleCase(p.status)} /></TD>
            <TD className="max-w-[180px] truncate font-mono text-[11px]">{p.click_id || "—"}</TD><TD className="max-w-[180px] truncate font-mono text-[11px]">{p.event_id || "—"}</TD><TD className="text-[12px] text-ink-muted">{p.detail || ""}</TD></TR>)}
          {log.data && !log.data.items.length && <EmptyRow cols={6} />}
        </tbody></Table></Card>
      </>}
    </>
  );
}


function PostbackSection({ endpoint, stats }: { endpoint: string; stats?: any }) {
  const keys = useApi<any>("/api/admin/postback-keys");
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("Unstop backend");
  const [created, setCreated] = useState<string | null>(null);
  const toast = useToast();
  async function create() {
    try { const r = await api<any>("/api/admin/postback-keys", { json: { name } }); setCreated(r.key); keys.mutate(); }
    catch (e: any) { toast("error", e.message); }
  }
  async function revoke(id: number) {
    if (!window.confirm("Revoke this key? Any server still using it will immediately get 401 errors.")) return;
    await api(`/api/admin/postback-keys/${id}/revoke`, { method: "POST" }); toast("success", "Key revoked"); keys.mutate();
  }
  const example = `curl -X POST ${endpoint} \\
  -H "X-TrustTrack-Key: <YOUR_KEY>" \\
  -H "Content-Type: application/json" \\
  -d '{"click_id": "<tt_click_id saved at landing>",
       "event": "competition_registration_completed",
       "dedupe_key": "<Unstop registration ID>",
       "user_ip": "<student IP, optional>",
       "user_agent": "<student browser user-agent, optional>"}'`;
  return (
    <>
      <h2 className="mb-2.5 mt-7 text-[16px] font-bold text-ink">3. Server-to-server postback (backend pixel)</h2>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card><CardHeader title="How Unstop's server reports a conversion" description="Alternative or backup to the browser pixel. Same attribution, de-duplication and fraud rules." />
          <CardBody className="space-y-3 text-[13px]">
            <div className="flex flex-wrap items-center gap-2"><span className="text-ink-muted">Endpoint</span><code className="rounded bg-canvas px-2 py-1">{endpoint}</code><CopyButton value={endpoint} /></div>
            <CodeBlock code={example} label="Example" />
            <p className="text-[12px] text-ink-muted">If the same registration arrives through both the browser pixel and the postback (same <code>dedupe_key</code>), it is counted once.
              Responses are always HTTP 200 with a <code>status</code> except bad/missing key (401) or malformed request (400).</p>
            {stats && <div className="grid grid-cols-3 gap-2 text-center text-[11px]">
              {[["Received", stats.total], ["Accepted", stats.accepted], ["Failed", stats.failed]].map(([l, v]) => (
                <div key={l as string} className="rounded-md bg-canvas py-1.5"><div className="text-[14px] font-semibold tabular">{fmtNum(v as number)}</div><div className="text-ink-faint">{l}</div></div>))}
            </div>}
            <p className="text-[11px] text-ink-faint">Last postback: {timeAgo(stats?.last)}</p>
          </CardBody></Card>
        <Card><CardHeader title="Postback keys" description="Secret keys for Unstop's server. Shown once at creation; only a hash is stored."
          action={<Button size="sm" onClick={() => { setCreated(null); setName("Unstop backend"); setOpen(true); }}><KeyRound />Create key</Button>} />
          <Table><THead><tr><TH>Name</TH><TH>Key</TH><TH className="text-right">Uses</TH><TH>Last used</TH><TH>Status</TH><TH /></tr></THead><tbody>
            {keys.data?.items.map((k: any) => <TR key={k.id}><TD>{k.name}</TD><TD className="font-mono text-[11px]">{k.key_prefix}…</TD><TD className="text-right tabular">{fmtNum(k.use_count)}</TD>
              <TD className="text-ink-muted">{timeAgo(k.last_used_at)}</TD><TD><StatusBadge status={k.active ? "active" : "rejected"} label={k.active ? "Active" : "Revoked"} /></TD>
              <TD className="text-right">{k.active && <Button size="sm" variant="ghost" onClick={() => revoke(k.id)}>Revoke</Button>}</TD></TR>)}
            {keys.data && !keys.data.items.length && <EmptyRow cols={6}>No keys yet. Create one and give it to Unstop's developer.</EmptyRow>}
          </tbody></Table></Card>
      </div>
      <Dialog open={open} onOpenChange={setOpen} title={created ? "Copy this key now" : "Create postback key"}
        description={created ? "It will never be shown again. Send it to Unstop's developer through a private channel (not a group chat or email thread)." : "Give it a name you'll recognise, e.g. the system that will use it."}
        footer={created ? <Button onClick={() => setOpen(false)}>I've copied it</Button> : <Button onClick={create} disabled={name.trim().length < 2}>Create</Button>}>
        {created ? <div className="space-y-3"><code className="block break-all rounded-lg bg-canvas p-3 font-mono text-[12px]">{created}</code><CopyButton value={created} label="Copy key" variant="primary" /></div>
          : <Field label="Key name"><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>}
      </Dialog>
    </>
  );
}


type Row = { goal: string; event: string };

function TrackierSection({ base, events }: { base: string; events: { key: string; name: string }[] }) {
  const settings = useApi<any>("/api/admin/settings");
  const unmapped = useApi<{ items: { goal: string; count: number; last: string }[] }>("/api/admin/trackier/unmapped", { live: true });
  const toast = useToast();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [fallback, setFallback] = useState<string | null>(null);
  const [param, setParam] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (!settings.data) return null;
  const saved: Row[] = Object.entries(settings.data.trackier_goal_map || {}).map(([goal, event]) => ({ goal, event: event as string }));
  const list = rows ?? saved;
  const def = fallback ?? (settings.data.trackier_default_event || "");
  const clickParam = param ?? (settings.data.click_id_param || "");
  const dirty = rows !== null || fallback !== null || param !== null;
  const set = (i: number, patch: Partial<Row>) => setRows(list.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const held = (unmapped.data?.items || []).filter((u) => !list.some((r) => r.goal.trim().toLowerCase() === u.goal.toLowerCase() && r.event));

  async function save() {
    setBusy(true);
    try {
      const map = Object.fromEntries(list.filter((r) => r.goal.trim() && r.event).map((r) => [r.goal.trim(), r.event]));
      const r = await api<any>("/api/admin/settings", { method: "PUT", json: { trackier_goal_map: map, trackier_default_event: def, click_id_param: clickParam.trim() } });
      setRows(null); setFallback(null); setParam(null); settings.mutate(); unmapped.mutate();
      const n = r.replayed?.processed || 0;
      toast("success", n ? `Saved. ${n} held conversion${n === 1 ? "" : "s"} processed, ${r.replayed.accepted} accepted.` : "Saved");
    } catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  }

  const env = `TRACKIER_BASE_URL=${base}\nTRACKIER_SECURITY_TOKEN=<postback key from above>`;
  const message = `Hi,

TrustTrack is ready to receive your conversions. Your existing TrackierService code works as it is; only two values in the backend .env change:

TRACKIER_BASE_URL=${base}
TRACKIER_SECURITY_TOKEN=<key I'll send you separately>

Then run: php artisan config:clear

Please also:
1. Send me the list of goal_value names you send (e.g. registration, signup), so I can match them to our events.
2. Keep sending txn_id with each conversion (your registration/order ID) so retries are never double counted.
3. Test first: ${base}/acquisition?security_token=<key>&goal_value=signup_completed&test=1 should return "test_received".

Partner links will open your pages with ${clickParam.trim() ? `?${clickParam.trim()}=<id> (and tt_click_id)` : "?tt_click_id=<id>"} — please make sure that value is what you send as click_id.

Thanks`;

  return (
    <>
      <h2 className="mb-2.5 mt-7 text-[16px] font-bold text-ink">4. Switching from Trackier</h2>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card><CardHeader title="Same code, new address" description="Unstop's backend already sends Trackier postbacks. TrustTrack accepts the same request, so they only change two settings."
          action={<CopyButton value={message} label="Copy message for Unstop" />} />
          <CardBody className="space-y-3 text-[13px]">
            <CodeBlock code={env} label="Unstop backend .env" />
            <p className="text-[12px] text-ink-muted">
              TrustTrack answers Trackier&apos;s <code>/acquisition</code> call with the same fields: <code>click_id</code>, <code>goal_value</code>, <code>txn_id</code>,
              <code> sale_amount</code> / <code>revenue</code>. <code>sub1</code>–<code>sub10</code>, <code>currency</code> and <code>campaign_id</code> are accepted and ignored.
              <code> txn_id</code> stops double counting, so retries are safe.
            </p>
            <Field label="Also put the click ID in this link parameter" hint="Use the name Unstop's site reads Trackier's click ID from, usually click_id. Leave empty if not needed.">
              <Input className="h-9 font-mono" placeholder="click_id" value={clickParam} onChange={(e) => setParam(e.target.value)} />
            </Field>
            <p className="text-[12px] text-ink-muted">Every partner link then opens e.g. <code>unstop.com/…?{clickParam.trim() || "tt_click_id"}=CLK_…</code>. A destination URL can also use <code>{"{click_id}"}</code> anywhere, as in Trackier.</p>
            <Button onClick={save} loading={busy} disabled={!dirty} variant="outline">Save</Button>
          </CardBody></Card>
        <Card><CardHeader title="Trackier goals" description="Match each goal_value Unstop sends to the TrustTrack event it means." />
          <CardBody className="space-y-3 text-[13px]">
            {held.length > 0 && (
              <div className="rounded-xl bg-brand-soft px-4 py-3">
                <p className="font-semibold">Waiting to be matched</p>
                <p className="mb-2 text-[12px] text-ink-muted">Unstop sent these goals. Their conversions are kept and counted as soon as you match them and save.</p>
                {held.map((u) => (
                  <div key={u.goal} className="flex items-center justify-between gap-2 py-1">
                    <span><code>{u.goal}</code> <span className="text-ink-muted">· {fmtNum(u.count)} held · {timeAgo(u.last)}</span></span>
                    <Button size="sm" variant="outline" onClick={() => setRows([...list.filter((r) => r.goal.trim()), { goal: u.goal, event: "" }])}>Match</Button>
                  </div>
                ))}
              </div>
            )}
            {list.map((r, i) => (
              <div key={i} className="flex items-center gap-2">
                <Input className="h-9 flex-1" placeholder="goal_value, e.g. registration" aria-label="Trackier goal value" value={r.goal} onChange={(e) => set(i, { goal: e.target.value })} />
                <Select className="h-9 flex-1" aria-label="TrustTrack event" value={r.event} onChange={(e) => set(i, { event: e.target.value })}>
                  <option value="">Choose event</option>
                  {events.map((e) => <option key={e.key} value={e.key}>{e.name}</option>)}
                </Select>
                <Button size="sm" variant="ghost" aria-label="Remove goal" onClick={() => setRows(list.filter((_, j) => j !== i))}><Trash2 /></Button>
              </div>
            ))}
            <Button size="sm" variant="outline" onClick={() => setRows([...list, { goal: "", event: "" }])}><Plus />Add goal</Button>
            <Field label="When no goal_value is sent">
              <Select className="h-9" value={def} onChange={(e) => setFallback(e.target.value)}>
                <option value="">Reject it</option>
                {events.map((e) => <option key={e.key} value={e.key}>{e.name}</option>)}
              </Select>
            </Field>
            <p className="text-[12px] text-ink-muted">A goal_value that is already a TrustTrack event name (e.g. <code>signup_completed</code>) works without a row here.</p>
            <Button onClick={save} loading={busy} disabled={!dirty}>Save goals</Button>
          </CardBody></Card>
      </div>
    </>
  );
}
