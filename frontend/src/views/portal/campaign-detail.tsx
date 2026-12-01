"use client";
import { use, useState } from "react";
import Link from "next/link";
import { CheckCircle2 } from "lucide-react";
import { api, useApi } from "@/lib/api";
import { fmtDate, fmtINR, fmtNum, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Field, Textarea } from "@/components/ui/form";
import { CopyButton, ErrorNote, Spinner } from "@/components/ui/misc";
import { Table, TD, TH, THead, TR } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";
import { useBase } from "./common";

export default function CampaignDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const base = useBase();
  const { data, mutate, error } = useApi<any>(`/api/portal/campaigns/${id}`);
  const [pitch, setPitch] = useState(""); const [err, setErr] = useState<unknown>(null); const [busy, setBusy] = useState(false);
  const toast = useToast();
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Spinner />;
  const c = data;
  async function apply() { setBusy(true); setErr(null); try { await api(`/api/portal/campaigns/${id}/apply`, { json: { pitch } }); toast("success", "Application submitted"); mutate(); } catch (e) { setErr(e); } finally { setBusy(false); } }
  async function invite(action: string) { await api(`/api/portal/campaigns/${id}/invitation`, { json: { action } }); toast("success", action === "accept" ? "Invitation accepted" : "Invitation declined"); mutate(); }
  async function withdraw() { await api(`/api/portal/applications/${c.application.id}/withdraw`, { method: "POST" }); mutate(); }
  async function gen() { try { await api(`/api/portal/campaigns/${id}/links`, { method: "POST" }); toast("success", "Referral link and QR generated"); mutate(); } catch (e: any) { toast("error", e.message); } }
  return (
    <>
      <PageHeader title={c.name} description={<span className="flex items-center gap-2">{c.category && <Badge tone="brand">{c.category}</Badge>}<span>{c.brand}</span><span>· ends {fmtDate(c.end_at)}</span></span>}
        actions={<Button variant="outline" asChild><Link href={`${base}/marketplace`}>Back to marketplace</Link></Button>} />
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Card><CardHeader title="About this campaign" /><CardBody className="space-y-3 text-[13px]">
            <p>{c.description}</p>
            {c.target_audience && <p><span className="text-ink-muted">Audience:</span> {c.target_audience}</p>}
            {c.eligibility?.partner_types?.length > 0 && <p><span className="text-ink-muted">Eligible partner types:</span> {c.eligibility.partner_types.map(titleCase).join(", ")}</p>}
            <p><span className="text-ink-muted">Attribution:</span> {titleCase(c.attribution_model)} within {c.attribution_window_days} days of the click.</p>
          </CardBody></Card>
          {c.access === "approved" ? (
            <Card><CardHeader title="Your commission" description="Paid for verified conversions only. Clicks do not earn commission." />
              <Table><THead><tr><TH>Event</TH><TH>You earn</TH></tr></THead><tbody>
                {c.rules.map((r: any) => <TR key={r.id}><TD>{r.event_name}</TD><TD className="font-medium">{r.commission_type === "percentage" ? `${r.percentage}% of order value${r.max_commission ? ` (max ${fmtINR(r.max_commission)})` : ""}` : r.commission_type === "tiered" ? r.tiers.map((t: any) => `${fmtINR(t.amount)} from #${t.min_conversions || 1}`).join(" · ") : fmtINR(r.amount)}</TD></TR>)}
              </tbody></Table></Card>
          ) : (
            <Card><CardHeader title="What you can earn" /><CardBody className="text-[13px]">Up to <b>{c.headline_commission ? fmtINR(c.headline_commission) : "a share of each sale"}</b> per conversion for: {c.events.join(", ")}. Full commission details are shown once you are approved.</CardBody></Card>
          )}
          {c.terms && <Card><CardHeader title="Terms & conditions" /><CardBody className="whitespace-pre-wrap text-[13px] text-ink-muted">{c.terms}</CardBody></Card>}
        </div>
        <div className="space-y-4">
          <Card><CardHeader title="Your access" /><CardBody className="space-y-3 text-[13px]">
            {c.access === "approved" ? (<>
              <div className="flex items-center gap-2 text-success"><CheckCircle2 className="size-4" />You are approved for this campaign.</div>
              {c.links?.length ? c.links.map((l: any) => (
                <div key={l.id} className="rounded-md bg-canvas p-2.5"><div className="mb-1 text-[11px] uppercase text-ink-faint">{l.channel === "qr" ? "QR code link" : "Referral link"}</div><div className="flex items-center gap-2"><code className="min-w-0 flex-1 truncate text-[12px]">{l.url}</code><CopyButton value={l.url} /></div></div>
              )) : <Button onClick={gen} className="w-full">Generate my referral link & QR</Button>}
              {c.my_stats && <div className="grid grid-cols-3 gap-2 text-center"><div className="rounded-md bg-canvas p-2"><div className="font-semibold tabular">{fmtNum(c.my_stats.total_clicks)}</div><div className="text-[11px] text-ink-faint">Clicks</div></div><div className="rounded-md bg-canvas p-2"><div className="font-semibold tabular">{fmtNum(c.my_stats.total_conversions)}</div><div className="text-[11px] text-ink-faint">Conversions</div></div><div className="rounded-md bg-canvas p-2"><div className="font-semibold tabular">{fmtINR(c.my_stats.total_earnings)}</div><div className="text-[11px] text-ink-faint">Earned</div></div></div>}
              <Button variant="outline" asChild className="w-full"><Link href={`${base}/qr`}>Download QR code</Link></Button>
            </>) : c.access === "accept_invite" ? (<>
              <p>You have been invited to promote this campaign.</p>
              <div className="flex gap-2"><Button onClick={() => invite("accept")}>Accept invitation</Button><Button variant="outline" onClick={() => invite("decline")}>Decline</Button></div>
            </>) : c.application && ["applied", "under_review"].includes(c.application.status) ? (<>
              <div className="flex items-center gap-2">Application status: <StatusBadge status={c.application.status} /></div>
              <p className="text-ink-muted">Submitted {fmtDate(c.application.created_at)}. You&apos;ll be able to generate links once approved.</p>
              <Button variant="ghost" size="sm" onClick={withdraw}>Withdraw application</Button>
            </>) : c.access === "apply" ? (<>
              {c.application && <div className="flex items-center gap-2">Previous application: <StatusBadge status={c.application.status} /></div>}
              <Field label="Why are you a good fit? (optional)"><Textarea value={pitch} onChange={(e) => setPitch(e.target.value)} placeholder="Your audience, channels, past results…" /></Field>
              <ErrorNote error={err} />
              <Button onClick={apply} loading={busy} className="w-full">Apply to campaign</Button>
            </>) : <p className="text-ink-muted">This campaign is not open to applications from your account.</p>}
          </CardBody></Card>
        </div>
      </div>
    </>
  );
}
