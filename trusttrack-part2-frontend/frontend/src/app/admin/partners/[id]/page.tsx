"use client";
import { use, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Ban, Eye, LogIn, Mail, Pencil, Phone, RotateCcw, Trash2, UserCheck } from "lucide-react";
import { api, useApi } from "@/lib/api";
import { fmtDate, fmtINR, fmtNum, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, RiskBadge, StatusBadge } from "@/components/ui/badge";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { CopyButton, ErrorNote, Spinner } from "@/components/ui/misc";
import { Tabs } from "@/components/ui/tabs";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";
import { ImpersonateDialog } from "@/views/admin/impersonate-dialog";

type Tab = "overview" | "campaigns" | "referrals" | "financial" | "activity";
const v = (x: unknown) => (x === null || x === undefined || x === "" ? <span className="text-ink-faint">Not provided</span> : String(x));

function Rows({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="divide-y divide-line text-[13px]">
      {rows.map(([k, val]) => (
        <div key={k} className="flex justify-between gap-4 py-2"><dt className="text-ink-muted">{k}</dt><dd className="min-w-0 text-right">{val}</dd></div>
      ))}
    </dl>
  );
}

function Locked({ what }: { what: string }) {
  return <p className="px-5 py-6 text-center text-[13px] text-ink-faint">Your role does not include “{what}”.</p>;
}

