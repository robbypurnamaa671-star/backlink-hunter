import { useEffect, useState, type ReactNode } from "react"
import { Link, useParams } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { ArrowLeft, Bookmark, BookmarkCheck, CheckCircle2, ExternalLink, Info, Play, Save, Trash2, XCircle } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { AcceptsBadge, ScanStatusBadge, SpamBadge, Unavailable, scoreTone } from "@/components/common"
import { api, type DomainDetail, type Opportunity } from "@/lib/api"
import { OPP_STATUS_LABEL, OPP_TYPE_LABEL, PIPELINE_LABEL, fmtDate, fmtNum } from "@/lib/format"
import { cn } from "@/lib/utils"

function Fact({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <div className="flex flex-col gap-0.5 border-b py-2.5 last:border-0 sm:flex-row sm:items-start sm:gap-4">
      <div className="w-48 shrink-0 text-sm text-muted-foreground" title={hint}>{label}</div>
      <div className="min-w-0 text-sm break-words">{children}</div>
    </div>
  )
}

function yesNo(v: boolean | null | undefined, goodWhen = true) {
  if (v === null || v === undefined) return <Unavailable />
  const good = v === goodWhen
  const Icon = good ? CheckCircle2 : XCircle
  return <span className={cn("inline-flex items-center gap-1", good ? "text-success" : "text-danger")}><Icon className="size-4" />{v ? "Yes" : "No"}</span>
}

function val(v: ReactNode | null | undefined, source?: string | null) {
  if (v === null || v === undefined || v === "") return <Unavailable />
  return <>{v}{source && <span className="ml-2 text-xs text-muted-foreground">via {source.replace(/_/g, " ")}</span>}</>
}

function LinkList({ urls }: { urls: string[] | null | undefined }) {
  if (!urls?.length) return <Unavailable label="None found" />
  return (
    <ul className="flex flex-col gap-1">
      {urls.map((u) => (
        <li key={u}>
          {u.includes("@") && !u.startsWith("http") ? <span>{u}</span> : <a href={u} target="_blank" rel="noreferrer noopener" className="text-primary hover:underline">{u}</a>}
        </li>
      ))}
    </ul>
  )
}

