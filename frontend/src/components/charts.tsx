"use client";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { fmtINR, fmtNum, titleCase } from "@/lib/utils";

export const CHART = { navy: "#1C4980", yellow: "#FFB900", teal: "#356B76", grey: "#A9B4C4", red: "#C2410C", green: "#15803D", sky: "#6C9BCF" };
const PALETTE = [CHART.navy, CHART.yellow, CHART.teal, CHART.sky, CHART.grey, CHART.red];

const tooltipStyle = { borderRadius: 8, border: "1px solid #E5E9EF", fontSize: 12, boxShadow: "0 6px 20px rgba(23,74,128,.12)" };
const shortDate = (d: string) => new Date(d).toLocaleDateString("en-IN", { day: "2-digit", month: "short" });

export function TrafficChart({ data, height = 240, conversionsLabel = "Conversions" }: { data: { date: string; clicks: number; conversions: number }[]; height?: number; conversionsLabel?: string }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
        <defs>
          <linearGradient id="gClicks" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={CHART.navy} stopOpacity={0.18} /><stop offset="100%" stopColor={CHART.navy} stopOpacity={0} /></linearGradient>
        </defs>
        <CartesianGrid stroke="#EEF1F5" vertical={false} />
        <XAxis dataKey="date" tickFormatter={shortDate} tickLine={false} axisLine={false} minTickGap={24} />
        <YAxis yAxisId="l" tickLine={false} axisLine={false} width={44} tickFormatter={(v) => fmtNum(v)} />
        <YAxis yAxisId="r" orientation="right" tickLine={false} axisLine={false} width={36} />
        <Tooltip contentStyle={tooltipStyle} labelFormatter={(l) => shortDate(String(l))} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={{ fontSize: 12 }} />
        <Area yAxisId="l" type="monotone" dataKey="clicks" name="Clicks" stroke={CHART.navy} strokeWidth={1.8} fill="url(#gClicks)" />
        <Line yAxisId="r" type="monotone" dataKey="conversions" name={conversionsLabel} stroke={CHART.yellow} strokeWidth={2} dot={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function EarningsChart({ data, height = 220 }: { data: { date: string; earnings: number }[]; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -4, bottom: 0 }}>
        <CartesianGrid stroke="#EEF1F5" vertical={false} />
        <XAxis dataKey="date" tickFormatter={shortDate} tickLine={false} axisLine={false} minTickGap={24} />
        <YAxis tickLine={false} axisLine={false} width={56} tickFormatter={(v) => fmtINR(v)} />
        <Tooltip contentStyle={tooltipStyle} formatter={(v) => fmtINR(Number(v))} labelFormatter={(l) => shortDate(String(l))} />
        <Bar dataKey="earnings" name="Commission" fill={CHART.teal} radius={[3, 3, 0, 0]} maxBarSize={18} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function HBarChart({ data, dataKey, nameKey, height = 240, color = CHART.navy, money }: {
  data: any[]; dataKey: string; nameKey: string; height?: number; color?: string; money?: boolean;
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
        <CartesianGrid stroke="#EEF1F5" horizontal={false} />
        <XAxis type="number" tickLine={false} axisLine={false} tickFormatter={(v) => (money ? fmtINR(v) : fmtNum(v))} />
        <YAxis type="category" dataKey={nameKey} tickLine={false} axisLine={false} width={130} tick={{ fontSize: 11, fill: "#5B6677" }} />
        <Tooltip contentStyle={tooltipStyle} formatter={(v) => (money ? fmtINR(Number(v)) : fmtNum(Number(v)))} />
        <Bar dataKey={dataKey} fill={color} radius={[0, 3, 3, 0]} maxBarSize={14} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function DonutChart({ data, nameKey, dataKey, height = 220, colors }: { data: any[]; nameKey: string; dataKey: string; height?: number; colors?: string[] }) {
  const total = data.reduce((s, d) => s + Number(d[dataKey] || 0), 0);
  return (
    <ResponsiveContainer width="100%" height={height}>
      <PieChart>
        <Pie data={data} dataKey={dataKey} nameKey={nameKey} innerRadius="58%" outerRadius="82%" paddingAngle={1.5} stroke="none">
          {data.map((_, i) => <Cell key={i} fill={(colors || PALETTE)[i % (colors || PALETTE).length]} />)}
        </Pie>
        <Tooltip contentStyle={tooltipStyle} formatter={(v, n) => [`${fmtNum(Number(v))} (${total ? ((100 * Number(v)) / total).toFixed(1) : 0}%)`, titleCase(String(n))]} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={{ fontSize: 11 }} formatter={(v) => titleCase(String(v))} />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function RiskBars({ data, height = 200 }: { data: { level: string; count: number }[]; height?: number }) {
  const colors: Record<string, string> = { low: "#9DB7D5", medium: CHART.yellow, high: "#E07B39", critical: "#B91C1C" };
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
        <CartesianGrid stroke="#EEF1F5" vertical={false} />
        <XAxis dataKey="level" tickFormatter={titleCase} tickLine={false} axisLine={false} />
        <YAxis tickLine={false} axisLine={false} width={44} />
        <Tooltip contentStyle={tooltipStyle} formatter={(v) => fmtNum(Number(v))} labelFormatter={(l) => titleCase(String(l))} />
        <Bar dataKey="count" name="Conversions" radius={[3, 3, 0, 0]} maxBarSize={44}>
          {data.map((d, i) => <Cell key={i} fill={colors[d.level]} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function SparkLine({ data, dataKey, color = CHART.navy }: { data: any[]; dataKey: string; color?: string }) {
  return (
    <ResponsiveContainer width="100%" height={40}>
      <LineChart data={data}><Line type="monotone" dataKey={dataKey} stroke={color} strokeWidth={1.5} dot={false} /></LineChart>
    </ResponsiveContainer>
  );
}