export default function PartnerProfile({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data: p, mutate, error } = useApi<any>(`/api/admin/partners/${id}`);
  const settings = useApi<any>(p?.is_main_admin ? "/api/admin/settings" : null);
  const [tab, setTab] = useState<Tab>("overview");
  const [dialog, setDialog] = useState<null | "edit" | "status" | "email" | "note" | "imp" | "phone">(null);
  const [statusAction, setStatusAction] = useState<string>("");
  const [revealed, setRevealed] = useState<any>(null);
  const toast = useToast();
  if (error) return <ErrorNote error={error} />;
  if (!p) return <Spinner />;
  const g = new Set<string>(p.permissions);
  const st = p.status as string;
  const a = p.account;

  async function sendVerification() {
    try { const r = await api<any>(`/api/admin/partners/${id}/send-verification`, { method: "POST" });
      toast("success", r.message); if (r.dev_verification_link) window.prompt("Development mode – verification link:", r.dev_verification_link); mutate(); }
    catch (e: any) { toast("error", e.message); }
  }
  async function reveal() {
    try { setRevealed(await api(`/api/admin/partners/${id}/payout-details`)); toast("success", "Revealed – this access was audit-logged"); } catch (e: any) { toast("error", e.message); }
  }
  async function unassign(cid: number, restrict = false) {
    if (!window.confirm(restrict ? "Restrict this campaign? The partner will not be able to see or re-apply." : "Remove this campaign assignment?")) return;
    try { await api(`/api/admin/partners/${id}/assignments/${cid}${restrict ? "?restrict=true" : ""}`, { method: "DELETE" }); toast("success", "Campaign access updated"); mutate(); }
    catch (e: any) { toast("error", e.message); }
  }
  async function assign(cid: string, mode: string) {
    try { await api(`/api/admin/partners/${id}/assignments`, { json: { campaign_id: Number(cid), mode } }); toast("success", "Campaign assigned"); mutate(); }
    catch (e: any) { toast("error", e.message); }
  }
  const openStatus = (action: string) => { setStatusAction(action); setDialog("status"); };

  return (
    <>
      <Link href="/admin/partners" className="mb-3 inline-flex items-center gap-1 text-[13px] text-ink-muted hover:text-navy"><ArrowLeft className="size-3.5" />Partner Management</Link>
      <PageHeader title={p.name}
        description={<span className="flex flex-wrap items-center gap-2"><span className="font-mono">{p.partner_code}</span><StatusBadge status={st} />
          <Badge tone="navy">{titleCase(p.kind === "agency_member" ? "agency member" : a.account_type)}</Badge>
          {a.agency && <span>· {a.agency.name}</span>}</span>}
        actions={<>
          {(g.has("partners.impersonate_view") || g.has("partners.impersonate_manage")) && st === "active" &&
            <Button onClick={() => setDialog("imp")}><LogIn />Login as Partner</Button>}
          {g.has("partners.edit") && <Button variant="outline" onClick={() => setDialog("edit")}><Pencil />Edit partner</Button>}
          {st === "pending" && g.has("partners.approve") && <><Button variant="outline" onClick={() => openStatus("approve")}><UserCheck />Approve</Button>
            <Button variant="danger-outline" onClick={() => openStatus("reject")}>Reject</Button></>}
          {st === "active" && g.has("partners.suspend") && <Button variant="danger-outline" onClick={() => openStatus("suspend")}><Ban />Suspend</Button>}
          {(st === "suspended" || st === "rejected") && g.has("partners.reactivate") && <Button variant="outline" onClick={() => openStatus("reactivate")}><RotateCcw />Reactivate</Button>}
          {st === "removed" && g.has("partners.restore") && <Button variant="outline" onClick={() => openStatus("restore")}><RotateCcw />Restore account</Button>}
          {st !== "removed" && g.has("partners.remove") && <Button variant="danger" onClick={() => openStatus("remove")}><Trash2 />Remove partner</Button>}
        </>} />

      {st === "removed" && <div className="mb-4 rounded-lg border border-danger/30 bg-danger-soft px-4 py-2.5 text-[13px] text-danger">
        Removed {fmtDate(a.removed_at, true)}: {a.removal_reason}. Login is blocked; history is preserved.</div>}

      <Tabs value={tab} onChange={setTab} className="mb-5" items={[
        { value: "overview", label: "Profile & account" }, { value: "campaigns", label: "Campaigns" },
        { value: "referrals", label: "Referrals" }, { value: "financial", label: "Financial" }, { value: "activity", label: "Activity & notes" }]} />

      {tab === "overview" && (
        <div className="grid gap-4 xl:grid-cols-3">
          <Card><CardHeader title="A. Personal information" />
            {p.personal ? <CardBody className="py-2">
              {p.personal.photo_url && /* eslint-disable-next-line @next/next/no-img-element */ <img src={p.personal.photo_url} alt="" className="mb-2 size-16 rounded-full object-cover" />}
              <Rows rows={[["Full name", p.personal.name], ["Email", <span key="e" className="inline-flex items-center gap-1">{p.personal.email}{a.email_verified ? <Badge tone="success">verified</Badge> : <Badge tone="warning">unverified</Badge>}</span>],
                ["Phone", <span key="p" className="inline-flex items-center gap-1">{v(p.personal.phone)}{p.personal.phone && (a.phone_verified ? <Badge tone="success">verified</Badge> : <Badge tone="warning">unverified</Badge>)}</span>],
                ["Registered", fmtDate(p.personal.registered_at, true)], ["Date of birth", <span key="d" className="text-ink-faint">Not collected</span>],
                ["Gender", <span key="g" className="text-ink-faint">Not collected</span>], ["City", v(p.personal.city)], ["State", v(p.personal.state)], ["Country", v(p.personal.country)],
                ["Social", v(p.personal.social_handle)], ["Audience", p.personal.audience_size ? fmtNum(p.personal.audience_size) : v(null)]]} />
              {g.has("partners.edit") && <div className="flex flex-wrap gap-2 border-t border-line pt-3">
                <Button size="sm" variant="outline" onClick={() => setDialog("email")}><Mail />Change email</Button>
                {!a.email_verified && <Button size="sm" variant="ghost" onClick={sendVerification}>Send verification</Button>}
                {p.personal.phone && !a.phone_verified && <Button size="sm" variant="ghost" onClick={() => setDialog("phone")}><Phone />Mark phone verified</Button>}
              </div>}
            </CardBody> : <Locked what="View personal information" />}</Card>
          <Card><CardHeader title="B. Educational / professional" />
            {p.education ? <CardBody className="py-2"><Rows rows={[["College / University / Organisation", v(p.education.organization)], ["Department", v(p.education.department)],
              ["Course / Degree", v(p.education.course)], ["Year of study", v(p.education.year_of_study)], ["Graduation year", v(p.education.graduation_year)],
              ["Designation", v(p.education.designation)]]} /></CardBody> : <Locked what="View educational information" />}</Card>
          <Card><CardHeader title="C. Account information" /><CardBody className="py-2">
            <Rows rows={[["Partner ID", <span key="i" className="font-mono">{a.partner_code}</span>], ["Account type", titleCase(a.account_type)],
              ["Registered", fmtDate(a.registered_at, true)], ["Status", <StatusBadge key="s" status={a.status} />],
              ["Email verification", a.email_verified ? `Verified ${fmtDate(a.email_verified_at)}` : "Not verified"],
              ["Sign-in method", titleCase(a.auth_provider)], ["Google authentication", <span key="ga" className="text-[12px] text-ink-muted">{a.google_auth}</span>],
              ["Last login", fmtDate(a.last_login_at, true)]]} />
            <p className="mt-2 text-xs font-semibold">Status history</p>
            <ul className="mt-1 space-y-1 text-[12px]">{a.status_history.slice(0, 8).map((h: any, i: number) => (
              <li key={i} className="flex justify-between gap-2"><span>{h.action} <span className="text-ink-faint">by {h.actor}</span>{h.details?.reason && <span className="text-ink-muted"> · “{h.details.reason}”</span>}</span><span className="text-ink-faint">{fmtDate(h.created_at)}</span></li>))}
              {!a.status_history.length && <li className="text-ink-faint">No status changes</li>}</ul>
          </CardBody></Card>
          {p.fraud_cases && <Card className="xl:col-span-3"><CardHeader title="Fraud cases" description="Main Admin only" />
            <Table><THead><tr><TH>Case</TH><TH>Risk</TH><TH>Status</TH></tr></THead><tbody>
              {p.fraud_cases.map((c: any) => <TR key={c.id}><TD><Link className="text-navy hover:underline" href={`/admin/fraud/cases/${c.id}`}>{c.title}</Link></TD><TD><RiskBadge score={c.risk_score} level={c.risk_level} /></TD><TD><StatusBadge status={c.status} /></TD></TR>)}
              {!p.fraud_cases.length && <EmptyRow cols={3}>No cases</EmptyRow>}</tbody></Table></Card>}
        </div>
      )}

      {tab === "campaigns" && (p.campaigns ? <div className="space-y-4">
        {g.has("partners.assign_campaigns") && p.assignable_campaigns && st === "active" && p.kind !== "agency_member" && <AssignBar campaigns={p.assignable_campaigns} onAssign={assign} />}
        <Card><CardHeader title="D. Campaign participation" />
          <Table><THead><tr><TH>Campaign</TH><TH>State</TH><TH>Access source</TH><TH className="text-right">Conversions</TH><TH className="text-right">Successful</TH><TH className="text-right">Earnings</TH><TH /></tr></THead><tbody>
            {p.campaigns.assignments.map((c: any) => (
              <TR key={c.campaign_id}><TD>{c.campaign_name} <span className="font-mono text-[11px] text-ink-faint">{c.campaign_code}</span></TD>
                <TD><StatusBadge status={c.state === "restricted" ? "rejected" : c.state} label={titleCase(c.state)} /></TD><TD>{titleCase(c.source)}</TD>
                <TD className="text-right tabular">{fmtNum(c.conversions)}</TD><TD className="text-right tabular">{fmtNum(c.referrals)}</TD>
                <TD className="text-right tabular">{c.earnings === null ? "—" : fmtINR(c.earnings)}</TD>
                <TD className="text-right">{c.in_scope && g.has("partners.unassign_campaigns") && c.status !== "removed" && c.status !== "blocked" && <div className="flex justify-end gap-1">
                  <Button size="sm" variant="ghost" onClick={() => unassign(c.campaign_id)}>Remove access</Button>
                  <Button size="sm" variant="ghost" onClick={() => unassign(c.campaign_id, true)}>Restrict</Button></div>}</TD></TR>))}
            {!p.campaigns.assignments.length && <EmptyRow cols={7}>No campaign access</EmptyRow>}
          </tbody></Table></Card>
        <Card><CardHeader title="Applications" /><Table><THead><tr><TH>Campaign</TH><TH>Status</TH><TH>Applied</TH></tr></THead><tbody>
          {p.campaigns.applications.map((x: any) => <TR key={x.id}><TD>{x.campaign_name}</TD><TD><StatusBadge status={x.status} /></TD><TD className="text-ink-muted">{fmtDate(x.created_at)}</TD></TR>)}
          {!p.campaigns.applications.length && <EmptyRow cols={3}>No applications</EmptyRow>}</tbody></Table></Card>
      </div> : <Card><Locked what="View campaign participation" /></Card>)}

      {tab === "referrals" && (p.referrals ? <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          {[["Clicks", p.referrals.total_clicks], ["Successful referrals", p.referrals.successful_referrals], ["Pending", p.referrals.attribution.pending],
            ["Rejected", p.referrals.attribution.rejected], ["Conversion rate", `${p.referrals.attribution.conversion_rate}%`]].map(([l, val]) => (
            <Card key={l as string} className="px-4 py-3"><div className="text-[11px] uppercase text-ink-muted">{l}</div><div className="mt-1 text-[20px] font-semibold tabular">{typeof val === "number" ? fmtNum(val) : val}</div></Card>))}
        </div>
        <Card><CardHeader title="E. Referral links & QR codes" /><Table><THead><tr><TH>Referral ID</TH><TH>Campaign</TH><TH>Channel</TH><TH>URL</TH><TH className="text-right">Clicks</TH><TH>Status</TH></tr></THead><tbody>
          {p.referrals.links.map((l: any) => <TR key={l.id}><TD className="font-mono text-[12px]">{l.code}</TD><TD>{l.campaign_name}</TD>
            <TD><Badge tone={l.channel === "qr" ? "teal" : "navy"}>{l.channel === "qr" ? `QR · ${l.qr_reference || ""}` : "Link"}</Badge></TD>
            <TD><div className="flex items-center gap-2"><code className="text-[11px]">{l.url}</code><CopyButton value={l.url} /></div></TD>
            <TD className="text-right tabular">{fmtNum(l.clicks)}</TD><TD><StatusBadge status={l.status} /></TD></TR>)}
          {!p.referrals.links.length && <EmptyRow cols={6}>No links generated</EmptyRow>}</tbody></Table></Card>
      </div> : <Card><Locked what="View referral information" /></Card>)}

      {tab === "financial" && (p.financial ? <div className="grid gap-4 xl:grid-cols-3">
        <Card><CardHeader title="F. Financial summary" /><CardBody className="py-2"><Rows rows={[["Total eligible earnings", fmtINR(p.financial.eligible_earnings)],
          ["Pending (not yet eligible)", fmtINR(p.financial.pending_earnings)], ["Total paid", fmtINR(p.financial.paid)],
          ["Payout method", v(p.financial.payout_method && titleCase(p.financial.payout_method))],
          ["Payout verification", p.financial.payout_verified ? "Verified by a successful payout" : "Not yet verified"]]} />
          <p className="mt-3 text-xs font-semibold">Payout account</p>
          <div className="mt-1 rounded-md bg-canvas p-2.5 font-mono text-[12px]">
            {Object.entries(revealed?.payout_details || p.financial.payout_details_masked).map(([k, val]) => <div key={k}>{titleCase(k)}: {String(val)}</div>)}
            {!Object.keys(p.financial.payout_details_masked).length && <span className="text-ink-faint">Not provided</span>}
          </div>
          {p.financial.can_reveal && !revealed && Object.keys(p.financial.payout_details_masked).length > 0 &&
            <Button size="sm" variant="ghost" className="mt-2" onClick={reveal}><Eye />Reveal (audited)</Button>}
        </CardBody></Card>
        <Card className="xl:col-span-2"><CardHeader title="Payout history" /><Table><THead><tr><TH>Payout</TH><TH className="text-right">Amount</TH><TH>Status</TH><TH>Reference</TH><TH>Paid</TH></tr></THead><tbody>
          {p.financial.payouts.map((x: any) => <TR key={x.payout_code}><TD className="font-mono text-[12px]">{x.payout_code}</TD><TD className="text-right tabular">{fmtINR(x.amount)}</TD><TD><StatusBadge status={x.status} /></TD><TD className="font-mono text-[11px]">{x.reference || "—"}</TD><TD>{fmtDate(x.paid_at)}</TD></TR>)}
          {!p.financial.payouts.length && <EmptyRow cols={5}>No payouts</EmptyRow>}</tbody></Table></Card>
      </div> : <Card><Locked what="View financial information" /></Card>)}

      {tab === "activity" && <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2"><CardHeader title="G. Account activity" description="Profile changes, status changes, administrative actions and impersonation" />
          <Table><THead><tr><TH>When</TH><TH>Event</TH><TH>By</TH><TH>Details</TH></tr></THead><tbody>
            {p.activity.events.map((e: any, i: number) => <TR key={i}><TD className="whitespace-nowrap text-ink-muted">{fmtDate(e.created_at, true)}</TD><TD><Badge tone="navy">{e.action}</Badge></TD>
              <TD className="font-mono text-[12px]">{e.actor}</TD><TD className="max-w-md text-[11px] text-ink-muted"><Changes d={e.details} /></TD></TR>)}
            {!p.activity.events.length && <EmptyRow cols={4} />}</tbody></Table></Card>
        <div className="space-y-4">
          <Card><CardHeader title="Internal notes" description="Admin-only" action={g.has("partners.edit") && <Button size="sm" variant="outline" onClick={() => setDialog("note")}>Add note</Button>} />
            <CardBody className="space-y-2">{p.activity.notes.map((n: any) => <div key={n.id} className="rounded-md bg-canvas p-2.5 text-[13px]"><p className="whitespace-pre-wrap">{n.body}</p><p className="mt-1 text-[11px] text-ink-faint">{n.author} · {fmtDate(n.created_at, true)}</p></div>)}
              {!p.activity.notes.length && <p className="text-[13px] text-ink-faint">No notes</p>}</CardBody></Card>
          <Card><CardHeader title="Login history" /><CardBody className="space-y-1 text-[12px]">
            {p.activity.logins.map((l: any, i: number) => <div key={i} className="flex justify-between"><span className={l.success ? "text-success" : "text-danger"}>{l.success ? "Signed in" : `Failed (${l.detail})`}</span><span className="text-ink-faint">{fmtDate(l.created_at, true)}</span></div>)}
            {!p.activity.logins.length && <p className="text-ink-faint">No logins recorded</p>}</CardBody></Card>
          <Card><CardHeader title="Impersonation sessions" /><CardBody className="space-y-2 text-[12px]">
            {p.impersonation_history.map((s: any) => <div key={s.session_code} className="rounded-md bg-canvas p-2"><b>{s.admin}</b> · {titleCase(s.mode)} · {s.actions} actions<div className="text-ink-muted">“{s.reason}”</div>
              <div className="text-ink-faint">{fmtDate(s.started_at, true)} → {s.ended_at ? `${fmtDate(s.ended_at, true)} (${s.end_reason})` : "active"}</div></div>)}
            {!p.impersonation_history.length && <p className="text-ink-faint">Never impersonated</p>}</CardBody></Card>
        </div>
      </div>}

      <EditDialog open={dialog === "edit"} onClose={() => setDialog(null)} p={p} onSaved={() => { setDialog(null); mutate(); }} />
      <StatusDialog open={dialog === "status"} action={statusAction} p={p} onClose={() => setDialog(null)} onDone={() => { setDialog(null); mutate(); }} />
      <SimpleDialog open={dialog === "email"} title="Change email address" onClose={() => setDialog(null)}
        description="A verification link goes to the NEW address. The email changes only after it is confirmed. Sign-in identity and password are untouched."
        fields={[{ key: "new_email", label: "New email", type: "email" }, { key: "reason", label: "Reason (audit log)" }]}
        submit={async (vals) => { const r = await api<any>(`/api/admin/partners/${id}/email-change`, { json: vals }); toast("success", r.message);
          if (r.dev_verification_link) window.prompt("Development mode – verification link to send:", r.dev_verification_link); mutate(); }} />
      <SimpleDialog open={dialog === "note"} title="Add internal note" onClose={() => setDialog(null)} fields={[{ key: "body", label: "Note", area: true }]}
        submit={async (vals) => { await api(`/api/admin/partners/${id}/notes`, { json: vals }); toast("success", "Note added"); mutate(); }} />
      <SimpleDialog open={dialog === "phone"} title="Mark phone as verified" onClose={() => setDialog(null)}
        description="No SMS provider is connected. Record how you verified the number (e.g. call-back)."
        fields={[{ key: "reason", label: "Verification procedure used" }]}
        submit={async (vals) => { await api(`/api/admin/partners/${id}/verify-phone`, { json: vals }); toast("success", "Phone marked verified"); mutate(); }} />
      <ImpersonateDialog target={dialog === "imp" ? { id: p.id, name: p.name, email: p.personal?.email || "(hidden)", partner_code: p.partner_code } : null}
        onClose={() => setDialog(null)} perms={p.permissions} defaultMode={settings.data?.impersonation_default_mode} />
    </>
  );
}

