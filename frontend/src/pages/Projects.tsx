import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { Check, Plus, Trash2, X } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { PageHeader } from "@/components/common"
import { useProject } from "@/hooks/project"
import { api, type Project } from "@/lib/api"

const empty = { name: "", niche: "", keywords: "", language: "", description: "" }

function ProjectForm({ initial, onSubmit, submitLabel, busy }: { initial: typeof empty; onSubmit: (v: typeof empty) => void; submitLabel: string; busy?: boolean }) {
  const [f, setF] = useState(initial)
  const set = (k: keyof typeof empty) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value })
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="flex flex-col gap-1.5"><Label>Name</Label><Input value={f.name} onChange={set("name")} placeholder="My garden blog" /></div>
      <div className="flex flex-col gap-1.5"><Label>Niche</Label><Input value={f.niche} onChange={set("niche")} placeholder="gardening" /></div>
      <div className="flex flex-col gap-1.5 sm:col-span-2"><Label>Keywords (comma separated)</Label><Input value={f.keywords} onChange={set("keywords")} placeholder="gardening, compost, raised beds, vegetables" />
        <span className="text-xs text-muted-foreground">Used for topical relevance scoring and query generation.</span></div>
      <div className="flex flex-col gap-1.5"><Label>Content language (optional)</Label><Input value={f.language} onChange={set("language")} placeholder="en, id, es…" /></div>
      <div className="flex flex-col gap-1.5 sm:col-span-2"><Label>Description</Label><Textarea rows={2} value={f.description} onChange={set("description")} /></div>
      <div><Button disabled={!f.name.trim() || busy} onClick={() => onSubmit(f)}><Check />{submitLabel}</Button></div>
    </div>
  )
}

function Targets({ project }: { project: Project }) {
  const qc = useQueryClient()
  const [d, setD] = useState("")
  const { data } = useQuery({ queryKey: ["project", project.id], queryFn: () => api.get<Project>(`/api/projects/${project.id}`) })
  const add = useMutation({
    mutationFn: () => api.post(`/api/projects/${project.id}/targets`, { domain: d }),
    onSuccess: () => { setD(""); qc.invalidateQueries() },
    onError: (e: Error) => toast.error(e.message),
  })
  const del = useMutation({ mutationFn: (id: number) => api.del(`/api/projects/${project.id}/targets/${id}`), onSuccess: () => qc.invalidateQueries() })
  return (
    <div className="flex flex-col gap-2">
      <Label>Your websites (targets)</Label>
      <div className="flex flex-wrap gap-1.5">
        {data?.target_domains?.map((t) => (
          <Badge key={t.id} variant="secondary" className="gap-1.5 py-1">{t.domain}<button onClick={() => del.mutate(t.id)} aria-label={`Remove ${t.domain}`}><X /></button></Badge>
        ))}
        {!data?.target_domains?.length && <span className="text-xs text-muted-foreground">None yet</span>}
      </div>
      <div className="flex max-w-md gap-2">
        <Input value={d} onChange={(e) => setD(e.target.value)} placeholder="mysite.com" />
        <Button variant="outline" onClick={() => add.mutate()} disabled={!d.trim()}><Plus />Add</Button>
      </div>
    </div>
  )
}

export default function Projects() {
  const { projects, projectId, setProjectId } = useProject()
  const qc = useQueryClient()
  const [creating, setCreating] = useState(false)
  const create = useMutation({
    mutationFn: (v: typeof empty) => api.post<Project>("/api/projects", v),
    onSuccess: (p) => { toast.success("Project created"); setProjectId(p.id); setCreating(false); qc.invalidateQueries() },
    onError: (e: Error) => toast.error(e.message),
  })
  const update = useMutation({
    mutationFn: ({ id, v }: { id: number; v: typeof empty }) => api.patch(`/api/projects/${id}`, v),
    onSuccess: () => { toast.success("Project saved"); qc.invalidateQueries() },
    onError: (e: Error) => toast.error(e.message),
  })
  const del = useMutation({
    mutationFn: (id: number) => api.del(`/api/projects/${id}`),
    onSuccess: () => { setProjectId(null); qc.invalidateQueries() },
  })
  return (
    <>
      <PageHeader title="Projects" description="One project per website you build links for." actions={<Button onClick={() => setCreating(true)}><Plus />New project</Button>} />
      <div className="flex flex-col gap-4">
        {(creating || !projects.length) && (
          <Card>
            <CardHeader><CardTitle>New project</CardTitle></CardHeader>
            <CardContent><ProjectForm initial={empty} submitLabel="Create project" busy={create.isPending} onSubmit={(v) => create.mutate(v)} /></CardContent>
          </Card>
        )}
        {projects.map((p) => (
          <Card key={p.id} className={p.id === projectId ? "border-primary/50" : undefined}>
            <CardHeader className="flex-row items-start justify-between">
              <div>
                <CardTitle className="flex items-center gap-2">{p.name}{p.id === projectId && <Badge>Active</Badge>}</CardTitle>
                <CardDescription>{p.keyword_list.length} keyword(s){p.niche ? ` · ${p.niche}` : ""}</CardDescription>
              </div>
              <div className="flex gap-2">
                {p.id !== projectId && <Button size="sm" variant="outline" onClick={() => setProjectId(p.id)}>Switch to</Button>}
                <Button size="sm" variant="ghost" className="text-danger" onClick={() => { if (confirm(`Delete project "${p.name}" and all its domains, scans and backlinks?`)) del.mutate(p.id) }}><Trash2 /></Button>
              </div>
            </CardHeader>
            <CardContent className="flex flex-col gap-5">
              <ProjectForm
                key={`${p.id}-${p.name}-${p.keywords}`}
                initial={{ name: p.name, niche: p.niche ?? "", keywords: p.keywords ?? "", language: p.language ?? "", description: p.description ?? "" }}
                submitLabel="Save"
                busy={update.isPending}
                onSubmit={(v) => update.mutate({ id: p.id, v })}
              />
              <Targets project={p} />
            </CardContent>
          </Card>
        ))}
      </div>
    </>
  )
}
