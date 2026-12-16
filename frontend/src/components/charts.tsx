import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

const axis = { stroke: "var(--muted-foreground)", fontSize: 11, tickLine: false, axisLine: false } as const

function ChartTooltip({ active, payload, label, unit }: { active?: boolean; payload?: { value: number }[]; label?: string; unit: string }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-md border bg-popover px-2.5 py-1.5 text-xs shadow-md">
      <div className="text-muted-foreground">{label}</div>
      <div className="font-semibold text-foreground">{payload[0].value.toLocaleString()} {unit}</div>
    </div>
  )
}

/** Single-series vertical bar chart (one hue, no legend needed). */
export function ColumnChart({ data, x, y, unit, height = 220, tickFormatter }: {
  data: Record<string, unknown>[]
  x: string
  y: string
  unit: string
  height?: number
  tickFormatter?: (v: string) => string
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
        <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
        <XAxis dataKey={x} {...axis} tickFormatter={tickFormatter} interval="preserveStartEnd" minTickGap={12} />
        <YAxis {...axis} allowDecimals={false} width={40} />
        <Tooltip cursor={{ fill: "var(--accent)", opacity: 0.6 }} content={<ChartTooltip unit={unit} />} />
        <Bar dataKey={y} fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={36} />
      </BarChart>
    </ResponsiveContainer>
  )
}

/** Single-series horizontal bar chart for category counts. */
export function RowChart({ data, label, value, unit, height }: {
  data: Record<string, unknown>[]
  label: string
  value: string
  unit: string
  height?: number
}) {
  const h = height ?? Math.max(120, data.length * 34 + 20)
  return (
    <ResponsiveContainer width="100%" height={h}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 0 }}>
        <CartesianGrid horizontal={false} stroke="var(--chart-grid)" />
        <XAxis type="number" {...axis} allowDecimals={false} />
        <YAxis type="category" dataKey={label} {...axis} width={150} />
        <Tooltip cursor={{ fill: "var(--accent)", opacity: 0.6 }} content={<ChartTooltip unit={unit} />} />
        <Bar dataKey={value} fill="var(--series-1)" radius={[0, 4, 4, 0]} maxBarSize={20} />
      </BarChart>
    </ResponsiveContainer>
  )
}
