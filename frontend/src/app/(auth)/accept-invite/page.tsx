"use client";
import { Suspense } from "react";
import { SetPasswordForm } from "@/components/set-password";

export default function AcceptInvitePage() {
  return <Suspense><SetPasswordForm title="Join your agency on TrustTrack" intro="Set a password to activate your agency member account." /></Suspense>;
}