function Changes({ d }: { d: any }) {
  if (!d) return null;
  if (d.changes) return <span>{Object.entries(d.changes).map(([k, c]: any) => <span key={k} className="mr-2 inline-block"><b>{k}</b>: {String(c.from ?? "∅")} → {String(c.to ?? "∅")}</span>)}{d.reason && <i> · “{d.reason}”</i>}</span>;
  return <span className="font-mono">{JSON.stringify(d).slice(0, 220)}</span>;
}

function AssignBar({ campaigns, onAssign }: { campaigns: any[]; onAssign: (cid: string, mode: string) => void }) {
  const [cid, setCid] = useState(""); const [mode, setMode] = useState("direct");
  return (
    <Card className="flex flex-wrap items-center gap-2 p-3">
      <span className="text-[13px] font-medium">Assign campaign</span>
      <Select className="w-64" value={cid} onChange={(e) => setCid(e.target.value)} aria-label="Campaign to assign"><option value="">Select campaign…</option>{campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>
      <Select className="w-52" value={mode} onChange={(e) => setMode(e.target.value)} aria-label="Mode"><option value="direct">Direct (promote now)</option><option value="invite">Invite</option><option value="private">Private access (apply)</option></Select>
      <Button size="sm" disabled={!cid} onClick={() => { onAssign(cid, mode); setCid(""); }}>Assign</Button>
    </Card>
  );
}

const EDIT_FIELDS: { key: string; label: string; type?: string; section: string }[] = [
  { key: "name", label: "Full name", section: "Personal" }, { key: "phone", label: "Phone number", section: "Personal" },
  { key: "city", label: "City", section: "Personal" }, { key: "state", label: "State", section: "Personal" }, { key: "country", label: "Country", section: "Personal" },
  { key: "organization", label: "College / University / Organisation", section: "Education" }, { key: "department", label: "Department", section: "Education" },
  { key: "course", label: "Course / Degree", section: "Education" }, { key: "year_of_study", label: "Year of study", type: "number", section: "Education" },
  { key: "graduation_year", label: "Graduation year", type: "number", section: "Education" }, { key: "designation", label: "Professional designation", section: "Education" },
];

function EditDialog({ open, onClose, p, onSaved }: { open: boolean; onClose: () => void; p: any; onSaved: () => void }) {
  const initial: Record<string, any> = { ...(p.personal || {}), ...(p.education || {}), name: p.name, partner_type: p.account.account_type };
  const [vals, setVals] = useState<Record<string, any>>(initial);
  const [reason, setReason] = useState(""); const [confirm, setConfirm] = useState(false); const [err, setErr] = useState<unknown>(null);
  const toast = useToast();
  const changed = Object.keys(vals).filter((k) => (vals[k] ?? "") !== (initial[k] ?? "") && (EDIT_FIELDS.some((f) => f.key === k) || k === "partner_type"));
  async function save() {
    setErr(null);
    const body: Record<string, any> = { reason };
    changed.forEach((k) => { const f = EDIT_FIELDS.find((x) => x.key === k); body[k] = f?.type === "number" ? (vals[k] === "" ? null : Number(vals[k])) : (vals[k] || null); });
    try { const r = await api<any>(`/api/admin/partners/${p.id}`, { method: "PUT", json: body }); toast("success", `Saved ${r.changed.length} change(s)`); setConfirm(false); setReason(""); onSaved(); }
    catch (e) { setErr(e); setConfirm(false); }
  }
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) { onClose(); setConfirm(false); setVals(initial); } }} wide title={confirm ? "Confirm changes" : "Edit partner"}
      description={confirm ? "These changes will be saved and recorded in the audit log." : "Email changes use the verification workflow. Passwords and sign-in credentials can never be changed by admins."}
      footer={confirm ? <><Button variant="outline" onClick={() => setConfirm(false)}>Back</Button><Button onClick={save}>Confirm & save</Button></>
        : <Button disabled={!changed.length || reason.trim().length < 3} onClick={() => setConfirm(true)}>Review changes ({changed.length})</Button>}>
      {confirm ? (
        <div className="space-y-2 text-[13px]">
          {changed.map((k) => <div key={k} className="flex justify-between gap-3 rounded-md bg-canvas px-3 py-2"><b>{EDIT_FIELDS.find((f) => f.key === k)?.label || "Account type"}</b>
            <span><span className="text-ink-muted line-through">{String(initial[k] ?? "∅")}</span> → <span className="font-medium">{String(vals[k] || "∅")}</span></span></div>)}
          <p className="text-ink-muted">Reason: “{reason}”</p>
        </div>
      ) : (
        <div className="space-y-4">
          {["Personal", "Education"].map((sec) => (
            <div key={sec}><p className="mb-2 text-xs font-semibold uppercase text-ink-muted">{sec}</p>
              <div className="grid gap-3 md:grid-cols-3">{EDIT_FIELDS.filter((f) => f.section === sec).map((f) => (
                <Field key={f.key} label={f.label}><Input type={f.type || "text"} value={vals[f.key] ?? ""} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })} /></Field>))}</div></div>))}
          {p.kind === "individual" && <Field label="Account type" className="w-64"><Select value={vals.partner_type} onChange={(e) => setVals({ ...vals, partner_type: e.target.value })}>
            {["student_ambassador", "ambassador", "affiliate", "influencer", "other"].map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</Select></Field>}
          <Field label="Reason for modification (required, audit log)"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <ErrorNote error={err} />
        </div>
      )}
    </Dialog>
  );
}

