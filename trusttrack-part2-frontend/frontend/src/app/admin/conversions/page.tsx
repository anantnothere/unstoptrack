"use client";
import { useState } from "react";
import { api, qs, useApi } from "@/lib/api";
import { fmtDate, fmtINR, fmtNum, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { FilterBar, useFilters } from "@/components/filters";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Badge, RiskBadge, StatusBadge } from "@/components/ui/badge";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Spinner } from "@/components/ui/misc";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";

export default function ConversionsPage() {
  const { f, setF, query } = useFilters();
  const [minRisk, setMinRisk] = useState(""); const [q, setQ] = useState(""); const [page, setPage] = useState(1);
  const extra = qs({ min_risk: minRisk, q, page }).replace("?", "");
  const { data, mutate } = useApi<any>(`/api/admin/conversions${query}${query ? "&" : "?"}${extra}`, { live: true });
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [detail, setDetail] = useState<number | null>(null);
  const [bulk, setBulk] = useState<string | null>(null); const [reason, setReason] = useState("");
  const toast = useToast();

  async function runBulk() {
    try { const r = await api<any>("/api/admin/conversions/bulk", { json: { ids: [...sel], status: bulk, reason: reason || null } });
      toast(r.failed.length ? "error" : "success", `${r.updated.length} updated${r.failed.length ? `, ${r.failed.length} skipped (${r.failed[0].error})` : ""}`);
      setSel(new Set()); setBulk(null); setReason(""); mutate(); } catch (e: any) { toast("error", e.message); }
  }
  return (
    <>
      <PageHeader title="Conversions" description="Pixel-reported conversions after attribution. Pending conversions are not payable until approved."
        actions={sel.size > 0 && <><span className="text-[13px] text-ink-muted">{sel.size} selected</span>
          <Button size="sm" onClick={() => setBulk("approved")}>Approve</Button><Button size="sm" variant="danger-outline" onClick={() => setBulk("rejected")}>Reject</Button><Button size="sm" variant="outline" onClick={() => setBulk("reversed")}>Reverse</Button></>} />
      <FilterBar f={f} setF={setF} />
      <div className="mb-3 flex gap-2">
        <Input className="h-8 w-64 text-[13px]" placeholder="Conversion code, Click ID or event ID" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select className="h-8 w-44 text-[13px]" value={minRisk} onChange={(e) => setMinRisk(e.target.value)} aria-label="Risk"><option value="">Any risk</option><option value="30">Medium+ (≥30)</option><option value="60">High+ (≥60)</option><option value="80">Critical (≥80)</option></Select>
      </div>
      <Card>
        <Table><THead><tr><TH className="w-8"><input type="checkbox" aria-label="Select page" onChange={(e) => setSel(e.target.checked ? new Set(data?.items.map((c: any) => c.id)) : new Set())} /></TH>
          <TH>Conversion</TH><TH>Partner</TH><TH>Campaign</TH><TH>Event</TH><TH className="text-right">Commission</TH><TH>Risk</TH><TH>Status</TH><TH>Time</TH></tr></THead>
          <tbody>
            {data?.items.map((c: any) => (
              <TR key={c.id}>
                <TD><input type="checkbox" aria-label={`Select ${c.conversion_code}`} checked={sel.has(c.id)} onChange={(e) => { const s = new Set(sel); if (e.target.checked) s.add(c.id); else s.delete(c.id); setSel(s); }} /></TD>
                <TD><button className="font-mono text-[12px] text-navy hover:underline" onClick={() => setDetail(c.id)}>{c.conversion_code}</button>{c.is_synthetic && <Badge className="ml-1">synthetic</Badge>}</TD>
                <TD><span className="font-mono text-[12px]">{c.partner_code}</span> <span className="text-ink-muted">{c.partner_name}</span></TD>
                <TD className="max-w-[160px] truncate">{c.campaign_name}</TD><TD className="font-mono text-[11px]">{c.event_type}</TD>
                <TD className="text-right tabular">{fmtINR(c.commission_amount)}</TD><TD><RiskBadge score={c.risk_score} level={c.risk_level} /></TD>
                <TD><StatusBadge status={c.status} /></TD><TD className="whitespace-nowrap text-ink-muted">{fmtDate(c.created_at, true)}</TD>
              </TR>
            ))}
            {data && !data.items.length && <EmptyRow cols={9} />}
          </tbody></Table>
        <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-[12px] text-ink-muted">
          <span>{fmtNum(data?.total)} conversions</span>
          <div className="flex gap-2"><Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button><Button size="sm" variant="outline" disabled={!data || page * 50 >= data.total} onClick={() => setPage(page + 1)}>Next</Button></div>
        </div>
      </Card>
      <ConversionDetail id={detail} onClose={() => setDetail(null)} onChanged={() => mutate()} />
      <Dialog open={!!bulk} onOpenChange={(o) => !o && setBulk(null)} title={`${titleCase(bulk || "")} ${sel.size} conversion(s)`} description="Commission ledger entries move with the conversion. Invalid transitions are skipped."
        footer={<><Button variant="outline" onClick={() => setBulk(null)}>Cancel</Button><Button onClick={runBulk}>Confirm</Button></>}>
        <Field label="Reason (audit log)"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
      </Dialog>
    </>
  );
}

