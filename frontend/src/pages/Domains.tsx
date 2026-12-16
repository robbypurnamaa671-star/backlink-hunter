import { useState } from "react"
import { Link } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { Bookmark, BookmarkCheck, Download, Globe, Lock, Play, Plus, Trash2, Upload } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { EmptyState, PageHeader, Pager, ScanStatusBadge, ScoreCell, SortHead, SpamBadge } from "@/components/common"
import { useProject } from "@/hooks/project"
import { api, qs, type Domain, type Paged, type Settings } from "@/lib/api"
import { PIPELINE_LABEL, fmtDate } from "@/lib/format"

type AddResult = { added: number; duplicates: number; invalid: string[]; invalid_count?: number }

function AddDomainsDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { projectId } = useProject()
  const qc = useQueryClient()
  const [text, setText] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [category, setCategory] = useState("")
  const done = (r: AddResult) => {
    toast.success(`${r.added} domain(s) added`, {
      description: `${r.duplicates} duplicate(s) skipped${r.invalid?.length ? `, ${r.invalid_count ?? r.invalid.length} invalid line(s) ignored` : ""}`,
    })
    qc.invalidateQueries()
    setText("")
    setFile(null)
    onOpenChange(false)
  }
  const addText = useMutation({
    mutationFn: () => api.post<AddResult>("/api/domains", { project_id: projectId, domains: text, category: category || null }),
    onSuccess: done,
    onError: (e: Error) => toast.error(e.message),
  })
  const addFile = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      fd.set("project_id", String(projectId))
      fd.set("file", file!)
      if (category) fd.set("category", category)
      return api.post<AddResult>("/api/domains/import", fd)
    },
    onSuccess: done,
    onError: (e: Error) => toast.error(e.message),
  })
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Add domains</DialogTitle>
          <DialogDescription>Paste domains or URLs, or import a CSV/TXT file. Duplicates are removed automatically.</DialogDescription>
        </DialogHeader>
        <Tabs defaultValue="paste">
          <TabsList>
            <TabsTrigger value="paste">Paste</TabsTrigger>
            <TabsTrigger value="file">Import file</TabsTrigger>
          </TabsList>
          <TabsContent value="paste" className="flex flex-col gap-3">
            <Textarea rows={8} value={text} onChange={(e) => setText(e.target.value)} placeholder={"example.com\nhttps://www.another-site.org/blog/post\nthird-site.net"} />
          </TabsContent>
          <TabsContent value="file" className="flex flex-col gap-2">
            <Input type="file" accept=".csv,.txt" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            <p className="text-xs text-muted-foreground">CSV: a column named domain, url, website or site is used (otherwise the first column). TXT: one domain or URL per line.</p>
          </TabsContent>
          <div className="mt-1 flex flex-col gap-1.5">
            <Label htmlFor="cat">Category (optional)</Label>
            <Input id="cat" value={category} onChange={(e) => setCategory(e.target.value)} placeholder="e.g. Gardening blogs" />
          </div>
          <DialogFooter className="mt-2">
            <TabsContent value="paste" className="contents">
              <Button disabled={!text.trim() || addText.isPending} onClick={() => addText.mutate()}><Plus />Add domains</Button>
            </TabsContent>
            <TabsContent value="file" className="contents">
              <Button disabled={!file || addFile.isPending} onClick={() => addFile.mutate()}><Upload />Import</Button>
            </TabsContent>
          </DialogFooter>
        </Tabs>
      </DialogContent>
    </Dialog>
  )
}

