"use client";
import useSWR, { SWRConfiguration } from "swr";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((x) => (x && typeof x === "object" && "msg" in x ? String(x.msg).replace(/^Value error, /, "") : String(x))).join("; ");
  }
  return `Request failed (${status})`;
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  const method = (init.method || (init.json !== undefined ? "POST" : "GET")).toUpperCase();
  if (method !== "GET") headers["x-tt-csrf"] = "1"; // CSRF guard checked by the backend
  let body = init.body;
  if (init.json !== undefined) {
    headers["content-type"] = "application/json";
    body = JSON.stringify(init.json);
  }
  let res = await fetch(path, { ...init, method, headers, body, credentials: "same-origin" });
  if (res.status === 428 && typeof window !== "undefined") {
    // Support-mode impersonation: sensitive actions need explicit confirmation from the admin
    const j = await res.clone().json().catch(() => ({}));
    const msg = String(j.detail || "").replace(/^confirmation_required:\s*/, "");
    if (window.confirm(msg || "Confirm this action on the partner's behalf?")) {
      res = await fetch(path, { ...init, method, headers: { ...headers, "x-tt-confirm": "1" }, body, credentials: "same-origin" });
    }
  }
  const ct = res.headers.get("content-type") || "";
  const data = ct.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    if (res.status === 403 && typeof window !== "undefined" && String((data as any)?.detail || "").startsWith("two_factor_setup_required")
        && window.location.pathname !== "/admin/security") {
      window.location.href = "/admin/security";
    }
    if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/api/auth/")) {
      window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
    }
    throw new ApiError(res.status, errorMessage(data, res.status));
  }
  return data as T;
}

export const fetcher = (path: string) => api(path);

const DEFAULT_REFRESH = Number(process.env.NEXT_PUBLIC_REFRESH_MS || 10000);

/** Polls persisted backend state. `live` enables background refresh for dashboards. */
export function useApi<T = any>(path: string | null, opts: SWRConfiguration & { live?: boolean } = {}) {
  const { live, ...rest } = opts;
  return useSWR<T>(path, (p: string) => api<T>(p), {
    revalidateOnFocus: true,
    refreshInterval: live ? DEFAULT_REFRESH : 0,
    keepPreviousData: true,
    ...rest,
  });
}

export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const u = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") u.set(k, String(v));
  });
  const s = u.toString();
  return s ? `?${s}` : "";
}
