import { useMutation } from "@tanstack/react-query"
import { Activity, Square } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { EmptyState, PageHeader } from "@/components/common"
import { useJobs } from "@/hooks/jobs"
import { api } from "@/lib/api"
import { fmtDate } from "@/lib/format"

export default function ActivityPage() {
  const { jobs } = useJobs()
  const cancel = useMutation({ mutationFn: (id: string) => api.post(`/api/jobs/${id}/cancel`) })
  return (
    <>
      <PageHeader title="Activity" description="Background scans and backlink checks in this session." />
      {!jobs.length ? (
        <Card><EmptyState icon={<Activity />} title="No activity yet">Scans and checks you start appear here with a live log.</EmptyState></Card>
      ) : (
        <div className="flex flex-col gap-3">
          {jobs.map((j) => {
            const running = j.status === "running" || j.status === "pending"
            return (
              <Card key={j.id}>
                <CardContent className="flex flex-col gap-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-medium">{j.label}</span>
                      <Badge variant={j.status === "done" ? "success" : j.status === "failed" ? "danger" : j.status === "cancelled" ? "secondary" : "default"}>{j.status}</Badge>
                    </div>
                    <div className="flex items-center gap-3 text-xs text-muted-foreground">
                      {fmtDate(j.created_at, true)}
                      {running && <Button size="sm" variant="outline" onClick={() => cancel.mutate(j.id)}><Square />Stop</Button>}
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <Progress value={j.total ? (j.done / j.total) * 100 : running ? 5 : 100} />
                    <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{j.done}/{j.total}</span>
                  </div>
                  {j.error && <p className="text-sm text-danger">{j.error}</p>}
                  {!!j.logs.length && (
                    <pre className="max-h-48 overflow-y-auto rounded-md bg-muted p-3 text-xs leading-relaxed whitespace-pre-wrap">{j.logs.join("\n")}</pre>
                  )}
                </CardContent>
              </Card>
            )
          })}
        </div>
      )}
    </>
  )
}
