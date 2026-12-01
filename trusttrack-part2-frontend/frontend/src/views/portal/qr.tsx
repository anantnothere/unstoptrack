"use client";
import { Download, QrCode } from "lucide-react";
import { useApi } from "@/lib/api";
import { fmtNum } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CopyButton, EmptyState } from "@/components/ui/misc";

export default function QrCodes() {
  const { data } = useApi<any>("/api/portal/links");
  const qrs = (data?.items || []).filter((l: any) => l.channel === "qr");
  return (
    <>
      <PageHeader title="QR Codes" description="Print or share these for offline promotion. Scans go through TrustTrack and are attributed to you, tracked separately from link clicks." />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {qrs.map((l: any) => (
          <Card key={l.id} className="p-5 text-center">
            <h3 className="truncate text-[14px] font-semibold text-navy">{l.campaign_name}</h3>
            <p className="text-[11px] text-ink-faint">{l.campaign_code} · {fmtNum(l.clicks)} scans</p>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/api/portal/links/${l.id}/qr.svg`} alt={`QR code for ${l.campaign_name}`} className="mx-auto my-4 size-48 rounded-lg border border-line" />
            <code className="block truncate text-[11px] text-ink-muted">{l.url}</code>
            <div className="mt-3 flex justify-center gap-2">
              <Button size="sm" asChild><a href={`/api/portal/links/${l.id}/qr.png?download=true`}><Download />PNG</a></Button>
              <Button size="sm" variant="outline" asChild><a href={`/api/portal/links/${l.id}/qr.svg?download=true`}><Download />SVG</a></Button>
              <CopyButton value={l.url} label="URL" />
            </div>
          </Card>
        ))}
        {data && !qrs.length && <Card className="sm:col-span-2 xl:col-span-3"><EmptyState icon={<QrCode />} title="No QR codes yet">Generate a referral link for an approved campaign and its QR code appears here.</EmptyState></Card>}
      </div>
    </>
  );
}
