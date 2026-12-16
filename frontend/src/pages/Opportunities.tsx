import { useState } from "react"
import { Link } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Download, ExternalLink, Sparkles } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { AcceptsBadge, EmptyState, PageHeader, Pager, ScoreCell, SortHead, SpamBadge } from "@/components/common"
import { useProject } from "@/hooks/project"
import { api, qs, type Opportunity, type Paged } from "@/lib/api"
import { OPP_STATUS_LABEL, OPP_TYPE_LABEL } from "@/lib/format"

export default function Opportunities() {
  const { projectId } = useProject()
  const qc = useQueryClient()
  const [type, setType] = useState("all")
  const [accepts, setAccepts] = useState("yes,unclear")
  const [status, setStatus] = useState("all")
  const [search, setSearch] = useState("")
  const [hidePaid, setHidePaid] = useState(false)
  const [sort, setSort] = useState("confidence")
  const [order, setOrder] = useState<"asc" | "desc">("desc")
  const [page, setPage] = useState(1)
  const pageSize = 50
  const filters = { project_id: projectId, type, accepts, status, search, include_paid: hidePaid ? false : undefined }
  const { data, isLoading } = useQuery({
    queryKey: ["opportunities", filters, sort, order, page],
    queryFn: () => api.get<Paged<Opportunity>>(`/api/opportunities${qs({ ...filters, sort, order, page, page_size: pageSize })}`),
    enabled: projectId !== null,
  })
  const setOppStatus = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) => api.patch(`/api/opportunities/${id}`, { status }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["opportunities"] }),
  })
  const onSort = (f: string) => {
    if (sort === f) setOrder(order === "asc" ? "desc" : "asc")
    else { setSort(f); setOrder(f === "domain" ? "asc" : "desc") }
  }
  const items = data?.items ?? []
  return (
    <>
      <PageHeader
        title="Opportunities"
        description="Pages whose content was checked for guest posts, editorial contributions, resource pages, directories, communities and partnerships."
        actions={<Button variant="outline" asChild><a href={`/api/opportunities/export.csv${qs(filters)}`}><Download />Export CSV</a></Button>}
      />
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b p-3">
          <Input className="w-56" placeholder="Search domain or URL…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} />
          <Select value={type} onValueChange={(v) => { setType(v); setPage(1) }}>
            <SelectTrigger><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All types</SelectItem>
              {Object.entries(OPP_TYPE_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
            </SelectContent>
          </Select>
          <Select value={accepts} onValueChange={(v) => { setAccepts(v); setPage(1) }}>
            <SelectTrigger><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="yes,unclear">Open or unclear</SelectItem>
              <SelectItem value="yes">Verified open only</SelectItem>
              <SelectItem value="unclear">Unclear only</SelectItem>
              <SelectItem value="no">Closed</SelectItem>
              <SelectItem value="all">Everything</SelectItem>
            </SelectContent>
          </Select>
          <Select value={status} onValueChange={(v) => { setStatus(v); setPage(1) }}>
            <SelectTrigger><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Any status</SelectItem>
              {Object.entries(OPP_STATUS_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
            </SelectContent>
          </Select>
          <label className="flex items-center gap-2 text-sm"><Checkbox checked={hidePaid} onCheckedChange={(v) => setHidePaid(!!v)} />Hide paid placements</label>
        </div>
        {!isLoading && !items.length ? (
          <EmptyState icon={<Sparkles />} title="No opportunities match">Scan domains to find pages. Only pages whose content mentions real submission instructions are marked open.</EmptyState>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <SortHead label="Domain" field="domain" sort={sort} order={order} onSort={onSort} />
                <TableHead>Page</TableHead>
                <SortHead label="Type" field="type" sort={sort} order={order} onSort={onSort} />
                <TableHead>Accepts</TableHead>
                <SortHead label="Confidence" field="confidence" sort={sort} order={order} onSort={onSort} />
                <SortHead label="BH Score" field="score" sort={sort} order={order} onSort={onSort} />
                <TableHead>Spam</TableHead>
                <TableHead>Contact</TableHead>
                <SortHead label="Status" field="status" sort={sort} order={order} onSort={onSort} />
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((o) => (
                <TableRow key={o.id}>
                  <TableCell><Link to={`/domains/${o.domain_id}`} className="font-medium hover:underline">{o.domain}</Link></TableCell>
                  <TableCell className="max-w-64">
                    <a href={o.url} target="_blank" rel="noreferrer noopener" className="flex items-center gap-1 truncate hover:underline" title={o.url}>
                      <span className="truncate">{o.page_title || o.url}</span><ExternalLink className="size-3 shrink-0" />
                    </a>
                    {o.paid_only && <Badge variant="warning" className="mt-1">Paid placement mentioned</Badge>}
                  </TableCell>
                  <TableCell className="whitespace-nowrap">{OPP_TYPE_LABEL[o.opportunity_type]}</TableCell>
                  <TableCell><AcceptsBadge value={o.accepts_submissions} verified={o.verified} /></TableCell>
                  <TableCell className="tabular-nums">{Math.round(o.confidence * 100)}%</TableCell>
                  <TableCell><ScoreCell score={o.domain_score} /></TableCell>
                  <TableCell><SpamBadge risk={o.domain_spam_risk} /></TableCell>
                  <TableCell className="max-w-48 truncate text-muted-foreground">{o.contact_email ?? "—"}</TableCell>
                  <TableCell>
                    <Select value={o.status} onValueChange={(v) => setOppStatus.mutate({ id: o.id, status: v })}>
                      <SelectTrigger className="h-8 min-w-28"><SelectValue /></SelectTrigger>
                      <SelectContent>{Object.entries(OPP_STATUS_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
                    </Select>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {data && <Pager page={page} pageSize={pageSize} total={data.total} onPage={setPage} />}
      </Card>
    </>
  )
}
