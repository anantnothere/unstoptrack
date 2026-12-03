import { cn, titleCase } from "@/lib/utils";

const tones = {
  neutral: "bg-canvas text-ink-muted border-line",
  navy: "bg-navy-soft text-navy border-navy/15",
  brand: "bg-brand-soft text-[#8A6100] border-brand/30",
  teal: "bg-teal-soft text-teal border-teal/20",
  success: "bg-success-soft text-success border-success/20",
  warning: "bg-warning-soft text-warning border-warning/20",
  danger: "bg-danger-soft text-danger border-danger/20",
} as const;
export type Tone = keyof typeof tones;

export function Badge({ tone = "neutral", children, className, dot }: { tone?: Tone; children: React.ReactNode; className?: string; dot?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium leading-4", tones[tone], className)}>
      {dot && <span className="size-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

const STATUS_TONE: Record<string, Tone> = {
  active: "success", approved: "success", paid: "success", valid: "success", accepted: "success", verified: "success",
  legitimate: "success", completed: "success",
  pending: "warning", applied: "brand", under_review: "brand", invited: "brand", processing: "brand", investigating: "brand",
  draft: "neutral", ended: "neutral", archived: "neutral", withdrawn: "neutral", closed: "neutral", visible: "navy",
  not_verified: "neutral", test_received: "teal",
  rejected: "danger", suspended: "danger", reversed: "danger", failed: "danger", confirmed_fraud: "danger", bot: "danger",
  paused: "warning", open: "warning", receiving_errors: "warning", declined: "neutral", removed: "neutral",
  low: "success", medium: "warning", high: "danger", critical: "danger",
};

export function StatusBadge({ status, label }: { status?: string | null; label?: string }) {
  if (!status) return <span className="text-ink-faint">—</span>;
  return <Badge tone={STATUS_TONE[status] || "neutral"} dot>{label || titleCase(status)}</Badge>;
}

export function RiskBadge({ score, level }: { score: number; level: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="w-7 text-right font-mono text-xs tabular">{score}</span>
      <StatusBadge status={level} />
    </span>
  );
}