function OpportunityCard({ o }: { o: Opportunity }) {
  const qc = useQueryClient()
  const m = useMutation({
    mutationFn: (status: string) => api.patch(`/api/opportunities/${o.id}`, { status }),
    onSuccess: () => qc.invalidateQueries(),
  })
  return (
    <Card>
      <CardContent className="flex flex-col gap-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="secondary">{OPP_TYPE_LABEL[o.opportunity_type]}</Badge>
              <AcceptsBadge value={o.accepts_submissions} verified={o.verified} />
              {o.paid_only && <Badge variant="warning">Mentions paid placement</Badge>}
              <span className="text-xs text-muted-foreground">Confidence {Math.round(o.confidence * 100)}%</span>
            </div>
            <a href={o.url} target="_blank" rel="noreferrer noopener" className="mt-1.5 flex items-center gap-1 font-medium hover:underline">
              {o.page_title || o.url}<ExternalLink className="size-3.5" />
            </a>
            <div className="truncate text-xs text-muted-foreground">{o.url}</div>
          </div>
          <Select value={o.status} onValueChange={(v) => m.mutate(v)}>
            <SelectTrigger className="h-8"><SelectValue /></SelectTrigger>
            <SelectContent>{Object.entries(OPP_STATUS_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        {!!o.evidence?.length && (
          <div>
            <div className="mb-1 text-xs font-medium text-muted-foreground">Evidence from the page</div>
            <ul className="flex flex-col gap-1 text-sm">{o.evidence.map((e, i) => <li key={i} className="border-l-2 pl-2 text-muted-foreground">“{e}”</li>)}</ul>
          </div>
        )}
        {!!o.requirements?.length && (
          <div>
            <div className="mb-1 text-xs font-medium text-muted-foreground">Publishing requirements found</div>
            <ul className="list-disc pl-5 text-sm">{o.requirements.map((r, i) => <li key={i}>{r}</li>)}</ul>
          </div>
        )}
        {o.contact_email && <div className="text-sm"><span className="text-muted-foreground">Contact: </span>{o.contact_email}</div>}
      </CardContent>
    </Card>
  )
}

function ManageForm({ d }: { d: DomainDetail }) {
  const qc = useQueryClient()
  const [form, setForm] = useState({
    category: d.category ?? "", niche: d.niche ?? "", opportunity_status: d.opportunity_status,
    contact_name: d.contact_name ?? "", contact_email: d.contact_email ?? "", contact_url: d.contact_url ?? "",
    publishing_requirements: d.publishing_requirements ?? "",
  })
  useEffect(() => {
    setForm({
      category: d.category ?? "", niche: d.niche ?? "", opportunity_status: d.opportunity_status,
      contact_name: d.contact_name ?? "", contact_email: d.contact_email ?? "", contact_url: d.contact_url ?? "",
      publishing_requirements: d.publishing_requirements ?? "",
    })
  }, [d.id, d.category, d.niche, d.opportunity_status, d.contact_name, d.contact_email, d.contact_url, d.publishing_requirements])
  const [note, setNote] = useState("")
  const save = useMutation({
    mutationFn: () => api.patch(`/api/domains/${d.id}`, Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v === "" ? null : v]))),
    onSuccess: () => { toast.success("Saved"); qc.invalidateQueries() },
    onError: (e: Error) => toast.error(e.message),
  })
  const addNote = useMutation({
    mutationFn: () => api.post("/api/notes", { domain_id: d.id, body: note }),
    onSuccess: () => { setNote(""); qc.invalidateQueries({ queryKey: ["domain", d.id] }) },
  })
  const delNote = useMutation({
    mutationFn: (id: number) => api.del(`/api/notes/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["domain", d.id] }),
  })
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value })
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader><CardTitle>Opportunity details</CardTitle><CardDescription>Your own records for outreach.</CardDescription></CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5"><Label>Outreach status</Label>
            <Select value={form.opportunity_status} onValueChange={(v) => setForm({ ...form, opportunity_status: v })}>
              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>{Object.entries(PIPELINE_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="flex flex-col gap-1.5"><Label>Category</Label><Input value={form.category} onChange={set("category")} /></div>
          <div className="flex flex-col gap-1.5"><Label>Niche</Label><Input value={form.niche} onChange={set("niche")} /></div>
          <div className="flex flex-col gap-1.5"><Label>Contact name</Label><Input value={form.contact_name} onChange={set("contact_name")} /></div>
          <div className="flex flex-col gap-1.5"><Label>Contact email</Label><Input value={form.contact_email} onChange={set("contact_email")} /></div>
          <div className="flex flex-col gap-1.5"><Label>Contact page / form URL</Label><Input value={form.contact_url} onChange={set("contact_url")} /></div>
          <div className="flex flex-col gap-1.5 sm:col-span-2"><Label>Publishing requirements</Label>
            <Textarea rows={4} value={form.publishing_requirements} onChange={set("publishing_requirements")} placeholder="Word count, topics, link policy, turnaround…" />
          </div>
          <div className="sm:col-span-2"><Button onClick={() => save.mutate()} disabled={save.isPending}><Save />Save details</Button></div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Notes</CardTitle></CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add a note…" />
          <div><Button variant="outline" disabled={!note.trim() || addNote.isPending} onClick={() => addNote.mutate()}>Add note</Button></div>
          <ul className="flex flex-col gap-2">
            {d.notes.map((n) => (
              <li key={n.id} className="group rounded-md border p-3 text-sm">
                <div className="mb-1 flex justify-between text-xs text-muted-foreground">
                  {fmtDate(n.created_at, true)}
                  <button className="opacity-0 group-hover:opacity-100" onClick={() => delNote.mutate(n.id)} aria-label="Delete note"><Trash2 className="size-3.5" /></button>
                </div>
                <div className="whitespace-pre-wrap">{n.body}</div>
              </li>
            ))}
            {!d.notes.length && <li className="text-sm text-muted-foreground">No notes yet.</li>}
          </ul>
        </CardContent>
      </Card>
    </div>
  )
}

export default function DomainDetailPage() {
  const id = Number(useParams().id)
  const qc = useQueryClient()
  const { data: d } = useQuery({
    queryKey: ["domain", id],
    queryFn: () => api.get<DomainDetail>(`/api/domains/${id}`),
    refetchInterval: (q) => {
      const s = (q.state.data as DomainDetail | undefined)?.status
      return s === "queued" || s === "scanning" ? 2500 : false
    },
  })
  const rescan = useMutation({
    mutationFn: () => api.post("/api/scans", { domain_ids: [id] }),
    onSuccess: () => { toast.success("Scan started"); qc.invalidateQueries() },
    onError: (e: Error) => toast.error(e.message),
  })
  const toggleSave = useMutation({
    mutationFn: () => api.patch(`/api/domains/${id}`, { saved: !d?.saved }),
    onSuccess: () => qc.invalidateQueries(),
  })
  if (!d) return <div className="text-sm text-muted-foreground">Loading…</div>
  const s = d.latest_scan
  const q = d.quality
  const factors = q ? Object.entries(q.factors) : []
  return (
    <>
      <Link to="/domains" className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" />Domains</Link>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">{d.domain}</h1>
            <ScanStatusBadge status={d.status} />
            {d.category && <Badge variant="secondary">{d.category}</Badge>}
          </div>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">{s?.title ?? "Not scanned yet"}</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" asChild><a href={s?.final_url ?? `https://${d.domain}`} target="_blank" rel="noreferrer noopener"><ExternalLink />Visit</a></Button>
          <Button variant="outline" onClick={() => toggleSave.mutate()}>{d.saved ? <BookmarkCheck className="text-primary" /> : <Bookmark />}{d.saved ? "Saved" : "Save"}</Button>
          <Button onClick={() => rescan.mutate()} disabled={rescan.isPending || d.status === "scanning" || d.status === "queued"}><Play />{d.last_scanned_at ? "Rescan" : "Scan"}</Button>
        </div>
      </div>

      {(s?.error || s?.blocked_reason) && (
        <div className="mb-4 rounded-lg border border-danger/40 bg-danger/10 p-3 text-sm">
          <b>{d.status === "blocked" ? "Scan blocked" : "Scan failed"}:</b> {s.blocked_reason || s.error}
          {d.status === "blocked" && <span className="text-muted-foreground"> Backlink Hunter does not bypass robots.txt, logins or bot challenges.</span>}
        </div>
      )}

      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Card><CardContent className="py-4">
          <div className="text-xs text-muted-foreground">Backlink Hunter Quality Score</div>
          <div className={cn("mt-1 text-3xl font-semibold tabular-nums", scoreTone(q?.score))}>{q ? q.score : "—"}<span className="text-base text-muted-foreground">/100</span></div>
          <div className="mt-1 text-xs text-muted-foreground">Own metric · not DA, DR or a Google score</div>
        </CardContent></Card>
        <Card><CardContent className="py-4">
          <div className="text-xs text-muted-foreground">Spam risk</div>
          <div className="mt-2"><SpamBadge risk={q?.spam_risk} /></div>
          <div className="mt-1 text-xs text-muted-foreground">{q ? `Risk points: ${q.spam_score}/100` : "Scan to evaluate"}</div>
        </CardContent></Card>
        <Card><CardContent className="py-4">
          <div className="text-xs text-muted-foreground">Opportunity pages</div>
          <div className="mt-1 text-3xl font-semibold tabular-nums">{d.opportunities.filter((o) => o.accepts_submissions !== "no").length}</div>
          <div className="mt-1 text-xs text-muted-foreground">{d.opportunities.filter((o) => o.verified).length} verified open</div>
        </CardContent></Card>
      </div>

      <Tabs defaultValue="overview">
        <TabsList className="flex-wrap">
          <TabsTrigger value="overview">Scan results</TabsTrigger>
          <TabsTrigger value="quality">Quality analysis</TabsTrigger>
          <TabsTrigger value="opportunities">Opportunities ({d.opportunities.length})</TabsTrigger>
          <TabsTrigger value="manage">Manage & notes</TabsTrigger>
          <TabsTrigger value="history">History</TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          {!s ? <Card><CardContent className="py-10 text-center text-sm text-muted-foreground">Not scanned yet.</CardContent></Card> : (
            <div className="grid gap-4 xl:grid-cols-2">
              <Card><CardHeader><CardTitle>Website</CardTitle></CardHeader><CardContent>
                <Fact label="Homepage title">{val(s.title)}</Fact>
                <Fact label="Meta description">{val(s.meta_description)}</Fact>
                <Fact label="Final URL">{val(s.final_url)}</Fact>
                <Fact label="HTTP status">{val(s.http_status)}{s.response_ms != null && <span className="ml-2 text-xs text-muted-foreground">{s.response_ms} ms</span>}</Fact>
                <Fact label="HTTPS available">{yesNo(s.https_available)}</Fact>
                <Fact label="Language">{val(s.language, s.language_source)}</Fact>
                <Fact label="Country" hint="Only shown when reliably identifiable">{val(s.country, s.country_source)}</Fact>
                <Fact label="Category">{val(s.category)}</Fact>
                <Fact label="Rendered with browser">{s.rendered_with_browser ? "Yes (JavaScript page)" : "No"}</Fact>
              </CardContent></Card>
              <Card><CardHeader><CardTitle>Crawl & registration</CardTitle></CardHeader><CardContent>
                <Fact label="robots.txt">{yesNo(s.robots_txt_found)}{s.robots_allows_crawl === false && <span className="ml-2 text-xs text-danger">disallows crawling</span>}</Fact>
                <Fact label="XML sitemap">{yesNo(s.sitemap_found)}{s.sitemap_url_count != null && <span className="ml-2 text-xs text-muted-foreground">{fmtNum(s.sitemap_url_count)} URLs read</span>}</Fact>
                <Fact label="Noindex on homepage">{yesNo(s.meta_noindex, false)}</Fact>
                <Fact label="Internal pages discovered">{val(fmtNum(s.internal_pages_count))}</Fact>
                <Fact label="External links discovered">{val(fmtNum(s.external_links_count))}</Fact>
                <Fact label="Pages fetched in scan">{s.pages_fetched}</Fact>
                <Fact label="DNS">{yesNo(s.dns_resolves)}{s.ip_addresses?.length ? <span className="ml-2 text-xs text-muted-foreground">{s.ip_addresses.slice(0, 3).join(", ")}</span> : null}</Fact>
                <Fact label="Registration date (RDAP)">{val(s.registration_date)}{!s.registration_date && s.rdap_status && <span className="ml-2 text-xs text-muted-foreground">({s.rdap_status.replace("_", " ")})</span>}</Fact>
                <Fact label="Registrar">{val(s.registrar)}</Fact>
              </CardContent></Card>
              <Card className="xl:col-span-2"><CardHeader><CardTitle>Public contact & guidelines</CardTitle></CardHeader><CardContent>
                <Fact label="Emails">{s.contact_emails?.length ? s.contact_emails.join(", ") : <Unavailable label="None found" />}</Fact>
                <Fact label="Contact pages"><LinkList urls={s.contact_pages} /></Fact>
                <Fact label="Publishing guidelines"><LinkList urls={s.guideline_pages} /></Fact>
                <Fact label="Social profiles"><LinkList urls={s.social_links} /></Fact>
              </CardContent></Card>
            </div>
          )}
        </TabsContent>

        <TabsContent value="quality">
          {!q ? <Card><CardContent className="py-10 text-center text-sm text-muted-foreground">No quality analysis yet.</CardContent></Card> : (
            <div className="grid gap-4 xl:grid-cols-3">
              <Card className="xl:col-span-2">
                <CardHeader><CardTitle>Score breakdown</CardTitle><CardDescription>{q.disclaimer}</CardDescription></CardHeader>
                <CardContent className="flex flex-col gap-4">
                  {factors.map(([k, f]) => (
                    <div key={k}>
                      <div className="mb-1 flex items-center justify-between text-sm">
                        <span className="font-medium">{f.label} <span className="text-xs font-normal text-muted-foreground">weight {f.weight}</span></span>
                        {f.available ? <span className="tabular-nums">{f.points}/100</span> : <Unavailable />}
                      </div>
                      <Progress value={f.points ?? 0} className={cn(!f.available && "opacity-40")} />
                      {!!f.notes.length && <div className="mt-1 text-xs text-muted-foreground">{f.notes.join(" · ")}</div>}
                    </div>
                  ))}
                </CardContent>
              </Card>
              <div className="flex flex-col gap-4">
                <Card>
                  <CardHeader><CardTitle>Spam-risk flags</CardTitle></CardHeader>
                  <CardContent>
                    {q.spam_flags?.length ? <ul className="list-disc pl-5 text-sm">{q.spam_flags.map((f) => <li key={f}>{f}</li>)}</ul> : <p className="text-sm text-muted-foreground">No spam signals detected.</p>}
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader><CardTitle className="flex items-center gap-2"><Info className="size-4" />Unavailable metrics</CardTitle></CardHeader>
                  <CardContent className="text-sm text-muted-foreground">
                    {q.unavailable?.length ? <>Not included in the score: {q.unavailable.join(", ")}.</> : "All factors were measurable."}
                    <p className="mt-2">Traffic, authority and backlink counts are not available without paid data sources, so they are never estimated.</p>
                  </CardContent>
                </Card>
              </div>
            </div>
          )}
        </TabsContent>

        <TabsContent value="opportunities" className="flex flex-col gap-3">
          {d.opportunities.length ? d.opportunities.map((o) => <OpportunityCard key={o.id} o={o} />) : (
            <Card><CardContent className="py-10 text-center text-sm text-muted-foreground">No opportunity pages found. Only pages whose content was checked are listed here.</CardContent></Card>
          )}
        </TabsContent>

        <TabsContent value="manage"><ManageForm d={d} /></TabsContent>

        <TabsContent value="history">
          <Card><CardContent className="px-0 py-2">
            <ul className="divide-y">
              {d.history.map((h) => (
                <li key={h.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-2.5 text-sm">
                  <span className="flex items-center gap-2">
                    <Badge variant={h.status === "ok" ? "success" : h.status === "blocked" ? "warning" : "danger"}>{h.status}</Badge>
                    {h.message}
                  </span>
                  <span className="text-xs text-muted-foreground">{fmtDate(h.started_at, true)} · {h.pages_fetched} requests · {h.duration_ms ? `${Math.round(h.duration_ms / 1000)}s` : ""}</span>
                </li>
              ))}
              {!d.history.length && <li className="px-5 py-6 text-sm text-muted-foreground">No scans yet.</li>}
            </ul>
          </CardContent></Card>
        </TabsContent>
      </Tabs>
    </>
  )
}
