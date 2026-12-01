"use client";
import { useState } from "react";
import Link from "next/link";
import { Download, LogIn, Search } from "lucide-react";
import { qs, useApi } from "@/lib/api";
import { fmtDate, fmtINR, fmtNum, titleCase } from "@/lib/utils";
import { useMe } from "@/components/app-shell";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { ImpersonateDialog, type ImpTarget } from "@/views/admin/impersonate-dialog";

const dash = (v: unknown) => (v === null || v === undefined || v === "" ? <span className="text-ink-faint">—</span> : String(v));

export default function PartnerDirectory() {
  const me = useMe();
  const [f, setF] = useState<Record<string, string>>({ sort: "registered_desc" });
  const [page, setPage] = useState(1);
  const query = qs({ ...f, page, page_size: 50 });
  const { data } = useApi<any>(`/api/admin/partners${query}`, { live: true });
  const camps = useApi<any>(me.role === "super_admin" ? "/api/admin/campaigns" : null);
  const settings = useApi<any>(me.role === "super_admin" ? "/api/admin/settings" : null);
  const [imp, setImp] = useState<ImpTarget | null>(null);
  const perms = data?.permissions || me.permissions || [];
  const canImp = perms.includes("partners.impersonate_view") || perms.includes("partners.impersonate_manage");
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => { setF({ ...f, [k]: e.target.value }); setPage(1); };
  return (
    <>
      <PageHeader title="Partner Management" description="Find any partner, open their full profile, manage access, or securely log in as them."
        actions={perms.includes("partners.export") && <Button variant="outline" asChild><a href={`/api/admin/partners/export.csv${qs(f)}`}><Download />Export CSV</a></Button>} />
      <div className="mb-4 flex flex-wrap gap-2 rounded-[var(--radius-card)] border border-line bg-surface p-2.5">
        <div className="relative"><Search className="absolute left-2.5 top-2.5 size-4 text-ink-faint" />
          <Input className="w-72 pl-8" placeholder="Name, email or Partner ID" value={f.q || ""} onChange={set("q")} /></div>
        <Select className="w-48" aria-label="Status" value={f.status || ""} onChange={set("status")}>
          <option value="">Active directory</option>{["pending", "active", "suspended", "rejected", "removed", "invited"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select>
        <Select className="w-48" aria-label="Account type" value={f.partner_type || ""} onChange={set("partner_type")}>
          <option value="">All account types</option>{["student_ambassador", "ambassador", "affiliate", "influencer", "agency", "other"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select>
        <Input className="w-44" placeholder="College / University" value={f.college || ""} onChange={set("college")} />
        {camps.data && <Select className="w-44" aria-label="Campaign" value={f.campaign_id || ""} onChange={set("campaign_id")}>
          <option value="">Any campaign</option>{camps.data.items.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>}
        <Input type="date" aria-label="Registered from" className="w-36" value={f.registered_from || ""} onChange={set("registered_from")} />
        <Input type="date" aria-label="Registered to" className="w-36" value={f.registered_to || ""} onChange={set("registered_to")} />
        <Select className="w-56" aria-label="Sort" value={f.sort} onChange={set("sort")}>
          <option value="registered_desc">Newest registrations</option><option value="registered_asc">Oldest registrations</option>
          <option value="name">Name A–Z</option><option value="last_login">Recent login</option></Select>
      </div>
      <Card>
        <Table><THead><tr>
          <TH>Partner ID</TH><TH>Full name</TH><TH>Email</TH><TH>Phone</TH><TH>College / Organisation</TH><TH>City / State</TH>
          <TH>Registered</TH><TH>Type</TH><TH>Status</TH><TH className="text-right">Campaigns</TH><TH className="text-right">Referrals</TH>
          <TH className="text-right">Earnings</TH><TH>Last login</TH><TH>Actions</TH></tr></THead>
          <tbody>
            {data?.items.map((p: any) => (
              <TR key={p.id}>
                <TD className="font-mono text-[12px]"><Link className="text-navy hover:underline" href={`/admin/partners/${p.id}`}>{p.partner_code}</Link></TD>
                <TD className="whitespace-nowrap"><Link className="font-medium text-navy hover:underline" href={`/admin/partners/${p.id}`}>{p.name}</Link>{p.agency_name && <div className="text-[11px] text-ink-faint">{p.agency_name}</div>}</TD>
                <TD className="whitespace-nowrap text-ink-muted">{dash(p.email)}</TD><TD className="whitespace-nowrap text-ink-muted">{dash(p.phone)}</TD>
                <TD>{dash(p.organization)}</TD><TD className="whitespace-nowrap text-ink-muted">{dash([p.city, p.state].filter(Boolean).join(", "))}</TD>
                <TD className="whitespace-nowrap text-ink-muted">{fmtDate(p.created_at)}</TD>
                <TD className="whitespace-nowrap"><Badge tone="navy">{titleCase(p.kind === "agency_member" ? "agency member" : p.partner_type)}</Badge></TD>
                <TD><StatusBadge status={p.status} /></TD>
                <TD className="text-right tabular">{p.campaign_participation ?? "—"}</TD>
                <TD className="text-right tabular">{p.successful_referrals === null ? "—" : fmtNum(p.successful_referrals)}</TD>
                <TD className="text-right tabular">{p.earnings === null ? "—" : fmtINR(p.earnings)}</TD>
                <TD className="whitespace-nowrap text-ink-muted">{fmtDate(p.last_login_at, true)}</TD>
                <TD><div className="flex gap-1">
                  <Button size="sm" variant="outline" asChild><Link href={`/admin/partners/${p.id}`}>Open</Link></Button>
                  {canImp && p.status === "active" && <Button size="sm" variant="ghost" aria-label={`Login as ${p.name}`}
                    onClick={() => setImp({ id: p.id, name: p.name, email: p.email, partner_code: p.partner_code })}><LogIn />Login as Partner</Button>}
                </div></TD>
              </TR>
            ))}
            {data && !data.items.length && <EmptyRow cols={14}>No partners match.</EmptyRow>}
          </tbody></Table>
        <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-[12px] text-ink-muted">
          <span>{fmtNum(data?.total)} partners{me.role === "mini_admin" ? " in your scope" : ""}</span>
          <div className="flex gap-2"><Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
            <Button size="sm" variant="outline" disabled={!data || page * 50 >= data.total} onClick={() => setPage(page + 1)}>Next</Button></div>
        </div>
      </Card>
      <ImpersonateDialog target={imp} onClose={() => setImp(null)} perms={perms} defaultMode={settings.data?.impersonation_default_mode} />
    </>
  );
}
