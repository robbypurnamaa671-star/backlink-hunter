import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Lock, Unlock } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { PageHeader } from "@/components/common"
import { api, type Settings } from "@/lib/api"

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 border-b py-2.5 last:border-0 sm:flex-row sm:gap-4">
      <div className="w-56 shrink-0 text-sm text-muted-foreground">{label}</div>
      <div className="min-w-0 text-sm break-all">{children}</div>
    </div>
  )
}

export default function SettingsPage() {
  const qc = useQueryClient()
  const { data: s } = useQuery({ queryKey: ["settings"], queryFn: () => api.get<Settings>("/api/settings") })
  const toggle = useMutation({
    mutationFn: (v: boolean) => api.patch("/api/settings", { bulk_scan_unlocked: v }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["settings"] }),
  })
  if (!s) return null
  return (
    <>
      <PageHeader title="Settings" description={`Backlink Hunter ${s.version}`} />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Crawling</CardTitle><CardDescription>Change these in backend/.env, then restart the app.</CardDescription></CardHeader>
          <CardContent>
            <Row label="User-Agent">{s.user_agent}</Row>
            <Row label="Delay per website">{s.per_host_delay} seconds</Row>
            <Row label="Max concurrent requests">{s.max_concurrency}</Row>
            <Row label="Max pages per domain">{s.max_pages_per_domain}</Row>
            <Row label="Request timeout">{s.request_timeout} seconds</Row>
            <Row label="JavaScript rendering">
              {s.use_playwright ? (s.playwright_installed ? <Badge variant="success">On</Badge> : <Badge variant="warning">On, but Playwright not installed</Badge>) : <Badge variant="secondary">Off</Badge>}
            </Row>
            <Row label="Daily backlink check">{String(s.monitor_hour).padStart(2, "0")}:00 local time (while the app runs)</Row>
            <Row label="Database">{s.database}</Row>
          </CardContent>
        </Card>
        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader><CardTitle>Bulk scanning</CardTitle><CardDescription>Locked until a small test batch of up to {s.small_batch_limit} domains succeeds.</CardDescription></CardHeader>
            <CardContent className="flex items-center justify-between gap-3">
              {s.bulk_scan_unlocked ? <Badge variant="success"><Unlock />Unlocked</Badge> : <Badge variant="warning"><Lock />Locked</Badge>}
              {s.bulk_scan_unlocked
                ? <Button variant="outline" size="sm" onClick={() => toggle.mutate(false)}><Lock />Lock again</Button>
                : <Button size="sm" onClick={() => toggle.mutate(true)}><Unlock />Unlock bulk scanning</Button>}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>External data providers</CardTitle><CardDescription>None are required. The app is built so paid SEO APIs can be plugged in later; their metrics are always shown under the provider's own name.</CardDescription></CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              {s.providers.length ? s.providers.map((p) => <div key={p.name}>{p.name}: {p.configured ? "configured" : "not configured"}</div>) : "No providers installed. Everything runs on free, public data."}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Crawling rules</CardTitle></CardHeader>
            <CardContent>
              <ul className="list-disc pl-5 text-sm text-muted-foreground">
                <li>robots.txt is always obeyed, including Crawl-delay.</li>
                <li>No search engine scraping, CAPTCHA, login or paywall bypass.</li>
                <li>Forms are never submitted and nothing is ever published automatically.</li>
              </ul>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  )
}
