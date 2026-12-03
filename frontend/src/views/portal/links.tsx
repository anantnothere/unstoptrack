"use client";
import { Link2, Share2 } from "lucide-react";
import { useApi } from "@/lib/api";
import { fmtDate, fmtNum } from "@/lib/utils";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { CopyButton, EmptyState } from "@/components/ui/misc";
import { EmptyRow, Table, TD, TH, THead, TR } from "@/components/ui/table";
import { ShareButtons } from "./share";

export default function Links() {
  const { data } = useApi<any>("/api/portal/links", { live: true });
  return (
    <>
      <PageHeader title="Referral Links" description="Each link is yours alone. QR links are counted separately, so you can see whether posters or chats work better." />
      <Card>
        <Table><THead><tr><TH>Campaign</TH><TH>Channel</TH><TH>Your URL</TH><TH className="text-right">Clicks</TH><TH>Status</TH><TH>Created</TH><TH /></tr></THead><tbody>
          {data?.items.map((l: any) => (
            <TR key={l.id}><TD className="font-medium">{l.campaign_name}</TD><TD><Badge tone={l.channel === "qr" ? "teal" : "navy"}>{l.channel === "qr" ? "QR" : "Link"}</Badge></TD>
              <TD><code className="text-[12px]">{l.url}</code></TD><TD className="text-right tabular">{fmtNum(l.clicks)}</TD>
              <TD><StatusBadge status={l.can_promote ? "active" : "paused"} label={l.can_promote ? "Live" : "Inactive"} /></TD><TD className="text-ink-muted">{fmtDate(l.created_at)}</TD>
              <TD><div className="flex justify-end"><ShareButtons url={l.url} campaign={l.campaign_name} size="sm" /></div></TD></TR>
          ))}
          {data && !data.items.length && <EmptyRow cols={7}><EmptyState icon={<Link2 />} title="No links yet">Generate links from My Campaigns once you are approved.</EmptyState></EmptyRow>}
        </tbody></Table>
      </Card>
    </>
  );
}
