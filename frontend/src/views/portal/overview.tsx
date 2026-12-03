"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Megaphone } from "lucide-react";
import { useApi } from "@/lib/api";
import { cn, fmtDate, fmtINR, fmtNum, fmtPct, titleCase } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/misc";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { TrafficChart } from "@/components/charts";
import { useBase } from "./common";
import { ShareButtons } from "./share";

/** Levels by successful (approved) referrals. Purely motivational – commission is set per campaign. */
const LEVELS = [
  { name: "Starter", from: 0 },
  { name: "Rising", from: 10 },
  { name: "Pro", from: 50 },
  { name: "Elite", from: 150 },
];

function levelFor(n: number) {
  let i = 0;
  LEVELS.forEach((l, j) => { if (n >= l.from) i = j; });
  const next = LEVELS[i + 1];
  const pct = next ? (n - LEVELS[i].from) / (next.from - LEVELS[i].from) : 1;
  return { index: i, current: LEVELS[i], next, pct: Math.max(0, Math.min(1, pct)), toGo: next ? next.from - n : 0 };
}

export default function PortalOverview() {
  const me = useMe(); const base = useBase();
  const { data } = useApi<any>("/api/portal/overview", { live: true });
  const live = useApi<any>("/api/portal/live", { live: true, refreshInterval: 5000 });
  const links = useApi<any>("/api/portal/links");
  const k = live.data?.kpis || data?.kpis;
  const firstName = me.name.split(" ")[0];

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[26px] font-bold tracking-tight text-ink">Hi {firstName}</h1>
          <p className="text-[14px] text-ink-muted">
            {me.agency ? `${me.agency.name}, your team's results` : "Here's what your sharing has earned so far."}
          </p>
        </div>
        {me.role !== "agency_member" && (
          <Button asChild variant="outline"><Link href={`${base}/marketplace`}><Megaphone />Find more campaigns</Link></Button>
        )}
      </header>

      <div className="grid gap-4 xl:grid-cols-[1.65fr_1fr]">
        <ShareCard items={links.data?.items} loading={!links.data} base={base} />
        <EarningsCard k={k} />
      </div>

      <LevelTrack n={k?.successful_conversions ?? 0} loading={!k} />

      <Card>
        <div className="grid grid-cols-2 divide-line md:grid-cols-4 md:divide-x">
          {[
            ["Link clicks", fmtNum(k?.total_clicks), "people who opened your links"],
            ["Successful referrals", fmtNum(k?.successful_conversions), "confirmed by Unstop"],
            ["Conversion rate", fmtPct(k?.conversion_rate), "successful ÷ clicks"],
            ["QR scans", fmtNum(k?.qr_clicks), "from printed or shared QR codes"],
          ].map(([label, value, hint]) => (
            <div key={label} className="px-5 py-4">
              <div className="text-[13px] font-medium text-ink-muted">{label}</div>
              <div className="mt-0.5 text-[26px] font-bold tracking-tight tabular">{k ? value : <Skeleton className="h-8 w-16" />}</div>
              <div className="text-[12px] text-ink-faint">{hint}</div>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-4 xl:grid-cols-[1.65fr_1fr]">
        <Card>
          <CardHeader title="Your campaigns" description="Clicks, confirmed referrals and money earned per campaign"
            action={<Button size="sm" variant="ghost" asChild><Link href={`${base}/campaigns`}>All campaigns<ArrowUpRight /></Link></Button>} />
          <Table><THead><tr><TH>Campaign</TH><TH className="text-right">Clicks</TH><TH className="text-right">Successful</TH><TH className="text-right">Earned</TH></tr></THead>
            <tbody>{(data?.campaigns || []).map((c: any) => (
              <TR key={c.id}><TD className="font-medium">{c.name}</TD><TD className="text-right tabular">{fmtNum(c.clicks)}</TD>
                <TD className="text-right tabular">{fmtNum(c.conversions)}</TD><TD className="text-right font-semibold tabular text-success">{fmtINR(c.earnings)}</TD></TR>))}
              {data && !data.campaigns.length && <EmptyRow cols={4}>Nothing yet. Share a link and your first results appear here.</EmptyRow>}
            </tbody></Table>
        </Card>
        <Card>
          <CardHeader title="Latest successful referrals" />
          <ul className="divide-y divide-line">
            {(live.data?.recent || []).map((c: any) => (
              <li key={c.conversion_code} className="flex items-center gap-3 px-5 py-3">
                <span className="grid size-8 shrink-0 place-items-center rounded-full bg-success-soft text-[13px] font-bold text-success">✓</span>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[13px] font-medium">{titleCase(c.event_type.replace(/_completed|_submitted/, ""))}</div>
                  <div className="truncate text-[12px] text-ink-faint">{c.campaign_name}, {fmtDate(c.created_at)}</div>
                </div>
                <span className="text-[13px] font-semibold tabular text-success">+{fmtINR(c.commission_amount)}</span>
              </li>
            ))}
            {live.data && !live.data.recent.length && (
              <li className="px-5 py-10 text-center text-[13px] text-ink-muted">Referrals appear here once Unstop confirms them.</li>
            )}
          </ul>
        </Card>
      </div>

      <Card><CardHeader title="Last 30 days" description="Link clicks compared with confirmed referrals" /><CardBody><TrafficChart data={data?.timeseries || []} height={220} conversionsLabel="Successful referrals" /></CardBody></Card>
    </div>
  );
}

function ShareCard({ items, loading, base }: { items?: any[]; loading: boolean; base: string }) {
  // one card per campaign: the link plus its matching QR link
  const campaigns = useMemo(() => {
    const by: Record<number, any> = {};
    (items || []).forEach((l) => {
      if (!l.can_promote) return;
      by[l.campaign_id] = by[l.campaign_id] || { id: l.campaign_id, name: l.campaign_name, clicks: 0 };
      if (l.channel === "link") { by[l.campaign_id].link = l; }
      else { by[l.campaign_id].qr = l; }
      by[l.campaign_id].clicks += l.clicks || 0;
    });
    return Object.values(by).filter((c: any) => c.link);
  }, [items]);
  // remember the partner's pick (by campaign id) on this device; falls back to the newest campaign
  const KEY = "tt_featured_campaign";
  const [selId, setSelId] = useState<number | null>(null);
  useEffect(() => {
    try { const v = Number(localStorage.getItem(KEY)); if (v) setSelId(v); } catch { /* storage blocked: use default */ }
  }, []);
  const pick = (id: number) => { setSelId(id); try { localStorage.setItem(KEY, String(id)); } catch { /* ignore */ } };
  const c: any = campaigns.find((x: any) => x.id === selId) || campaigns[0];
  const tabsRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = tabsRef.current, el = box?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (box && el) box.scrollLeft = Math.max(0, el.offsetLeft - box.offsetLeft - 4);
  }, [c?.id]);

  return (
    <section aria-label="Share your link" className="relative overflow-hidden rounded-[20px] bg-navy p-5 text-white md:p-7">
      {/* the Unstop circle, borrowed from the logo */}
      <span aria-hidden className="pointer-events-none absolute -right-20 -top-24 size-[320px] rounded-full bg-white/[0.07]" />
      <div className="relative">
        {loading ? <Skeleton className="h-40 bg-white/10" /> : !c ? (
          <div className="max-w-md py-4">
            <h2 className="display text-[30px]">Get your first link</h2>
            <p className="mt-2 text-[14px] text-white/75">Join a campaign, then your personal link and QR code show up here, ready to share.</p>
            <Button asChild className="mt-5"><Link href={`${base}/marketplace`}>Browse campaigns</Link></Button>
          </div>
        ) : (<>
          {campaigns.length > 1 && (
            <div ref={tabsRef} role="tablist" aria-label="Choose a campaign to share" className="-mx-1 mb-5 flex gap-1.5 overflow-x-auto px-1 pb-1">
              {campaigns.map((x: any) => {
                const on = x.id === c.id;
                return (
                  <button key={x.id} type="button" role="tab" aria-selected={on} onClick={() => pick(x.id)}
                    className={cn("shrink-0 whitespace-nowrap rounded-full px-3.5 py-1.5 text-[13px] transition-colors",
                      on ? "bg-white font-semibold text-navy" : "bg-white/10 text-white/80 hover:bg-white/20 hover:text-white")}>{x.name}</button>
                );
              })}
            </div>
          )}
          <div className="text-[13px] text-white/70">Share your link for</div>
          <h2 className="mt-1 max-w-[34rem] text-[28px] font-extrabold leading-tight tracking-tight md:text-[32px]">{c.name}</h2>
          <div className="mt-4 max-w-[34rem] truncate rounded-xl bg-white/10 px-4 py-3 text-[15px] font-medium text-white/95">{c.link.url}</div>
          <div className="mt-4"><ShareButtons url={c.link.url} campaign={c.name} qrLinkId={c.qr?.id} tone="dark" /></div>
          <p className="mt-4 text-[13px] text-white/65">{fmtNum(c.clicks)} {c.clicks === 1 ? "person has" : "people have"} opened this link so far.</p>
        </>)}
      </div>
    </section>
  );
}

