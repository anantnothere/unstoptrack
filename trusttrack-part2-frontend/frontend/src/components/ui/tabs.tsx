"use client";
import { cn } from "@/lib/utils";

export function Tabs<T extends string>({ value, onChange, items, className }: {
  value: T; onChange: (v: T) => void; items: { value: T; label: React.ReactNode }[]; className?: string;
}) {
  return (
    <div className={cn("flex gap-1 border-b border-line", className)} role="tablist">
      {items.map((it) => (
        <button key={it.value} role="tab" aria-selected={value === it.value} onClick={() => onChange(it.value)}
          className={cn("-mb-px border-b-2 px-3 py-2 text-[13px] font-medium transition-colors",
            value === it.value ? "border-brand text-navy" : "border-transparent text-ink-muted hover:text-ink")}>
          {it.label}
        </button>
      ))}
    </div>
  );
}
