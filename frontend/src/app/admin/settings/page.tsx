"use client";
import { useEffect, useState } from "react";
import { api, qs, useApi } from "@/lib/api";
import { fmtDate, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Checkbox, Field, Input, Textarea } from "@/components/ui/form";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Tabs } from "@/components/ui/tabs";
import { Dialog } from "@/components/ui/dialog";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";

export default function SettingsPage() {
  const [tab, setTab] = useState<"system" | "impersonation" | "events" | "users" | "audit">("system");
  return (
    <>
      <PageHeader title="Settings" description="Fraud thresholds, tracking behaviour, event types, users and the audit trail." />
      <Tabs value={tab} onChange={setTab} className="mb-5" items={[{ value: "system", label: "System & fraud" }, { value: "impersonation", label: "Impersonation log" }, { value: "events", label: "Event types" }, { value: "users", label: "Users" }, { value: "audit", label: "Audit log" }]} />
      {tab === "system" && <System />}{tab === "impersonation" && <ImpLog />}{tab === "events" && <Events />}{tab === "users" && <Users />}{tab === "audit" && <Audit />}
    </>
  );
}

function System() {
  const { data, mutate } = useApi<any>("/api/admin/settings");
  const [s, setS] = useState<any>(null);
  const toast = useToast();
  useEffect(() => { if (data) setS(data); }, [data]);
  if (!s) return null;
  const num = (k: string) => (e: React.ChangeEvent<HTMLInputElement>) => setS({ ...s, [k]: Number(e.target.value) });
  const th = (k: string) => (e: React.ChangeEvent<HTMLInputElement>) => setS({ ...s, fraud_thresholds: { ...s.fraud_thresholds, [k]: Number(e.target.value) } });
  async function save() { try { await api("/api/admin/settings", { method: "PUT", json: s }); toast("success", "Settings saved"); mutate(); } catch (e: any) { toast("error", e.message); } }
  async function purge() { if (!window.confirm("Anonymise tracking data older than the retention window?")) return; const r = await api<any>("/api/admin/settings/purge", { method: "POST" }); toast("success", `${r.clicks_anonymised} clicks anonymised`); }
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Card><CardHeader title="Risk thresholds" description="Score bands (0–100) used across the platform." /><CardBody className="grid grid-cols-3 gap-3">
        <Field label="Medium from"><Input type="number" value={s.fraud_thresholds.medium} onChange={th("medium")} /></Field>
        <Field label="High from"><Input type="number" value={s.fraud_thresholds.high} onChange={th("high")} /></Field>
        <Field label="Critical from"><Input type="number" value={s.fraud_thresholds.critical} onChange={th("critical")} /></Field>
        <Field label="Hold & open case at score" className="col-span-3" hint="Conversions at or above this score are never auto-approved and open/update a case."><Input type="number" value={s.fraud_hold_score} onChange={num("fraud_hold_score")} /></Field>
      </CardBody></Card>
      <Card><CardHeader title="Conversion review" /><CardBody className="space-y-3">
        <Checkbox label="Auto-approve low-risk conversions" checked={s.auto_approve_low_risk} onChange={(e) => setS({ ...s, auto_approve_low_risk: e.target.checked })} />
        <Field label="Auto-approve when score ≤"><Input type="number" value={s.auto_approve_max_score} onChange={num("auto_approve_max_score")} /></Field>
        <p className="text-[12px] text-ink-muted">Off by default: every conversion starts as pending and becomes payable only after approval.</p>
      </CardBody></Card>
      <Card><CardHeader title="Click & timing rules" /><CardBody className="grid grid-cols-2 gap-3">
        <Field label="Duplicate-click window (min)"><Input type="number" value={s.click_dedupe_minutes} onChange={num("click_dedupe_minutes")} /></Field>
        <Field label="Click flood threshold (per 10 min / source)"><Input type="number" value={s.click_flood_per_10min} onChange={num("click_flood_per_10min")} /></Field>
        <Field label="Min seconds click → conversion"><Input type="number" value={s.min_seconds_click_to_conversion} onChange={num("min_seconds_click_to_conversion")} /></Field>
        <Field label="Dashboard refresh (s)"><Input type="number" value={s.dashboard_refresh_seconds} onChange={num("dashboard_refresh_seconds")} /></Field>
      </CardBody></Card>
      <Card><CardHeader title="What partners can see" description="Applies to partner, agency and member dashboards." /><CardBody className="space-y-2">
        <Checkbox label="Show partners their pending referrals, unconfirmed earnings and payouts in progress"
          checked={!!s.partner_show_pending} onChange={(e) => setS({ ...s, partner_show_pending: e.target.checked })} />
        <p className="text-[12px] text-ink-muted">Off (recommended): partners only see referrals you have approved, money earned from them, and completed payouts.
          Pending and rejected items stay internal and are never sent to their browser.</p>
      </CardBody></Card>
      <Card><CardHeader title="Partner impersonation" description="Applies to “Login as Partner”." /><CardBody className="grid grid-cols-2 gap-3">
        <Field label="Default mode"><select className="h-9 w-full rounded-lg border border-line bg-surface px-3 text-sm" value={s.impersonation_default_mode}
          onChange={(e) => setS({ ...s, impersonation_default_mode: e.target.value })}><option value="view">View only</option><option value="manage">Support / Manage</option></select></Field>
        <Field label="Session length (minutes, 5–120)"><Input type="number" value={s.impersonation_max_minutes} onChange={num("impersonation_max_minutes")} /></Field>
      </CardBody></Card>
      <Card><CardHeader title="Privacy" /><CardBody className="space-y-3">
        <Field label="Data retention (days)" hint="User agents, IP hashes and referrers older than this are removed by the purge job."><Input type="number" value={s.data_retention_days} onChange={num("data_retention_days")} /></Field>
        <Checkbox label="Tracker requires consent before storing Click IDs (sets requireConsent in the install guide)" checked={s.consent_required} onChange={(e) => setS({ ...s, consent_required: e.target.checked })} />
        <Button variant="outline" size="sm" onClick={purge}>Run retention purge now</Button>
      </CardBody></Card>
      <div className="xl:col-span-2"><Button onClick={save}>Save settings</Button></div>
    </div>
  );
}

