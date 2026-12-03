"use client";
import { Link2, MousePointerClick, QrCode } from "lucide-react";
import { useApi } from "@/lib/api";
import { fmtNum } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/misc";
import { ShareButtons } from "./share";

export default function Links() {
  const { data } = useApi<any>("/api/portal/links", { live: true });
  const items: any[] = data?.items || [];
  return (
    <>
      <PageHeader title="Your links" description="Each link is yours alone. Anyone who joins through it is credited to you." />
      {data && !items.length ? (
        <Card><EmptyState icon={<Link2 />} title="No links yet">Join a campaign and your link appears here, ready to share.</EmptyState></Card>
      ) : (
        <Card className="divide-y divide-line/70">
          {items.map((l) => (
            <div key={l.id} className="flex flex-col gap-3 px-5 py-4 md:flex-row md:items-center md:gap-6">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="truncate text-[15px] font-semibold">{l.campaign_name}</span>
                  <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-canvas px-2 py-0.5 text-[11px] text-ink-muted">
                    {l.channel === "qr" ? <><QrCode className="size-3" />For QR code</> : <><Link2 className="size-3" />For sharing</>}
                  </span>
                  {!l.can_promote && <span className="shrink-0 rounded-full bg-warning-soft px-2 py-0.5 text-[11px] text-warning">Paused</span>}
                </div>
                <div className="mt-1 truncate text-[13px] text-ink-muted">{l.url}</div>
              </div>
              <div className="flex shrink-0 items-center gap-1.5 text-[13px] text-ink-muted md:w-28 md:justify-end">
                <MousePointerClick className="size-4 text-ink-faint" /><b className="font-semibold text-ink tabular">{fmtNum(l.clicks)}</b> clicks
              </div>
              <div className="shrink-0"><ShareButtons url={l.url} campaign={l.campaign_name} size="sm" /></div>
            </div>
          ))}
        </Card>
      )}
    </>
  );
}