function ConversionDetail({ id, onClose, onChanged }: { id: number | null; onClose: () => void; onChanged: () => void }) {
  const { data, mutate } = useApi<any>(id ? `/api/admin/conversions/${id}` : null);
  const toast = useToast();
  async function act(status: string) {
    try { await api(`/api/admin/conversions/${id}/status`, { json: { status } }); toast("success", `Conversion ${status}`); mutate(); onChanged(); }
    catch (e: any) { toast("error", e.message); }
  }
  const c = data?.conversion;
  return (
    <Dialog open={!!id} onOpenChange={(o) => !o && onClose()} wide title={c ? c.conversion_code : "Conversion"} description={c ? `${c.partner_name} · ${c.campaign_name}` : undefined}
      footer={c && <>
        {(c.status === "pending" || c.status === "rejected") && <Button onClick={() => act("approved")}>Approve</Button>}
        {(c.status === "pending" || c.status === "approved") && <Button variant="danger-outline" onClick={() => act("rejected")}>Reject</Button>}
        {(c.status === "approved" || c.status === "paid") && <Button variant="outline" onClick={() => act("reversed")}>Reverse</Button>}
      </>}>
      {!data ? <Spinner /> : (
        <div className="space-y-4 text-[13px]">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {[["Status", <StatusBadge key="s" status={c.status} />], ["Commission", fmtINR(c.commission_amount)], ["Risk", <RiskBadge key="r" score={c.risk_score} level={c.risk_level} />], ["Click → conversion", `${fmtNum(c.seconds_from_click)}s`],
              ["Event", c.event_type], ["Event ID", c.event_id], ["Click ID", c.click_id], ["Order value", c.order_value ? fmtINR(c.order_value) : "—"]].map(([l, v]) => (
              <div key={l as string} className="min-w-0"><div className="text-[11px] text-ink-muted">{l}</div><div className="truncate font-mono text-[12px]">{v}</div></div>))}
          </div>
          {c.risk_reasons?.length > 0 && <div><p className="mb-1.5 text-xs font-semibold">Risk signals</p>
            <ul className="space-y-1">{c.risk_reasons.map((r: any) => <li key={r.rule} className="flex gap-2 rounded-md bg-canvas px-3 py-1.5"><span className="w-8 font-mono text-danger">+{r.points}</span><span><b>{titleCase(r.rule)}</b> — {r.explanation}</span></li>)}</ul></div>}
          {data.model_scores?.length > 0 && <div className="rounded-md border border-line p-3 text-[12px]"><b>Advisory model</b> ({data.model_scores[0].model_version}, synthetic-trained): probability {data.model_scores[0].score}. Top factors: {data.model_scores[0].explanation?.map((e: any) => `${e.feature} (${e.contribution > 0 ? "+" : ""}${e.contribution})`).join(", ")}</div>}
          <div><p className="mb-1.5 text-xs font-semibold">Originating click</p>
            <div className="grid grid-cols-2 gap-2 rounded-md bg-canvas p-3 text-[12px] md:grid-cols-4"><div>{fmtDate(data.click.created_at, true)}</div><div>{data.click.source.toUpperCase()} · {data.click.device}</div><div>{data.click.browser} / {data.click.os}</div><div className="truncate">{data.click.referrer || "no referrer"}</div></div></div>
          <div><p className="mb-1.5 text-xs font-semibold">Pixel requests for this Click ID</p>
            <Table><THead><tr><TH>Time</TH><TH>Event</TH><TH>Outcome</TH><TH>Event ID</TH></tr></THead><tbody>
              {data.pixel_events.map((p: any, i: number) => <TR key={i}><TD>{fmtDate(p.received_at, true)}</TD><TD className="font-mono text-[11px]">{p.event_type}</TD><TD>{titleCase(p.status)}</TD><TD className="font-mono text-[11px]">{p.event_id}</TD></TR>)}
            </tbody></Table></div>
          {c.status_reason && <p className="text-ink-muted">Status note: {c.status_reason}</p>}
        </div>)}
    </Dialog>
  );
}
