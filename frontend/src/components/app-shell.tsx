"use client";
import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3, Briefcase, Eye, Building2, ClipboardCheck, Coins, FileBarChart, Gauge, Link2, LogOut, Megaphone, Menu,
  MousePointerClick, QrCode, Radar, Settings, ShieldAlert, Store, Target, User as UserIcon, Users, Wallet, X,
} from "lucide-react";
import { api, useApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Logo } from "./network";
import { Spinner } from "./ui/misc";

export type Impersonation = {
  session: string; mode: "view" | "manage"; expires_at: string; reason: string; partner_id: number; partner_code: string;
  admin: { name: string; email: string; public_id: string };
};

export type Me = {
  id: number; public_id: string; email: string; name: string; role: "super_admin" | "mini_admin" | "partner" | "agency" | "agency_member"; status: string;
  permissions?: string[]; impersonation?: Impersonation;
  partner?: { id: number; partner_code: string; kind: string; partner_type: string };
  agency?: { id: number; agency_code: string; name: string; status: string };
};

type NavItem = { href: string; label: string; icon: React.ComponentType<{ className?: string }> };

const ADMIN_NAV: NavItem[] = [
  { href: "/admin", label: "Overview", icon: Gauge },
  { href: "/admin/campaigns", label: "Campaign Management", icon: Megaphone },
  { href: "/admin/partners", label: "Partner Management", icon: Users },
  { href: "/admin/agencies", label: "Agencies", icon: Building2 },
  { href: "/admin/applications", label: "Applications", icon: ClipboardCheck },
  { href: "/admin/tracking", label: "Tracking & Pixels", icon: Radar },
  { href: "/admin/clicks", label: "Click Intelligence", icon: MousePointerClick },
  { href: "/admin/conversions", label: "Conversions", icon: Target },
  { href: "/admin/fraud", label: "Fraud Intelligence", icon: ShieldAlert },
  { href: "/admin/payouts", label: "Earnings & Payouts", icon: Wallet },
  { href: "/admin/reports", label: "Reports", icon: FileBarChart },
  { href: "/admin/settings", label: "Settings", icon: Settings },
];

function portalNav(base: string, role: Me["role"]): NavItem[] {
  const items: NavItem[] = [
    { href: base, label: "Overview", icon: Gauge },
    { href: `${base}/marketplace`, label: "Campaign Marketplace", icon: Store },
    { href: `${base}/campaigns`, label: "My Campaigns", icon: Briefcase },
    { href: `${base}/links`, label: "Referral Links", icon: Link2 },
    { href: `${base}/qr`, label: "QR Codes", icon: QrCode },
    { href: `${base}/performance`, label: "Performance", icon: BarChart3 },
    { href: `${base}/earnings`, label: "Earnings", icon: Coins },
    { href: `${base}/payouts`, label: "Payout History", icon: Wallet },
  ];
  if (role === "agency") items.splice(3, 0, { href: `${base}/members`, label: "Members", icon: Users });
  if (role === "agency_member") return items.filter((i) => !i.href.endsWith("/marketplace") && !i.href.endsWith("/payouts"))
    .concat({ href: `${base}/profile`, label: "Profile", icon: UserIcon });
  return items.concat({ href: `${base}/profile`, label: "Profile", icon: UserIcon });
}

export function homeFor(role?: string) {
  return role === "super_admin" ? "/admin" : role === "mini_admin" ? "/admin/partners"
    : role === "agency" || role === "agency_member" ? "/agency" : "/partner";
}

function ImpersonationBanner({ me }: { me: Me }) {
  const imp = me.impersonation!;
  const [busy, setBusy] = React.useState(false);
  const [left, setLeft] = React.useState("");
  React.useEffect(() => {
    const tick = () => {
      const s = Math.max(0, Math.floor((new Date(imp.expires_at).getTime() - Date.now()) / 1000));
      setLeft(`${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`);
      if (s === 0) window.location.reload(); // server ends the session; reload returns to admin
    };
    tick(); const t = setInterval(tick, 1000); return () => clearInterval(t);
  }, [imp.expires_at]);
  async function exit() {
    setBusy(true);
    const r = await api<{ redirect: string }>("/api/impersonation/end", { method: "POST" }).catch(() => ({ redirect: "/admin/partners" }));
    window.location.href = r.redirect;
  }
  return (
    <div role="alert" data-testid="impersonation-banner"
      className="sticky top-0 z-50 flex flex-wrap items-center gap-x-4 gap-y-1 border-b-2 border-ink bg-brand px-4 py-2 text-[13px] text-ink">
      <span className="flex items-center gap-1.5 font-bold tracking-wide"><Eye className="size-4" />YOU ARE VIEWING THIS ACCOUNT AS ADMIN</span>
      <span><b>{me.name}</b> · {me.email} · <span className="font-mono">{imp.partner_code}</span></span>
      <span className="text-ink/75">Admin: {imp.admin.name} ({imp.admin.public_id})</span>
      <span className="rounded bg-ink px-1.5 py-0.5 text-[11px] font-semibold uppercase text-brand">{imp.mode === "manage" ? "Support / Manage" : "View only"}</span>
      <span className="text-ink/75">Ends in {left}</span>
      <button onClick={exit} disabled={busy}
        className="ml-auto inline-flex items-center gap-1.5 rounded-md bg-ink px-3 py-1.5 text-[12px] font-semibold text-white hover:bg-navy-deep">
        <LogOut className="size-3.5" />Exit impersonation · Return to Admin Dashboard
      </button>
    </div>
  );
}

