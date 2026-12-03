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
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [useRecovery, setUseRecovery] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  function go(user: Me) {
    const next = params.get("next");
    const home = homeFor(user.role);
    window.location.href = next && next.startsWith(home) ? next : home;
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const r = await api<{ user?: Me; mfa_required?: boolean; mfa_token?: string }>("/api/auth/login", { json: { email, password } });
      if (r.mfa_required && r.mfa_token) { setMfaToken(r.mfa_token); setBusy(false); return; }
      go(r.user!);
    } catch (e) { setErr(e); setBusy(false); }
  }

  async function submitCode(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const r = await api<{ user: Me; recovery_codes_left: number | null }>("/api/auth/login/mfa", { json: { mfa_token: mfaToken, code } });
      if (r.recovery_codes_left !== null && r.recovery_codes_left <= 3)
        window.alert(`You have ${r.recovery_codes_left} recovery codes left. Create new ones in Security.`);
      go(r.user);
    } catch (e: any) {
      if (e?.status === 401 && /expired/i.test(e.message)) { setMfaToken(null); setCode(""); }
      setErr(e); setBusy(false);
    }
  }

  if (mfaToken) {
    return (
      <Card className="p-7">
        <h1 className="text-xl font-semibold text-navy">Enter your code</h1>
        <p className="mt-1 text-[13px] text-ink-muted">
          {useRecovery ? "Type one of the recovery codes you saved when you set up two-step sign-in. Each works once."
            : "Open your authenticator app (Google Authenticator, Microsoft Authenticator…) and type the 6-digit code for TrustTrack."}
        </p>
        <form onSubmit={submitCode} className="mt-6 space-y-4">
          <Field label={useRecovery ? "Recovery code" : "6-digit code"}>
            <Input autoFocus required value={code} onChange={(e) => setCode(e.target.value)}
              inputMode={useRecovery ? "text" : "numeric"} autoComplete="one-time-code" maxLength={useRecovery ? 12 : 7}
              placeholder={useRecovery ? "abcd-efgh" : "123 456"} className="text-center text-[18px] tracking-[0.3em]" />
          </Field>
          <ErrorNote error={err} />
          <Button type="submit" className="w-full" size="lg" loading={busy}>Verify and sign in</Button>
        </form>
        <div className="mt-5 flex justify-between text-[13px]">
          <button type="button" className="text-navy hover:underline" onClick={() => { setUseRecovery(!useRecovery); setCode(""); setErr(null); }}>
            {useRecovery ? "Use authenticator code" : "Lost your phone? Use a recovery code"}
          </button>
          <button type="button" className="text-ink-muted hover:underline" onClick={() => { setMfaToken(null); setCode(""); setErr(null); }}>Back</button>
        </div>
      </Card>
    );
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
