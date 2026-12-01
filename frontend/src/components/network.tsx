/* Subtle connected-network motif (circular nodes + thin links) used sparingly. */
import { cn } from "@/lib/utils";

const NODES: [number, number, number][] = [
  [40, 60, 5], [120, 30, 4], [200, 80, 7], [280, 40, 4], [340, 110, 5], [160, 150, 4], [250, 170, 6],
  [70, 160, 4], [320, 200, 4], [110, 230, 6], [210, 250, 4], [380, 60, 3], [20, 240, 3], [300, 270, 5],
];
const EDGES = [[0, 1], [1, 2], [2, 3], [3, 4], [2, 5], [5, 6], [6, 4], [0, 7], [7, 5], [6, 8], [7, 9], [9, 10], [10, 6], [3, 11], [9, 12], [8, 13], [10, 13], [1, 5]];

export function NetworkGraphic({ className, tone = "light" }: { className?: string; tone?: "light" | "dark" }) {
  const line = tone === "dark" ? "rgba(255,255,255,0.16)" : "rgba(53,107,118,0.22)";
  const node = tone === "dark" ? "rgba(255,255,255,0.35)" : "rgba(53,107,118,0.45)";
  return (
    <svg viewBox="0 0 400 300" className={cn("pointer-events-none", className)} aria-hidden>
      {EDGES.map(([a, b], i) => (
        <line key={i} x1={NODES[a][0]} y1={NODES[a][1]} x2={NODES[b][0]} y2={NODES[b][1]} stroke={line} strokeWidth={1} />
      ))}
      {NODES.map(([x, y, r], i) => (
        <circle key={i} cx={x} cy={y} r={r} fill={i === 2 || i === 9 ? "#FFB900" : node} opacity={i === 2 || i === 9 ? 0.9 : 1} />
      ))}
    </svg>
  );
}

export function Logo({ dark = false, className }: { dark?: boolean; className?: string }) {
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <svg viewBox="0 0 28 28" className="size-7" aria-hidden>
        <line x1="7" y1="8" x2="20" y2="7" stroke={dark ? "rgba(255,255,255,.5)" : "#356B76"} strokeWidth="1.4" />
        <line x1="7" y1="8" x2="13" y2="20" stroke={dark ? "rgba(255,255,255,.5)" : "#356B76"} strokeWidth="1.4" />
        <line x1="20" y1="7" x2="13" y2="20" stroke={dark ? "rgba(255,255,255,.5)" : "#356B76"} strokeWidth="1.4" />
        <circle cx="7" cy="8" r="3.2" fill={dark ? "#fff" : "#174A80"} />
        <circle cx="20" cy="7" r="3.2" fill={dark ? "#fff" : "#174A80"} />
        <circle cx="13" cy="20" r="4.2" fill="#FFB900" />
      </svg>
      <div className="leading-tight">
        <div className={cn("text-[15px] font-semibold tracking-tight", dark ? "text-white" : "text-navy")}>TrustTrack</div>
        <div className={cn("text-[10px] uppercase tracking-[0.14em]", dark ? "text-white/55" : "text-ink-faint")}>by Unstop</div>
      </div>
    </div>
  );
}
