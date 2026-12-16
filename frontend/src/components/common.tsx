import type { ReactNode } from "react"
import { AlertTriangle, ArrowDown, ArrowUp, ArrowUpDown, CheckCircle2, CircleDashed, Loader2, ShieldAlert, XCircle } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { TableHead } from "@/components/ui/table"
import { cn } from "@/lib/utils"

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Unavailable({ label = "Unavailable" }: { label?: string }) {
  return <span className="text-xs italic text-muted-foreground">{label}</span>
}

export function ScanStatusBadge({ status }: { status: string }) {
  switch (status) {
    case "scanned":
      return <Badge variant="success"><CheckCircle2 />Scanned</Badge>
    case "scanning":
      return <Badge><Loader2 className="animate-spin" />Scanning</Badge>
    case "queued":
      return <Badge variant="secondary"><CircleDashed />Queued</Badge>
    case "failed":
      return <Badge variant="danger"><XCircle />Failed</Badge>
    case "blocked":
      return <Badge variant="warning"><ShieldAlert />Blocked</Badge>
    default:
      return <Badge variant="secondary"><CircleDashed />Not scanned</Badge>
  }
}

export function scoreTone(score: number | null | undefined) {
  if (score === null || score === undefined) return "text-muted-foreground"
  if (score >= 70) return "text-success"
  if (score >= 45) return "text-[color-mix(in_oklch,var(--warning)_70%,var(--foreground))]"
  return "text-danger"
}

export function ScoreCell({ score }: { score: number | null | undefined }) {
  if (score === null || score === undefined) return <Unavailable label="—" />
  return (
    <div className={cn("flex items-center gap-2", scoreTone(score))} title="Backlink Hunter Quality Score (own metric, not DA/DR)">
      <span className="w-7 text-right font-semibold tabular-nums">{score}</span>
      <div className="h-1.5 w-14 overflow-hidden rounded-full bg-muted">
        <div className="h-full rounded-full bg-current opacity-70" style={{ width: `${score}%` }} />
      </div>
    </div>
  )
}

export function SpamBadge({ risk }: { risk: string | null | undefined }) {
  if (!risk) return <Unavailable label="—" />
  if (risk === "low") return <Badge variant="success"><CheckCircle2 />Low</Badge>
  if (risk === "medium") return <Badge variant="warning"><AlertTriangle />Medium</Badge>
  return <Badge variant="danger"><ShieldAlert />High</Badge>
}

export function AcceptsBadge({ value, verified }: { value: string; verified?: boolean }) {
  if (value === "yes") return <Badge variant="success"><CheckCircle2 />{verified ? "Verified open" : "Open"}</Badge>
  if (value === "no") return <Badge variant="danger"><XCircle />Closed</Badge>
  return <Badge variant="warning"><AlertTriangle />Unclear</Badge>
}

export function BacklinkStatusBadge({ status, label }: { status: string; label: string }) {
  const v = status === "active" ? "success" : status === "pending" ? "secondary" : status === "blocked" || status === "rel_changed" ? "warning" : "danger"
  const Icon = status === "active" ? CheckCircle2 : status === "pending" ? CircleDashed : status === "rel_changed" || status === "blocked" ? AlertTriangle : XCircle
  return <Badge variant={v}><Icon />{label}</Badge>
}

export function SortHead({
  label,
  field,
  sort,
  order,
  onSort,
  className,
}: {
  label: string
  field: string
  sort: string
  order: "asc" | "desc"
  onSort: (field: string) => void
  className?: string
}) {
  const active = sort === field
  const Icon = !active ? ArrowUpDown : order === "asc" ? ArrowUp : ArrowDown
  return (
    <TableHead className={className} aria-sort={active ? (order === "asc" ? "ascending" : "descending") : "none"}>
      <button className={cn("inline-flex items-center gap-1 uppercase hover:text-foreground", active && "text-foreground")} onClick={() => onSort(field)}>
        {label}
        <Icon className="size-3" />
      </button>
    </TableHead>
  )
}

export function EmptyState({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-14 text-center">
      <div className="text-muted-foreground [&_svg]:size-8">{icon}</div>
      <p className="font-medium">{title}</p>
      {children && <div className="max-w-md text-sm text-muted-foreground">{children}</div>}
    </div>
  )
}

export function Pager({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return (
    <div className="flex items-center justify-between border-t px-3 py-2 text-sm text-muted-foreground">
      <span>
        {total === 0 ? "No results" : `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)} of ${total.toLocaleString()}`}
      </span>
      <div className="flex gap-1">
        <button className="rounded px-2 py-1 hover:bg-accent disabled:opacity-40" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        <span className="px-2 py-1">{page} / {pages}</span>
        <button className="rounded px-2 py-1 hover:bg-accent disabled:opacity-40" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
      </div>
    </div>
  )
}
