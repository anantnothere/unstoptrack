import { Logo } from "@/components/network";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <div className="relative hidden overflow-hidden bg-navy p-12 text-white lg:flex lg:flex-col">
        <Logo dark />
        {/* the logo's circle, scaled up as a quiet backdrop */}
        <span aria-hidden className="absolute -right-40 top-1/2 size-[620px] -translate-y-1/2 rounded-full bg-white/[0.06]" />
        <span aria-hidden className="absolute -right-24 top-1/2 size-[380px] -translate-y-1/2 rounded-full border-[2px] border-brand/60" />
        <div className="relative mt-auto max-w-[30rem]">
          <h2 className="display text-[44px]">Share Unstop.<br />Get credit for every student you bring.</h2>
          <p className="mt-5 max-w-[26rem] text-[15px] leading-relaxed text-white/75">
            One link or QR code per campaign. Every signup and registration that comes through it is traced back to you,
            checked, and paid out.
          </p>
        </div>
      </div>
      <div className="flex items-center justify-center bg-canvas px-4 py-10">
        <div className="w-full max-w-[420px]">
          <div className="mb-8 lg:hidden"><Logo /></div>
          {children}
        </div>
      </div>
    </div>
  );
}
