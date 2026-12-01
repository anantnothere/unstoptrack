"use client";
import * as React from "react";
import { RotateCcw } from "lucide-react";
import { qs, useApi } from "@/lib/api";
import { Button } from "./ui/button";
import { Input, Select } from "./ui/form";

export type FilterState = {
  date_from?: string; date_to?: string; campaign_id?: string; partner_id?: string; agency_id?: string;
  event_type?: string; status?: string; include_synthetic?: string;
};

export const EVENT_TYPES = ["signup_completed", "event_registration_completed", "competition_registration_completed", "application_submitted", "payment_completed"];

export function useFilters(initial: FilterState = {}) {
  const [f, setF] = React.useState<FilterState>(initial);
  return { f, setF, query: qs(f as Record<string, string>) };
}

export function FilterBar({ f, setF, show = ["date", "campaign", "partner", "agency", "event", "status", "synthetic"] }: {
  f: FilterState; setF: (f: FilterState) => void; show?: string[];
}) {
  const campaigns = useApi<{ items: { id: number; name: string }[] }>(show.includes("campaign") ? "/api/admin/campaigns" : null);
  const partners = useApi<{ items: { id: number; name: string; partner_code: string }[] }>(show.includes("partner") ? "/api/admin/partners?page_size=500" : null);
  const agencies = useApi<{ items: { id: number; name: string }[] }>(show.includes("agency") ? "/api/admin/agencies" : null);
  const set = (k: keyof FilterState) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value || undefined });
  return (
    <div className="mb-5 flex flex-wrap items-center gap-2 rounded-[var(--radius-card)] border border-line bg-surface p-2.5">
      {show.includes("date") && (<>
        <Input type="date" aria-label="From date" className="h-8 w-[140px] text-[13px]" value={f.date_from || ""} onChange={set("date_from")} />
        <span className="text-ink-faint">→</span>
        <Input type="date" aria-label="To date" className="h-8 w-[140px] text-[13px]" value={f.date_to || ""} onChange={set("date_to")} />
      </>)}
      {show.includes("campaign") && (
        <Select aria-label="Campaign" className="h-8 w-[180px] text-[13px]" value={f.campaign_id || ""} onChange={set("campaign_id")}>
          <option value="">All campaigns</option>
          {campaigns.data?.items.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
      )}
      {show.includes("partner") && (
        <Select aria-label="Partner" className="h-8 w-[180px] text-[13px]" value={f.partner_id || ""} onChange={set("partner_id")}>
          <option value="">All partners</option>
          {partners.data?.items.map((p) => <option key={p.id} value={p.id}>{p.partner_code} · {p.name}</option>)}
        </Select>
      )}
      {show.includes("agency") && (
        <Select aria-label="Agency" className="h-8 w-[160px] text-[13px]" value={f.agency_id || ""} onChange={set("agency_id")}>
          <option value="">All agencies</option>
          {agencies.data?.items.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </Select>
      )}
      {show.includes("event") && (
        <Select aria-label="Event type" className="h-8 w-[190px] text-[13px]" value={f.event_type || ""} onChange={set("event_type")}>
          <option value="">All events</option>
          {EVENT_TYPES.map((e) => <option key={e} value={e}>{e}</option>)}
        </Select>
      )}
      {show.includes("status") && (
        <Select aria-label="Conversion status" className="h-8 w-[140px] text-[13px]" value={f.status || ""} onChange={set("status")}>
          <option value="">Any status</option>
          {["pending", "approved", "rejected", "reversed", "paid"].map((s) => <option key={s} value={s}>{s}</option>)}
        </Select>
      )}
      {show.includes("synthetic") && (
        <Select aria-label="Data source" className="h-8 w-[170px] text-[13px]" value={f.include_synthetic || "true"} onChange={set("include_synthetic")}>
          <option value="true">Real + synthetic</option>
          <option value="false">Real data only</option>
        </Select>
      )}
      <Button variant="ghost" size="sm" onClick={() => setF({})}><RotateCcw />Reset</Button>
    </div>
  );
}
