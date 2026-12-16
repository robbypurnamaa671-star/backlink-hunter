import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { ExternalLink, History, Link2, Plus, RefreshCw, Trash2 } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { BacklinkStatusBadge, EmptyState, PageHeader } from "@/components/common"
import { useProject } from "@/hooks/project"
import { api, qs, type Backlink, type BacklinkCheck } from "@/lib/api"
import { BACKLINK_STATUS_LABEL, fmtDate, hostOf } from "@/lib/format"

function AddDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { projectId, project } = useProject()
  const qc = useQueryClient()
  const [f, setF] = useState({ target_domain: "", source_url: "", target_url: "", anchor_text: "", expected_rel: "dofollow" })
  const m = useMutation({
    mutationFn: () => api.post("/api/backlinks", { ...f, project_id: projectId, target_domain: f.target_domain || null }),
    onSuccess: () => {
      toast.success("Backlink registered", { description: "Use Check now, or wait for the daily check." })
      setF({ target_domain: "", source_url: "", target_url: "", anchor_text: "", expected_rel: "dofollow" })
      qc.invalidateQueries()
      onOpenChange(false)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Register a backlink</DialogTitle>
          <DialogDescription>A link to your site that has been published somewhere else.</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1.5"><Label>Your website</Label>
            <Input value={f.target_domain} onChange={set("target_domain")} placeholder={project?.target_domains?.[0]?.domain ?? "mysite.com"} list="targets" />
            <datalist id="targets">{project?.target_domains?.map((t) => <option key={t.id} value={t.domain} />)}</datalist>
          </div>
          <div className="flex flex-col gap-1.5"><Label>Published backlink URL (page that links to you)</Label><Input value={f.source_url} onChange={set("source_url")} placeholder="https://their-blog.com/article" /></div>
          <div className="flex flex-col gap-1.5"><Label>Target URL (your page)</Label><Input value={f.target_url} onChange={set("target_url")} placeholder="https://mysite.com/guide" /></div>
          <div className="flex flex-col gap-1.5"><Label>Anchor text</Label><Input value={f.anchor_text} onChange={set("anchor_text")} /></div>
          <div className="flex flex-col gap-1.5"><Label>Expected link attribute</Label>
            <Select value={f.expected_rel} onValueChange={(v) => setF({ ...f, expected_rel: v })}>
              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="dofollow">Dofollow</SelectItem>
                <SelectItem value="nofollow">Nofollow</SelectItem>
                <SelectItem value="sponsored">Sponsored</SelectItem>
                <SelectItem value="ugc">UGC</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>
        <DialogFooter><Button onClick={() => m.mutate()} disabled={!f.source_url || !f.target_url || m.isPending}><Plus />Register</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function HistoryDialog({ id, onClose }: { id: number | null; onClose: () => void }) {
  const { data } = useQuery({
    queryKey: ["backlink", id],
    queryFn: () => api.get<Backlink & { checks: BacklinkCheck[] }>(`/api/backlinks/${id}`),
    enabled: id !== null,
  })
  return (
    <Dialog open={id !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader><DialogTitle>Check history</DialogTitle><DialogDescription className="break-all">{data?.source_url}</DialogDescription></DialogHeader>
        <ul className="divide-y text-sm">
          {data?.checks.map((c) => (
            <li key={c.id} className="flex flex-col gap-1 py-2">
              <div className="flex flex-wrap items-center gap-2">
                <BacklinkStatusBadge status={c.status} label={BACKLINK_STATUS_LABEL[c.status] ?? c.status} />
                {c.rel && <Badge variant="outline">{c.rel}</Badge>}
                {c.page_changed && <Badge variant="secondary">Page content changed</Badge>}
                <span className="ml-auto text-xs text-muted-foreground">{fmtDate(c.checked_at, true)}{c.http_status ? ` · HTTP ${c.http_status}` : ""}</span>
              </div>
              {c.message && <div className="text-xs text-muted-foreground">{c.message}</div>}
            </li>
          ))}
          {!data?.checks.length && <li className="py-4 text-muted-foreground">Not checked yet.</li>}
        </ul>
      </DialogContent>
    </Dialog>
  )
}

export default function Backlinks() {
  const { projectId } = useProject()
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [historyId, setHistoryId] = useState<number | null>(null)
  const [status, setStatus] = useState("all")
  const { data = [] } = useQuery({
    queryKey: ["backlinks", projectId, status],
    queryFn: () => api.get<Backlink[]>(`/api/backlinks${qs({ project_id: projectId, status })}`),
    enabled: projectId !== null,
  })
  const check = useMutation({
    mutationFn: (ids?: number[]) => api.post("/api/backlinks/check", { ids }),
    onSuccess: () => { toast.success("Check started"); qc.invalidateQueries({ queryKey: ["jobs"] }) },
    onError: (e: Error) => toast.error(e.message),
  })
  const del = useMutation({
    mutationFn: (id: number) => api.del(`/api/backlinks/${id}`),
    onSuccess: () => qc.invalidateQueries(),
  })
  return (
    <>
      <PageHeader
        title="Backlink Monitor"
        description="Checks daily (while the app is running) that your links are live, point to the right page and keep the expected attribute."
        actions={
          <>
            <Button variant="outline" onClick={() => check.mutate(data.map((b) => b.id))} disabled={!data.length || check.isPending}><RefreshCw />Check now</Button>
            <Button onClick={() => setOpen(true)}><Plus />Register backlink</Button>
          </>
        }
      />
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b p-3">
          <Select value={status} onValueChange={setStatus}>
            <SelectTrigger><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All statuses</SelectItem>
              {Object.entries(BACKLINK_STATUS_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
              <SelectItem value="missing,wrong_target,rel_changed,unreachable">Any problem</SelectItem>
            </SelectContent>
          </Select>
        </div>
        {!data.length ? (
          <EmptyState icon={<Link2 />} title="No backlinks registered">Register links you've earned and Backlink Hunter will watch them for removal, redirects and attribute changes.</EmptyState>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Backlink page</TableHead>
                <TableHead>Target</TableHead>
                <TableHead>Anchor</TableHead>
                <TableHead>Expected</TableHead>
                <TableHead>Found</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Last check</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.map((b) => (
                <TableRow key={b.id}>
                  <TableCell className="max-w-60">
                    <a href={b.source_url} target="_blank" rel="noreferrer noopener" className="flex items-center gap-1 font-medium hover:underline" title={b.source_url}>
                      <span className="truncate">{hostOf(b.source_url)}</span><ExternalLink className="size-3 shrink-0" />
                    </a>
                    <div className="truncate text-xs text-muted-foreground">{b.source_url}</div>
                  </TableCell>
                  <TableCell className="max-w-52 truncate text-muted-foreground" title={b.target_url}>{b.target_url}</TableCell>
                  <TableCell className="max-w-40 truncate">{b.actual_anchor ?? b.anchor_text ?? "—"}</TableCell>
                  <TableCell><Badge variant="outline">{b.expected_rel}</Badge></TableCell>
                  <TableCell>{b.actual_rel ? <Badge variant="outline">{b.actual_rel}</Badge> : "—"}</TableCell>
                  <TableCell>
                    <BacklinkStatusBadge status={b.status} label={BACKLINK_STATUS_LABEL[b.status] ?? b.status} />
                    {b.page_changed_at && <div className="mt-1 text-xs text-muted-foreground">Page changed {fmtDate(b.page_changed_at)}</div>}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-muted-foreground">{fmtDate(b.last_checked_at, true)}</TableCell>
                  <TableCell>
                    <div className="flex justify-end gap-1">
                      <Button size="icon" variant="ghost" onClick={() => check.mutate([b.id])} aria-label="Check now"><RefreshCw /></Button>
                      <Button size="icon" variant="ghost" onClick={() => setHistoryId(b.id)} aria-label="History"><History /></Button>
                      <Button size="icon" variant="ghost" className="text-danger" onClick={() => { if (confirm("Remove this backlink from monitoring?")) del.mutate(b.id) }} aria-label="Delete"><Trash2 /></Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>
      <AddDialog open={open} onOpenChange={setOpen} />
      <HistoryDialog id={historyId} onClose={() => setHistoryId(null)} />
    </>
  )
}
