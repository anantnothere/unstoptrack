"use client";
import { useState } from "react";
import Link from "next/link";
import { Calendar, Search } from "lucide-react";
import { qs, useApi } from "@/lib/api";
import { fmtDate, fmtINR, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, Skeleton } from "@/components/ui/misc";
import { useBase } from "./common";

export default function Marketplace() {
  const base = useBase();
  const [q, setQ] = useState(""); const [cat, setCat] = useState("");
  const { data, isLoading } = useApi<any>(`/api/portal/marketplace${qs({ q, category: cat })}`);
  return (
    <>
      <PageHeader title="Campaign Marketplace" description="Discover campaigns open to you. Apply, get approved, then generate your unique links." />
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative"><Search className="absolute left-2.5 top-2.5 size-4 text-ink-faint" /><Input className="w-72 pl-8" placeholder="Search campaigns" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <Select className="w-48" value={cat} onChange={(e) => setCat(e.target.value)} aria-label="Category"><option value="">All categories</option>{data?.categories.map((c: string) => <option key={c}>{c}</option>)}</Select>
      </div>
      {isLoading ? <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-52" />)}</div> : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data?.items.map((c: any) => (
            <Card key={c.id} className="flex flex-col overflow-hidden">
              <div className="h-1.5 bg-brand" />
              <div className="flex flex-1 flex-col p-5">
                <div className="flex items-center gap-1.5">{c.category && <Badge tone="brand">{c.category}</Badge>}{c.visibility !== "public" && <Badge tone="navy">{c.visibility === "invite_only" ? "Invitation" : "Exclusive"}</Badge>}</div>
                <h3 className="mt-2 text-[15px] font-semibold text-navy">{c.name}</h3>
                <p className="mt-1 line-clamp-2 text-[13px] text-ink-muted">{c.description}</p>
                <div className="mt-3 flex flex-wrap gap-1">{c.events.map((e: string) => <Badge key={e}>{e}</Badge>)}</div>
                <div className="mt-auto flex items-end justify-between pt-4">
                  <div><div className="text-[11px] text-ink-faint">Earn up to</div><div className="text-[18px] font-semibold tabular">{c.headline_commission ? fmtINR(c.headline_commission) : "% of sale"}<span className="text-[12px] font-normal text-ink-muted"> / conversion</span></div>
                    <div className="mt-0.5 flex items-center gap-1 text-[11px] text-ink-faint"><Calendar className="size-3" />Ends {fmtDate(c.end_at)}</div></div>
                  <div className="text-right">
                    {c.application_status && c.access !== "approved" ? <StatusBadge status={c.application_status} /> : c.access === "approved" ? <StatusBadge status="approved" label="Joined" /> : c.access === "accept_invite" ? <Badge tone="brand">Invited</Badge> : null}
                    <Button asChild size="sm" variant={c.access === "apply" && !c.application_status ? "primary" : "outline"} className="mt-1.5 block"><Link href={`${base}/marketplace/${c.id}`}>{c.access === "apply" && !c.application_status ? "View & apply" : "View"}</Link></Button>
                  </div>
                </div>
              </div>
            </Card>
          ))}
          {data && !data.items.length && <Card className="md:col-span-2 xl:col-span-3"><EmptyState title="No campaigns match" icon={<Search />}>New public campaigns appear here as soon as they are published.</EmptyState></Card>}
        </div>
      )}
    </>
  );
}
