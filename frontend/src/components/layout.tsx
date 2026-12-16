import { useState, type ReactNode } from "react"
import { NavLink, useNavigate } from "react-router-dom"
import {
  Activity, FolderKanban, Globe, LayoutDashboard, Link2, Loader2, Menu, Moon, Search, Settings, Sparkles, Sun, X,
} from "lucide-react"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Progress } from "@/components/ui/progress"
import { useProject } from "@/hooks/project"
import { useJobs } from "@/hooks/jobs"
import { cn } from "@/lib/utils"

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/domains", label: "Domains & Scanner", icon: Globe },
  { to: "/opportunities", label: "Opportunities", icon: Sparkles },
  { to: "/discovery", label: "Discovery", icon: Search },
  { to: "/backlinks", label: "Backlink Monitor", icon: Link2 },
  { to: "/activity", label: "Activity", icon: Activity },
  { to: "/projects", label: "Projects", icon: FolderKanban },
  { to: "/settings", label: "Settings", icon: Settings },
]

function ThemeToggle() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"))
  return (
    <button
      className="flex w-full items-center gap-3 rounded-md px-3 py-2 text-sm text-muted-foreground hover:bg-accent hover:text-foreground"
      onClick={() => {
        const next = !dark
        document.documentElement.classList.toggle("dark", next)
        localStorage.setItem("bh-theme", next ? "dark" : "light")
        setDark(next)
      }}
    >
      {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
      {dark ? "Light theme" : "Dark theme"}
    </button>
  )
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { projects, projectId, setProjectId } = useProject()
  const { active } = useJobs()
  const navigate = useNavigate()
  return (
    <div className="flex h-full flex-col gap-4 p-3">
      <div className="flex items-center gap-2 px-2 pt-1">
        <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
          <Link2 className="size-4" />
        </div>
        <div>
          <div className="text-sm font-semibold leading-tight">Backlink Hunter</div>
          <div className="text-[11px] text-muted-foreground">Private · local</div>
        </div>
      </div>
      <div className="px-1">
        <div className="mb-1 px-1 text-[11px] font-medium uppercase tracking-wide text-muted-foreground">Project</div>
        {projects.length ? (
          <Select value={projectId ? String(projectId) : undefined} onValueChange={(v) => setProjectId(Number(v))}>
            <SelectTrigger className="w-full"><SelectValue placeholder="Choose project" /></SelectTrigger>
            <SelectContent>
              {projects.map((p) => <SelectItem key={p.id} value={String(p.id)}>{p.name}</SelectItem>)}
            </SelectContent>
          </Select>
        ) : (
          <button className="w-full rounded-md border border-dashed px-3 py-2 text-left text-sm text-muted-foreground hover:bg-accent" onClick={() => navigate("/projects")}>
            + Create a project
          </button>
        )}
      </div>
      <nav className="flex flex-col gap-0.5">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm text-muted-foreground transition-colors hover:bg-accent hover:text-foreground",
                isActive && "bg-accent font-medium text-foreground",
              )
            }
          >
            <Icon className="size-4" />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="mt-auto flex flex-col gap-2">
        {active.map((j) => (
          <NavLink to="/activity" key={j.id} className="rounded-md border bg-card p-2.5 text-xs">
            <div className="mb-1.5 flex items-center gap-1.5 font-medium">
              <Loader2 className="size-3 animate-spin" />
              <span className="truncate">{j.label}</span>
            </div>
            <Progress value={j.total ? (j.done / j.total) * 100 : 5} />
            <div className="mt-1 text-muted-foreground">{j.done} / {j.total || "…"}</div>
          </NavLink>
        ))}
        <ThemeToggle />
      </div>
    </div>
  )
}

export function Layout({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-60 shrink-0 border-r bg-sidebar lg:block">
        <div className="sticky top-0 h-screen">
          <Sidebar />
        </div>
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 border-r bg-sidebar">
            <button className="absolute top-3 right-3 p-1" onClick={() => setOpen(false)} aria-label="Close menu"><X className="size-4" /></button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-12 items-center gap-3 border-b bg-background/90 px-4 backdrop-blur lg:hidden">
          <button onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="size-5" /></button>
          <span className="text-sm font-semibold">Backlink Hunter</span>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 p-4 md:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  )
}
