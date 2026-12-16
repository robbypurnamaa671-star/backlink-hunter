import { createContext, useContext, useEffect, useState, type ReactNode } from "react"
import { useQuery } from "@tanstack/react-query"
import { api, type Project } from "@/lib/api"

type Ctx = {
  projects: Project[]
  projectId: number | null
  project: Project | null
  setProjectId: (id: number | null) => void
  loading: boolean
}

const ProjectContext = createContext<Ctx | null>(null)

export function ProjectProvider({ children }: { children: ReactNode }) {
  const { data = [], isLoading } = useQuery({ queryKey: ["projects"], queryFn: () => api.get<Project[]>("/api/projects") })
  const [projectId, setId] = useState<number | null>(() => {
    const v = localStorage.getItem("bh-project")
    return v ? Number(v) : null
  })
  useEffect(() => {
    if (isLoading) return
    if (data.length && (projectId === null || !data.some((p) => p.id === projectId))) setId(data[0].id)
    if (!data.length && projectId !== null) setId(null)
  }, [data, isLoading, projectId])
  const setProjectId = (id: number | null) => {
    setId(id)
    if (id === null) localStorage.removeItem("bh-project")
    else localStorage.setItem("bh-project", String(id))
  }
  const project = data.find((p) => p.id === projectId) ?? null
  return (
    <ProjectContext.Provider value={{ projects: data, projectId, project, setProjectId, loading: isLoading }}>
      {children}
    </ProjectContext.Provider>
  )
}

export function useProject() {
  const ctx = useContext(ProjectContext)
  if (!ctx) throw new Error("useProject outside provider")
  return ctx
}
