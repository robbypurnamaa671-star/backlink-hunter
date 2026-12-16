import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { AlertTriangle, CheckCircle2, Globe, Link2, Link2Off, ScanSearch, ShieldAlert, Sparkles, Target } from "lucide-react"
import type { ReactNode } from "react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { ColumnChart, RowChart } from "@/components/charts"
import { EmptyState, PageHeader, ScoreCell, SpamBadge } from "@/components/common"
import { Button } from "@/components/ui/button"
import { useProject } from "@/hooks/project"
import { api, qs, type DashboardData } from "@/lib/api"
import { OPP_TYPE_LABEL, PIPELINE_LABEL } from "@/lib/format"

function Stat({ label, value, icon, hint, to }: { label: string; value: number | undefined; icon: ReactNode; hint?: string; to?: string }) {
  const body = (
    <Card className="h-full transition-colors hover:border-primary/40">
      <CardContent className="flex items-start justify-between gap-3 py-4">
        <div>
          <div className="text-xs font-medium text-muted-foreground">{label}</div>
          <div className="mt-1 text-3xl font-semibold tabular-nums tracking-tight">{value?.toLocaleString() ?? "—"}</div>
          {hint && <div className="mt-1 text-xs text-muted-foreground">{hint}</div>}
        </div>
        <div className="rounded-md bg-muted p-2 text-muted-foreground [&_svg]:size-4">{icon}</div>
      </CardContent>
    </Card>
  )
  return to ? <Link to={to}>{body}</Link> : body
}

export default function Dashboard() {
  const { projectId, project, projects, loading } = useProject()
  const { data } = useQuery({
    queryKey: ["dashboard", projectId],
    queryFn: () => api.get<DashboardData>(`/api/dashboard${qs({ project_id: projectId })}`),
    refetchInterval: 15000,
  })
  if (!loading && !projects.length) {
    return (
      <>
        <PageHeader title="Welcome to Backlink Hunter" description="Your private backlink research workspace." />
        <Card>
          <EmptyState icon={<Target />} title="Create your first project">
            A project holds your website, its niche keywords and the domains you research for it.
            <div className="mt-4"><Button asChild><Link to="/projects">Create project</Link></Button></div>
          </EmptyState>
        </Card>
      </>
    )
  }
  const t = data?.totals
  const types = Object.entries(data?.opportunities_by_type ?? {})
    .map(([k, v]) => ({ type: OPP_TYPE_LABEL[k] ?? k, count: v }))
    .sort((a, b) => b.count - a.count)
  const spam = data?.spam_risk ?? {}
  const spamTotal = (spam.low ?? 0) + (spam.medium ?? 0) + (spam.high ?? 0)
  return (
    <>
      <PageHeader title="Dashboard" description={project ? `Overview for ${project.name}` : "Overview"} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Discovered domains" value={t?.discovered} icon={<Globe />} to="/domains" />
        <Stat label="Analyzed domains" value={t?.analyzed} icon={<ScanSearch />} hint={t?.failed_scans ? `${t.failed_scans} failed or blocked` : undefined} to="/domains" />
        <Stat label="Qualified opportunities" value={t?.qualified} icon={<CheckCircle2 />} hint="Score ≥ 60 and low spam risk" to="/domains" />
        <Stat label="Publishing opportunities" value={t?.publishing_opportunities} icon={<Sparkles />} hint="Verified open pages" to="/opportunities" />
        <Stat label="Active backlinks" value={t?.active_backlinks} icon={<Link2 />} to="/backlinks" />
        <Stat label="Failed or removed backlinks" value={t?.lost_backlinks} icon={<Link2Off />} to="/backlinks" />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Scan activity</CardTitle>
            <CardDescription>Domains scanned per day, last 14 days</CardDescription>
          </CardHeader>
          <CardContent>
            <ColumnChart data={data?.scan_activity ?? []} x="date" y="scans" unit="scans"
              tickFormatter={(d) => new Date(d + "T00:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" })} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Spam risk</CardTitle>
            <CardDescription>Across analyzed domains</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            {[
              { key: "low", label: "Low risk", icon: <CheckCircle2 className="size-4 text-success" />, bar: "bg-success" },
              { key: "medium", label: "Medium risk", icon: <AlertTriangle className="size-4 text-warning" />, bar: "bg-warning" },
              { key: "high", label: "High risk", icon: <ShieldAlert className="size-4 text-danger" />, bar: "bg-danger" },
            ].map((r) => (
              <div key={r.key}>
                <div className="mb-1.5 flex items-center justify-between text-sm">
                  <span className="flex items-center gap-2">{r.icon}{r.label}</span>
                  <span className="font-medium tabular-nums">{(spam[r.key] ?? 0).toLocaleString()}</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-muted">
                  <div className={`h-full rounded-full ${r.bar}`} style={{ width: `${spamTotal ? ((spam[r.key] ?? 0) / spamTotal) * 100 : 0}%` }} />
                </div>
              </div>
            ))}
            <div className="border-t pt-3">
              <div className="mb-2 text-xs font-medium text-muted-foreground">Outreach pipeline</div>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(data?.pipeline ?? {}).filter(([k]) => k !== "none").map(([k, v]) => (
                  <span key={k} className="rounded-md bg-muted px-2 py-0.5 text-xs">{PIPELINE_LABEL[k] ?? k}: <b className="tabular-nums">{v}</b></span>
                ))}
                {!Object.keys(data?.pipeline ?? {}).filter((k) => k !== "none").length && <span className="text-xs text-muted-foreground">No outreach statuses set yet</span>}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Opportunities by type</CardTitle>
            <CardDescription>Open or unclear pages found</CardDescription>
          </CardHeader>
          <CardContent>
            {types.length ? <RowChart data={types} label="type" value="count" unit="pages" /> : <p className="py-10 text-center text-sm text-muted-foreground">Scan domains to find opportunities.</p>}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Quality score distribution</CardTitle>
            <CardDescription>Backlink Hunter's own 0–100 score (not DA/DR)</CardDescription>
          </CardHeader>
          <CardContent>
            <ColumnChart data={data?.score_distribution ?? []} x="bucket" y="count" unit="domains" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Best prospects</CardTitle>
            <CardDescription>Highest scoring domains with open opportunities</CardDescription>
          </CardHeader>
          <CardContent className="px-0 py-2">
            {data?.top_domains.length ? (
              <Table>
                <TableHeader>
                  <TableRow><TableHead>Domain</TableHead><TableHead>Score</TableHead><TableHead>Spam</TableHead></TableRow>
                </TableHeader>
                <TableBody>
                  {data.top_domains.map((d) => (
                    <TableRow key={d.id}>
                      <TableCell className="max-w-40 truncate"><Link className="font-medium hover:underline" to={`/domains/${d.id}`}>{d.domain}</Link></TableCell>
                      <TableCell><ScoreCell score={d.score} /></TableCell>
                      <TableCell><SpamBadge risk={d.spam_risk} /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : <p className="px-5 py-10 text-center text-sm text-muted-foreground">No prospects yet.</p>}
          </CardContent>
        </Card>
      </div>
    </>
  )
}
