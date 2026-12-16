import { useEffect, useRef } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { api, type Job } from "@/lib/api"

/** Polls background jobs while any are running and refreshes data when they finish. */
export function useJobs() {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ["jobs"],
    queryFn: () => api.get<Job[]>("/api/jobs"),
    refetchInterval: (query) => {
      const data = query.state.data as Job[] | undefined
      return data?.some((j) => j.status === "running" || j.status === "pending") ? 1500 : 10000
    },
  })
  const seen = useRef<Record<string, string>>({})
  useEffect(() => {
    for (const j of q.data ?? []) {
      const prev = seen.current[j.id]
      if (prev && prev !== j.status && ["done", "failed", "cancelled"].includes(j.status)) {
        if (j.status === "done") toast.success(`${j.label}: finished`)
        else if (j.status === "failed") toast.error(`${j.label}: failed`, { description: j.error ?? undefined })
        else toast(`${j.label}: cancelled`)
        qc.invalidateQueries({ predicate: (query) => query.queryKey[0] !== "jobs" })
      } else if (prev && j.status === "running" && j.done > 0) {
        qc.invalidateQueries({ queryKey: ["domains"] })
      }
      seen.current[j.id] = j.status
    }
  }, [q.data, qc])
  const active = (q.data ?? []).filter((j) => j.status === "running" || j.status === "pending")
  return { jobs: q.data ?? [], active }
}
