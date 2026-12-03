"use client";
import { useState } from "react";
import { Check, Copy, Download, ShieldCheck, Smartphone } from "lucide-react";
import { api, useApi } from "@/lib/api";
import { fmtDate } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { ErrorNote, Spinner } from "@/components/ui/misc";
import { useToast } from "@/components/ui/toast";

type Status = { enabled: boolean; required: boolean; enabled_at: string | null; recovery_codes_left: number };

function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const [saved, setSaved] = useState(false);
  const text = `TrustTrack recovery codes (each works once)\n\n${codes.join("\n")}\n`;
  return (
    <Card className="p-6 md:p-8">
      <h2 className="text-[18px] font-semibold">Save your recovery codes</h2>
      <p className="mt-1 max-w-[62ch] text-[14px] text-ink-muted">
        If you lose your phone, each of these codes lets you sign in once. Keep them somewhere safe, like a password manager or a printed copy.
        They won&apos;t be shown again.
      </p>
      <div className="mt-5 grid max-w-md grid-cols-2 gap-2 rounded-xl bg-canvas p-4 font-mono text-[15px]">
        {codes.map((c) => <span key={c}>{c}</span>)}
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => { navigator.clipboard?.writeText(text); setSaved(true); }}><Copy />Copy</Button>
        <Button variant="outline" onClick={() => {
          const a = document.createElement("a");
          a.href = URL.createObjectURL(new Blob([text], { type: "text/plain" })); a.download = "trusttrack-recovery-codes.txt"; a.click();
          setSaved(true);
        }}><Download />Download</Button>
      </div>
      <label className="mt-6 flex cursor-pointer items-center gap-2 text-[14px]">
        <input type="checkbox" className="size-4 accent-[var(--color-navy)]" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
        I&apos;ve saved these codes
      </label>
      <Button className="mt-4" disabled={!saved} onClick={onDone}>Done</Button>
    </Card>
  );
}

