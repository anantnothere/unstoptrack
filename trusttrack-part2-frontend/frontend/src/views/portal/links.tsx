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

export default function Links() {
  const { data } = useApi<any>("/api/portal/links", { live: true });
  const share = async (url: string, title: string) => {
    if (navigator.share) { try { await navigator.share({ title, url }); } catch {} } else { await navigator.clipboard.writeText(url); }
  };
  return (
    <>
      <PageHeader title="Referral Links" description="Each link is unique to you and the campaign. QR links are tracked separately so you can compare offline vs online." />
      <Card>
        <Table><THead><tr><TH>Campaign</TH><TH>Channel</TH><TH>Your URL</TH><TH className="text-right">Clicks</TH><TH>Status</TH><TH>Created</TH><TH /></tr></THead><tbody>
          {data?.items.map((l: any) => (
            <TR key={l.id}><TD className="font-medium">{l.campaign_name}</TD><TD><Badge tone={l.channel === "qr" ? "teal" : "navy"}>{l.channel === "qr" ? "QR" : "Link"}</Badge></TD>
              <TD><code className="text-[12px]">{l.url}</code></TD><TD className="text-right tabular">{fmtNum(l.clicks)}</TD>
              <TD><StatusBadge status={l.can_promote ? "active" : "paused"} label={l.can_promote ? "Live" : "Inactive"} /></TD><TD className="text-ink-muted">{fmtDate(l.created_at)}</TD>
              <TD><div className="flex justify-end gap-1"><CopyButton value={l.url} /><Button size="sm" variant="ghost" onClick={() => share(l.url, l.campaign_name)}><Share2 />Share</Button></div></TD></TR>
          ))}
          {data && !data.items.length && <EmptyRow cols={7}><EmptyState icon={<Link2 />} title="No links yet">Generate links from My Campaigns once you are approved.</EmptyState></EmptyRow>}
        </tbody></Table>
      </Card>
    </>
  );
}
