"use client";
import { useState } from "react";
import Link from "next/link";
import { Brain, Play, ShieldAlert } from "lucide-react";
import { api, qs, useApi } from "@/lib/api";
import { fmtDate, fmtNum, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, RiskBadge, StatusBadge } from "@/components/ui/badge";
import { Select } from "@/components/ui/form";
import { Spinner } from "@/components/ui/misc";
import { Tabs } from "@/components/ui/tabs";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { Kpi, KpiGrid } from "@/components/kpi";
import { HBarChart, RiskBars, CHART } from "@/components/charts";
import { useToast } from "@/components/ui/toast";

export default function FraudPage() {
  const [tab, setTab] = useState<"overview" | "cases" | "models">("overview");
  const { data, mutate } = useApi<any>("/api/admin/fraud/overview", { live: true });
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  async function analyse() {
    setBusy(true);
    try { const r = await api<any>("/api/admin/fraud/run-analysis", { method: "POST" }); toast("success", `Analysed ${r.partners_analysed} partners · ${r.cases_opened_or_updated} cases opened/updated`); mutate(); }
    catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  }
  return (
    <>
      <PageHeader title="Fraud Intelligence" description={<span className="flex items-center gap-2"><ShieldAlert className="size-3.5 text-danger" />Admin-only. Rules are the primary signal; ML is advisory. No single signal can mark a partner as fraudulent.</span>}
        actions={<Button onClick={analyse} loading={busy}><Play />Run analysis now</Button>} />
      <Tabs value={tab} onChange={setTab} className="mb-5" items={[{ value: "overview", label: "Overview" }, { value: "cases", label: "Cases" }, { value: "models", label: "Models" }]} />
      {!data ? <Spinner /> : tab === "overview" ? (<>
        <KpiGrid cols={5}>
          <Kpi label="Open cases" value={fmtNum(data.case_counts.open || 0)} accent="danger" />
          <Kpi label="Investigating" value={fmtNum(data.case_counts.investigating || 0)} />
          <Kpi label="Flagged conversions (30d)" value={fmtNum(data.flagged_conversions_30d)} hint={`score ≥ ${data.thresholds.high}`} />
          <Kpi label="Confirmed fraud" value={fmtNum(data.case_counts.confirmed_fraud || 0)} />
          <Kpi label="Marked legitimate" value={fmtNum(data.case_counts.legitimate || 0)} accent="success" />
        </KpiGrid>
        <div className="mt-4 grid gap-4 xl:grid-cols-3">
          <Card><CardHeader title="Risk distribution (30d)" description={`Low <${data.thresholds.medium} · Medium <${data.thresholds.high} · High <${data.thresholds.critical} · Critical`} /><CardBody><RiskBars data={data.risk_distribution} /></CardBody></Card>
          <Card className="xl:col-span-2"><CardHeader title="Most-triggered rules (30d)" /><CardBody><HBarChart data={data.top_rules.map((r: any) => ({ ...r, label: titleCase(r.rule_key) }))} dataKey="n" nameKey="label" color={CHART.red} height={240} /></CardBody></Card>
        </div>
        <div className="mt-4 grid gap-4 xl:grid-cols-2">
          <Card><CardHeader title="Suspicious partners" description="Partners with high-risk conversions or open cases" />
            <Table><THead><tr><TH>Partner</TH><TH className="text-right">Conv.</TH><TH className="text-right">Flagged</TH><TH className="text-right">Avg risk</TH><TH>Account</TH></tr></THead><tbody>
              {data.suspicious_partners.map((p: any) => <TR key={p.id}><TD><Link className="text-navy hover:underline" href={`/admin/partners/${p.id}`}>{p.name}</Link> <span className="font-mono text-[11px] text-ink-faint">{p.partner_code}</span></TD>
                <TD className="text-right tabular">{fmtNum(p.conversions)}</TD><TD className="text-right tabular text-danger">{fmtNum(p.flagged)}</TD><TD className="text-right tabular">{p.avg_risk}</TD><TD><StatusBadge status={p.status} /></TD></TR>)}
              {!data.suspicious_partners.length && <EmptyRow cols={5}>Nothing suspicious.</EmptyRow>}</tbody></Table></Card>
          <Card><CardHeader title="Campaign risk" />
            <Table><THead><tr><TH>Campaign</TH><TH className="text-right">Conv.</TH><TH className="text-right">Flagged</TH><TH className="text-right">Avg risk</TH></tr></THead><tbody>
              {data.suspicious_campaigns.map((c: any) => <TR key={c.id}><TD><Link className="text-navy hover:underline" href={`/admin/campaigns/${c.id}`}>{c.name}</Link></TD><TD className="text-right tabular">{fmtNum(c.conversions)}</TD><TD className="text-right tabular">{fmtNum(c.flagged)}</TD><TD className="text-right tabular">{c.avg_risk}</TD></TR>)}
            </tbody></Table></Card>
        </div>
      </>) : tab === "cases" ? <Cases /> : <Models active={data.active_model} />}
    </>
  );
}