export default function Domains() {
  const { projectId } = useProject()
  const qc = useQueryClient()
  const [addOpen, setAddOpen] = useState(false)
  const [search, setSearch] = useState("")
  const [status, setStatus] = useState("all")
  const [spam, setSpam] = useState("all")
  const [pipeline, setPipeline] = useState("all")
  const [category, setCategory] = useState("all")
  const [savedOnly, setSavedOnly] = useState(false)
  const [withOpps, setWithOpps] = useState(false)
  const [sort, setSort] = useState("created")
  const [order, setOrder] = useState<"asc" | "desc">("desc")
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const pageSize = 50

  const filters = {
    project_id: projectId, search, status, spam_risk: spam, opportunity_status: pipeline, category,
    saved: savedOnly ? true : undefined, has_opportunities: withOpps || undefined,
  }
  const { data, isLoading } = useQuery({
    queryKey: ["domains", filters, sort, order, page],
    queryFn: () => api.get<Paged<Domain>>(`/api/domains${qs({ ...filters, sort, order, page, page_size: pageSize })}`),
    enabled: projectId !== null,
    refetchInterval: (q) => ((q.state.data as Paged<Domain> | undefined)?.items.some((d) => d.status === "queued" || d.status === "scanning") ? 2500 : false),
  })
  const { data: settings } = useQuery({ queryKey: ["settings"], queryFn: () => api.get<Settings>("/api/settings") })

  const scan = useMutation({
    mutationFn: (body: object) => api.post("/api/scans", body),
    onSuccess: () => {
      toast.success("Scan started", { description: "Progress is shown in the sidebar. Polite delays mean this takes a while." })
      setSelected(new Set())
      qc.invalidateQueries()
    },
    onError: (e: Error) => toast.error("Could not start scan", { description: e.message }),
  })
  const bulk = useMutation({
    mutationFn: ({ path, body }: { path: string; body: object }) => api.post(path, body),
    onSuccess: () => { setSelected(new Set()); qc.invalidateQueries() },
    onError: (e: Error) => toast.error(e.message),
  })

  const onSort = (f: string) => {
    if (sort === f) setOrder(order === "asc" ? "desc" : "asc")
    else { setSort(f); setOrder(f === "domain" ? "asc" : "desc") }
  }
  const items = data?.items ?? []
  const allChecked = items.length > 0 && items.every((d) => selected.has(d.id))
  const toggleAll = () => setSelected(allChecked ? new Set() : new Set(items.map((d) => d.id)))
  const toggle = (id: number) => {
    const s = new Set(selected)
    if (s.has(id)) s.delete(id)
    else s.add(id)
    setSelected(s)
  }
  const locked = settings && !settings.bulk_scan_unlocked
  const limit = settings?.small_batch_limit ?? 5
  const ids = [...selected]

  if (projectId === null) {
    return <><PageHeader title="Domains & Scanner" /><Card><EmptyState icon={<Globe />} title="No project selected">Create a project first on the Projects page.</EmptyState></Card></>
  }

  return (
    <>
      <PageHeader
        title="Domains & Scanner"
        description="Discovered domains, scan status and your outreach notes."
        actions={
          <>
            <Button variant="outline" asChild>
              <a href={`/api/domains/export.csv${qs(filters)}`}><Download />Export CSV</a>
            </Button>
            <Button variant="outline" onClick={() => scan.mutate({ project_id: projectId, only_unscanned: true })} disabled={scan.isPending || !!locked}
              title={locked ? `Run a test scan of ${limit} or fewer domains first` : "Scan every domain not scanned yet"}>
              {locked ? <Lock /> : <Play />}Scan all new
            </Button>
            <Button onClick={() => setAddOpen(true)}><Plus />Add domains</Button>
          </>
        }
      />
      {locked && (
        <div className="mb-4 flex items-start gap-3 rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm">
          <Lock className="mt-0.5 size-4 shrink-0" />
          <div><b>Bulk scanning is locked.</b> Select up to {limit} domains and scan them as a test batch. When one succeeds, bulk scanning unlocks automatically.</div>
        </div>
      )}
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b p-3">
          <Input className="w-56" placeholder="Search domains…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} />
          <Select value={status} onValueChange={(v) => { setStatus(v); setPage(1) }}>
            <SelectTrigger><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All scan states</SelectItem>
              <SelectItem value="new">Not scanned</SelectItem>
              <SelectItem value="scanned">Scanned</SelectItem>
              <SelectItem value="failed">Failed</SelectItem>
              <SelectItem value="blocked">Blocked</SelectItem>
              <SelectItem value="queued,scanning">In progress</SelectItem>
            </SelectContent>
          </Select>
          <Select value={spam} onValueChange={(v) => { setSpam(v); setPage(1) }}>
            <SelectTrigger><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Any spam risk</SelectItem>
              <SelectItem value="low">Low risk</SelectItem>
              <SelectItem value="medium">Medium risk</SelectItem>
              <SelectItem value="high">High risk</SelectItem>
              <SelectItem value="low,medium">Low or medium</SelectItem>
            </SelectContent>
          </Select>
          <Select value={pipeline} onValueChange={(v) => { setPipeline(v); setPage(1) }}>
            <SelectTrigger><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Any outreach status</SelectItem>
              {Object.entries(PIPELINE_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
            </SelectContent>
          </Select>
          {!!data?.categories?.length && (
            <Select value={category} onValueChange={(v) => { setCategory(v); setPage(1) }}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All categories</SelectItem>
                {data.categories.map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}
              </SelectContent>
            </Select>
          )}
          <label className="flex items-center gap-2 text-sm"><Checkbox checked={savedOnly} onCheckedChange={(v) => { setSavedOnly(!!v); setPage(1) }} />Saved</label>
          <label className="flex items-center gap-2 text-sm"><Checkbox checked={withOpps} onCheckedChange={(v) => { setWithOpps(!!v); setPage(1) }} />Has opportunities</label>
        </div>
        {selected.size > 0 && (
          <div className="flex flex-wrap items-center gap-2 border-b bg-accent/50 px-3 py-2 text-sm">
            <span className="mr-2 font-medium">{selected.size} selected</span>
            <Button size="sm" onClick={() => scan.mutate({ domain_ids: ids })} disabled={scan.isPending || (!!locked && ids.length > limit)}>
              <Play />{locked ? `Test scan (max ${limit})` : "Scan"}
            </Button>
            <Button size="sm" variant="outline" onClick={() => bulk.mutate({ path: "/api/domains/bulk-update", body: { ids, patch: { saved: true } } })}><BookmarkCheck />Save</Button>
            <Select onValueChange={(v) => bulk.mutate({ path: "/api/domains/bulk-update", body: { ids, patch: { opportunity_status: v } } })}>
              <SelectTrigger className="h-8"><SelectValue placeholder="Set outreach status" /></SelectTrigger>
              <SelectContent>{Object.entries(PIPELINE_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
            </Select>
            <Button size="sm" variant="ghost" className="text-danger" onClick={() => { if (confirm(`Delete ${ids.length} domain(s) and their data?`)) bulk.mutate({ path: "/api/domains/bulk-delete", body: { ids } }) }}><Trash2 />Delete</Button>
          </div>
        )}
        {!isLoading && items.length === 0 ? (
          <EmptyState icon={<Globe />} title="No domains here yet">
            Add domains by pasting a list, importing a CSV, or using the Discovery page to find candidate sites.
          </EmptyState>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-8"><Checkbox checked={allChecked} onCheckedChange={toggleAll} aria-label="Select all" /></TableHead>
                <SortHead label="Domain" field="domain" sort={sort} order={order} onSort={onSort} />
                <SortHead label="Scan" field="status" sort={sort} order={order} onSort={onSort} />
                <SortHead label="Category" field="category" sort={sort} order={order} onSort={onSort} />
                <SortHead label="BH Score" field="score" sort={sort} order={order} onSort={onSort} />
                <SortHead label="Spam risk" field="spam" sort={sort} order={order} onSort={onSort} />
                <SortHead label="Opportunities" field="opportunities" sort={sort} order={order} onSort={onSort} />
                <SortHead label="Outreach" field="opportunity_status" sort={sort} order={order} onSort={onSort} />
                <SortHead label="Last scan" field="scanned" sort={sort} order={order} onSort={onSort} />
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((d) => (
                <TableRow key={d.id} data-state={selected.has(d.id) ? "selected" : undefined}>
                  <TableCell><Checkbox checked={selected.has(d.id)} onCheckedChange={() => toggle(d.id)} aria-label={`Select ${d.domain}`} /></TableCell>
                  <TableCell>
                    <div className="flex items-center gap-1.5">
                      {d.saved ? <Bookmark className="size-3.5 fill-primary text-primary" /> : null}
                      <Link to={`/domains/${d.id}`} className="font-medium hover:underline">{d.domain}</Link>
                    </div>
                  </TableCell>
                  <TableCell><ScanStatusBadge status={d.status} /></TableCell>
                  <TableCell className="text-muted-foreground">{d.category ?? "—"}</TableCell>
                  <TableCell><ScoreCell score={d.latest_score} /></TableCell>
                  <TableCell><SpamBadge risk={d.latest_spam_risk} /></TableCell>
                  <TableCell className="tabular-nums">{d.status === "scanned" ? d.opportunity_count : "—"}</TableCell>
                  <TableCell className="text-muted-foreground">{d.opportunity_status === "none" ? "—" : PIPELINE_LABEL[d.opportunity_status]}</TableCell>
                  <TableCell className="whitespace-nowrap text-muted-foreground">{fmtDate(d.last_scanned_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {data && <Pager page={page} pageSize={pageSize} total={data.total} onPage={setPage} />}
      </Card>
      <AddDomainsDialog open={addOpen} onOpenChange={setAddOpen} />
    </>
  )
}
