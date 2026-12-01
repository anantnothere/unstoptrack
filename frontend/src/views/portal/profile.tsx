"use client";
import { useEffect, useState } from "react";
import { api, useApi } from "@/lib/api";
import { titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { useToast } from "@/components/ui/toast";

export default function Profile() {
  const { data, mutate } = useApi<any>("/api/portal/profile");
  const [f, setF] = useState<any>(null);
  const [pd, setPd] = useState<Record<string, string>>({});
  const toast = useToast();
  useEffect(() => { if (data) setF(data); }, [data]);
  if (!f) return null;
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  async function save() {
    try {
      await api("/api/portal/profile", { method: "PUT", json: { name: f.name, phone: f.phone || null, organization: f.organization || null, city: f.city || null, social_handle: f.social_handle || null,
        audience_size: f.audience_size ? Number(f.audience_size) : null, bio: f.bio || null,
        state: f.state || null, country: f.country || null, department: f.department || null, course: f.course || null,
        year_of_study: f.year_of_study ? Number(f.year_of_study) : null, graduation_year: f.graduation_year ? Number(f.graduation_year) : null,
        designation: f.designation || null,
        ...(f.payout_method !== data.payout_method ? { payout_method: f.payout_method || null } : {}),
        ...(Object.keys(pd).length ? { payout_details: pd } : {}) } });
      toast("success", "Profile saved"); setPd({}); mutate();
    } catch (e: any) { toast("error", e.message); }
  }
  return (
    <>
      <PageHeader title="Profile" description={`${data.public_id} · ${titleCase(data.partner_type)}${data.agency ? ` · ${data.agency.name}` : ""}`} />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card><CardHeader title="Personal details" /><CardBody className="grid gap-3 md:grid-cols-2">
          <Field label="Full name"><Input value={f.name || ""} onChange={set("name")} /></Field>
          <Field label="Email" hint={f.email_verified ? "Verified · contact an admin to change" : "Not verified · contact an admin to change"}><Input disabled value={f.email} /></Field>
          <Field label="Phone"><Input value={f.phone || ""} onChange={set("phone")} /></Field>
          <Field label="City"><Input value={f.city || ""} onChange={set("city")} /></Field>
          <Field label="State"><Input value={f.state || ""} onChange={set("state")} /></Field>
          <Field label="Country"><Input value={f.country || ""} onChange={set("country")} /></Field>
          <Field label="College / University / Organisation"><Input value={f.organization || ""} onChange={set("organization")} /></Field>
          <Field label="Department"><Input value={f.department || ""} onChange={set("department")} /></Field>
          <Field label="Course / Degree"><Input value={f.course || ""} onChange={set("course")} /></Field>
          <Field label="Year of study"><Input type="number" min={1} max={10} value={f.year_of_study || ""} onChange={set("year_of_study")} /></Field>
          <Field label="Graduation year"><Input type="number" value={f.graduation_year || ""} onChange={set("graduation_year")} /></Field>
          <Field label="Designation (if working)"><Input value={f.designation || ""} onChange={set("designation")} /></Field>
          <Field label="Social handle"><Input value={f.social_handle || ""} onChange={set("social_handle")} /></Field>
          <Field label="Audience size"><Input type="number" value={f.audience_size || ""} onChange={set("audience_size")} /></Field>
          <Field label="About" className="md:col-span-2"><Textarea value={f.bio || ""} onChange={set("bio")} /></Field>
        </CardBody></Card>
        <Card><CardHeader title="Payout details" description="Stored securely; shown masked." /><CardBody className="space-y-3">
          <Field label="Method"><Select value={f.payout_method || ""} onChange={set("payout_method")}><option value="">Not set</option><option value="upi">UPI</option><option value="bank_transfer">Bank transfer</option></Select></Field>
          {Object.keys(data.payout_details_masked || {}).length > 0 && <div className="rounded-md bg-canvas p-3 text-[12px]">{Object.entries(data.payout_details_masked).map(([k, v]) => <div key={k}><span className="text-ink-muted">{titleCase(k)}:</span> <span className="font-mono">{String(v)}</span></div>)}</div>}
          {f.payout_method === "upi" && <Field label="UPI ID (leave blank to keep current)"><Input value={pd.upi_id || ""} onChange={(e) => setPd({ ...pd, upi_id: e.target.value })} /></Field>}
          {f.payout_method === "bank_transfer" && <div className="grid grid-cols-2 gap-3">
            <Field label="Account name"><Input value={pd.account_name || ""} onChange={(e) => setPd({ ...pd, account_name: e.target.value })} /></Field>
            <Field label="Account number"><Input value={pd.account_number || ""} onChange={(e) => setPd({ ...pd, account_number: e.target.value })} /></Field>
            <Field label="IFSC"><Input value={pd.ifsc || ""} onChange={(e) => setPd({ ...pd, ifsc: e.target.value })} /></Field>
            <Field label="Bank"><Input value={pd.bank_name || ""} onChange={(e) => setPd({ ...pd, bank_name: e.target.value })} /></Field>
          </div>}
        </CardBody></Card>
      </div>
      <Button className="mt-4" onClick={save}>Save profile</Button>
    </>
  );
}
