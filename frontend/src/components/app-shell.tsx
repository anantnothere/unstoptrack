"use client";
import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3, Briefcase, Eye, Building2, ClipboardCheck, Coins, FileBarChart, Gauge, Link2, LogOut, Megaphone, Menu,
  MousePointerClick, QrCode, Radar, Settings, ShieldAlert, Store, Target, User as UserIcon, UserCog, Users, Wallet, X, Home, Share2, ChevronDown, ShieldCheck,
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
  permissions?: string[]; impersonation?: Impersonation; two_factor?: { enabled: boolean; required: boolean };
  partner?: { id: number; partner_code: string; kind: string; partner_type: string };
  agency?: { id: number; agency_code: string; name: string; status: string };
};

type NavItem = { href: string; label: string; icon: React.ComponentType<{ className?: string }> };

const ADMIN_NAV: NavItem[] = [
  { href: "/admin", label: "Overview", icon: Gauge },
  { href: "/admin/campaigns", label: "Campaign Management", icon: Megaphone },
  { href: "/admin/partners", label: "Partner Management", icon: Users },
  { href: "/admin/mini-admins", label: "Mini admins", icon: UserCog },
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
    (area === "admin" && (me.role === "super_admin" || (me.role === "mini_admin" && (pathname.startsWith("/admin/partners") || pathname === "/admin/security")))) ||
    (area === "partner" && me.role === "partner") ||
    (area === "agency" && (me.role === "agency" || me.role === "agency_member"))
  );

  // admins who still have to set up two-step sign-in can only open the Security page
  const needs2fa = !!(me?.two_factor?.required && !me.two_factor.enabled && !me.impersonation);
  React.useEffect(() => {
    if (error) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    else if (me && !allowed) router.replace(homeFor(me.role));
    else if (needs2fa && pathname !== "/admin/security") router.replace("/admin/security");
  }, [error, me, allowed, router, pathname, needs2fa]);
  React.useEffect(() => setOpen(false), [pathname]);

  if (isLoading || !me || !allowed || (needs2fa && pathname !== "/admin/security")) {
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

  const initials = me.name.split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  if (area === "partner") {
    return (
      <MeContext.Provider value={me}>
        {me.impersonation && <ImpersonationBanner me={me} />}
        <PartnerChrome me={me} initials={initials} logout={logout} sticky={!me.impersonation}>{children}</PartnerChrome>
      </MeContext.Provider>
    );
  }
  const sidebar = (
    <aside className="flex h-full w-[240px] flex-col border-r border-line bg-surface">
      <div className="flex items-center justify-between px-5 pb-5 pt-6">
        <Logo compact />
        <button className="rounded p-1 text-ink-muted lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu"><X className="size-4" /></button>
      </div>
      <div className="mb-1 px-6 text-[11px] font-medium text-ink-faint">{subtitle}</div>
      <nav className="flex-1 space-y-px overflow-y-auto px-3 pb-4">
        {nav.map((it) => {
          const active = it.href === `/${area}` ? pathname === it.href : pathname === it.href || pathname.startsWith(it.href + "/");
          const Icon = it.icon;
          return (
            <Link key={it.href} href={it.href} aria-current={active ? "page" : undefined}
              className={cn("relative flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] transition-colors",
                active ? "bg-navy-soft/70 font-semibold text-navy" : "text-ink-muted hover:bg-canvas hover:text-ink")}>
              {active && <span aria-hidden className="absolute -left-3 top-1.5 bottom-1.5 w-[3px] rounded-r-full bg-brand" />}
              <Icon className={cn("size-[17px]", active ? "text-navy" : "text-ink-faint")} />
              <span className="truncate">{it.label}</span>
            </Link>
          );
        })}
      </nav>
      <div className="flex items-center gap-3 border-t border-line px-5 py-4">
        <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-full bg-navy text-[12px] font-semibold text-white">{initials}</span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] font-medium text-ink">{me.name}</div>
          <div className="truncate text-[11px] text-ink-faint">{me.public_id}</div>
        </div>
        {area === "admin" && <Link href="/admin/security" title="Security" aria-label="Security" className={cn("rounded-md p-1.5 hover:bg-canvas hover:text-ink", pathname === "/admin/security" ? "text-navy" : "text-ink-faint")}><ShieldCheck className="size-4" /></Link>}
        <button onClick={logout} title="Sign out" aria-label="Sign out" className="rounded-md p-1.5 text-ink-faint hover:bg-canvas hover:text-ink"><LogOut className="size-4" /></button>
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
          <main className="mx-auto w-full max-w-[1280px] px-4 py-7 md:px-10 md:py-9">{children}</main>
        </div>
      </div>
    </MeContext.Provider>
  );
}


/* ------------------------------------------------------------------ partner layout
   Five destinations instead of nine links. Top bar on desktop, bottom tab bar on phones;
   related pages sit together as sub-tabs inside a section. */
