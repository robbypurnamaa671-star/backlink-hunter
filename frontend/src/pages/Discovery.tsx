import { useEffect, useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { Archive, Copy, ExternalLink, Plus, Search, ShieldCheck } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { PageHeader } from "@/components/common"
import { useProject } from "@/hooks/project"
import { api, qs } from "@/lib/api"
import { OPP_TYPE_LABEL } from "@/lib/format"

type Query = { keyword: string; type: string; query: string; links: { google: string; bing: string; duckduckgo: string } }
type CC = { ok: boolean; error?: string; collection?: string; urls: { url: string; captured: string }[] }

export default function Discovery() {
  const { project, projectId } = useProject()
  const qc = useQueryClient()
  const [keywords, setKeywords] = useState("")
  const [niche, setNiche] = useState("")
  const [paste, setPaste] = useState("")
  const [ccDomain, setCcDomain] = useState("")
  useEffect(() => {
    setKeywords(project?.keywords ?? "")
    setNiche(project?.niche ?? "")
  }, [project?.id, project?.keywords, project?.niche])

  const gen = useMutation({
    mutationFn: () => api.post<{ queries: Query[]; note: string }>("/api/discovery/queries", {
      keywords: keywords.split(",").map((k) => k.trim()).filter(Boolean), niche, language: project?.language,
    }),
  })
  const add = useMutation({
    mutationFn: () => api.post<{ added: number; duplicates: number }>("/api/domains", { project_id: projectId, domains: paste, source: "query" }),
    onSuccess: (r) => { toast.success(`${r.added} domain(s) added`, { description: `${r.duplicates} already in this project` }); setPaste(""); qc.invalidateQueries() },
    onError: (e: Error) => toast.error(e.message),
  })
  const cc = useMutation({ mutationFn: () => api.get<CC>(`/api/discovery/commoncrawl${qs({ domain: ccDomain })}`) })

  const grouped = (gen.data?.queries ?? []).reduce<Record<string, Query[]>>((acc, q) => {
    ;(acc[q.type] ||= []).push(q)
    return acc
  }, {})

  return (
    <>
      <PageHeader title="Discovery" description="Find candidate websites using free, terms-compliant sources." />
      <div className="mb-4 flex items-start gap-3 rounded-lg border bg-card p-3 text-sm text-muted-foreground">
        <ShieldCheck className="mt-0.5 size-4 shrink-0 text-success" />
        Backlink Hunter never scrapes search engines. It builds targeted queries that open in your own browser; paste the sites you like below or import a CSV on the Domains page.
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader><CardTitle>Search query generator</CardTitle><CardDescription>Keyword and niche-based footprints for each opportunity type.</CardDescription></CardHeader>
          <CardContent className="flex flex-col gap-3">
            <div className="grid gap-3 sm:grid-cols-[1fr_200px_auto] sm:items-end">
              <div className="flex flex-col gap-1.5"><Label>Keywords (comma separated)</Label><Input value={keywords} onChange={(e) => setKeywords(e.target.value)} placeholder="gardening, composting, raised beds" /></div>
              <div className="flex flex-col gap-1.5"><Label>Niche</Label><Input value={niche} onChange={(e) => setNiche(e.target.value)} placeholder="gardening" /></div>
              <Button onClick={() => gen.mutate()} disabled={(!keywords.trim() && !niche.trim()) || gen.isPending}><Search />Generate</Button>
            </div>
            {Object.entries(grouped).map(([type, qs]) => (
              <div key={type}>
                <div className="mb-2 mt-2 flex items-center gap-2 text-sm font-medium">{OPP_TYPE_LABEL[type]}<Badge variant="secondary">{qs.length}</Badge></div>
                <ul className="divide-y rounded-md border">
                  {qs.map((q) => (
                    <li key={q.query} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
                      <code className="min-w-0 break-all text-xs">{q.query}</code>
                      <div className="flex shrink-0 gap-1">
                        <Button size="sm" variant="ghost" onClick={() => { navigator.clipboard.writeText(q.query); toast("Copied") }} aria-label="Copy query"><Copy /></Button>
                        <Button size="sm" variant="outline" asChild><a href={q.links.google} target="_blank" rel="noreferrer noopener">Google<ExternalLink /></a></Button>
                        <Button size="sm" variant="outline" asChild><a href={q.links.bing} target="_blank" rel="noreferrer noopener">Bing<ExternalLink /></a></Button>
                        <Button size="sm" variant="outline" asChild><a href={q.links.duckduckgo} target="_blank" rel="noreferrer noopener">DDG<ExternalLink /></a></Button>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </CardContent>
        </Card>
        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader><CardTitle>Add what you found</CardTitle><CardDescription>Paste URLs or domains from your searches. Duplicates are skipped.</CardDescription></CardHeader>
            <CardContent className="flex flex-col gap-3">
              <Textarea rows={7} value={paste} onChange={(e) => setPaste(e.target.value)} placeholder={"https://site-one.com/write-for-us\nsite-two.org"} />
              <Button onClick={() => add.mutate()} disabled={!paste.trim() || add.isPending || projectId === null}><Plus />Add to project</Button>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Common Crawl lookup</CardTitle><CardDescription>List archived opportunity-like pages on a domain from the free Common Crawl index (can be slow).</CardDescription></CardHeader>
            <CardContent className="flex flex-col gap-3">
              <div className="flex gap-2">
                <Input value={ccDomain} onChange={(e) => setCcDomain(e.target.value)} placeholder="example.com" />
                <Button variant="outline" onClick={() => cc.mutate()} disabled={!ccDomain.trim() || cc.isPending}><Archive />{cc.isPending ? "Looking…" : "Look up"}</Button>
              </div>
              {cc.data && !cc.data.ok && <p className="text-sm text-danger">{cc.data.error}</p>}
              {cc.data?.ok && (
                <div className="text-sm">
                  <div className="mb-1 text-xs text-muted-foreground">{cc.data.urls.length} page(s) in {cc.data.collection}</div>
                  <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto">
                    {cc.data.urls.map((u) => <li key={u.url} className="truncate"><a className="text-primary hover:underline" href={u.url} target="_blank" rel="noreferrer noopener">{u.url}</a></li>)}
                    {!cc.data.urls.length && <li className="text-muted-foreground">No matching archived pages.</li>}
                  </ul>
                </div>
              )}
              {cc.isError && <p className="text-sm text-danger">{(cc.error as Error).message}</p>}
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  )
}
