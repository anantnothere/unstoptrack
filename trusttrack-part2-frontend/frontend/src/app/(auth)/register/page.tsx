"use client";
import { useState } from "react";
import Link from "next/link";
import { CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { ErrorNote } from "@/components/ui/misc";

export default function RegisterPage() {
  const [type, setType] = useState<"partner" | "agency">("partner");
  const [f, setF] = useState<Record<string, string>>({ partner_type: "student_ambassador" });
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setErr(null);
    try {
      const r = await api<{ public_id: string }>("/api/auth/register", { json: {
        account_type: type, ...f, audience_size: f.audience_size ? Number(f.audience_size) : null } });
      setDone(r.public_id);
    } catch (e) { setErr(e); } finally { setBusy(false); }
  }

  if (done) return (
    <Card className="p-7 text-center">
      <CheckCircle2 className="mx-auto size-10 text-success" />
      <h1 className="mt-3 text-lg font-semibold text-navy">Registration received</h1>
      <p className="mt-1 text-[13px] text-ink-muted">Your {type === "agency" ? "agency" : "partner"} ID is <b className="font-mono">{done}</b>. An administrator will review your account; you can sign in once approved.</p>
      <Button asChild className="mt-5"><Link href="/login">Back to sign in</Link></Button>
    </Card>
  );

  return (
    <Card className="p-7">
      <h1 className="text-xl font-semibold text-navy">Join TrustTrack</h1>
      <p className="mt-1 text-[13px] text-ink-muted">Promote Unstop campaigns and earn for every verified conversion.</p>
      <div className="mt-5 grid grid-cols-2 gap-1 rounded-lg bg-canvas p-1">
        {(["partner", "agency"] as const).map((t) => (
          <button key={t} type="button" onClick={() => setType(t)} className={cn("rounded-md py-1.5 text-[13px] font-medium", type === t ? "bg-surface text-navy shadow-[var(--shadow-card)]" : "text-ink-muted")}>
            {t === "partner" ? "Partner / Ambassador" : "Agency"}
          </button>
        ))}
      </div>
      <form onSubmit={submit} className="mt-5 space-y-3.5">
        {type === "agency" && <Field label="Agency name"><Input required value={f.agency_name || ""} onChange={set("agency_name")} /></Field>}
        <Field label={type === "agency" ? "Owner full name" : "Full name"}><Input required value={f.name || ""} onChange={set("name")} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Email"><Input type="email" required value={f.email || ""} onChange={set("email")} /></Field>
          <Field label="Phone"><Input value={f.phone || ""} onChange={set("phone")} /></Field>
        </div>
        {type === "partner" ? (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Partner type">
              <Select value={f.partner_type} onChange={set("partner_type")}>
                <option value="student_ambassador">Student ambassador</option><option value="ambassador">Individual ambassador</option>
                <option value="affiliate">Affiliate partner</option><option value="influencer">Influencer</option><option value="other">Other</option>
              </Select>
            </Field>
            <Field label="College / organisation"><Input value={f.organization || ""} onChange={set("organization")} /></Field>
          </div>
        ) : <Field label="Website"><Input value={f.website || ""} onChange={set("website")} placeholder="https://" /></Field>}
        <div className="grid grid-cols-2 gap-3">
          <Field label="City"><Input value={f.city || ""} onChange={set("city")} /></Field>
          <Field label="Audience size"><Input type="number" min={0} value={f.audience_size || ""} onChange={set("audience_size")} /></Field>
        </div>
        {type === "partner" && <Field label="Social handle / channel"><Input value={f.social_handle || ""} onChange={set("social_handle")} /></Field>}
        <Field label="How will you promote?"><Textarea value={f.bio || ""} onChange={set("bio")} /></Field>
        <Field label="Password" hint="At least 8 characters with letters and numbers"><Input type="password" required minLength={8} value={f.password || ""} onChange={set("password")} /></Field>
        <ErrorNote error={err} />
        <Button type="submit" className="w-full" size="lg" loading={busy}>Submit for approval</Button>
      </form>
      <p className="mt-4 text-center text-[13px] text-ink-muted">Already have an account? <Link href="/login" className="text-navy hover:underline">Sign in</Link></p>
    </Card>
  );
}