function EarningsCard({ k }: { k: any }) {
  const earned = k?.total_earnings ?? 0;
  const paid = k?.paid_earnings ?? 0;
  const paidPct = earned > 0 ? Math.min(100, (paid / earned) * 100) : 0;
  return (
    <Card className="flex flex-col justify-between rounded-[20px] p-6">
      <div>
        <div className="text-[14px] font-medium text-ink-muted">You've earned</div>
        <div className="display mt-1 text-[46px] tabular text-ink">{k ? fmtINR(earned) : <Skeleton className="h-12 w-40" />}</div>
        <div className="mt-4 h-2 overflow-hidden rounded-full bg-canvas" role="img" aria-label={`${Math.round(paidPct)}% paid out`}>
          <div className="h-full rounded-full bg-success" style={{ width: `${paidPct}%` }} />
        </div>
        <div className="mt-2 flex justify-between text-[13px]">
          <span className="text-ink-muted">Paid to you</span>
          <span className="font-semibold tabular text-success">{fmtINR(paid)}</span>
        </div>
      </div>
      <p className="mt-5 border-t border-line pt-4 text-[12px] leading-relaxed text-ink-muted">
        A referral counts once Unstop confirms it. Earnings are paid out in batches to the UPI or bank account in your profile.
      </p>
    </Card>
  );
}

