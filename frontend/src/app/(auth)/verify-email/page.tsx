"use client";
import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Spinner } from "@/components/ui/misc";

function Inner() {
  const token = useSearchParams().get("token") || "";
  const [state, setState] = useState<{ ok: boolean; msg: string } | null>(null);
  const [started, setStarted] = useState(false);
  useEffect(() => { setStarted(false); }, [token]);
  return (
    <Card className="p-7 text-center">
      {!started ? (<>
        <h1 className="text-lg font-semibold text-navy">Confirm your email address</h1>
        <p className="mt-1 text-[13px] text-ink-muted">Click below to confirm this address for your TrustTrack account.</p>
        <Button className="mt-5" disabled={!token} onClick={async () => {
          setStarted(true);
          try { const r = await api<any>("/api/auth/verify-email", { json: { token } }); setState({ ok: true, msg: r.message }); }
          catch (e: any) { setState({ ok: false, msg: e.message }); }
        }}>Confirm email</Button>
      </>) : !state ? <Spinner /> : (<>
        {state.ok ? <CheckCircle2 className="mx-auto size-10 text-success" /> : <XCircle className="mx-auto size-10 text-danger" />}
        <p className="mt-3 text-[14px]">{state.msg}</p>
        <Button asChild className="mt-5"><Link href="/login">Go to sign in</Link></Button>
      </>)}
    </Card>
  );
}

export default function VerifyEmailPage() { return <Suspense><Inner /></Suspense>; }
