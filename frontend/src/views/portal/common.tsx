"use client";
import { usePathname } from "next/navigation";
export function useBase() {
  const p = usePathname();
  return p.startsWith("/agency") ? "/agency" : "/partner";
}