function LevelTrack({ n, loading }: { n: number; loading: boolean }) {
  const lv = levelFor(n);
  const overall = (lv.index + lv.pct) / (LEVELS.length - 1);
  return (
    <Card className="rounded-[20px] px-6 py-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[16px] font-bold">You're a {lv.current.name} partner</h2>
        <p className="text-[13px] text-ink-muted">
          {loading ? "" : lv.next ? `${fmtNum(lv.toGo)} more successful ${lv.toGo === 1 ? "referral" : "referrals"} to reach ${lv.next.name}` : "Top level reached. Thank you!"}
        </p>
      </div>
      <div className="relative mt-5 h-12">
        <div className="absolute inset-x-[10px] top-[9px] h-[4px] rounded-full bg-canvas" />
        <div className="absolute left-[10px] top-[9px] h-[4px] rounded-full bg-brand" style={{ width: `calc((100% - 20px) * ${Math.min(1, overall)})` }} />
        {LEVELS.map((l, i) => (
          <div key={l.name} className={cn("absolute top-0 flex flex-col",
              i === 0 ? "items-start" : i === LEVELS.length - 1 ? "-translate-x-full items-end" : "-translate-x-1/2 items-center")}
            style={{ left: i === 0 ? "0px" : i === LEVELS.length - 1 ? "100%" : `calc(10px + (100% - 20px) * ${i / (LEVELS.length - 1)})` }}>
            <span className={cn("grid size-[22px] place-items-center rounded-full border-[3px]",
              i <= lv.index ? "border-brand bg-navy" : "border-line bg-surface")} />
            <span className={cn("mt-1 whitespace-nowrap text-[12px] leading-tight", i === lv.index ? "font-bold text-navy" : "text-ink-muted")}>{l.name}</span>
            <span className="whitespace-nowrap text-[11px] leading-tight text-ink-faint">{l.from ? `${l.from}+ referrals` : "Start here"}</span>
          </div>
        ))}
      </div>
    </Card>
  );
}