function Cases() {
  const [status, setStatus] = useState("open"); const [level, setLevel] = useState("");
  const { data } = useApi<any>(`/api/admin/fraud/cases${qs({ status, level })}`, { live: true });
  return (
    <Card><CardHeader title="Case management" action={<div className="flex gap-2">
      <Select className="h-8 w-40 text-[13px]" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status"><option value="">All</option>{["open", "investigating", "legitimate", "confirmed_fraud", "closed"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select>
      <Select className="h-8 w-32 text-[13px]" value={level} onChange={(e) => setLevel(e.target.value)} aria-label="Level"><option value="">Any level</option>{["medium", "high", "critical"].map((s) => <option key={s}>{s}</option>)}</Select></div>} />
      <Table><THead><tr><TH>Case</TH><TH>Subject</TH><TH>Risk</TH><TH className="text-right">Signals</TH><TH>Status</TH><TH>Updated</TH></tr></THead><tbody>
        {data?.items.map((c: any) => <TR key={c.id}><TD><Link className="font-medium text-navy hover:underline" href={`/admin/fraud/cases/${c.id}`}>{c.title}</Link><div className="font-mono text-[11px] text-ink-faint">{c.case_code}{c.is_synthetic && " · synthetic"}</div></TD>
          <TD>{c.partner ? <>{c.partner.name} <span className="font-mono text-[11px] text-ink-faint">{c.partner.partner_code}</span></> : c.campaign ? c.campaign.name : titleCase(c.subject_type)}{c.campaign && c.partner && <div className="text-[11px] text-ink-faint">{c.campaign.name}</div>}</TD>
          <TD><RiskBadge score={c.risk_score} level={c.risk_level} /></TD><TD className="text-right tabular">{c.signal_count}</TD><TD><StatusBadge status={c.status} /></TD><TD className="text-ink-muted">{fmtDate(c.updated_at, true)}</TD></TR>)}
        {data && !data.items.length && <EmptyRow cols={6}>No cases.</EmptyRow>}
      </tbody></Table></Card>
  );
}

function Models({ active }: { active: any }) {
  const { data, mutate } = useApi<any>("/api/admin/fraud/models", { refreshInterval: 4000 });
  const toast = useToast();
  async function train() {
    try { await api("/api/admin/fraud/models/train?n_clicks=100000", { method: "POST" }); toast("success", "Training started on 100,000 synthetic clicks"); mutate(); } catch (e: any) { toast("error", e.message); }
  }
  async function activate(id: number) { await api(`/api/admin/fraud/models/${id}/activate`, { method: "POST" }); mutate(); }
  async function deactivate() { await api(`/api/admin/fraud/models/deactivate`, { method: "POST" }); mutate(); }
  const m = active;
  return (<>
    <div className="mb-4 rounded-lg border border-warning/30 bg-warning-soft px-4 py-3 text-[13px] text-warning">
      <b>Not a validated production detector.</b> Models are trained and evaluated on <b>synthetic</b> data only. They add at most +15 advisory points, and only when a rule has already fired. Retrain on reviewed case outcomes before relying on them.
    </div>
    <div className="mb-4 flex gap-2"><Button onClick={train} loading={data?.training?.running}><Brain />Train new model (100k synthetic)</Button>{m && <Button variant="outline" onClick={deactivate}>Disable model scoring</Button>}
      {data?.training?.last_error && <span className="text-[12px] text-danger">Last error: {data.training.last_error}</span>}</div>
    {m && <Card className="mb-4"><CardHeader title={`Active: ${m.version}`} description={`${m.algorithm} · trained on ${m.training_data} · ${titleCase(m.validation_status)}`} />
      <CardBody className="grid gap-4 md:grid-cols-3 text-[13px]">
        <div><p className="mb-1 text-xs font-semibold">XGBoost (synthetic hold-out)</p>{Object.entries(m.metrics.xgb).map(([k, v]) => <div key={k} className="flex justify-between"><span className="text-ink-muted">{k}</span><span className="font-mono">{String(v)}</span></div>)}
          <div className="mt-1 flex justify-between"><span className="text-ink-muted">IsolationForest AUC</span><span className="font-mono">{m.metrics.isolation_forest.roc_auc}</span></div></div>
        <div><p className="mb-1 text-xs font-semibold">Feature importance</p>{Object.entries(m.metrics.feature_importance).sort((a: any, b: any) => b[1] - a[1]).slice(0, 7).map(([k, v]) => <div key={k} className="flex justify-between"><span className="text-ink-muted">{k}</span><span className="font-mono">{String(v)}</span></div>)}</div>
        <div><p className="mb-1 text-xs font-semibold">Flag rate by synthetic pattern</p>{Object.entries(m.metrics.per_synthetic_pattern).map(([k, v]: any) => <div key={k} className="flex justify-between"><span className="text-ink-muted">{k}</span><span className="font-mono">{v.flag_rate} (n={v.n})</span></div>)}</div>
        <p className="md:col-span-3 text-[12px] text-ink-faint">{m.metrics.caveat}</p>
      </CardBody></Card>}
    <Card><Table><THead><tr><TH>Version</TH><TH>Algorithm</TH><TH>Training data</TH><TH>F1 / AUC</TH><TH>Validation</TH><TH /></tr></THead><tbody>
      {data?.items.map((x: any) => <TR key={x.id}><TD className="font-mono">{x.version}</TD><TD>{x.algorithm}</TD><TD>{x.training_data}</TD><TD className="font-mono">{x.metrics?.xgb?.f1} / {x.metrics?.xgb?.roc_auc}</TD><TD><Badge tone="warning">{titleCase(x.validation_status)}</Badge></TD>
        <TD className="text-right">{x.is_active ? <Badge tone="success">active</Badge> : <Button size="sm" variant="outline" onClick={() => activate(x.id)}>Activate</Button>}</TD></TR>)}
      {data && !data.items.length && <EmptyRow cols={6}>No models trained yet.</EmptyRow>}
    </tbody></Table></Card>
  </>);
}
