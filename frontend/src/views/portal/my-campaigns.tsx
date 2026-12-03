"use client";
import Link from "next/link";
import { Briefcase } from "lucide-react";
import { api, useApi } from "@/lib/api";
import { fmtDate, fmtINR, fmtNum } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { CopyButton, EmptyState } from "@/components/ui/misc";
import { useToast } from "@/components/ui/toast";
import { useBase } from "./common";
import { ShareButtons } from "./share";

export default function MyCampaigns() {
  const base = useBase(); const me = useMe();
  const { data, mutate } = useApi<any>("/api/portal/my-campaigns", { live: true });
  const apps = useApi<any>(me.role !== "agency_member" ? "/api/portal/applications" : null);
  const toast = useToast();
  async function gen(id: number) { try { await api(`/api/portal/campaigns/${id}/links`, { method: "POST" }); toast("success", "Links generated"); mutate(); } catch (e: any) { toast("error", e.message); } }
  const pendingApps = (apps.data?.items || []).filter((a: any) => ["applied", "under_review"].includes(a.status));
  return (
    <>
      <PageHeader title="My Campaigns" description={me.role === "agency_member" ? "Campaigns your agency has assigned to you." : "Campaigns you are approved, invited or assigned to."} />
      {pendingApps.length > 0 && <div className="mb-4 rounded-lg border border-brand/40 bg-brand-soft px-4 py-2.5 text-[13px]">{pendingApps.length} application(s) awaiting review: {pendingApps.map((a: any) => a.campaign.name).join(", ")}</div>}
      <div className="space-y-3">
        {data?.items.map((c: any) => {
          const link = c.links?.find((l: any) => l.channel === "link");
          return (
            <Card key={c.id} className="p-5">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0">
                  <div className="flex items-center gap-2"><Link href={`${base}/marketplace/${c.id}`} className="text-[15px] font-semibold text-navy hover:underline">{c.name}</Link>
                    {c.assignment_status === "invited" ? <Badge tone="brand">Invitation pending</Badge> : <StatusBadge status={c.can_promote ? "active" : "paused"} label={c.can_promote ? "Promoting" : "Not promotable"} />}</div>
                  <p className="mt-0.5 text-[12px] text-ink-muted">{c.campaign_code} · ends {fmtDate(c.end_at)}{c.promote_note && ` · ${c.promote_note}`}</p>
                  {c.rules && <div className="mt-2 flex flex-wrap gap-1">{c.rules.map((r: any) => <Badge key={r.id} tone="neutral">{r.event_name}: {r.commission_type === "percentage" ? `${r.percentage}%` : fmtINR(r.amount)}</Badge>)}</div>}
                </div>
                <div className="grid grid-cols-4 gap-4 text-center">
                  {[["Clicks", fmtNum(c.stats?.clicks)], ["Successful", fmtNum(c.stats?.conversions)], ...(c.stats?.pending !== undefined ? [["Awaiting", fmtNum(c.stats?.pending)]] : []), ["Earned", fmtINR(c.stats?.earnings)]].map(([l, v]) => (
                    <div key={l}><div className="text-[15px] font-semibold tabular">{v}</div><div className="text-[11px] text-ink-faint">{l}</div></div>))}
                </div>
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3">
                {c.assignment_status === "invited" ? <Button size="sm" asChild><Link href={`${base}/marketplace/${c.id}`}>Respond to invitation</Link></Button>
                  : link ? (<><code className="min-w-0 max-w-full truncate rounded-lg bg-canvas px-2.5 py-1.5 text-[12px]">{link.url}</code>
                    <ShareButtons url={link.url} campaign={c.name} qrLinkId={c.links?.find((l: any) => l.channel === "qr")?.id} size="sm" />
                    <Button size="sm" variant="ghost" asChild><Link href={`${base}/performance?campaign=${c.id}`}>Performance</Link></Button></>)
                  : c.can_promote && <Button size="sm" onClick={() => gen(c.id)}>Generate referral link</Button>}
              </div>
            </Card>
          );
        })}
        {data && !data.items.length && <Card><EmptyState icon={<Briefcase />} title="No campaigns yet" action={me.role !== "agency_member" && <Button asChild><Link href={`${base}/marketplace`}>Browse marketplace</Link></Button>}>
          {me.role === "agency_member" ? "Your agency owner assigns campaigns to you." : "Apply to campaigns in the marketplace. Approved campaigns show up here."}</EmptyState></Card>}
      </div>
    </>
  );
}