function Events() {
  const { data, mutate } = useApi<any>("/api/admin/event-types");
  const [edit, setEdit] = useState<any>(null);
  const toast = useToast();
  async function save() {
    try { if (edit.id) await api(`/api/admin/event-types/${edit.id}`, { method: "PUT", json: edit }); else await api("/api/admin/event-types", { json: edit });
      toast("success", "Event type saved"); setEdit(null); mutate(); } catch (e: any) { toast("error", e.message); }
  }
  return (<>
    <div className="mb-3"><Button onClick={() => setEdit({ key: "", name: "", description: "", placement_hint: "", is_active: true })}>Add event type</Button></div>
    <Card><Table><THead><tr><TH>Key</TH><TH>Name</TH><TH>Description</TH><TH>Status</TH><TH /></tr></THead><tbody>
      {data?.items.map((e: any) => <TR key={e.id}><TD className="font-mono text-[12px]">{e.key}</TD><TD>{e.name}</TD><TD className="max-w-md text-ink-muted">{e.description}</TD><TD><StatusBadge status={e.is_active ? "active" : "draft"} label={e.is_active ? "Active" : "Disabled"} /></TD><TD><Button size="sm" variant="ghost" onClick={() => setEdit(e)}>Edit</Button></TD></TR>)}
    </tbody></Table></Card>
    <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title={edit?.id ? "Edit event type" : "New event type"} footer={<Button onClick={save}>Save</Button>}>
      {edit && <div className="space-y-3">
        <Field label="Key" hint="lowercase_with_underscores — immutable once created"><Input disabled={!!edit.id} value={edit.key} onChange={(e) => setEdit({ ...edit, key: e.target.value })} /></Field>
        <Field label="Name"><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
        <Field label="Description"><Textarea value={edit.description || ""} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
        <Field label="Placement guidance"><Textarea value={edit.placement_hint || ""} onChange={(e) => setEdit({ ...edit, placement_hint: e.target.value })} /></Field>
        <Checkbox label="Active" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} />
      </div>}
    </Dialog>
  </>);
}

