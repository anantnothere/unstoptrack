"use client";
import { useState } from "react";
import { api, qs, useApi } from "@/lib/api";
import { fmtDate, fmtINR } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input } from "@/components/ui/form";
import { StatusBadge } from "@/components/ui/badge";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { Kpi, KpiGrid } from "@/components/kpi";
import { useToast } from "@/components/ui/toast";

export default function PayoutsPage() {
  const { data, mutate } = useApi<any>("/api/admin/payouts/summary", { live: true });
  const [batch, setBatch] = useState<number | null>(null);
  const payouts = useApi<any>(`/api/admin/payouts${qs({ batch_id: batch, status: batch ? "" : "processing" })}`, { live: true });
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [pay, setPay] = useState<any>(null); const [ref, setRef] = useState("");
  const toast = useToast();
  async function createBatch() {
    try { const r = await api<any>("/api/admin/payouts/batches", { json: { partner_ids: sel.size ? [...sel] : null } }); toast("success", `Batch ${r.batch_code} created · ${fmtINR(r.total_amount)}`); setSel(new Set()); setBatch(r.batch_id); mutate(); payouts.mutate(); }
    catch (e: any) { toast("error", e.message); }
  }
  async function act(p: any, action: string, reference?: string) {
    try { await api(`/api/admin/payouts/${p.id}/action`, { json: { action, reference } }); toast("success", action === "mark_paid" ? "Payout recorded as paid" : "Payout failed; balance returned"); setPay(null); setRef(""); mutate(); payouts.mutate(); }
    catch (e: any) { toast("error", e.message); }
  }
  const t = data?.totals || {};
  return (
    <>
      <PageHeader title="Earnings & Payouts" description="Only approved commission is payable. Pending commission is never shown as paid."
        actions={<><Button variant="outline" asChild><a href="/api/admin/reports/payouts.xlsx">Export statements</a></Button><Button onClick={createBatch}>Create payout batch{sel.size ? ` (${sel.size})` : " (all payable)"}</Button></>} />
      <KpiGrid cols={3}><Kpi label="Pending (awaiting review)" value={fmtINR(t.pending)} /><Kpi label="Payable now" value={fmtINR(t.payable)} accent="brand" hint="approved, not yet in a batch" /><Kpi label="Paid to date" value={fmtINR(t.paid)} accent="success" /></KpiGrid>
      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <Card className="xl:col-span-3"><CardHeader title="Partner balances" description="Select partners to batch, or batch everyone with a payable balance." />
          <Table><THead><tr><TH className="w-8" /><TH>Partner</TH><TH>Method</TH><TH className="text-right">Pending</TH><TH className="text-right">Payable</TH><TH className="text-right">Paid</TH></tr></THead><tbody>
            {data?.partners.map((p: any) => <TR key={p.partner_id}><TD><input type="checkbox" aria-label={`Select ${p.name}`} disabled={p.payable <= 0} checked={sel.has(p.partner_id)} onChange={(e) => { const s = new Set(sel); if (e.target.checked) s.add(p.partner_id); else s.delete(p.partner_id); setSel(s); }} /></TD>
              <TD>{p.name} <span className="font-mono text-[11px] text-ink-faint">{p.partner_code}</span>{p.status === "suspended" && <StatusBadge status="suspended" />}</TD><TD className="text-ink-muted">{p.payout_method || "—"}</TD>
              <TD className="text-right tabular text-ink-muted">{fmtINR(p.pending)}</TD><TD className="text-right tabular font-medium">{fmtINR(p.payable)}</TD><TD className="text-right tabular">{fmtINR(p.paid)}</TD></TR>)}
            {data && !data.partners.length && <EmptyRow cols={6} />}
          </tbody></Table></Card>
        <Card className="xl:col-span-2"><CardHeader title="Payout batches" />
          <Table><THead><tr><TH>Batch</TH><TH className="text-right">Total</TH><TH>Status</TH></tr></THead><tbody>
            {data?.batches.map((b: any) => <TR key={b.id} className={batch === b.id ? "bg-brand-soft/50" : "cursor-pointer"} onClick={() => setBatch(b.id)}><TD><span className="font-mono text-[12px] text-navy">{b.batch_code}</span><div className="text-[11px] text-ink-faint">{fmtDate(b.created_at)}</div></TD><TD className="text-right tabular">{fmtINR(b.total_amount)}</TD><TD><StatusBadge status={b.status} /></TD></TR>)}
          </tbody></Table></Card>
      </div>
      <Card className="mt-4"><CardHeader title={batch ? "Payouts in selected batch" : "Payouts awaiting confirmation"} action={batch && <Button size="sm" variant="ghost" onClick={() => setBatch(null)}>Show all processing</Button>} />
        <Table><THead><tr><TH>Payout</TH><TH>Partner</TH><TH className="text-right">Amount</TH><TH>Status</TH><TH>Reference</TH><TH /></tr></THead><tbody>
          {payouts.data?.items.map((p: any) => <TR key={p.id}><TD className="font-mono text-[12px]">{p.payout_code}</TD><TD>{p.partner_name} <span className="font-mono text-[11px] text-ink-faint">{p.partner_code}</span></TD><TD className="text-right tabular">{fmtINR(p.amount)}</TD><TD><StatusBadge status={p.status} /></TD><TD className="font-mono text-[11px]">{p.reference || "—"}</TD>
            <TD className="text-right">{p.status === "processing" && <div className="flex justify-end gap-1"><Button size="sm" onClick={() => setPay(p)}>Mark paid</Button><Button size="sm" variant="ghost" onClick={() => act(p, "mark_failed")}>Failed</Button></div>}</TD></TR>)}
          {payouts.data && !payouts.data.items.length && <EmptyRow cols={6}>No payouts to show.</EmptyRow>}
        </tbody></Table></Card>
      <Dialog open={!!pay} onOpenChange={(o) => !o && setPay(null)} title="Record successful payout" description={pay ? `${pay.partner_name} · ${fmtINR(pay.amount)}` : ""}
        footer={<><Button variant="outline" onClick={() => setPay(null)}>Cancel</Button><Button disabled={!ref} onClick={() => act(pay, "mark_paid", ref)}>Confirm paid</Button></>}>
        <Field label="Bank / UPI transaction reference"><Input value={ref} onChange={(e) => setRef(e.target.value)} placeholder="UTR number" /></Field>
      </Dialog>
    </>
  );
}
