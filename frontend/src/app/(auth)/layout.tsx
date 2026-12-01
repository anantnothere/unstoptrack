import { Logo, NetworkGraphic } from "@/components/network";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <div className="relative hidden overflow-hidden bg-navy p-10 text-white lg:flex lg:flex-col">
        <Logo dark />
        <NetworkGraphic tone="dark" className="absolute right-[-60px] top-24 w-[620px] opacity-90" />
        <div className="relative mt-auto max-w-md">
          <div className="mb-3 inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-[11px] uppercase tracking-wider text-white/80">
            <span className="size-1.5 rounded-full bg-brand" />Partner network intelligence
          </div>
          <h2 className="text-[28px] font-semibold leading-tight">Every referral, attributed.<br />Every partner, accountable.</h2>
          <p className="mt-3 text-sm text-white/70">Campaigns, referral links, QR codes, first-party conversion pixels and admin-only fraud intelligence in one platform.</p>
        </div>
      </div>
      <div className="flex items-center justify-center bg-canvas px-4 py-10">
        <div className="w-full max-w-[420px]">
          <div className="mb-6 lg:hidden"><Logo /></div>
          {children}
        </div>
      </div>
    </div>
  );
}