export function Security() {
  const { data, mutate } = useApi<Status>("/api/auth/2fa");
  const toast = useToast();
  const [setup, setSetup] = useState<{ secret: string; qr: string } | null>(null);
  const [code, setCode] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const [regen, setRegen] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  if (!data) return <Spinner />;

  async function start() {
    setErr(null); setBusy(true);
    try { setSetup(await api("/api/auth/2fa/setup", { method: "POST" })); } catch (e) { setErr(e); } finally { setBusy(false); }
  }
  async function enable(e: React.FormEvent) {
    e.preventDefault(); setErr(null); setBusy(true);
    try {
      const r = await api<Status & { recovery_codes: string[] }>("/api/auth/2fa/enable", { json: { code } });
      setCodes(r.recovery_codes); setSetup(null); setCode("");
    } catch (e) { setErr(e); } finally { setBusy(false); }
  }
  async function newCodes(e: React.FormEvent) {
    e.preventDefault(); setErr(null); setBusy(true);
    try {
      const r = await api<Status & { recovery_codes: string[] }>("/api/auth/2fa/recovery-codes", { json: { code } });
      setCodes(r.recovery_codes); setRegen(false); setCode("");
    } catch (e) { setErr(e); } finally { setBusy(false); }
  }

  const header = <PageHeader title="Security" description="Two-step sign-in protects your account even if someone learns your password." />;

  if (codes) return (<>{header}<RecoveryCodes codes={codes} onDone={() => {
    setCodes(null); mutate(); toast("success", "Two-step sign-in is on");
    window.location.href = "/admin/security"; // reload the app with full access
  }} /></>);

  if (data.enabled) return (
    <>
      {header}
      <Card className="p-6 md:p-8">
        <div className="flex items-start gap-4">
          <span className="grid size-11 shrink-0 place-items-center rounded-full bg-success-soft text-success"><ShieldCheck className="size-5" /></span>
          <div>
            <h2 className="text-[18px] font-semibold">Two-step sign-in is on</h2>
            <p className="mt-1 text-[14px] text-ink-muted">Turned on {fmtDate(data.enabled_at)}. Each sign-in asks for a code from your authenticator app.</p>
            <p className="mt-3 text-[14px]">Recovery codes left: <b>{data.recovery_codes_left}</b> of 10</p>
          </div>
        </div>
        {!regen ? (
          <Button variant="outline" className="mt-6" onClick={() => { setRegen(true); setErr(null); }}>Create new recovery codes</Button>
        ) : (
          <form onSubmit={newCodes} className="mt-6 max-w-sm space-y-3">
            <p className="text-[13px] text-ink-muted">Your old recovery codes stop working. Enter a code from your app to confirm.</p>
            <Field label="6-digit code"><Input autoFocus inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} /></Field>
            <ErrorNote error={err} />
            <div className="flex gap-2"><Button type="submit" loading={busy}>Create new codes</Button><Button type="button" variant="ghost" onClick={() => setRegen(false)}>Cancel</Button></div>
          </form>
        )}
      </Card>
      <p className="mt-4 max-w-[70ch] text-[13px] text-ink-muted">
        Lost your phone and your recovery codes? A mini admin can ask the main admin to reset it on the Mini admins page.
        The main admin can reset their own from the server: <code className="rounded bg-canvas px-1">python -m scripts.reset_2fa your@email</code> in Render › Shell.
      </p>
    </>
  );

  return (
    <>
      {header}
      {data.required && (
        <div className="mb-6 rounded-xl border border-brand/40 bg-brand-soft px-5 py-4 text-[14px]">
          <b>One more step before you continue.</b> Admin accounts must use two-step sign-in. It takes about two minutes.
        </div>
      )}
      <Card className="p-6 md:p-8">
        {!setup ? (
          <div className="flex flex-col gap-5 md:flex-row md:items-center">
            <span className="grid size-11 shrink-0 place-items-center rounded-full bg-navy-soft text-navy"><Smartphone className="size-5" /></span>
            <div className="flex-1">
              <h2 className="text-[18px] font-semibold">Set up two-step sign-in</h2>
              <p className="mt-1 max-w-[62ch] text-[14px] text-ink-muted">
                You&apos;ll need a free authenticator app on your phone, such as Google Authenticator or Microsoft Authenticator.
                After this, signing in asks for your password and a 6-digit code from the app.
              </p>
            </div>
            <Button onClick={start} loading={busy}>Start setup</Button>
          </div>
        ) : (
          <ol className="space-y-7">
            <li>
              <h3 className="text-[15px] font-semibold">1. Install an authenticator app</h3>
              <p className="mt-1 text-[14px] text-ink-muted">Google Authenticator or Microsoft Authenticator, from the App Store or Play Store.</p>
            </li>
            <li>
              <h3 className="text-[15px] font-semibold">2. Scan this QR code with the app</h3>
              <p className="mt-1 text-[14px] text-ink-muted">In the app, tap <b>+</b> then <b>Scan a QR code</b>.</p>
              <div className="mt-3 flex flex-col gap-4 sm:flex-row sm:items-center">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={setup.qr} alt="QR code for your authenticator app" className="size-44 rounded-xl border border-line bg-white p-1" />
                <div className="text-[13px] text-ink-muted">
                  Can&apos;t scan? Choose <b>Enter a setup key</b> and type:
                  <div className="mt-2 flex items-center gap-2">
                    <code className="rounded-lg bg-canvas px-3 py-2 font-mono text-[14px] text-ink">{setup.secret}</code>
                    <Button size="sm" variant="ghost" aria-label="Copy setup key" onClick={() => { navigator.clipboard?.writeText(setup.secret.replace(/ /g, "")); toast("success", "Copied"); }}><Copy /></Button>
                  </div>
                </div>
              </div>
            </li>
            <li>
              <h3 className="text-[15px] font-semibold">3. Enter the 6-digit code the app shows</h3>
              <form onSubmit={enable} className="mt-3 flex max-w-sm flex-col gap-3">
                <Input autoFocus required inputMode="numeric" autoComplete="one-time-code" maxLength={7} placeholder="123 456" aria-label="6-digit code"
                  value={code} onChange={(e) => setCode(e.target.value)} className="text-center text-[18px] tracking-[0.3em]" />
                <ErrorNote error={err} />
                <Button type="submit" loading={busy}><Check />Turn on two-step sign-in</Button>
              </form>
            </li>
          </ol>
        )}
        {!setup && <div className="mt-4"><ErrorNote error={err} /></div>}
      </Card>
    </>
  );
}
