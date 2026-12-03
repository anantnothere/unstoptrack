"use client";
import { useState } from "react";
import { Check, Eye, EyeOff, KeyRound, Plus, RefreshCw } from "lucide-react";
import { api, useApi } from "@/lib/api";
import { cn, timeAgo } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Field, Input } from "@/components/ui/form";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";
import { Spinner } from "@/components/ui/misc";

const VIEWER = ["partners.view_directory", "partners.view_profile", "partners.view_campaigns", "partners.view_referrals"];
const SUPPORT = [...VIEWER, "partners.view_personal", "partners.view_education", "partners.edit", "partners.assign_campaigns", "partners.impersonate_view"];
const MANAGER = [...SUPPORT, "partners.view_financial", "partners.approve", "partners.suspend", "partners.reactivate",
  "partners.unassign_campaigns", "partners.export", "partners.impersonate_manage"];

type Level = { key: string; name: string; summary: string; permissions: string[] | null };
const LEVELS = (all: string[]): Level[] => [
  { key: "viewer", name: "Viewer", summary: "Can look up partners and see their campaigns and referrals. Can't change anything.", permissions: VIEWER },
  { key: "support", name: "Support", summary: "Viewer, plus contact details, editing partner details, assigning campaigns and seeing a partner's dashboard (view only).", permissions: SUPPORT },
  { key: "manager", name: "Manager", summary: "Support, plus earnings, approving, suspending, exporting and acting inside a partner's account.", permissions: MANAGER },
  { key: "full", name: "Full partner control", summary: "Everything in Partner Management, including removing and restoring partners.", permissions: all },
  { key: "custom", name: "Custom", summary: "Pick each permission yourself.", permissions: null },
];

function levelOf(perms: string[], all: string[]) {
  const set = [...perms].sort().join();
  return LEVELS(all).find((l) => l.permissions && [...l.permissions].sort().join() === set)?.key || "custom";
}

function newPassword(): string {
  const chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789";
  const a = new Uint32Array(12); crypto.getRandomValues(a);
  const p = Array.from(a, (n) => chars[n % chars.length]).join("");
  return /\d/.test(p) && /[A-Za-z]/.test(p) ? p : newPassword();
}

function PasswordInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const [show, setShow] = useState(false);
  return (
    <div className="flex gap-2">
      <div className="relative flex-1">
        <Input aria-label="Password" type={show ? "text" : "password"} autoComplete="new-password" value={value} onChange={(e) => onChange(e.target.value)} className="pr-9" placeholder="At least 8 characters, letters and numbers" />
        <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-ink-faint hover:text-ink">{show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}</button>
      </div>
      <Button type="button" variant="outline" onClick={() => { onChange(newPassword()); setShow(true); }}><RefreshCw />Generate</Button>
    </div>
  );
}

