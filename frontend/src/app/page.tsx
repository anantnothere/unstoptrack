"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { homeFor, type Me } from "@/components/app-shell";
import { Spinner } from "@/components/ui/misc";

export default function Home() {
  const router = useRouter();
  useEffect(() => {
    api<Me>("/api/auth/me").then((me) => router.replace(homeFor(me.role))).catch(() => router.replace("/login"));
  }, [router]);
  return <div className="grid min-h-screen place-items-center"><Spinner /></div>;
}
