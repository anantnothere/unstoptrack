"use client";
import { useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { ErrorNote } from "@/components/ui/misc";

export default function ForgotPage() {
  const [email, setEmail] = useState("");
  const [res, setRes] = useState<{ message: string; dev_reset_token?: string } | null>(null);
  const [err, setErr] = useState<unknown>(null);
  return (
    <Card className="p-7">
      <h1 className="text-xl font-semibold text-navy">Reset your password</h1>
      {res ? (
        <div className="mt-4 space-y-3 text-[13px]">
          <p className="text-ink-muted">{res.message}</p>
          {res.dev_reset_token && (
            <div className="rounded-lg border border-brand/40 bg-brand-soft p-3">
              <b>Development mode:</b> no email server is configured, so here is the link:{" "}
              <Link className="text-navy underline" href={`/reset-password?token=${res.dev_reset_token}`}>Reset password</Link>
            </div>
          )}
        </div>
      ) : (
        <form className="mt-5 space-y-4" onSubmit={async (e) => { e.preventDefault(); try { setRes(await api("/api/auth/forgot-password", { json: { email } })); } catch (x) { setErr(x); } }}>
          <Field label="Email"><Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <ErrorNote error={err} />
          <Button type="submit" className="w-full">Send reset link</Button>
        </form>
      )}
      <p className="mt-4 text-[13px]"><Link href="/login" className="text-navy hover:underline">Back to sign in</Link></p>
    </Card>
  );
}