type Section = { label: string; href: string; icon: React.ComponentType<{ className?: string }>; tabs?: [string, string][] };
const PARTNER_SECTIONS: Section[] = [
  { label: "Home", href: "/partner", icon: Home },
  { label: "Campaigns", href: "/partner/campaigns", icon: Briefcase, tabs: [["/partner/campaigns", "My campaigns"], ["/partner/marketplace", "Find campaigns"]] },
  { label: "Share", href: "/partner/links", icon: Share2, tabs: [["/partner/links", "Links"], ["/partner/qr", "QR codes"]] },
  { label: "Earnings", href: "/partner/earnings", icon: Wallet, tabs: [["/partner/earnings", "Summary"], ["/partner/performance", "Performance"], ["/partner/payouts", "Payouts"]] },
  { label: "Profile", href: "/partner/profile", icon: UserIcon },
];
const under = (path: string, href: string) => path === href || path.startsWith(href + "/");
function sectionFor(path: string) {
  return PARTNER_SECTIONS.find((s) => s.href !== "/partner" && (under(path, s.href) || s.tabs?.some(([h]) => under(path, h))))
    || PARTNER_SECTIONS[0];
}

function PartnerChrome({ me, initials, logout, sticky, children }: { me: Me; initials: string; logout: () => void; sticky: boolean; children: React.ReactNode }) {
  const pathname = usePathname();
  const current = sectionFor(pathname);
  const [menu, setMenu] = React.useState(false);
  React.useEffect(() => setMenu(false), [pathname]);
  const tabs = current.tabs;
  return (
    <div className="min-h-screen bg-canvas">
      <header className={cn("z-30 border-b border-line bg-surface/95 backdrop-blur print:hidden", sticky && "sticky top-0")}>
        <div className="mx-auto flex h-16 max-w-[1080px] items-center gap-8 px-4 md:px-8">
          <Link href="/partner" aria-label="Home"><Logo compact /></Link>
          <nav aria-label="Main" className="hidden h-full flex-1 items-stretch gap-1 md:flex">
            {PARTNER_SECTIONS.filter((s) => s.label !== "Profile").map((s) => {
              const active = s === current;
              return (
                <Link key={s.href} href={s.href} aria-current={active ? "page" : undefined}
                  className={cn("relative flex items-center px-3 text-[14px] transition-colors", active ? "font-semibold text-ink" : "text-ink-muted hover:text-ink")}>
                  {s.label}
                  {active && <span aria-hidden className="absolute inset-x-3 bottom-0 h-[3px] rounded-t-full bg-brand" />}
                </Link>
              );
            })}
          </nav>
          <div className="relative ml-auto">
            <button onClick={() => setMenu(!menu)} aria-expanded={menu} aria-haspopup="menu"
              className="flex items-center gap-2 rounded-full py-1 pl-1 pr-2 hover:bg-canvas">
              <span className="grid size-8 place-items-center rounded-full bg-navy text-[12px] font-semibold text-white">{initials}</span>
              <span className="hidden text-[13px] font-medium md:inline">{me.name.split(" ")[0]}</span>
              <ChevronDown className="hidden size-4 text-ink-faint md:block" />
            </button>
            {menu && (<>
              <div className="fixed inset-0 z-40" onClick={() => setMenu(false)} />
              <div role="menu" className="absolute right-0 top-12 z-50 w-60 overflow-hidden rounded-xl border border-line bg-surface shadow-[var(--shadow-pop)]">
                <div className="border-b border-line px-4 py-3">
                  <div className="truncate text-[14px] font-semibold">{me.name}</div>
                  <div className="truncate text-[12px] text-ink-faint">{me.email}</div>
                  <div className="mt-0.5 text-[12px] text-ink-faint">Partner ID {me.public_id}</div>
                </div>
                <Link role="menuitem" href="/partner/profile" className="flex items-center gap-2.5 px-4 py-2.5 text-[14px] hover:bg-canvas"><UserIcon className="size-4 text-ink-faint" />Profile & payout details</Link>
                <button role="menuitem" onClick={logout} className="flex w-full items-center gap-2.5 px-4 py-2.5 text-[14px] hover:bg-canvas"><LogOut className="size-4 text-ink-faint" />Sign out</button>
              </div>
            </>)}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1080px] px-4 pb-28 pt-7 md:px-8 md:pb-16 md:pt-10">
        {tabs && (
          <div role="tablist" aria-label={current.label} className="mb-7 inline-flex max-w-full overflow-x-auto rounded-full bg-line/60 p-1 print:hidden">
            {tabs.map(([href, label]) => {
              const active = under(pathname, href);
              return (
                <Link key={href} href={href} role="tab" aria-selected={active}
                  className={cn("whitespace-nowrap rounded-full px-4 py-1.5 text-[13px] transition-colors",
                    active ? "bg-surface font-semibold text-ink shadow-[0_1px_2px_rgba(16,24,40,0.08)]" : "text-ink-muted hover:text-ink")}>{label}</Link>
              );
            })}
          </div>
        )}
        {children}
      </main>

      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden print:hidden">
        <div className="grid grid-cols-5">
          {PARTNER_SECTIONS.map((s) => {
            const active = s === current; const Icon = s.icon;
            return (
              <Link key={s.href} href={s.href} aria-current={active ? "page" : undefined}
                className={cn("flex flex-col items-center gap-1 py-2.5 text-[11px]", active ? "font-semibold text-navy" : "text-ink-faint")}>
                <span className={cn("grid h-7 w-12 place-items-center rounded-full transition-colors", active && "bg-brand-soft")}><Icon className="size-[19px]" /></span>
                {s.label}
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