function Users() {
  const [q, setQ] = useState("");
  const { data } = useApi<any>(`/api/admin/users${qs({ q })}`);
  return (<>
    <Input className="mb-3 w-72" placeholder="Search users" value={q} onChange={(e) => setQ(e.target.value)} />
    <Card><Table><THead><tr><TH>ID</TH><TH>Name</TH><TH>Email</TH><TH>Role</TH><TH>Status</TH><TH>Last login</TH></tr></THead><tbody>
      {data?.items.map((u: any) => <TR key={u.id}><TD className="font-mono text-[12px]">{u.public_id}</TD><TD>{u.name}</TD><TD className="text-ink-muted">{u.email}</TD><TD><Badge tone="navy">{titleCase(u.role)}</Badge></TD><TD><StatusBadge status={u.status} /></TD><TD className="text-ink-muted">{fmtDate(u.last_login_at, true)}</TD></TR>)}
    </tbody></Table></Card>
  </>);
}

function Audit() {
  const [action, setAction] = useState(""); const [page, setPage] = useState(1);
  const { data } = useApi<any>(`/api/admin/audit-logs${qs({ action, page })}`, { live: true });
  return (<>
    <Input className="mb-3 w-72" placeholder="Filter by action (e.g. campaign, fraud_case)" value={action} onChange={(e) => setAction(e.target.value)} />
    <Card><Table><THead><tr><TH>Time</TH><TH>Actor</TH><TH>Action</TH><TH>Entity</TH><TH>Details</TH></tr></THead><tbody>
      {data?.items.map((a: any) => <TR key={a.id}><TD className="whitespace-nowrap text-ink-muted">{fmtDate(a.created_at, true)}</TD><TD className="font-mono text-[12px]">{a.actor}</TD><TD><Badge tone="navy">{a.action}</Badge></TD><TD className="font-mono text-[11px]">{a.entity_type} {a.entity_id}</TD><TD className="max-w-md truncate font-mono text-[11px] text-ink-muted">{a.details ? JSON.stringify(a.details) : ""}</TD></TR>)}
      {data && !data.items.length && <EmptyRow cols={5} />}
    </tbody></Table>
      <div className="flex justify-end gap-2 border-t border-line px-4 py-2.5"><Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button><Button size="sm" variant="outline" disabled={!data || page * 100 >= data.total} onClick={() => setPage(page + 1)}>Next</Button></div>
    </Card>
  </>);
}


function ImpLog() {
  const { data } = useApi<any>("/api/admin/impersonation-sessions", { live: true });
  return (
    <Card><Table><THead><tr><TH>Session</TH><TH>Administrator</TH><TH>Partner</TH><TH>Mode</TH><TH>Reason</TH><TH>Started</TH><TH>Ended</TH><TH className="text-right">Actions</TH></tr></THead><tbody>
      {data?.items.map((s: any) => <TR key={s.session_code}><TD className="font-mono text-[11px]">{s.session_code}</TD><TD>{s.admin} <span className="font-mono text-[11px] text-ink-faint">{s.admin_id}</span></TD>
        <TD><a className="text-navy hover:underline" href={`/admin/partners/${s.partner_id}`}>{s.partner}</a></TD><TD><Badge tone={s.mode === "manage" ? "warning" : "navy"}>{s.mode === "manage" ? "Support / Manage" : "View only"}</Badge></TD>
        <TD className="max-w-xs text-[12px] text-ink-muted">{s.reason}</TD><TD className="whitespace-nowrap text-ink-muted">{fmtDate(s.started_at, true)}</TD>
        <TD className="whitespace-nowrap text-ink-muted">{s.ended_at ? `${fmtDate(s.ended_at, true)} · ${s.end_reason}` : <StatusBadge status="active" label="Live" />}</TD><TD className="text-right tabular">{s.actions}</TD></TR>)}
      {data && !data.items.length && <EmptyRow cols={8}>No impersonation sessions yet.</EmptyRow>}
    </tbody></Table></Card>
  );
}
