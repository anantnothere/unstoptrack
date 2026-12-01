"use client";
import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { homeFor, type Me } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { ErrorNote } from "@/components/ui/misc";

function LoginForm() {
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const { user } = await api<{ user: Me }>("/api/auth/login", { json: { email, password } });
      const next = params.get("next");
      const home = homeFor(user.role);
      window.location.href = next && next.startsWith(home) ? next : home;
    } catch (e) { setErr(e); setBusy(false); }
  }

  return (
    <Card className="p-7">
      <h1 className="text-xl font-semibold text-navy">Sign in</h1>
      <p className="mt-1 text-[13px] text-ink-muted">Admins, partners and agencies use the same sign-in. You&apos;ll land on your own dashboard.</p>
      <form onSubmit={submit} className="mt-6 space-y-4">
        <Field label="Email"><Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label="Password"><Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <ErrorNote error={err} />
        <Button type="submit" className="w-full" size="lg" loading={busy}>Sign in</Button>
      </form>
      <div className="mt-5 flex justify-between text-[13px]">
        <Link href="/forgot-password" className="text-navy hover:underline">Forgot password?</Link>
        <Link href="/register" className="text-navy hover:underline">Become a partner</Link>
      </div>
    </Card>
  );
}

export default function LoginPage() {
  return <Suspense><LoginForm /></Suspense>;
}