const STATUS_TEXT: Record<string, { title: string; desc: string; danger?: boolean; reason?: boolean }> = {
  approve: { title: "Approve registration", desc: "The partner can sign in and apply to campaigns." },
  reject: { title: "Reject registration", desc: "The applicant will not be able to sign in.", danger: true, reason: true },
  suspend: { title: "Suspend partner", desc: "Signs them out immediately. They cannot access the dashboard, apply, generate links or earn on new clicks. Attribution and financial records stay intact.", danger: true, reason: true },
  reactivate: { title: "Reactivate partner", desc: "Restores dashboard access. Campaign eligibility is re-checked; access revoked in the meantime is not regained." },
  remove: { title: "Remove partner", desc: "Soft removal: login blocked, campaign access withdrawn, all history preserved. Can be restored later.", danger: true, reason: true },
  restore: { title: "Restore removed account", desc: "Login is re-enabled. Campaign access is NOT restored: reassign campaigns or let them re-apply." },
};

function StatusDialog({ open, action, p, onClose, onDone }: { open: boolean; action: string; p: any; onClose: () => void; onDone: () => void }) {
  const t = STATUS_TEXT[action] || STATUS_TEXT.approve;
  const preview = useApi<any>(open && action === "remove" ? `/api/admin/partners/${p.id}/removal-preview` : null);
  const [reason, setReason] = useState(""); const [code, setCode] = useState(""); const [err, setErr] = useState<unknown>(null); const [busy, setBusy] = useState(false);
  const toast = useToast();
  async function go() {
    setBusy(true); setErr(null);
    try { await api(`/api/admin/partners/${p.id}/status`, { json: { action, reason: reason || null, confirm_partner_code: code || null } });
      toast("success", `${t.title}: done`); setReason(""); setCode(""); onDone(); }
    catch (e) { setErr(e); } finally { setBusy(false); }
  }
  const pv = preview.data;
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()} wide={action === "remove"} title={t.title} description={t.desc}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button variant={t.danger ? "danger" : "primary"} loading={busy}
        disabled={(t.reason && reason.trim().length < 3) || (action === "remove" && code !== p.partner_code)} onClick={go}>Confirm</Button></>}>
      <div className="space-y-3 text-[13px]">
        {action === "remove" && (pv ? <div className="grid gap-3 md:grid-cols-2">
          <div className="rounded-lg bg-canvas p-3"><p className="text-xs font-semibold">Identity</p><p>{pv.partner.name} · <span className="font-mono">{pv.partner.partner_code}</span></p><p className="text-ink-muted">{pv.partner.email}</p></div>
          <div className="rounded-lg bg-canvas p-3"><p className="text-xs font-semibold">Outstanding obligations</p><p>Unpaid commission: <b>{fmtINR(pv.outstanding.unpaid_commission)}</b></p><p>Payouts processing: {pv.outstanding.payouts_processing}</p></div>
          <div className="rounded-lg bg-canvas p-3"><p className="text-xs font-semibold">Referral activity</p><p>{fmtNum(pv.referral_activity.clicks)} clicks · {fmtNum(pv.referral_activity.conversions)} conversions ({fmtNum(pv.referral_activity.pending)} pending)</p></div>
          <div className="rounded-lg bg-canvas p-3"><p className="text-xs font-semibold">Campaigns</p><p>{pv.campaigns.map((c: any) => `${c.name} (${c.status})`).join(", ") || "None"}</p></div>
          <ul className="list-disc space-y-0.5 pl-5 text-[12px] text-ink-muted md:col-span-2">{pv.what_happens.map((w: string) => <li key={w}>{w}</li>)}</ul>
        </div> : <Spinner />)}
        {(t.reason || action !== "approve") && <Field label={t.reason ? "Reason (required, audit log)" : "Note (optional)"}><Textarea value={reason} onChange={(e) => setReason(e.target.value)} /></Field>}
        {action === "remove" && <Field label={`Type the Partner ID (${p.partner_code}) to confirm`}><Input value={code} onChange={(e) => setCode(e.target.value)} /></Field>}
        <ErrorNote error={err} />
      </div>
    </Dialog>
  );
}

function SimpleDialog({ open, title, description, fields, submit, onClose }: {
  open: boolean; title: string; description?: string; onClose: () => void;
  fields: { key: string; label: string; type?: string; area?: boolean }[]; submit: (v: Record<string, string>) => Promise<void>;
}) {
  const [vals, setVals] = useState<Record<string, string>>({}); const [err, setErr] = useState<unknown>(null); const [busy, setBusy] = useState(false);
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) { onClose(); setVals({}); setErr(null); } }} title={title} description={description}
      footer={<Button loading={busy} disabled={fields.some((f) => !(vals[f.key] || "").trim())} onClick={async () => {
        setBusy(true); setErr(null); try { await submit(vals); setVals({}); onClose(); } catch (e) { setErr(e); } finally { setBusy(false); } }}>Save</Button>}>
      <div className="space-y-3">{fields.map((f) => <Field key={f.key} label={f.label}>{f.area
        ? <Textarea value={vals[f.key] || ""} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })} />
        : <Input type={f.type || "text"} value={vals[f.key] || ""} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })} />}</Field>)}
        <ErrorNote error={err} /></div>
    </Dialog>
  );
}
