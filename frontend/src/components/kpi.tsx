import { cn } from "@/lib/utils";
import { Skeleton } from "./ui/misc";

export function Kpi({ label, value, hint, icon, accent, loading }: {
  label: string; value: React.ReactNode; hint?: React.ReactNode; icon?: React.ReactNode; accent?: "brand" | "danger" | "success"; loading?: boolean;
}) {
  return (
    <div className="relative overflow-hidden rounded-[var(--radius-card)] border border-line bg-surface px-4 py-3.5 shadow-[var(--shadow-card)]">
      {accent && <span className={cn("absolute left-0 top-0 h-full w-[3px]", accent === "brand" && "bg-brand", accent === "danger" && "bg-danger", accent === "success" && "bg-success")} />}
      <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wide text-ink-muted">
        <span className="truncate">{label}</span>
        {icon && <span className="text-ink-faint [&_svg]:size-3.5">{icon}</span>}
      </div>
      <div className="mt-1.5 text-[22px] font-semibold leading-tight text-ink tabular">
        {loading ? <Skeleton className="h-7 w-20" /> : value}
      </div>
      {hint && <div className="mt-0.5 truncate text-[11px] text-ink-faint">{hint}</div>}
    </div>
  );
}

export function KpiGrid({ children, cols = 4 }: { children: React.ReactNode; cols?: 3 | 4 | 5 | 6 }) {
  const c = { 3: "lg:grid-cols-3", 4: "lg:grid-cols-4", 5: "lg:grid-cols-5", 6: "lg:grid-cols-6" }[cols];
  return <div className={cn("grid grid-cols-2 gap-3 md:grid-cols-3", c)}>{children}</div>;
}
