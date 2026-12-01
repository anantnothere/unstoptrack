"use client";
import * as React from "react";
import { Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/form";
import { ErrorNote } from "@/components/ui/misc";
import { EVENT_TYPES } from "@/components/filters";

type Rule = { event_type: string; commission_type: "fixed" | "percentage" | "tiered"; amount: number; percentage?: number | null;
  max_commission?: number | null; tiers?: { min_conversions: number; amount: number }[] | null; description?: string | null; is_active: boolean };

export type CampaignInput = {
  name: string; campaign_code?: string; description?: string; brand?: string; destination_url: string; banner_url?: string;
  category?: string; campaign_type?: string; start_at?: string; end_at?: string; status: string; target_audience?: string;
  visibility: string; max_budget?: number | null; max_conversions?: number | null; attribution_window_days: number;
  attribution_model: string; eligibility?: { partner_types?: string[] } | null; terms?: string; rules: Rule[];
};

const PARTNER_TYPES = ["ambassador", "student_ambassador", "affiliate", "influencer", "agency", "other"];
const toLocal = (iso?: string | null) => (iso ? iso.slice(0, 16) : "");

export function CampaignForm({ initial, onSaved, submitLabel }: { initial?: any; onSaved: (c: any) => void; submitLabel: string }) {
  const [c, setC] = React.useState<CampaignInput>(() => initial ? {
    ...initial, start_at: toLocal(initial.start_at), end_at: toLocal(initial.end_at),
    rules: (initial.rules || []).map((r: any) => ({ ...r })),
  } : {
    name: "", destination_url: "", status: "draft", visibility: "public", attribution_window_days: 30,
    attribution_model: "last_click", brand: "Unstop", eligibility: { partner_types: [] },
    rules: [{ event_type: "signup_completed", commission_type: "fixed", amount: 5, is_active: true }],
  });
  const [err, setErr] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState(false);
  const set = (k: keyof CampaignInput) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setC({ ...c, [k]: e.target.value });
  const setRule = (i: number, patch: Partial<Rule>) => setC({ ...c, rules: c.rules.map((r, j) => (j === i ? { ...r, ...patch } : r)) });
  const types = c.eligibility?.partner_types || [];

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setErr(null);
    const body = {
      ...c,
      campaign_code: c.campaign_code || null,
      start_at: c.start_at ? new Date(c.start_at).toISOString() : null,
      end_at: c.end_at ? new Date(c.end_at).toISOString() : null,
      max_budget: c.max_budget === undefined || c.max_budget === null || String(c.max_budget) === "" ? null : Number(c.max_budget),
      max_conversions: c.max_conversions === undefined || c.max_conversions === null || String(c.max_conversions) === "" ? null : Number(c.max_conversions),
      attribution_window_days: Number(c.attribution_window_days),
      rules: c.rules.map((r) => ({ ...r, amount: Number(r.amount || 0), percentage: r.percentage === null || r.percentage === undefined || String(r.percentage) === "" ? null : Number(r.percentage),
        max_commission: r.max_commission === null || r.max_commission === undefined || String(r.max_commission) === "" ? null : Number(r.max_commission) })),
    };
    try {
      const saved = initial ? await api(`/api/admin/campaigns/${initial.id}`, { method: "PUT", json: body }) : await api("/api/admin/campaigns", { json: body });
      onSaved(saved);
    } catch (x) { setErr(x); } finally { setBusy(false); }
  }

  return (
    <form onSubmit={submit} className="grid gap-4 xl:grid-cols-3">
      <div className="space-y-4 xl:col-span-2">
        <Card><CardHeader title="Campaign details" /><CardBody className="grid gap-4 md:grid-cols-2">
          <Field label="Campaign name" className="md:col-span-2"><Input required value={c.name} onChange={set("name")} placeholder="Unstop Hackathon 2027" /></Field>
          <Field label="Campaign ID" hint="Leave blank to auto-generate (CAMP_0001)"><Input value={c.campaign_code || ""} onChange={set("campaign_code")} placeholder="CAMP_0001" pattern="[A-Z0-9_]{3,32}" /></Field>
          <Field label="Brand / advertiser"><Input value={c.brand || ""} onChange={set("brand")} /></Field>
          <Field label="Description" className="md:col-span-2"><Textarea value={c.description || ""} onChange={set("description")} /></Field>
          <Field label="Destination URL" className="md:col-span-2" hint="Must be on an approved host (ALLOWED_DESTINATION_HOSTS). Changing it later keeps all links and QR codes working.">
            <Input required type="url" value={c.destination_url} onChange={set("destination_url")} placeholder="https://unstop.com/..." />
          </Field>
          <Field label="Banner image URL"><Input value={c.banner_url || ""} onChange={set("banner_url")} /></Field>
          <Field label="Category"><Input value={c.category || ""} onChange={set("category")} placeholder="Hackathon" /></Field>
          <Field label="Campaign type"><Input value={c.campaign_type || ""} onChange={set("campaign_type")} placeholder="Event / Signup / Sales" /></Field>
          <Field label="Target audience"><Input value={c.target_audience || ""} onChange={set("target_audience")} /></Field>
          <Field label="Terms & conditions" className="md:col-span-2"><Textarea value={c.terms || ""} onChange={set("terms")} /></Field>
        </CardBody></Card>

        <Card>
          <CardHeader title="Commission structure" description="Only these conversion events are accepted for this campaign. Clicks never earn commission."
            action={<Button type="button" size="sm" variant="outline" onClick={() => setC({ ...c, rules: [...c.rules, { event_type: EVENT_TYPES.find((e) => !c.rules.some((r) => r.event_type === e)) || EVENT_TYPES[0], commission_type: "fixed", amount: 0, is_active: true }] })}><Plus />Add event</Button>} />
          <CardBody className="space-y-3">
            {c.rules.map((r, i) => (
              <div key={i} className="rounded-lg border border-line p-3">
                <div className="grid gap-3 md:grid-cols-[1.4fr_1fr_1fr_1fr_auto] md:items-end">
                  <Field label="Event"><Select value={r.event_type} onChange={(e) => setRule(i, { event_type: e.target.value })}>{EVENT_TYPES.map((e) => <option key={e}>{e}</option>)}</Select></Field>
                  <Field label="Type"><Select value={r.commission_type} onChange={(e) => setRule(i, { commission_type: e.target.value as Rule["commission_type"], tiers: e.target.value === "tiered" ? (r.tiers || [{ min_conversions: 0, amount: Number(r.amount) || 10 }, { min_conversions: 51, amount: (Number(r.amount) || 10) + 5 }]) : r.tiers })}>
                    <option value="fixed">Fixed (₹)</option><option value="percentage">Percentage</option><option value="tiered">Tiered</option></Select></Field>
                  {r.commission_type === "percentage" ? (<>
                    <Field label="Percent of value"><Input type="number" step="0.1" min={0} max={100} value={r.percentage ?? ""} onChange={(e) => setRule(i, { percentage: e.target.value as any })} /></Field>
                    <Field label="Cap (₹)"><Input type="number" min={0} value={r.max_commission ?? ""} onChange={(e) => setRule(i, { max_commission: e.target.value as any })} /></Field>
                  </>) : (<>
                    <Field label={r.commission_type === "tiered" ? "Base amount (₹)" : "Amount (₹)"}><Input type="number" step="0.01" min={0} value={r.amount} onChange={(e) => setRule(i, { amount: e.target.value as any })} /></Field>
                    <div className="pb-2"><Checkbox label="Active" checked={r.is_active} onChange={(e) => setRule(i, { is_active: e.target.checked })} /></div>
                  </>)}
                  <Button type="button" variant="ghost" size="icon" aria-label="Remove rule" onClick={() => setC({ ...c, rules: c.rules.filter((_, j) => j !== i) })}><Trash2 /></Button>
                </div>
                {r.commission_type === "tiered" && (
                  <div className="mt-3 space-y-2 rounded-md bg-canvas p-3">
                    <p className="text-[11px] text-ink-muted">Tier applies from the Nth conversion of this event by a partner (e.g. from #51 pay ₹15).</p>
                    {(r.tiers || []).map((t, ti) => (
                      <div key={ti} className="flex items-center gap-2 text-[13px]">
                        From conversion #<Input className="h-8 w-20" type="number" min={0} value={t.min_conversions} onChange={(e) => setRule(i, { tiers: r.tiers!.map((x, k) => k === ti ? { ...x, min_conversions: Number(e.target.value) } : x) })} />
                        pay ₹<Input className="h-8 w-24" type="number" min={0} value={t.amount} onChange={(e) => setRule(i, { tiers: r.tiers!.map((x, k) => k === ti ? { ...x, amount: Number(e.target.value) } : x) })} />
                        <Button type="button" size="icon" variant="ghost" aria-label="Remove tier" onClick={() => setRule(i, { tiers: r.tiers!.filter((_, k) => k !== ti) })}><Trash2 /></Button>
                      </div>
                    ))}
                    <Button type="button" size="sm" variant="ghost" onClick={() => setRule(i, { tiers: [...(r.tiers || []), { min_conversions: 100, amount: 0 }] })}><Plus />Add tier</Button>
                  </div>
                )}
              </div>
            ))}
            {!c.rules.length && <p className="text-[13px] text-ink-muted">No events configured. Add at least one event or the campaign will not record conversions.</p>}
          </CardBody>
        </Card>
      </div>

      <div className="space-y-4">
        <Card><CardHeader title="Publishing" /><CardBody className="space-y-4">
          <Field label="Status"><Select value={c.status} onChange={set("status")}>{["draft", "active", "paused", "ended", "archived"].map((s) => <option key={s}>{s}</option>)}</Select></Field>
          <Field label="Visibility" hint={{
            public: "All eligible approved partners can discover & apply.",
            private: "Only partners you select can see it and apply.",
            invite_only: "You send invitations; partners accept to join.",
            direct: "You assign partners directly; they can promote immediately.",
          }[c.visibility]}>
            <Select value={c.visibility} onChange={set("visibility")}><option value="public">Public</option><option value="private">Private</option><option value="invite_only">Invite only</option><option value="direct">Direct assignment</option></Select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Start"><Input type="datetime-local" value={c.start_at || ""} onChange={set("start_at")} /></Field>
            <Field label="End"><Input type="datetime-local" value={c.end_at || ""} onChange={set("end_at")} /></Field>
          </div>
          <div>
            <p className="mb-1.5 text-xs font-medium">Partner eligibility</p>
            <div className="flex flex-wrap gap-x-4 gap-y-2">
              {PARTNER_TYPES.map((t) => <Checkbox key={t} label={t.replace("_", " ")} checked={types.includes(t)}
                onChange={(e) => setC({ ...c, eligibility: { partner_types: e.target.checked ? [...types, t] : types.filter((x) => x !== t) } })} />)}
            </div>
            <p className="mt-1 text-[11px] text-ink-faint">None selected = everyone eligible.</p>
          </div>
        </CardBody></Card>
        <Card><CardHeader title="Attribution & limits" /><CardBody className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Attribution window (days)"><Input type="number" min={1} max={365} value={c.attribution_window_days} onChange={set("attribution_window_days")} /></Field>
            <Field label="Model"><Select value={c.attribution_model} onChange={set("attribution_model")}><option value="last_click">Last click</option><option value="first_click">First click</option></Select></Field>
            <Field label="Max budget (₹)"><Input type="number" min={0} value={c.max_budget ?? ""} onChange={set("max_budget")} /></Field>
            <Field label="Max conversions"><Input type="number" min={0} value={c.max_conversions ?? ""} onChange={set("max_conversions")} /></Field>
          </div>
        </CardBody></Card>
        <ErrorNote error={err} />
        <Button type="submit" size="lg" className="w-full" loading={busy}>{submitLabel}</Button>
      </div>
    </form>
  );
}
