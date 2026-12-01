"use client";
import * as React from "react";
import { Check, Copy } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "./button";

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-md bg-line/70", className)} />;
}

export function Spinner({ className }: { className?: string }) {
  return <span className={cn("inline-block size-4 animate-spin rounded-full border-2 border-navy/30 border-t-navy", className)} />;
}

export function EmptyState({ icon, title, children, action }: { icon?: React.ReactNode; title: string; children?: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      {icon && <div className="mb-3 rounded-full bg-navy-soft p-3 text-navy [&_svg]:size-5">{icon}</div>}
      <p className="text-sm font-semibold text-ink">{title}</p>
      {children && <p className="mt-1 max-w-sm text-xs text-ink-muted">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function CopyButton({ value, label = "Copy", size = "sm", variant = "outline" }: { value: string; label?: string; size?: "sm" | "md"; variant?: "outline" | "primary" | "ghost" }) {
  const [done, setDone] = React.useState(false);
  return (
    <Button type="button" size={size} variant={variant} onClick={async () => {
      try { await navigator.clipboard.writeText(value); } catch {
        const t = document.createElement("textarea"); t.value = value; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove();
      }
      setDone(true); setTimeout(() => setDone(false), 1500);
    }}>
      {done ? <Check /> : <Copy />}{done ? "Copied" : label}
    </Button>
  );
}

export function CodeBlock({ code, className, label = "HTML" }: { code: string; className?: string; label?: string }) {
  const [done, setDone] = React.useState(false);
  return (
    <div className={cn("overflow-hidden rounded-lg border border-[#1C2B44] bg-[#0F1B2D] text-[12px] text-[#D7E3F4]", className)}>
      <div className="flex items-center justify-between border-b border-white/10 px-3 py-1.5 text-[11px] text-white/50">
        <span className="uppercase tracking-wider">{label}</span>
        <button type="button" className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-white/70 hover:bg-white/10 hover:text-white"
          onClick={async () => { try { await navigator.clipboard.writeText(code); } catch {} setDone(true); setTimeout(() => setDone(false), 1500); }}>
          {done ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}{done ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="overflow-x-auto p-4 font-mono leading-relaxed"><code>{code}</code></pre>
    </div>
  );
}

export function ErrorNote({ error }: { error?: unknown }) {
  if (!error) return null;
  const msg = error instanceof Error ? error.message : String(error);
  return <div className="rounded-lg border border-danger/20 bg-danger-soft px-3 py-2 text-xs text-danger">{msg}</div>;
}
