"use client";
import { useRouter } from "next/navigation";
import { PageHeader } from "@/components/page";
import { CampaignForm } from "@/views/admin/campaign-form";
import { useToast } from "@/components/ui/toast";

export default function NewCampaign() {
  const router = useRouter(); const toast = useToast();
  return (
    <>
      <PageHeader title="New campaign" description="Draft campaigns are invisible to partners until you set them Active." />
      <CampaignForm submitLabel="Create campaign" onSaved={(c) => { toast("success", "Campaign created"); router.push(`/admin/campaigns/${c.id}`); }} />
    </>
  );
}
