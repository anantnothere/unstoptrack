"use client";
import { useState } from "react";
import { Check, Copy, Download, QrCode } from "lucide-react";
import { cn } from "@/lib/utils";
import { Dialog } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";

export function shareMessage(campaign: string, url: string) {
  return `I'm taking part in ${campaign} on Unstop – register through my link: ${url}`;
}

const WhatsApp = (p: { className?: string }) => (
  <svg viewBox="0 0 24 24" className={p.className} aria-hidden fill="currentColor"><path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2Zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8s-.4-.1-.6.1-.7.8-.8 1-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.3-.4.2-.4.7-1.4.1-.2 0-.3 0-.5l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.8 11.9 11.9 0 0 0 4.6 4c1.7.7 2.3.8 3.2.6a2.7 2.7 0 0 0 1.8-1.3 2.2 2.2 0 0 0 .2-1.3c-.1-.1-.3-.2-.5-.3Z" /></svg>
);
const LinkedIn = (p: { className?: string }) => (
  <svg viewBox="0 0 24 24" className={p.className} aria-hidden fill="currentColor"><path d="M20.4 20.5h-3.6v-5.6c0-1.3 0-3-1.8-3s-2.1 1.4-2.1 2.9v5.7H9.3V9h3.4v1.6c.5-.9 1.7-1.8 3.4-1.8 3.6 0 4.3 2.4 4.3 5.5v6.2ZM5.3 7.4a2.1 2.1 0 1 1 0-4.2 2.1 2.1 0 0 1 0 4.2Zm1.8 13.1H3.5V9h3.6v11.5ZM22.2 0H1.8C.8 0 0 .8 0 1.7v20.6c0 .9.8 1.7 1.8 1.7h20.4c1 0 1.8-.8 1.8-1.7V1.7C24 .8 23.2 0 22.2 0Z" /></svg>
);
const Telegram = (p: { className?: string }) => (
  <svg viewBox="0 0 24 24" className={p.className} aria-hidden fill="currentColor"><path d="M21.9 4.3 18.7 19.4c-.2 1.1-.9 1.3-1.8.8l-4.9-3.6-2.4 2.3c-.3.3-.5.5-1 .5l.3-5 9.1-8.2c.4-.4-.1-.6-.6-.2L6.2 13l-4.8-1.5c-1-.3-1.1-1 .2-1.5L20.4 2.9c.9-.3 1.7.2 1.5 1.4Z" /></svg>
);

/** Copy + WhatsApp / LinkedIn / Telegram + QR. `tone` adapts it to navy or white surfaces. */
export function ShareButtons({ url, campaign, qrLinkId, tone = "light", size = "md" }: {
  url: string; campaign: string; qrLinkId?: number; tone?: "light" | "dark"; size?: "sm" | "md";
}) {
  const [copied, setCopied] = useState(false);
  const [qr, setQr] = useState(false);
  const msg = encodeURIComponent(shareMessage(campaign, url));
  const targets = [
    { label: "WhatsApp", Icon: WhatsApp, href: `https://wa.me/?text=${msg}` },
    { label: "LinkedIn", Icon: LinkedIn, href: `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(url)}` },
    { label: "Telegram", Icon: Telegram, href: `https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(`Register for ${campaign} on Unstop`)}` },
  ];
  const ghost = tone === "dark"
    ? "border-white/20 bg-white/10 text-white hover:bg-white/20"
    : "border-line bg-surface text-ink hover:bg-canvas";
  const h = size === "sm" ? "h-8 px-2.5 text-[12px]" : "h-10 px-3.5 text-[13px]";
  const icon = size === "sm" ? "h-8 w-8 justify-center text-[12px]" : "h-10 w-10 justify-center text-[13px] sm:w-auto sm:px-3.5";
  async function copy() {
    try { await navigator.clipboard.writeText(url); } catch {
      const t = document.createElement("textarea"); t.value = url; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove();
    }
    setCopied(true); setTimeout(() => setCopied(false), 1600);
  }
  return (
    <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
      <button type="button" onClick={copy} aria-live="polite"
        className={cn("inline-flex items-center gap-1.5 rounded-full bg-brand font-semibold text-ink transition-colors hover:bg-brand-hover", h)}>
        {copied ? <Check className="size-4" /> : <Copy className="size-4" />}{copied ? "Copied" : "Copy link"}
      </button>
      {targets.map(({ label, Icon, href }) => (
        <a key={label} href={href} target="_blank" rel="noopener noreferrer" aria-label={`Share on ${label}`}
          className={cn("inline-flex items-center gap-1.5 rounded-full border font-medium transition-colors", ghost, icon)}>
          <Icon className="size-4" /><span className={size === "sm" ? "sr-only" : "hidden sm:inline"}>{label}</span>
        </a>
      ))}
      {qrLinkId && (
        <button type="button" onClick={() => setQr(true)} aria-label="Show QR code"
          className={cn("inline-flex items-center gap-1.5 rounded-full border font-medium transition-colors", ghost, icon)}>
          <QrCode className="size-4" /><span className={size === "sm" ? "sr-only" : "hidden sm:inline"}>QR code</span>
        </button>
      )}
      {qrLinkId && (
        <Dialog open={qr} onOpenChange={setQr} title={`QR code for ${campaign}`} description="Scans are tracked separately from link clicks, so you can see what works offline.">
          <div className="flex flex-col items-center gap-4">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/api/portal/links/${qrLinkId}/qr.svg`} alt={`QR code for ${campaign}`} className="size-60 rounded-xl border border-line" />
            <div className="flex gap-2">
              <Button asChild size="sm"><a href={`/api/portal/links/${qrLinkId}/qr.png?download=true`}><Download />PNG for print</a></Button>
              <Button asChild size="sm" variant="outline"><a href={`/api/portal/links/${qrLinkId}/qr.svg?download=true`}><Download />SVG</a></Button>
            </div>
          </div>
        </Dialog>
      )}
    </div>
  );
}