const MeContext = React.createContext<Me | null>(null);
export const useMe = () => React.useContext(MeContext)!;

export function AppShell({ area, children }: { area: "admin" | "partner" | "agency"; children: React.ReactNode }) {
  const { data: me, error, isLoading } = useApi<Me>("/api/auth/me", { shouldRetryOnError: false });
  const router = useRouter();
  const pathname = usePathname();
  const [open, setOpen] = React.useState(false);

  const allowed = me && (
    (area === "admin" && (me.role === "super_admin" || (me.role === "mini_admin" && pathname.startsWith("/admin/partners")))) ||
    (area === "partner" && me.role === "partner") ||
    (area === "agency" && (me.role === "agency" || me.role === "agency_member"))
  );

  React.useEffect(() => {
    if (error) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    else if (me && !allowed) router.replace(homeFor(me.role));
  }, [error, me, allowed, router, pathname]);
  React.useEffect(() => setOpen(false), [pathname]);

  if (isLoading || !me || !allowed) {
    return <div className="grid min-h-screen place-items-center"><Spinner /></div>;
  }

  const nav = area === "admin"
    ? (me.role === "mini_admin" ? ADMIN_NAV.filter((n) => n.href === "/admin/partners") : ADMIN_NAV)
    : portalNav(`/${area}`, me.role);
  const subtitle = area === "admin" ? (me.role === "mini_admin" ? "Mini Admin" : "Main Admin") : me.role === "agency" ? "Agency Console" : me.role === "agency_member" ? "Agency Member" : "Partner Hub";

  async function logout() {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    window.location.href = "/login";
  }

  const sidebar = (
    <aside className="relative flex h-full w-[248px] flex-col overflow-hidden bg-navy text-white">
      <span aria-hidden className="pointer-events-none absolute -bottom-24 -left-28 size-[300px] rounded-full border-[46px] border-white/[0.06]" />
      <div className="relative flex items-center justify-between px-5 pb-4 pt-5">
        <Logo dark />
        <button className="rounded p-1 text-white/70 lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu"><X className="size-4" /></button>
      </div>
      <div className="relative mx-5 mb-3 inline-flex w-fit items-center gap-1.5 rounded-full bg-white/10 px-2.5 py-1 text-[12px] font-medium text-white/80"><span className="size-1.5 rounded-full bg-brand" />{subtitle}</div>
      <nav className="relative flex-1 space-y-0.5 overflow-y-auto px-3 pb-4">
        {nav.map((it) => {
          const active = it.href === `/${area}` ? pathname === it.href : pathname === it.href || pathname.startsWith(it.href + "/");
          const Icon = it.icon;
          return (
            <Link key={it.href} href={it.href}
              className={cn("flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] transition-colors",
                active ? "bg-white text-navy font-semibold" : "text-white/78 hover:bg-white/8 hover:text-white")}>
              <Icon className={cn("size-4", active ? "text-navy" : "text-white/60")} />
              <span className="truncate">{it.label}</span>
              {active && <span className="ml-auto size-1.5 rounded-full bg-brand" />}
            </Link>
          );
        })}
      </nav>
      <div className="relative border-t border-white/10 bg-navy-deep px-4 py-3">
        <div className="truncate text-[13px] font-medium">{me.name}</div>
        <div className="truncate text-[11px] text-white/60">{me.public_id} · {me.email}</div>
        <button onClick={logout} className="mt-2 inline-flex items-center gap-1.5 text-[12px] text-white/70 hover:text-white"><LogOut className="size-3.5" />Sign out</button>
      </div>
    </aside>
  );

  return (
    <MeContext.Provider value={me}>
      {me.impersonation && <ImpersonationBanner me={me} />}
      <div className="flex min-h-screen">
        <div className={cn("sticky hidden lg:block print:!hidden", me.impersonation ? "top-[42px] h-[calc(100vh-42px)]" : "top-0 h-screen")}>{sidebar}</div>
        {open && (
          <div className="fixed inset-0 z-40 lg:hidden">
            <div className="absolute inset-0 bg-ink/40" onClick={() => setOpen(false)} />
            <div className="absolute inset-y-0 left-0">{sidebar}</div>
          </div>
        )}
        <div className="min-w-0 flex-1">
          <header className="sticky top-0 z-30 flex h-12 print:hidden items-center gap-3 border-b border-line bg-surface/90 px-4 backdrop-blur lg:hidden">
            <button onClick={() => setOpen(true)} aria-label="Open menu" className="rounded p-1 text-navy"><Menu className="size-5" /></button>
            <Logo />
          </header>
          <main className="mx-auto w-full max-w-[1320px] px-4 py-6 md:px-7">{children}</main>
        </div>
      </div>
    </MeContext.Provider>
  );
}
