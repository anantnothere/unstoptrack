"use client";
import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { ErrorNote } from "@/components/ui/misc";

export function SetPasswordForm({ title, intro }: { title: string; intro: string }) {
  const token = useSearchParams().get("token") || "";
  const [pw, setPw] = useState(""); const [pw2, setPw2] = useState("");
  const [err, setErr] = useState<unknown>(null); const [ok, setOk] = useState(false); const [busy, setBusy] = useState(false);
  return (
    <Card className="p-7">
      <h1 className="text-xl font-semibold text-navy">{title}</h1>
      <p className="mt-1 text-[13px] text-ink-muted">{intro}</p>
      {ok ? (
        <div className="mt-5 text-[13px]"><p className="text-success">Password saved.</p><Button asChild className="mt-4"><Link href="/login">Sign in</Link></Button></div>
      ) : (
        <form className="mt-5 space-y-4" onSubmit={async (e) => {
          e.preventDefault(); setErr(null);
          if (pw !== pw2) { setErr(new Error("Passwords do not match")); return; }
          setBusy(true);
          try { await api("/api/auth/reset-password", { json: { token, password: pw } }); setOk(true); } catch (x) { setErr(x); } finally { setBusy(false); }
        }}>
          <Field label="New password" hint="At least 8 characters with letters and numbers"><Input type="password" required minLength={8} value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
          <Field label="Confirm password"><Input type="password" required value={pw2} onChange={(e) => setPw2(e.target.value)} /></Field>
          <ErrorNote error={err} />
          <Button type="submit" className="w-full" loading={busy} disabled={!token}>Save password</Button>
        </form>
      )}
    </Card>
  );
}

