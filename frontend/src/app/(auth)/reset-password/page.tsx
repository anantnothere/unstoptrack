"use client";
import { Suspense } from "react";
import { SetPasswordForm } from "@/components/set-password";

export default function ResetPage() {
  return <Suspense><SetPasswordForm title="Choose a new password" intro="Reset links expire after one hour." /></Suspense>;
}