export function MiniAdmins() {
  const { data, mutate } = useApi<any>("/api/admin/team");
  const [edit, setEdit] = useState<any>(null);
  const [pw, setPw] = useState<{ id: number; name: string; email: string; password: string } | null>(null);
  const [saved, setSaved] = useState<{ email: string; password: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  if (!data) return <Spinner />;

  const catalog: Record<string, string> = data.catalog;
  const all = Object.keys(catalog);
  const levels = LEVELS(all);
  const minis = data.items.filter((u: any) => u.role === "mini_admin");
  const campaignName = (id: number) => data.campaigns.find((c: any) => c.id === id)?.name;

  async function save() {
    if (!edit.id && edit.password && (edit.password.length < 8 || !/\d/.test(edit.password) || !/[A-Za-z]/.test(edit.password)))
      return toast("error", "Password needs at least 8 characters, with letters and numbers");
    if (!edit.permissions.length) return toast("error", "Choose at least one permission");
    if (!edit.scope_all && !edit.campaign_scope.length) return toast("error", "Choose which partners they can see");
    setBusy(true);
    try {
      const body = { permissions: edit.permissions, scope_all: edit.scope_all, campaign_scope: edit.campaign_scope };
      if (edit.id) {
        await api(`/api/admin/team/${edit.id}`, { method: "PUT", json: body });
        toast("success", `Access updated for ${edit.name}`);
      } else {
        await api("/api/admin/team", { json: { ...body, name: edit.name.trim(), email: edit.email.trim(), password: edit.password } });
        setSaved({ email: edit.email.trim(), password: edit.password });
      }
      setEdit(null); mutate();
    } catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  }

  async function changePassword() {
    if (!pw) return;
    setBusy(true);
    try {
      await api(`/api/admin/team/${pw.id}/password`, { json: { password: pw.password } });
      setSaved({ email: pw.email, password: pw.password }); setPw(null); mutate();
    } catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  }

  async function reset2fa(u: any) {
    if (!window.confirm(`Reset two-step sign-in for ${u.name}? Use this if they lost their phone. They'll be signed out and set it up again at their next sign-in.`)) return;
    try { await api(`/api/admin/team/${u.id}/reset-2fa`, { method: "POST" }); toast("success", `${u.name} will set up two-step sign-in again`); mutate(); }
    catch (e: any) { toast("error", e.message); }
  }

  async function status(u: any, action: "suspend" | "reactivate") {
    try {
      await api(`/api/admin/team/${u.id}/status`, { json: { action } });
      toast("success", action === "suspend" ? `${u.name} can no longer sign in` : `${u.name} can sign in again`); mutate();
    } catch (e: any) { toast("error", e.message); }
  }

  const level = edit ? (edit.level || levelOf(edit.permissions, all)) : "custom";
  const toggle = (k: string) => setEdit({ ...edit, level: "custom", permissions: edit.permissions.includes(k) ? edit.permissions.filter((x: string) => x !== k) : [...edit.permissions, k] });

  return (<>
    <PageHeader title="Mini admins" description="People who help you manage partners. Each one signs in with their own email and password and sees only what you allow."
      actions={<Button onClick={() => setEdit({ name: "", email: "", password: newPassword(), permissions: VIEWER, level: "viewer", scope_all: true, campaign_scope: [] })}><Plus />Add mini admin</Button>} />

    <Card>
      <Table><THead><tr><TH>Name</TH><TH>Access level</TH><TH>Can see</TH><TH>Status</TH><TH>Two-step</TH><TH>Last sign-in</TH><TH /></tr></THead><tbody>
        {minis.map((u: any) => {
          const lv = levels.find((l) => l.key === levelOf(u.permissions, all))!;
          return (
            <TR key={u.id}>
              <TD><div className="font-medium">{u.name}</div><div className="text-[12px] text-ink-faint">{u.email}</div></TD>
              <TD>{lv.name}<div className="whitespace-nowrap text-[12px] text-ink-faint">{u.permissions.length} of {all.length} permissions</div></TD>
              <TD className="max-w-[240px] text-[13px] text-ink-muted">{u.scope_all ? "All partners" : `Partners in ${(u.campaign_scope || []).map(campaignName).filter(Boolean).join(", ") || "no campaigns"}`}</TD>
              <TD><StatusBadge status={u.locked ? "paused" : u.status} label={u.status === "suspended" ? "Access revoked" : u.locked ? "Locked 15 min" : undefined} /></TD>
              <TD className="whitespace-nowrap text-[13px]">{u.two_factor_enabled ? <span className="text-success">On</span> : <span className="text-ink-faint">Not set up</span>}</TD>
              <TD className="whitespace-nowrap text-[13px] text-ink-muted">{u.last_login_at ? timeAgo(u.last_login_at) : "Never"}</TD>
              <TD className="text-right"><div className="flex justify-end gap-1">
                <Button size="sm" variant="ghost" onClick={() => setEdit({ ...u })}>Edit access</Button>
                <Button size="sm" variant="ghost" onClick={() => setPw({ id: u.id, name: u.name, email: u.email, password: newPassword() })}><KeyRound />Password</Button>
                {u.two_factor_enabled && <Button size="sm" variant="ghost" onClick={() => reset2fa(u)}>Reset two-step</Button>}
                {u.status === "suspended"
                  ? <Button size="sm" variant="ghost" onClick={() => status(u, "reactivate")}>Restore access</Button>
                  : <Button size="sm" variant="ghost" className="text-danger" onClick={() => status(u, "suspend")}>Revoke access</Button>}
              </div></TD>
            </TR>
          );
        })}
        {!minis.length && <EmptyRow cols={7}>No mini admins yet. Add one to share partner management with your team.</EmptyRow>}
      </tbody></Table>
    </Card>
    <p className="mt-4 max-w-[70ch] text-[13px] text-ink-muted">
      Mini admins only see Partner Management. Campaigns, conversions, fraud, payouts, settings and this page stay with you.
      Every change they make is recorded in Settings › Audit log, and access you remove stops immediately.
    </p>

    {/* add / edit */}
    <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)} wide title={edit?.id ? `Edit access for ${edit.name}` : "Add mini admin"}
      footer={<><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save} disabled={busy}>{edit?.id ? "Save access" : "Add mini admin"}</Button></>}>
      {edit && <div className="space-y-6">
        {!edit.id && <div className="grid gap-3 md:grid-cols-2">
          <Field label="Name"><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} placeholder="Full name" /></Field>
          <Field label="Email (they sign in with this)"><Input type="email" value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} placeholder="name@company.com" /></Field>
          <Field label="Password" className="md:col-span-2" hint="Share it with them privately. You can set a new one any time with the Password button.">
            <PasswordInput value={edit.password} onChange={(v) => setEdit({ ...edit, password: v })} />
          </Field>
        </div>}

        <div>
          <h3 className="mb-2 text-[14px] font-semibold">Access level</h3>
          <div className="grid gap-2 md:grid-cols-2">
            {levels.map((l) => (
              <button key={l.key} type="button" role="radio" aria-checked={level === l.key}
                onClick={() => setEdit({ ...edit, level: l.key, permissions: l.permissions || edit.permissions })}
                className={cn("rounded-xl border p-3 text-left transition-colors", level === l.key ? "border-navy bg-navy-soft/60" : "border-line hover:bg-canvas", l.key === "custom" && "md:col-span-2")}>
                <div className="flex items-center gap-2 text-[14px] font-semibold">
                  <span className={cn("grid size-4 place-items-center rounded-full border", level === l.key ? "border-navy bg-navy text-white" : "border-line")}>{level === l.key && <Check className="size-3" />}</span>{l.name}
                </div>
                <p className="mt-1 pl-6 text-[12px] text-ink-muted">{l.summary}</p>
              </button>
            ))}
          </div>
          {level === "custom" && (
            <div className="mt-3 grid gap-x-6 gap-y-2 rounded-xl border border-line p-4 md:grid-cols-2">
              {Object.entries(catalog).map(([k, label]) => <Checkbox key={k} label={label} checked={edit.permissions.includes(k)} onChange={() => toggle(k)} />)}
            </div>
          )}
        </div>

        <div>
          <h3 className="mb-2 text-[14px] font-semibold">Which partners they can see</h3>
          <div className="space-y-2">
            <label className="flex cursor-pointer items-center gap-2 text-[14px]"><input type="radio" className="accent-[var(--color-navy)]" checked={edit.scope_all} onChange={() => setEdit({ ...edit, scope_all: true })} />All partners</label>
            <label className="flex cursor-pointer items-center gap-2 text-[14px]"><input type="radio" className="accent-[var(--color-navy)]" checked={!edit.scope_all} onChange={() => setEdit({ ...edit, scope_all: false })} />Only partners in selected campaigns</label>
          </div>
          {!edit.scope_all && <div className="mt-3 grid gap-2 rounded-xl border border-line p-4 md:grid-cols-2">
            {data.campaigns.map((c: any) => <Checkbox key={c.id} label={c.name} checked={edit.campaign_scope.includes(c.id)}
              onChange={(e) => setEdit({ ...edit, campaign_scope: e.target.checked ? [...edit.campaign_scope, c.id] : edit.campaign_scope.filter((x: number) => x !== c.id) })} />)}
          </div>}
        </div>
      </div>}
    </Dialog>

    {/* change password */}
    <Dialog open={!!pw} onOpenChange={(o) => !o && setPw(null)} title={`New password for ${pw?.name}`}
      description="They'll be signed out everywhere and must use the new password."
      footer={<><Button variant="ghost" onClick={() => setPw(null)}>Cancel</Button><Button onClick={changePassword} disabled={busy}>Set password</Button></>}>
      {pw && <Field label="New password"><PasswordInput value={pw.password} onChange={(v) => setPw({ ...pw, password: v })} /></Field>}
    </Dialog>

    {/* show credentials once */}
    <Dialog open={!!saved} onOpenChange={(o) => !o && setSaved(null)} title="Ready to sign in"
      description="Send these sign-in details to them privately. The password isn't shown again."
      footer={<Button onClick={() => setSaved(null)}>Done</Button>}>
      {saved && <div className="space-y-2 rounded-xl bg-canvas p-4 text-[14px]">
        <div><span className="text-ink-muted">Sign-in page: </span><b>{typeof window !== "undefined" ? `${window.location.origin}/login` : "/login"}</b></div>
        <div><span className="text-ink-muted">Email: </span><b>{saved.email}</b></div>
        <div><span className="text-ink-muted">Password: </span><b className="font-mono">{saved.password}</b></div>
        <Button size="sm" variant="outline" className="mt-2" onClick={() => {
          navigator.clipboard?.writeText(`Sign in to TrustTrack: ${window.location.origin}/login\nEmail: ${saved.email}\nPassword: ${saved.password}`);
          toast("success", "Copied");
        }}>Copy sign-in details</Button>
      </div>}
    </Dialog>
  </>);
}
