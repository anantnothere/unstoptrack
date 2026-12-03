import { cn } from "@/lib/utils";
import { Skeleton } from "./ui/misc";

/** A single figure. Inside <KpiGrid> tiles share one surface separated by hairlines.
 *  `icon` and `accent` are accepted for compatibility but intentionally not drawn: numbers carry the page. */
export function Kpi({ label, value, hint, accent, loading }: {
  label: string; value: React.ReactNode; hint?: React.ReactNode; icon?: React.ReactNode; accent?: "brand" | "danger" | "success"; loading?: boolean;
}) {
  return (
    <div className="bg-surface px-5 py-4">
      <div className="truncate text-[12px] text-ink-muted">{label}</div>
      <div className={cn("mt-1.5 text-[22px] font-semibold leading-tight tracking-tight tabular",
        accent === "danger" ? "text-danger" : accent === "success" ? "text-success" : "text-ink")}>
        {loading ? <Skeleton className="h-7 w-20" /> : value}
      </div>
      {hint && <div className="mt-1 truncate text-[11px] text-ink-faint">{hint}</div>}
    </div>
  );
}

export function KpiGrid({ children, cols = 4 }: { children: React.ReactNode; cols?: 3 | 4 | 5 | 6 }) {
  const c = { 3: "lg:grid-cols-3", 4: "lg:grid-cols-4", 5: "lg:grid-cols-5", 6: "lg:grid-cols-6" }[cols];
  return <div className={cn("grid grid-cols-2 gap-px overflow-hidden rounded-[var(--radius-card)] border border-line bg-line md:grid-cols-3", c)}>{children}</div>;
}
